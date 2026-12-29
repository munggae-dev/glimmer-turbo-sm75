"""Recompute throughput and latency from the anonymous concurrent-client records."""
import csv
import math
from collections import defaultdict
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "benchmarks" / "parallel"
with (root / "fixed.csv").open(newline="") as f:
    rows = list(csv.DictReader(f))

profiles = defaultdict(list)
for row in rows:
    profiles[row["build"], int(row["slots"])].append(row)
assert set(profiles) == {("previous", 1), *(("candidate", n) for n in range(1, 5))}
prompts = {r["prompt_hash"] for r in rows}
assert len(prompts) == 36
report = (root / "README.md").read_text()
for (build, n), data in profiles.items():
    assert len(data) == 36 and {r["prompt_hash"] for r in data} == prompts
    assert all(r["cached"] == "0" and r["input"] == r["output"] == "512" for r in data)
    groups = defaultdict(list)
    for row in data:
        assert 0 < float(row["ttft_s"]) <= float(row["request_s"]) <= float(row["group_wall_s"])
        groups[int(row["trial"]), int(row["group"])].append(row)
    assert set(groups) == {(t, g) for t in range(1, 4) for g in range(1, 12//n + 1)}
    for group in groups.values():
        assert len(group) == n and len({r["group_wall_s"] for r in group}) == 1
    wall = sum(float(g[0]["group_wall_s"]) for g in groups.values())
    generated = sum(int(r["output"]) for r in data)
    speed = generated / wall
    decode = (generated - len(data)) * 1000 / sum(float(r["tg_ms"]) for r in data)
    rank = math.ceil(len(data)*.95) - 1
    first = sorted(float(r["ttft_s"]) for r in data)[rank]
    reply = sorted(float(r["request_s"]) for r in data)[rank]
    cells = f"| {build.title()} | {n} | {speed:.2f} | {decode:.2f} | {first:.3f} | {reply:.3f} |"
    assert cells in report, cells
    print(cells)
