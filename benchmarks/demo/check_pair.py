"""Recompute the README numbers and check GIF timing from the two-slot captures."""
import hashlib
import json
import math
from pathlib import Path
import struct

from record_pair import TASKS

HERE = Path(__file__).resolve().parent


def delays(path):
    """Read the control block before each GIF image without decoding the pixels."""
    with path.open("rb") as f:
        assert f.read(6) == b"GIF89a"
        w, h, flags, _, _ = struct.unpack("<HHBBB", f.read(7))
        assert (w, h) == (1280, 836)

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
        assert list(delays(HERE / clip)) == [10]*math.ceil(duration/100000) + [200]
    print(f"{case}: {stock[2]:.2f} -> {turbo[2]:.2f} tok/s, {ratio:.2f}x, {duration / 1e6:.3f}s + hold")


if __name__ == "__main__":
    for task in ("fixed", "ko", "en"):
        verify(task)
