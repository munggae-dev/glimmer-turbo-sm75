"""Record one-slot visible continuations on a local Glimmer server after warm-up."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from parallel import MODEL, http

QUESTIONS = {
    "ko": (
        "모든 시계가 멈춘 도시에서 우편배달부가 매일 아침 배달되는 편지 한 통의 발신인을 찾아 나선다. "
        "이 장면으로 시작하는 SF 소설을 한국어로 2,000자 정도 써 줘. 짧은 문단과 구체적인 묘사를 사용해. "
        "제목이나 마크다운 없이 바로 소설 본문으로 시작해."
    ),
    "en": (
        "In a city where all the clocks have stopped, a postal worker sets out to find the sender of a "
        "letter that arrives every morning. Write a 900-word science fiction story in English beginning "
        "with that scene. Use short paragraphs and concrete details. Begin directly with the story. "
        "No title or Markdown."
    ),
}
LIMIT = 512


def digest(data):
    return hashlib.sha256(data).hexdigest()


def input_ids(question):
    data = dict(messages=[dict(role="user", content=question)], reasoning_effort="low")
    prefix = http("/apply-template", data)["prompt"]
    # Finish the assistant header in the prompt. Generation starts in the public answer.
    if not prefix.endswith("<|start|>assistant"):
        raise RuntimeError("Unexpected Glimmer template")
    prefix += " to=user<|message|>"
    return http("/tokenize", dict(content=prefix, add_special=True, parse_special=True))["tokens"]


def capture(ids):
    body = dict(prompt=ids, stream=True, return_tokens=True, id_slot=0, cache_prompt=False,
                temperature=0, top_k=64, top_p=0.95, min_p=0, seed=42, n_predict=LIMIT)

    def consume(response):
        chunks = []
        for line in response:
            if not line.startswith(b"data: ") or line[6:].strip() == b"[DONE]":
                continue
            ts = (time.monotonic_ns() - start) // 1000
            row = json.loads(line[6:])
            if "error" in row:
                raise RuntimeError("Completion failed")
            if not row.get("stop"):
                # Incomplete UTF-8 can defer a delta until the next token.
                n = row["tokens_predicted"]
                if n:
                    if chunks and n <= chunks[-1][1]:
                        raise RuntimeError("Non-monotone token positions")
                    chunks.append([ts, n, row["content"]])
                continue
            t = row["timings"]
            if row["id_slot"] != 0 or row["truncated"] or t["prompt_n"] != len(ids) or t["cache_n"]:
                raise RuntimeError("Unexpected slot or input accounting")
            if not (chunks and chunks[0][1] == 1 and chunks[-1][1] <= row["tokens_predicted"] == t["predicted_n"] == LIMIT
                    and t["draft_n"] > 0 and t["predicted_ms"] > 0):
                raise RuntimeError(("Expected a full continuation", t["predicted_n"], row["stop_type"]))
            text = "".join(s for _, _, s in chunks)
            if not text.strip() or "<|" in text or "�" in text:
                raise RuntimeError("Unexpected control marker or invalid text")
            rate = 1000 * (t["predicted_n"] - 1) / t["predicted_ms"]
            if abs(rate - t["predicted_per_second"]) > 0.001:
                raise RuntimeError("Reported decode rate differs from raw timing")
            return dict(input_tokens=len(ids), input_sha256=digest(json.dumps(ids).encode()),
                        request_sha256=digest(json.dumps(body, sort_keys=True).encode()),
                        output_sha256=digest(text.encode()),
                        generated_tokens=t["predicted_n"], cached_tokens=t["cache_n"], draft_tokens=t["draft_n"],
                        finish_reason=row["stop_type"], decode_ms=t["predicted_ms"], prompt_ms=t["prompt_ms"],
                        finish_us=ts, chunks=chunks)
        raise RuntimeError("Missing terminal event")

    start = time.monotonic_ns()
    return http("/completion", body, consume)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    props = http("/props")
    if not (props["total_slots"] == 1 and props["model_alias"] == MODEL and
            props["default_generation_settings"]["n_ctx"] == 262144 and not props["modalities"]["vision"]):
        raise ValueError("Use one text slot with CTX=262144")
    if any(slot["is_processing"] for slot in http("/slots")):
        raise ValueError("Use an idle, dedicated server")
    args.directory.mkdir(parents=True, exist_ok=True)
    warm = http("/v1/chat/completions", dict(model=MODEL, temperature=0, seed=42, cache_prompt=False,
                messages=[dict(role="user", content="Reply with 42 only.")], max_tokens=160, reasoning_effort="low"))
    if warm["timings"]["draft_n"] < 1:
        raise RuntimeError("DFlash2 is required")
    ids = {lang: input_ids(question) for lang, question in QUESTIONS.items()}
    for trial, order in enumerate(("ko en", "en ko", "ko en"), 1):
        for lang in order.split():
            path = args.directory / f"decode-{lang}-{trial}.json"
            if path.exists():
                raise FileExistsError(path)
            record = dict(language=lang, question=QUESTIONS[lang], trial=trial, **capture(ids[lang]))
            with path.open("x", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False, separators=(",", ":"))
                f.write("\n")
            print(lang, trial, record["generated_tokens"], record["decode_ms"], flush=True)


if __name__ == "__main__":
    main()
