"""Check two-slot benchmark tables against per-call measurements, without a model or GPU."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parents[1] / "benchmarks/two-slot"
MODELS = ("Stock", "v0.6.3", "v0.7.0")


def load(stem):
    with (BASE / (stem + ".csv")).open(newline="") as stream:
        return list(csv.DictReader(stream))


def by(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return groups


def pooled(rows):
    return 1000 * sum(int(r["generated"]) - 1 for r in rows) / sum(float(r["decode_ms"]) for r in rows)


def wall(rows):
    assert len({r["pair_s"] for r in rows}) == 1
    elapsed = float(rows[0]["pair_s"])
    assert abs(max(float(r["start_s"]) + float(r["request_s"]) for r in rows) - elapsed) < 0.00001
    assert {r["slot"] for r in rows} == {"0", "1"}
    a, b = (next(r for r in rows if r["slot"] == k) for k in ("0", "1"))
    assert float(a["start_s"]) == 0 < float(b["start_s"]) < float(a["request_s"])
    return elapsed


def fixed(tables):
    engines = by(load("fixed"), "engine")
    recall = by(load("recall"), "engine")
    assert set(engines) == set(recall) == set(MODELS)
    for name in MODELS:
        assert len(recall[name]) == 16 and all(r["correct"] == "1" for r in recall[name])
        assert {(r["input"], r["pinned"], r["first"], r["index"]) for r in recall[name]} == {
            (n, p, f, i) for n in ("512", "4096") for p in "01" for f in "01" for i in "01"
        }
        rows = engines[name]
        assert len(rows) == 10 and all(r["generated"] == "256" and int(r["draft"]) > 0 for r in rows)
        for r, ref in zip(rows, engines["Stock"]):
            assert all(r[k] == ref[k] for k in ("input", "trial", "slot", "input_sha"))
        for size, trials in (("512", 3), ("4096", 2)):
            subset = [r for r in rows if r["input"] == size]
            pairs = by(subset, "trial")
            assert len(pairs) == trials and all(len(p) == 2 for p in pairs.values())
            elapsed = sum(wall(p) for p in pairs.values())
            rate = sum(int(r["generated"]) for r in subset) / elapsed
            ttft = median(float(r["ttft_s"]) * 1000 for r in subset)
            expected = f"| {name} | {int(size):,} | {trials} | {rate:.2f} | {pooled(subset):.2f} | {ttft:,.0f} |"
            assert all(expected in text for text in tables), expected
            print(expected)


def quality(tables):
    engines = by(load("quality"), "engine")
    assert set(engines) == {"Stock", "v0.7.0"}
    signatures = []
    for name, rows in engines.items():
        tasks = by(rows, "task")
        pairs = by(rows, "pair")
        assert len(tasks) == 226 and len(pairs) == 113
        assert all(len({r["task"] for r in pair}) == 2 for pair in pairs.values())
        assert all(len({r["correct"] for r in steps}) == 1 for steps in tasks.values())
        assert all(r["cached"] == "0" and 0 < int(r["output_tokens"]) <= int(r["output_cap"]) for r in rows)
        assert all(int(r["step"]) == i for steps in tasks.values() for i, r in enumerate(steps, 1))
        elapsed = sum(wall(p) for p in pairs.values())
        hit = sum(int(steps[0]["correct"]) for steps in tasks.values())
        count = sum(int(r["output_tokens"]) for r in rows)
        expected = f"| {name} | {hit}/226 | {len(rows)} | {count:,} | {elapsed:.2f} | {count / elapsed:.2f} |"
        assert all(expected in text for text in tables), expected
        print(expected)
        signatures.append({(r['task'],r['step']): (r['pair'], r['slot'],r['request_sha256'],r['input_tokens'],r['output_cap'])
                           for r in rows})
    a, b = signatures
    equal = sum(v == b.get(k) for k, v in a.items())
    assert all(v == b.get(k) for k, v in a.items() if k[1] == "1")
    print("Matched request hashes, slots, limits and counts", equal, "of", len(a), "and", len(b))


if __name__ == "__main__":
    docs = [(BASE / f).read_text(encoding="utf-8") for f in ("README.md", "README.ko.md")]
    fixed(docs)
    quality(docs)
