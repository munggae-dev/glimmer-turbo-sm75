"""Record a warm, single-client stream from a dedicated local Glimmer server."""

import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from parallel import http, prompt


def capture(index, limit):
    ids = prompt(512, index)
    body = dict(
        prompt=ids,
        stream=True,
        temperature=0,
        seed=42,
        ignore_eos=True,
        cache_prompt=False,
        return_tokens=True,
        n_predict=limit,
    )
    arrivals = []
    output = hashlib.sha256()

    def consume(response):
        for line in response:
            if not line.startswith(b"data: ") or line[6:].strip() == b"[DONE]":
                continue
            elapsed_us = (time.monotonic_ns() - start) // 1000
            event = json.loads(line[6:])
            if "error" in event:
                raise RuntimeError(event["error"])
            if not event.get("stop"):
                output.update(event["content"].encode())
                arrivals.extend([elapsed_us] * len(event["tokens"]))
                continue
            t = event["timings"]
            if event["truncated"] or t["cache_n"] != 0 or t["prompt_n"] != len(ids):
                raise RuntimeError("Unexpected input or cache")
            if len(arrivals) != t["predicted_n"] or t["predicted_n"] < limit or not t["draft_n"]:
                raise RuntimeError((len(arrivals), t))
            return {
                "prompt_index": index,
                "input_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                "output_sha256": output.hexdigest(),
                "input_tokens": len(ids),
                "output_tokens": t["predicted_n"],
                "cached_tokens": t["cache_n"],
                "prompt_ms": t["prompt_ms"],
                "decode_ms": t["predicted_ms"],
                "draft_tokens": t["draft_n"],
                "finish_us": elapsed_us,
                "arrival_us": arrivals,
            }
        raise RuntimeError("Missing final event")

    start = time.monotonic_ns()
    return http("/completion", body, consume)


def record():
    props = http("/props")
    assert props["total_slots"] == 1
    assert props["default_generation_settings"]["n_ctx"] == 8192
    capture(999, 64)
    for index in (0, 100, 200):
        row = capture(index, 512)
        print(json.dumps(row, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    record()
