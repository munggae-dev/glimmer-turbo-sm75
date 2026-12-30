"""Check the public traces and input identities. No GPU or third-party packages required."""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(path, inputs):
    rows = list(map(json.loads, path.read_text().splitlines()))
    assert [r["prompt_index"] for r in rows] == [0, 100, 200]
    for r in rows:
        assert inputs[r["prompt_index"]] == r["input_sha256"]
        assert r["cached_tokens"] == 0 and r["draft_tokens"] > 0
        ts = r["arrival_us"]
        assert len(ts) == r["input_tokens"] == r["output_tokens"] == 512
        assert ts == sorted(ts) and 0 < ts[0] <= ts[-1] <= r["finish_us"]
    wall = sum(r["finish_us"] for r in rows) / 1e6
    rate = sum(r["output_tokens"] for r in rows) / wall
    decode = 1000 * sum(r["output_tokens"] - 1 for r in rows) / sum(r["decode_ms"] for r in rows)
    print(f"{path.name}: {wall:.3f} s, {rate:.2f} tok/s including prompt, {decode:.2f} tok/s decode")
    return wall


if __name__ == "__main__":
    with (HERE.parent / "prefix/requests.csv").open() as file:
        inputs = {
            100 * int(r["trial"]): r["input_sha256"]
            for r in csv.DictReader(file)
            if r["case"] == "fixed" and r["slots"] == "1" and r["request"] == "0"
        }
    sources = [Path(p) for p in sys.argv[1:]] or [HERE / "stock.jsonl", HERE / "turbo.jsonl"]
    a, b = [check(p, inputs) for p in sources]
    print(f"{a / b:.2f}x throughput, {100 * (1 - b / a):.1f}% less time")
