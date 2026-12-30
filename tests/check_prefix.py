"""Recompute v0.5.0 prefix timings from public per-request measurements, without a GPU."""

import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks/prefix/requests.csv"
VERSIONS = ("v0.4.0", "v0.5.0")
batches = defaultdict(list)
pairs = defaultdict(dict)
with DATA.open() as source:
    for row in csv.DictReader(source):
        slots, case, trial = int(row["slots"]), row["case"], int(row["trial"])
        key = (slots, case, trial)
        version = row["version"]
        assert version in VERSIONS
        request = (*key, int(row["request"]))
        assert version not in pairs[request]
        pairs[request][version] = row["input_sha256"]
        batches[(*key, version)].append(row)
        assert 0 < float(row["first_token_s"]) <= float(row["request_s"]) <= float(row["batch_s"])
        assert 0 <= int(row["cached"]) <= int(row["match_limit"] or 0)
        assert int(row["cached"]) < int(row["input_tokens"])
        if slots > 1 and (version == VERSIONS[0] or case == "unrelated"):
            assert int(row["cached"]) == 0
        if case == "fixed":
            assert row["finish"] == "fixed" and not row["correct"]
            assert int(row["input_tokens"]) == int(row["output_tokens"]) == 512
        else:
            assert row["correct"] in ("True", "False")
            if row["correct"] == "True":
                assert row["finish"] == "stop" and row["first_visible_s"]
            else:
                assert (version, slots, case, trial, row["finish"]) == ("v0.4.0", 4, "half", 2, "length")

assert len(pairs) == 155 and len(batches) == 82
assert all(set(v) == set(VERSIONS) and len(set(v.values())) == 1 for v in pairs.values())
for (slots, case, trial, version), rows in batches.items():
    assert len(rows) == (4 if slots == 1 else slots)
    assert len({r["batch_s"] for r in rows}) == 1
    if slots == 4 and version == "v0.5.0" and case in ("shared", "shared8k", "duplicate"):
        n = {"shared": 3835, "shared8k": 7675, "duplicate": 2047}[case]
        assert sorted(int(r["cached"]) for r in rows) == [0, n, n, n]


def summarize(slots, case, version):
    groups = [batch for (s, c, _, v), batch in batches.items() if (s, c, v) == (slots, case, version)]
    wall = sum(float(group[0]["batch_s"]) for group in groups)
    rows = [r for group in groups for r in group]
    output = sum(int(r["output_tokens"]) for r in rows)
    decode = (output - len(rows)) * 1000 / sum(float(r["decode_ms"]) for r in rows)
    first = statistics.median(float(r["first_token_s"]) for r in rows)
    return len(groups), wall / len(groups), output / wall, decode, first


print("slots case trials mean_batch_s_04 mean_batch_s_05 saved_pct output_tok_s_04/05 decode_tok_s_04/05 ttft_median_s_04/05")
for slots, case in sorted({key[:2] for key in batches}):
    a, b = [summarize(slots, case, version) for version in VERSIONS]
    assert a[0] == b[0]
    saved = 100 * (1 - b[1] / a[1])
    print(slots, case, a[0], f"{a[1]:.3f} {b[1]:.3f} {saved:.1f} {a[2]:.2f}/{b[2]:.2f} "
          f"{a[3]:.2f}/{b[3]:.2f} {a[4]:.3f}/{b[4]:.3f}")
    if slots == 4 and case in ("shared8k", "shared", "unrelated", "half"):
        assert math.isclose(saved, {"shared8k": 67.3, "shared": 62.9, "unrelated": 1.6, "half": 31.0}[case],
                            abs_tol=0.05)
