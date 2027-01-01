"""Compare pinned and automatic two-slot assignment. Only synthetic data is sent."""
import argparse
import hashlib
import json
import statistics
import time

from experiments import task_text
from parallel import chat, http, prompt, together
from vision import emit, require


def digest(tokens):
    return hashlib.sha256(json.dumps(tokens).encode()).hexdigest()


def first_difference(reference, candidate):
    for i, (a, b) in enumerate(zip(reference, candidate)):
        if a != b:
            return i
    return None if len(reference) == len(candidate) else min(len(reference), len(candidate))


def measure(inputs, count, pinned, first, references):
    def send(idx):
        if idx != first:
            time.sleep(0.05)
        payload = dict(prompt=inputs[idx], temperature=0, seed=42, n_predict=count, stream=True,
                       cache_prompt=False, ignore_eos=True, return_tokens=True)
        if pinned:
            payload["id_slot"] = idx

        def read(response):
            tokens = []
            ttft = None
            for line in response:
                if not line.startswith(b"data: ") or line[6:].strip() == b"[DONE]":
                    continue
                row = json.loads(line[6:])
                require("error" not in row, row.get("error"))
                if row.get("stop"):
                    end = time.monotonic()
                    t = row["timings"]
                    require(t["prompt_n"] == len(inputs[idx]) and t["cache_n"] == 0, t)
                    require(len(tokens) == t["predicted_n"] == count and ttft is not None, (len(tokens), t))
                    return dict(index=idx, slot=row["id_slot"], tokens=tokens, ttft_s=ttft,
                                start=start, end=end, prompt_ms=t["prompt_ms"], decode_ms=t["predicted_ms"])
                ids = row.get("tokens", [])
                if ids and ttft is None:
                    ttft = time.monotonic() - start
                tokens.extend(ids)
            raise RuntimeError("stream ended early")

        start = time.monotonic()
        return http("/completion", payload, read)

    rows = together([lambda: send(0), lambda: send(1)])
    require({r["slot"] for r in rows} == {0, 1}, "expected two slots")
    require(rows[first]["start"] < rows[1-first]["start"] < min(r["end"] for r in rows), "wrong order or no overlap")
    wall = max(r["end"] for r in rows) - rows[first]["start"]
    for idx, row in enumerate(rows):
        require(not pinned or row["slot"] == idx, "pinned slot changed")
        ids = row.pop("tokens")
        row["input_hash"] = digest(inputs[idx])
        row["output_hash"] = digest(ids)
        row["first_difference"] = first_difference(references.setdefault(idx, ids), ids)
        row["wall_s"] = row.pop("end") - row.pop("start")
    emit(size=len(inputs[0]), count=count, pinned=pinned, first=first, pair_s=wall, aggregate_tps=2*count/wall,
         median_ttft_s=statistics.median(r["ttft_s"] for r in rows), rows=rows)


def check_recall(n, pinned, first):
    inputs = [task_text(i, n) for i in range(2)]

    def send(idx):
        if idx != first:
            time.sleep(0.05)
        start = time.monotonic()
        answer, timing = chat([dict(role="user", content=inputs[idx])],
                              **({"id_slot": idx} if pinned else {}), cache_prompt=False)
        end = time.monotonic()
        require(timing["prompt_n"] == n and not timing["cache_n"], "recall input changed")
        return dict(index=idx, start=start, end=end, correct=answer.split() == ["738462", str(551 + 101*idx)],
                    tokens=timing["predicted_n"], answer_sha=hashlib.sha256(answer.encode()).hexdigest())

    rows = together([lambda: send(0), lambda: send(1)])
    require(rows[first]["start"] < rows[1-first]["start"] < min(r["end"] for r in rows), "no overlap")
    for r in rows:
        r["wall_s"] = r.pop("end") - r.pop("start")
    emit(test="recall", size=n, pinned=pinned, first=first, rows=rows)
    require(all(r["correct"] for r in rows), "recall mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokens", type=int, choices=(64, 128, 256), default=128)
    parser.add_argument("--recall-only", action="store_true", help="Check final answers instead of fixed-length outputs")
    args = parser.parse_args()
    require(http("/props")["total_slots"] == 2, "use a two-slot server")
    require(not any(s["is_processing"] for s in http("/slots")), "server busy")
    for n in (512, 4096):
        inputs = [] if args.recall_only else [prompt(n, 2027 + j) for j in range(2)]
        refs = {}
        for pinned, first in ((True, 0), (True, 1), (False, 0), (False, 1)):
            if args.recall_only:
                check_recall(n, pinned, first)
            else:
                measure(inputs, args.tokens, pinned, first, refs)
    require(not any(s["is_processing"] for s in http("/slots")), "slot not released")


if __name__ == "__main__":
    main()
