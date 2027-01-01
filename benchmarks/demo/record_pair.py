"""Capture two concurrent requests on one local server. Save visible deltas and timings only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from parallel import MODEL, http, prompt, token_ids


TASKS = {
    "ko": [
        "달의 등대지기가 무전기에서 파도 소리를 듣는다. 이 장면으로 시작하는 짧은 SF 소설을 한국어로 써 줘. "
        "짧은 문단 네 개에 생생한 묘사와 뜻밖의 결말을 담아 줘. 제목이나 마크다운 없이 이야기로 바로 시작해.",
        "자정에 출발하는 기차의 차장이 내일 날짜가 찍힌 승차권을 발견한다. 이 장면으로 시작하는 짧은 판타지 소설을 한국어로 써 줘. "
        "짧은 문단 네 개에 생생한 묘사와 뜻밖의 결말을 담아 줘. 제목이나 마크다운 없이 이야기로 바로 시작해.",
    ],
    "en": [
        "A lighthouse keeper on the Moon hears ocean waves on the radio. Start with that moment and write "
        "a short science fiction story in English. Use four short paragraphs, vivid details and a surprise ending. "
        "Start directly with the story. No title or Markdown.",
        "The conductor of a midnight train finds a ticket dated tomorrow. Start with that moment and write "
        "a short fantasy story in English. Use four short paragraphs, vivid details and a surprise ending. "
        "Start directly with the story. No title or Markdown.",
    ],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stamp():
    return time.monotonic_ns() // 1000


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def capture(case):
    fixed = case == "fixed"
    slots = (0, 1)
    inputs = [prompt(512, 2027 + s) if fixed else token_ids(TASKS[case][s]) for s in slots]
    limit = 512 if fixed else 2048
    gate = threading.Barrier(2, timeout=10)

    def run(slot):
        data = dict(id_slot=slot, temperature=0, seed=42, cache_prompt=False, stream=True,
                    top_k=64, top_p=0.95, min_p=0)
        if fixed:
            data.update(prompt=inputs[slot], return_tokens=True, ignore_eos=True, n_predict=limit)
        else:
            data.update(messages=[dict(role="user", content=TASKS[case][slot])], reasoning_effort="low",
                        model=MODEL, max_tokens=limit, stream_options={"include_usage": True})

        def consume(response):
            chunks, arrivals = [], []
            output = hashlib.sha256()
            first = finish = usage = timing = end = None
            for line in response:
                if not line.startswith(b"data: "):
                    continue
                now = stamp() - start
                if line[6:].strip() == b"[DONE]":
                    end = now
                    break
                event = json.loads(line[6:])
                if "error" in event:
                    raise RuntimeError("Error in the generation stream")
                timing = event.get("timings") or timing
                if fixed:
                    # Only the terminal event has an authoritative slot ID.
                    if event.get("stop"):
                        check(event["id_slot"] == slot, "slot mismatch")
                        check(not event["truncated"], "input truncated")
                        end, finish = now, event["stop_type"]
                        break
                    output.update(event.get("content", "").encode())
                    arrivals.extend([now] * len(event.get("tokens", [])))
                    continue
                usage = event.get("usage") or usage
                for choice in event.get("choices", []):
                    finish = choice.get("finish_reason") or finish
                    delta = choice.get("delta", {})
                    if first is None and any(delta.get(k) for k in ("content", "reasoning", "reasoning_content")):
                        first = now
                    if delta.get("content"):
                        chunks.append([now, delta["content"]])
            check(timing and end and finish and timing["draft_n"] > 0, "incomplete stream or inactive DFlash2")
            check(timing["cache_n"] == 0 and timing["prompt_n"] == len(inputs[slot]), "prompt changed")
            n = timing["predicted_n"]
            if fixed:
                check(len(arrivals) == n == limit, "token count mismatch")
                first = arrivals[0]
                extra = dict(arrival_us=arrivals, output_sha256=output.hexdigest())
            else:
                check(first and chunks and finish == "stop" and n < limit, f"incomplete story on slot {slot}: {finish}")
                check(usage["prompt_tokens"] == len(inputs[slot]) and usage["completion_tokens"] == n, "usage mismatch")
                extra = dict(question=TASKS[case][slot], chunks=chunks,
                             answer_sha256=sha("".join(s for _, s in chunks).encode()))
            return dict(slot=slot, start_us=start, first_us=first, duration_us=end, finish_reason=finish,
                        input_sha256=sha(json.dumps(inputs[slot]).encode()), input_tokens=len(inputs[slot]),
                        request_sha256=sha(json.dumps(data, sort_keys=True).encode()), cached_tokens=timing["cache_n"],
                        generated_tokens=n, draft_tokens=timing["draft_n"], decode_ms=timing["predicted_ms"], **extra)

        gate.wait()
        if slot:
            time.sleep(0.05)
        start = stamp()
        return http("/completion" if fixed else "/v1/chat/completions", data, consume)

    both = False
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(run, s) for s in slots]
        while not both and not any(t.done() for t in tasks):
            time.sleep(0.08)
            both = {s["id"] for s in http("/slots") if s["is_processing"]} == {0, 1}
        rows = [t.result() for t in tasks]
    t0 = rows[0]["start_us"]
    for row in rows:
        row["start_us"] -= t0
        if not fixed:
            text = "".join(s for _, s in row["chunks"])
            row["visible_tokens"] = len(http("/tokenize", dict(content=text, add_special=False, parse_special=False))["tokens"])
    check(both and 0 < rows[1]["start_us"] < rows[0]["first_us"], "overlap or admission order changed")
    return dict(case=case, simultaneous=both, limit=limit, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory for new JSON captures")
    parser.add_argument("--case", choices=(*TASKS, "fixed", "all"), default="all")
    args = parser.parse_args()
    props = http("/props")
    ctx = props["default_generation_settings"]["n_ctx"]
    check(props["total_slots"] == 2 and ctx == 262144 and not props["modalities"]["vision"],
          "Expected two text slots and CTX=262144")
    check(not any(s["is_processing"] for s in http("/slots")), "use an idle, isolated server")
    args.directory.mkdir(parents=True, exist_ok=True)
    warm = http("/v1/chat/completions", dict(model=MODEL, messages=[dict(role="user", content="Reply only 42.")],
                max_tokens=160, reasoning_effort="low", temperature=0, seed=42, cache_prompt=False))
    check(warm["timings"]["draft_n"] > 0, "DFlash2 required")
    for case in (("fixed", "ko", "en") if args.case == "all" else [args.case]):
        path = args.directory / f"pair-{case}.json"
        if path.exists():
            raise FileExistsError(path)
        result = capture(case)
        with path.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        print(case, [(r["generated_tokens"], r["duration_us"]) for r in result["rows"]], flush=True)


if __name__ == "__main__":
    main()
