"""Capture only user-visible text and its client arrival times from one local chat."""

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


def record():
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
    ids = token_ids(QUESTION)
    request = {
        **options,
        "messages": [{"role": "user", "content": QUESTION}],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": 1024,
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
    return http(url, request, consume)


if __name__ == "__main__":
    print(json.dumps(record(), ensure_ascii=False))
