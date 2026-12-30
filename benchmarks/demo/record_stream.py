"""Capture only user-visible text and its client arrival times from one local chat."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from parallel import MODEL, http, token_ids

QUESTION = (
    "Write iterative binary search in Python as search(a, x). Return the index or -1. "
    "Use short variable names and keep lines under 36 characters. "
    "Only the function, no comments or Markdown."
)


STORIES = {
    "en": (
        "A lighthouse keeper on the Moon hears ocean waves on the radio. "
        "Write a vivid science fiction story in English about the keeper's search for the source. "
        "Take us through the investigation scene by scene with short paragraphs and a surprise ending. "
        "Start directly with the story. No title or Markdown."
    ),
    "ko": (
        "달의 등대지기가 무전기에서 파도 소리를 듣는다. 소리의 정체를 찾아가는 과정을 그린 "
        "새로운 단편소설을 한국어로 1,000자 정도 써 줘. 짧은 문단과 생생한 묘사를 사용하고, "
        "마지막은 뜻밖의 발견으로 끝내 줘. 제목이나 마크다운 없이 소설 본문만 출력해."
    ),
}


def record(story=None):
    question = STORIES[story] if story else QUESTION
    props = http("/props")
    if props["total_slots"] != 1 or props["default_generation_settings"]["n_ctx"] != 8192:
        raise RuntimeError("Use one slot with an 8192-token context")
    options = {
        "model": MODEL,
        "temperature": 0,
        "seed": 42,
        "cache_prompt": False,
        "reasoning_effort": "low",
        "top_k": 64,
        "top_p": 0.95,
        "min_p": 0,
    }
    url = "/v1/chat/completions"
    warm = http(
        url,
        {
            **options,
            "messages": [{"role": "user", "content": "Reply with only 42."}],
            "max_tokens": 128,
        },
    )
    if not warm["timings"].get("draft_n"):
        raise RuntimeError("DFlash2 warm-up failed")
    ids = token_ids(question)
    request = {
        **options,
        "messages": [{"role": "user", "content": question}],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": 2048 if story else 1024,
    }

    def consume(response):
        chunks = []
        finish = timing = usage = None
        for line in response:
            if not line.startswith(b"data: "):
                continue
            at_us = (time.monotonic_ns() - start) // 1000
            if line[6:].strip() == b"[DONE]":
                break
            event = json.loads(line[6:])
            if "error" in event:
                raise RuntimeError("Server error during generation")
            timing = event.get("timings") or timing
            usage = event.get("usage") or usage
            for choice in event.get("choices", []):
                finish = choice.get("finish_reason") or finish
                text = choice.get("delta", {}).get("content")
                if text:
                    chunks.append([at_us, text])
        else:
            raise RuntimeError("Missing end of stream")
        if not chunks or finish != "stop" or not timing or not usage:
            raise RuntimeError("Incomplete reply")
        if (
            not timing.get("draft_n")
            or timing["cache_n"]
            or not (
                len(ids) == timing["prompt_n"] == usage["prompt_tokens"]
                and timing["predicted_n"] == usage["completion_tokens"]
            )
        ):
            raise RuntimeError("Unexpected token accounting or missing draft")
        answer = "".join(text for _, text in chunks)
        return {
            "request": request,
            "input_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
            "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(),
            "input_tokens": len(ids),
            "cached_tokens": timing["cache_n"],
            "draft_tokens": timing["draft_n"],
            "generated_tokens": timing["predicted_n"],
            "finish_reason": finish,
            "finish_us": at_us,
            "chunks": chunks,
        }

    start = time.monotonic_ns()
    result = http(url, request, consume)
    if story:
        # Count the visible answer separately, outside the timed request.
        answer = "".join(text for _, text in result["chunks"])
        tokens = http("/tokenize", {"content": answer, "add_special": False, "parse_special": False})
        result["visible_tokens"] = len(tokens["tokens"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--story", choices=sorted(STORIES), help="Capture long prose instead of Python")
    args = parser.parse_args()
    print(json.dumps(record(args.story), ensure_ascii=False))
