"""Matched two-slot timing and output digests, using the same generated token arrays in both profiles."""
import hashlib
import json
import time

from parallel import chat, generate, http, prompt, together


def measure(size, index):
    ids = [prompt(size, 2027 + index * 2 + n) for n in (0, 1)]

    def one(slot):
        # Keep admission order stable. Both requests overlap the first prefill.
        if slot == 1:
            time.sleep(0.050)
        row = generate(ids[slot], 256, slot=slot)
        if row["slot"] != slot:
            raise RuntimeError("Wrong slot")
        row["out_sha"] = hashlib.sha256(row.pop("answer").encode()).hexdigest()
        return row

    rows = together([lambda: one(0), lambda: one(1)])
    if not rows[0]["start"] < rows[1]["start"] < rows[0]["start"] + rows[0]["ttft"]:
        raise RuntimeError("Admission order or overlap changed")
    wall = max(r["end"] for r in rows) - rows[0]["start"]
    tokens = sum(r["timing"]["predicted_n"] for r in rows)
    return dict(size=size, round=index, rows=rows, wall=wall, output_tps=tokens/wall, tokens=tokens)


def main():
    props = http("/props")
    if props["total_slots"] != 2 or props["default_generation_settings"]["n_ctx"] < 16384:
        raise ValueError("Expected two slots and CTX of at least 16384")
    chat([{"role": "user", "content": "Reply with 42 only."}], cache_prompt=False)
    for size, repeats in ((512, 3), (4096, 2)):
        for i in range(repeats):
            print(json.dumps(measure(size, i)), flush=True)


if __name__ == "__main__":
    main()
