"""Exercise a dedicated loopback server with independent simultaneous clients."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import statistics
import threading
import time
from contextlib import closing
from http.client import HTTPConnection

MODEL = "muse-glimmer-1.5-30b"
PORT = int(os.environ.get("PORT", "18279"))


def http(path, data=None, stream=None):
    with closing(HTTPConnection("127.0.0.1", PORT, timeout=900)) as conn:
        payload = json.dumps(data).encode() if data is not None else None
        conn.request("POST" if payload else "GET", path, payload, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{response.status} {response.read(512)!r}")
        return stream(response) if stream else json.load(response)


def together(jobs):
    barrier = threading.Barrier(len(jobs), timeout=20)

    def run(job):
        barrier.wait()
        return job()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return list(pool.map(run, jobs))


def chat(messages, **opts):
    request = dict(model=MODEL, messages=messages, max_tokens=384, reasoning_effort="low",
                   stream=False, temperature=0, seed=42, cache_prompt=True)
    request.update(opts)
    result = http("/v1/chat/completions", request)
    choice = result["choices"][0]
    if choice["finish_reason"] != "stop":
        raise RuntimeError(f"Incomplete reply: {choice['finish_reason']}")
    return choice["message"]["content"].strip(), result["timings"]


def isolation(n, seed):
    rng = random.Random(seed)
    codes = rng.sample(range(10000000, 99999999), 2*n)
    first = [str(x) for x in codes[:n]]
    second = [str(x) for x in codes[n:]]
    histories = [
        [{"role": "system", "content": "Track the two private numbers for this session. Follow the output format."},
         {"role": "user", "content": f"My first number is {key}. Remember it and reply with OK."}]
        for key in first
    ]
    replies = together([lambda h=h: chat(h) for h in histories])
    for i, (answer, _) in enumerate(replies):
        if any(key in answer for key in first if key != first[i]):
            raise RuntimeError("Cross-session number in first round")
        histories[i].extend([
            {"role": "assistant", "content": answer},
            {"role": "user", "content": f"My second number is {second[i]}. Return both numbers in order, separated by a single space. No other text."},
        ])
    order = list(reversed(range(n)))
    results = together([lambda i=i: chat(histories[i]) for i in order])
    for i, (answer, _) in zip(order, results):
        if answer.split() != [first[i], second[i]]:
            raise RuntimeError(f"Session {i}, expected {first[i]} {second[i]}, got {answer!r}")
    return [t["cache_n"] for _, t in results]


def token_ids(text):
    template = http("/apply-template", {"messages": [{"role": "user", "content": text}], "reasoning_effort": "low"})
    return http("/tokenize", {"content": template["prompt"], "parse_special": True, "add_special": True})["tokens"]


def prompt(length, index, kind="code"):
    rng = random.Random(9713 + index)
    task = ("Write a complete Python package with documented functions, unit tests, a command line interface, "
            "an extensive tutorial and 20 realistic examples for processing the following event records. "
            "Include at least 5000 words. Task " + str(index) + ".")
    if kind == "ko":
        task = f"사건 기록 {index}번을 바탕으로 원인과 복구 과정을 다룬 한국어 장편 소설을 10개 장으로 나눠 6000자 이상 작성하세요."
    rows = "".join(f"event {i} sensor {rng.randrange(10000)} value {rng.randrange(99999)}\n" for i in range(length//8))
    ids = token_ids(task + "\n" + rows + "\n" + task)
    if len(ids) < length or length < 256:
        raise ValueError("Fixture needs at least 256 tokens and enough event rows")
    # Remove only filler, leaving the task and the assistant prefix intact.
    return ids[:length-128] + ids[-128:]


def generate(ids, limit, cancel_after=None, slot=None):
    start = time.monotonic()

    def read(response):
        first = None
        texts = []
        for row in response:
            if not row.startswith(b"data: ") or row[6:].strip() == b"[DONE]":
                continue
            event = json.loads(row[6:])
            if "error" in event:
                raise RuntimeError(str(event["error"])[:500])
            if event.get("content"):
                if first is None:
                    first = time.monotonic()
                texts.append(event["content"])
                if cancel_after and len(texts) >= cancel_after:
                    return {"cancelled": True, "slot": event["id_slot"]}
            if event.get("stop"):
                end = time.monotonic()
                timing = event["timings"]
                if first is None or timing["cache_n"] or timing["prompt_n"] != len(ids):
                    raise RuntimeError(f"Unexpected accounting: {timing}")
                if event["truncated"] or not limit <= timing["predicted_n"] <= limit + 32:
                    raise RuntimeError(f"Unexpected token count: {timing}")
                return dict(slot=event["id_slot"], start=start, end=end, ttft=first-start,
                            wall=end-start, timing=timing, answer="".join(texts),
                            sha=hashlib.sha256(json.dumps(ids).encode()).hexdigest())
        raise RuntimeError("Missing final event")

    payload = dict(prompt=ids, temperature=0, seed=42, stream=True,
                   n_predict=limit, ignore_eos=True, cache_prompt=False)
    if slot is not None:
        payload["id_slot"] = slot
    return http("/completion", payload, read)


def batch(inputs, serial=False):
    jobs = [lambda x=x: generate(*x) for x in inputs]
    rows = [job() for job in jobs] if serial else together(jobs)
    wall = max(r["end"] for r in rows) - min(r["start"] for r in rows)
    if not serial and len(set(r["slot"] for r in rows)) != len(rows):
        raise RuntimeError("Expected different active slots")
    count = sum(r["timing"]["predicted_n"] for r in rows)
    return dict(rows=rows, wall=wall, output_tps=count/wall, tokens=count)


def benchmark(n):
    """Three equal sets of 12 synthetic requests. Elapsed time includes the prompt."""
    chat([{"role": "user", "content": "Reply with only 42."}], max_tokens=128, cache_prompt=False)
    order = {1: (0, 2, 1), 2: (1, 2, 0), 3: (0, 1, 2), 4: (2, 0, 1)}
    elapsed = 0.0
    tokens = 0
    for r in order[n]:
        inputs = [(prompt(512, 100*r+i), 512) for i in range(12)]
        for i in range(0, 12, n):
            result = batch(inputs[i:i+n])
            elapsed += result["wall"]
            tokens += result["tokens"]
            for row in result["rows"]:
                del row["answer"]
            print(json.dumps(dict(round=r, **result)), flush=True)
    print(json.dumps(dict(slots=n, wall=elapsed, tokens=tokens, output_tps=tokens/elapsed)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", type=int, required=True, choices=range(1, 5))
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--benchmark", action="store_true", help="Run the fixed 36-request timing suite")
    args = parser.parse_args()
    n = args.slots
    props = http("/props")
    if props["total_slots"] != n or props["default_generation_settings"]["n_ctx"] < n*1100 or args.rounds < 1:
        raise ValueError("Check SLOTS, CTX and positive --rounds")
    if args.benchmark:
        benchmark(n)
        return
    rates = []
    for r in range(args.rounds):
        reuse = isolation(n, 90210+r)
        inputs = [(prompt(512, 4*r+i), 512) for i in range(n)]
        result = batch(inputs)
        rates.append(result["output_tps"])
        print(json.dumps(dict(round=r, reused=reuse, output_tps=rates[-1],
                              slots=[x["slot"] for x in result["rows"]], wall=result["wall"])), flush=True)
    print("PASS. Median aggregate output tok/s including prefill", round(statistics.median(rates), 2))


if __name__ == "__main__":
    main()
