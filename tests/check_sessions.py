"""Validate published v0.7 session measurements without starting a model."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "benchmarks/sessions"


def records(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def check():
    sessions = records("sessions")
    for r in sessions:
        assert int(r["reused"]) + int(r["processed"]) == int(r["prompt"])
        assert r["correct"] == "1" and float(r["wall_s"]) > 0
    trial = {(r["revision"], r["test"], r["case"]): r for r in sessions}
    warm = trial["r2", "reload", "reload"]
    cold = trial["r2", "warmoff", "warmoff"]
    assert warm["answer_sha"] == cold["answer_sha"] and warm["predicted"] == cold["predicted"]
    assert warm["prompt"] == cold["prompt"] == "3755"
    assert warm["reused"] == "3736" and cold["reused"] == "0"
    assert trial["r2", "miss", "miss"]["reused"] == "0"
    assert trial["r2", "ram", "bypass"]["reused"] == "0"
    assert trial["r2", "ram", "return"]["reused"] == "3236"
    assert trial["r1", "ramoff", "return"]["reused"] == "0"
    assert trial["r1", "edits", "archive-edit"]["reused"] == "0"
    edits = {r["case"]: r for r in sessions if r["test"] == "edits" and r["revision"] == "r2"}
    assert edits["archive"]["answer_sha"] == edits["archive-return"]["answer_sha"]
    assert edits["archive-edit"]["answer_sha"] == edits["archive-edit-return"]["answer_sha"]
    assert edits["archive"]["answer_sha"] != edits["archive-edit"]["answer_sha"]
    assert edits["archive-edit"]["processed"] == "4"
    assert edits["archive-return"]["processed"] == edits["archive-edit-return"]["processed"] == "128"

    long_rows = records("long")
    audit = [r for r in long_rows if r["pattern"] == "audit"]
    assert [int(r["input"]) for r in audit] == [32768, 131072, 258048]
    assert all(r["first_correct"] == r["peer_correct"] == "1" for r in audit)
    assert all(int(r["input"]) + int(r["peer_input"]) < 262144 for r in audit)
    stress = [r for r in long_rows if r["pattern"] == "repeat"]
    assert len(stress) == 2 and all(r["first_correct"] == "0" and r["peer_correct"] == "1" for r in stress)

    copies = records("copies")
    for row in copies:
        assert abs(float(row["combined_ms"]) - float(row["save_ms"]) - float(row["restore_ms"])) < 0.0001
    for path in ("host", "device"):
        assert sum(r["tokens"] == "1188" and r["path"] == path for r in copies) == 3

    runs = records("assignment")
    base = {r["input_sha"]: r["output_sha"] for r in runs if r["pinned"] == "1" and r["sent_first"] == "0"}
    assert len(runs) == 16 and len(base) == 4
    for row in runs:
        delta = row["first_difference"]
        assert (delta == "") == (base[row["input_sha"]] == row["output_sha"])
        assert not delta or 0 <= int(delta) < int(row["output"])
    assert sum(bool(r["first_difference"]) for r in runs) == 11
    quality = records("quality")
    assert len(quality) == 231 and len({r["id"] for r in quality}) == 226
    for key, score, reuse, tokens, speed, seconds in (
        ("v063", 212, 15970, 42662, 195.28, 265.92),
        ("v070", 214, 43233, 41827, 198.94, 244.15),
    ):
        assert sum({r["id"]: int(r[key + "_ok"]) for r in quality}.values()) == score
        assert sum(int(r[key + "_out"]) for r in quality) == tokens
        assert sum(int(r[key + "_cached"]) for r in quality) == reuse
        wall_s = sum(float(r[key + "_wall_s"]) for r in quality)
        decode_ms = sum(float(r[key + "_decode_ms"]) for r in quality)
        assert round(wall_s, 2) == seconds
        assert round(1000 * (tokens - len(quality)) / decode_ms, 2) == speed
    assert {r["id"] for r in quality if r["v063_ok"] != r["v070_ok"]} == {"K08", "H12"}
    assert {r["id"] for r in quality if not int(r["same_answer_and_calls"])} == {"K08", "H12", "code_csvRow"}
    print("Checked session reuse, image stress cases, KV copies, slot assignment and 231 paired calls")


if __name__ == "__main__":
    check()
