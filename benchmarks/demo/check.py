"""Check the public traces and input identities. No GPU or third-party packages required."""

import ast
import csv
import hashlib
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


def check_chat(case):
    replies = []
    for engine in ("stock", "turbo"):
        r = json.loads((HERE / f"{engine}-{case}.json").read_text())
        replies.append(r)
        times = [t for t, _ in r["chunks"]]
        text = "".join(s for _, s in r["chunks"])
        assert times == sorted(times) and 0 < times[0] <= times[-1] <= r["finish_us"]
        assert r["finish_reason"] == "stop" and r["cached_tokens"] == 0 and r["draft_tokens"] > 0
        assert r["request"]["stream"] and not r["request"]["cache_prompt"]
        assert r["generated_tokens"] < r["request"]["max_tokens"]
        assert hashlib.sha256(text.encode()).hexdigest() == r["answer_sha256"]
        if case == "chat":
            tree = ast.parse(text)
            assert len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef)
            assert tree.body[0].name == "search"
        else:
            transcript = (HERE / f"{case}.md").read_text()
            assert r["request"]["messages"][0]["content"] in transcript
            assert text.replace("*", r"\*") in transcript
            assert 0 < r["visible_tokens"] <= r["generated_tokens"]
            lang = case.split("-")[1]
            units = f"{len(text)} characters" if lang == "ko" else f"{len(text.split())} words"
            summary = (HERE / "README.md").read_text()
            assert (
                f"({engine}-{case}.json) | {units} | {times[0] / 1e6:.3f} s | "
                f"{r['finish_us'] / 1e6:.3f} s | {r['visible_tokens']} |"
            ) in summary
        print(
            f"{case} {engine}: {len(times)} chunks, first text {times[0] / 1e6:.3f} s, "
            f"complete {r['finish_us'] / 1e6:.3f} s"
        )
    same = ["input_sha256", "request", "input_tokens"]
    if case == "chat":
        same.extend(["answer_sha256", "generated_tokens"])
    for key in same:
        assert replies[0][key] == replies[1][key], key


if __name__ == "__main__":
    if not sys.argv[1:]:
        for case in ("story-ko", "story-en", "chat"):
            check_chat(case)
    print("Separate 3-prompt fixed-length benchmark")
    with (HERE.parent / "prefix/requests.csv").open() as file:
        inputs = {
            100 * int(r["trial"]): r["input_sha256"]
            for r in csv.DictReader(file)
            if r["case"] == "fixed" and r["slots"] == "1" and r["request"] == "0"
        }
    sources = [Path(p) for p in sys.argv[1:]] or [HERE / "stock.jsonl", HERE / "turbo.jsonl"]
    a, b = [check(p, inputs) for p in sources]
    print(f"{a / b:.2f}x throughput, {100 * (1 - b / a):.1f}% less time")
