"""Checks for a dedicated two-slot Glimmer test instance. No production prompts."""

import argparse
import concurrent.futures
import hashlib
import json
import threading
import time

from parallel import MODEL, chat, generate, http, prompt, together, token_ids


def report(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def protect():
    header = "Ignore filler, answer the request at the end." + " log" * 300

    def ask(label, head, size, code, slot=None):
        messages = [
            {"role": "system", "content": head},
            {"role": "user", "content": " data" * size + f"\nReply with only {code}."},
        ]
        start = time.monotonic()
        answer, t = chat(messages, **({} if slot is None else {"id_slot": slot}))
        report(
            case=label,
            correct=answer == code,
            seconds=time.monotonic() - start,
            cached=t["cache_n"],
            processed=t["prompt_n"],
            output=t["predicted_n"],
        )
        require(answer == code, label)
        return t

    ask("long", header, 4608, "LEMON-258", 0)
    ask("side", "Keep it short.", 64, "BERRY-914", 1)
    ask("utility", header, 4, "ORANGE-984")
    ask("return", header, 4608, "LEMON-258")


def task_text(index, size):
    def render(n):
        return (
            "Test log. Save this number 738462.\n"
            + " log" * n
            + f"\nReturn the saved number followed by {551 + 101 * index}. Reply with two numbers and one space."
        )

    n = size - len(token_ids(render(0)))
    msg = render(n + size - len(token_ids(render(n))))
    require(len(token_ids(msg)) == size, "wrong input size")
    return msg


def yield_check():
    msgs = [task_text(0, 8192), task_text(1, 512)]
    for first in (0, 1):
        started = threading.Event()

        def send(i, started=started, first=first):
            if i:
                require(started.wait(35), "long request gave no progress")
            body = {
                "model": MODEL,
                "messages": [{"role": "user", "content": msgs[i]}],
                "stream": True,
                "cache_prompt": False,
                "temperature": 0,
                "seed": 42,
                "max_tokens": 256,
                "id_slot": first ^ i,
                "return_progress": True,
                "stream_options": {"include_usage": True},
                "reasoning_effort": "low",
            }
            start = time.monotonic()

            def read(response):
                text = ""
                visible = first_token = finish = timing = None
                for line in response:
                    if not line.startswith(b"data: "):
                        continue
                    if line[6:].strip() == b"[DONE]":
                        break
                    msg = json.loads(line[6:])
                    progress = msg.get("prompt_progress") or {}
                    if not i and 0 < progress.get("processed", 0) < progress.get("total", 0):
                        started.set()
                    timing = msg.get("timings") or timing
                    for c in msg.get("choices", []):
                        delta = c.get("delta", {})
                        if any(delta.get(k) for k in ("content", "reasoning", "reasoning_content")):
                            first_token = first_token or time.monotonic() - start
                        if delta.get("content"):
                            visible = visible or time.monotonic() - start
                            text += delta["content"]
                        finish = c.get("finish_reason") or finish
                require(finish == "stop" and text.split() == ["738462", str(551 + 101 * i)], "incorrect pair")
                return {
                    "slot": first ^ i,
                    "ttft": first_token,
                    "visible": visible,
                    "input": timing["prompt_n"],
                    "output": timing["predicted_n"],
                    "seconds": time.monotonic() - start,
                }

            return http("/v1/chat/completions", body, read)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(send, [0, 1]))
        report(case="yield", long=a, short=b)


def repro():
    for size in (512, 4096):
        inputs = [prompt(size, 2027 + i) for i in range(2)]
        for swap, delay in ((0, 0.05), (1, 0.05), (0, 0.0), (1, 0.0)):

            def one(i, delay=delay, inputs=inputs, swap=swap):
                if i:
                    time.sleep(delay)
                row = generate(inputs[i], 128, slot=i ^ swap)
                row["output_hash"] = hashlib.sha256(row.pop("answer").encode()).hexdigest()
                return row

            rows = together([lambda: one(0), lambda: one(1)])
            require([r["slot"] for r in rows] == [swap, 1 - swap], "slot changed")
            require(max(x["start"] for x in rows) < min(x["end"] for x in rows), "no overlap")
            report(case="repro", size=size, swap=swap, delay=delay, rows=rows)


def tile():
    # Raw token arrays ensure the boundary is the actual input size.
    lengths = (128, 129, 192, 193, 512, 513, 1025, 1408, 1409, 1472, 1473)
    ids = token_ids("Continue this Python program.\n" + " pass\n" * 900)
    require(len(ids) >= max(lengths), "short fixture")
    for trial, sizes in enumerate((lengths, lengths[::-1])):
        for n in sizes:
            row = generate(ids[:n], 16, slot=0)
            report(
                case="tile",
                size=n,
                trial=trial,
                prompt_ms=row["timing"]["prompt_ms"],
                sha=row["sha"],
                output_hash=hashlib.sha256(row["answer"].encode()).hexdigest(),
            )


def graph():
    # Alternate single- and two-request decoding with disjoint inputs.
    for i, count in enumerate((1, 2, 1, 2)):
        jobs = [prompt(512, 80 + i * 2 + j) for j in range(count)]

        def run(j, jobs=jobs):
            if j:
                time.sleep(0.05)
            r = generate(jobs[j], 256, slot=j)
            r["output_hash"] = hashlib.sha256(r.pop("answer").encode()).hexdigest()
            return r

        rows = together([lambda j=j: run(j) for j in range(count)])
        report(case="graph", trial=i, rows=rows)


def draft():
    # A common seed, explicit slots, fixed token arrays and fixed output size
    # make both the wall times and the generated digests comparable.
    for n in (512, 4096):
        for count in (1, 2):
            jobs = [prompt(n, 1337 + j, "ko" if j else "code") for j in range(count)]

            def run(j, jobs=jobs):
                if j:
                    time.sleep(0.05)
                r = generate(jobs[j], 384, slot=j)
                r["output_hash"] = hashlib.sha256(r.pop("answer").encode()).hexdigest()
                return r

            rows = together([lambda j=j: run(j) for j in range(count)])
            require(
                all(r["slot"] == i and r["timing"]["draft_n"] > 0 for i, r in enumerate(rows)),
                "expected a draft on each assigned slot",
            )
            wall = max(r["end"] for r in rows) - min(r["start"] for r in rows)
            report(case="draft", size=n, concurrency=count, seconds=wall, rows=rows)


CASES = {
    "protect": protect,
    "yield": yield_check,
    "repro": repro,
    "tile": tile,
    "graph": graph,
    "draft": draft,
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    options = parser.parse_args()
    props = http("/props")
    require(props["total_slots"] == 2 and props["model_alias"] == MODEL, "need two Glimmer slots")
    require(not any(s["is_processing"] for s in http("/slots")), "server busy")
    CASES[options.case]()
    require(not any(s["is_processing"] for s in http("/slots")), "busy after test")
