"""Recompute the README numbers and check GIF timing from the two-slot captures."""
import csv
import hashlib
import json
import math
from statistics import median
from pathlib import Path
import struct

from record_decode import LIMIT, QUESTIONS
from record_pair import TASKS

HERE = Path(__file__).resolve().parent


def delays(path, height):
    """Read the control block before each GIF image without decoding the pixels."""
    with path.open("rb") as f:
        assert f.read(6) == b"GIF89a"
        w, h, flags, _, _ = struct.unpack("<HHBBB", f.read(7))
        assert (w, h) == (1280, height)

        def palette(bits):
            if bits & 128:
                f.read(3 * (2 << (bits & 7)))

        def blocks():
            while True:
                size = f.read(1)[0]
                if not size:
                    return
                f.read(size)

        palette(flags)
        delay = None
        while True:
            marker = f.read(1)
            if marker == b";":
                return
            if marker == b"!":
                if f.read(1) == b"\xf9":
                    assert f.read(1) == b"\x04"
                    delay = struct.unpack("<BHB", f.read(4))[1]
                    assert f.read(1) == b"\x00"
                else:
                    blocks()
            elif marker == b",":
                palette(f.read(9)[8])
                f.read(1)
                blocks()
                assert delay is not None
                yield delay
                delay = None
            else:
                raise ValueError(f"Bad GIF marker in {path}")


def verify(case):
    fixed = case == "fixed"
    pairs = []
    summary = (HERE / "README.md").read_text()
    for engine in ("stock", "turbo"):
        trace = json.loads((HERE / f"{engine}-pair-{case}.json").read_text())
        assert trace["case"] == case and trace["simultaneous"]
        assert trace["limit"] == (512 if fixed else 2048)
        rows = trace["rows"]
        assert [r["slot"] for r in rows] == [0, 1]
        assert rows[0]["start_us"] == 0 < rows[1]["start_us"] < rows[0]["first_us"]
        for r in rows:
            assert 0 < r["first_us"] <= r["duration_us"]
            assert r["draft_tokens"] > 0 and r["cached_tokens"] == 0 and r["decode_ms"] > 0
            assert 0 < r["generated_tokens"] <= trace["limit"]
            if fixed:
                assert r["input_tokens"] == r["generated_tokens"] == len(r["arrival_us"]) == 512
                assert r["finish_reason"] == "limit"
                times = r["arrival_us"]
                assert times[0] == r["first_us"]
            else:
                assert r["finish_reason"] == "stop" and r["generated_tokens"] < trace["limit"]
                assert 0 < r["visible_tokens"] <= r["generated_tokens"]
                assert r["question"] == TASKS[case][r["slot"]]
                times = [t for t, _ in r["chunks"]]
                text = "".join(chunk for _, chunk in r["chunks"])
                assert hashlib.sha256(text.encode()).hexdigest() == r["answer_sha256"]
                md = (HERE / f"pair-{case}.md").read_text()
                assert r["question"] in md and text in md
                assert f"| {times[0]/1e6:.3f} s | {r['duration_us']/1e6:.3f} s |" in md
            assert times == sorted(times) and r["first_us"] <= times[0] <= times[-1] <= r["duration_us"]
        tokens = sum(r["generated_tokens"] for r in rows)
        us = max(r["start_us"] + r["duration_us"] for r in rows)
        rate = tokens * 1e6 / us
        assert f"{tokens:,} in {us / 1e6:.3f} s · {rate:.2f} tok/s" in summary
        pairs.append((rows, us, rate))
    stock, turbo = pairs
    for a, b in zip(stock[0], turbo[0]):
        for field in ("input_sha256", "request_sha256", "input_tokens", "slot"):
            assert a[field] == b[field]
    ratio = turbo[2] / stock[2]
    assert f"{ratio:.2f}×" in summary
    clips = [f"pair-fixed-{l}.gif" for l in ("en", "ko")] if fixed else [f"pair-{case}.gif"]
    duration = max(stock[1], turbo[1])
    for clip in clips:
        step = 10 if fixed else 5
        assert list(delays(HERE / clip, 836 if fixed else 566)) == [step] * math.ceil(duration / (10000 * step)) + [200]
    print(f"{case}: {stock[2]:.2f} -> {turbo[2]:.2f} tok/s, {ratio:.2f}x, {duration / 1e6:.3f}s + hold")


def verify_decode(lang):
    with (HERE / "decode.csv").open(newline="") as f:
        trials = list(csv.DictReader(f))
    assert len(trials) == 12
    doc = (HERE / f"decode-{lang}.md").read_text()
    readme = (HERE.parents[1] / ("README.ko.md" if lang == "ko" else "README.md")).read_text()
    first = f"benchmarks/demo/decode-{lang}.gif"
    second = f"benchmarks/demo/pair-{lang}.gif"
    assert readme.count("[![") == 2 and readme.index(first) < readme.index(second)
    inputs = set()
    longest = 0
    for engine in ("stock", "turbo"):
        group = [r for r in trials if r["language"] == lang and r["engine"] == engine]
        assert [r["trial"] for r in group] == ["1", "2", "3"]
        for r in group:
            inputs.add((r["input_tokens"], r["input_sha256"], r["request_sha256"]))
            assert int(r["output_tokens"]) == LIMIT and int(r["draft"]) > 0
            assert abs(float(r["decode_tps"]) - 1000 * (LIMIT - 1) / float(r["decode_ms"])) < 1e-6
        rec = json.loads((HERE / f"{engine}-decode-{lang}.json").read_text())
        assert rec["question"] == QUESTIONS[lang] and rec["question"] in doc
        assert rec["language"] == lang and rec["generated_tokens"] == LIMIT == 512
        assert rec["finish_reason"] == "limit" and rec["cached_tokens"] == 0
        assert rec["decode_ms"] == median(float(r["decode_ms"]) for r in group)
        r = group[rec["trial"] - 1]
        assert all(str(rec[k]) == r[k] for k in ("decode_ms", "input_tokens", "input_sha256", "request_sha256", "output_sha256"))
        chunks = rec["chunks"]
        assert chunks[0][1] == 1 and chunks[-1][1] == LIMIT
        assert all(a[0] <= b[0] and a[1] < b[1] for a, b in zip(chunks, chunks[1:]))
        assert 0 < chunks[0][0] < chunks[-1][0] <= rec["finish_us"]
        text = "".join(row[2] for row in chunks)
        assert text in doc and hashlib.sha256(text.encode()).hexdigest() == rec["output_sha256"]
        rate = (LIMIT - 1) * 1000 / rec["decode_ms"]
        assert f"{rate:.2f} tok/s" in readme and f"{rate:.2f} tok/s" in doc
        longest = max(longest, rec["finish_us"] - chunks[0][0])
        print(f"{engine}, {lang}: {rate:.2f} tok/s, trial {rec['trial']}")
    assert len(inputs) == 1
    assert list(delays(HERE / f"decode-{lang}.gif", 398)) == [5] * math.ceil(longest / 50_000) + [200]


if __name__ == "__main__":
    for lang in ("ko", "en"):
        verify_decode(lang)
    for task in ("fixed", "ko", "en"):
        verify(task)
