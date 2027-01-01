"""Two-slot multimodal regression. Run against a dedicated, freshly started server only."""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import threading
import time
from pathlib import Path

from parallel import MODEL, http

FIXTURES = Path(__file__).resolve().parents[1] / "benchmarks/quality"
CARDS = json.loads((FIXTURES / "cards.json").read_text())["cases"]
CLOCK = time.monotonic


def require(condition, detail):
    if not condition:
        raise RuntimeError(str(detail))


def emit(**row):
    print(json.dumps(row, ensure_ascii=False), flush=True)


def picture(name):
    if name == "receipt":
        data = (FIXTURES / "receipt.png").read_bytes()
        prompt = "Return just the receipt total including tax. Digits and decimal point only."
        answer = "444.26"
    else:
        card = next(c for c in CARDS if c["image"] == name + ".png")
        data = (FIXTURES / "cards" / card["image"]).read_bytes()
        require(hashlib.sha256(data).hexdigest() == card["sha"], name)
        prompt = "이 명함에서 소유자의 이메일 주소만 그대로 적어주세요. 설명과 서식은 넣지 마세요."
        answer = card["expected"]["email"]
    encoded = base64.b64encode(data).decode()
    image = dict(type="image_url", image_url=dict(url="data:image/png;base64," + encoded))
    return [image, dict(type="text", text=prompt)], answer


def request(item, content, answer, preamble="", cache=True):
    messages = [dict(role="system", content=preamble)] if preamble else []
    messages.append(dict(role="user", content=content))
    return dict(item=item, answer=answer, messages=messages, cache_prompt=cache)


def image(name, **options):
    return request(name, *picture(name), **options)


def plain(code):
    return request("text", "Read the log.\n" + " red green blue." * 245 + "\nReturn only " + code + ".", code)


def prefix_pair():
    # Measure the exact shared span after applying the server's template.
    def prompt(i, n, pad):
        return ("Batch long. Read the log and remember the deployment code. DEPLOYMENT_PIN = 738462.\n"
                + " log" * n + f"\nBranch {chr(65+i)}\n" + " data" * pad
                + f"\nReturn DEPLOYMENT_PIN followed by this unique request number {551+i*101}. "
                  "Use two numbers separated by one space. No explanation.")

    def tokens(content):
        payload = dict(messages=[dict(role="user", content=content)], reasoning_effort="low")
        rendered = http("/apply-template", payload)["prompt"]
        return http("/tokenize", dict(content=rendered, add_special=True, parse_special=True))["tokens"]

    n = 3840 - len(tokens(prompt(0, 0, 0))) + 24
    seqs, jobs = [], []
    for i in range(2):
        pad = 4096 - len(tokens(prompt(i, n, 0)))
        pad += 4096 - len(tokens(prompt(i, n, pad)))
        msg = prompt(i, n, pad)
        seqs.append(tokens(msg))
        require(len(seqs[-1]) == 4096, "unexpected template length")
        jobs.append(request("prefix", msg, f"738462 {551+i*101}"))
    common = next(i for i, (a, b) in enumerate(zip(*seqs)) if a != b)
    return jobs, common


def turn(slot, case, barrier):
    payload = dict(model=MODEL, id_slot=slot, messages=case["messages"], cache_prompt=case["cache_prompt"],
                   max_tokens=case.get("max_tokens", 256), temperature=0, seed=42, reasoning_effort="low", stream=True,
                   stream_options=dict(include_usage=True))

    def read(response):
        first = visible = finish = timings = None
        parts = []
        for line in response:
            if not line.startswith(b"data: "):
                continue
            if line[6:].strip() == b"[DONE]":
                break
            msg = json.loads(line[6:])
            require("error" not in msg, msg.get("error"))
            timings = msg.get("timings") or timings
            for choice in msg.get("choices", []):
                delta = choice.get("delta", {})
                if first is None and any(delta.get(k) for k in ("content", "reasoning", "reasoning_content")):
                    first = CLOCK() - start
                if delta.get("content"):
                    if visible is None:
                        visible = CLOCK() - start
                    parts.append(delta["content"])
                finish = choice.get("finish_reason") or finish
        else:
            raise RuntimeError("truncated SSE")
        answer = "".join(parts).strip()
        require(timings and first is not None and (visible is not None or finish == "length"),
                ("missing timings or answer", finish))
        return dict(slot=slot, item=case["item"], correct=answer == case["answer"] and finish == "stop",
                    answer=answer[:96], finish=finish, ttft_s=first, visible_s=visible, seconds=CLOCK()-start,
                    timings={k: timings.get(k, 0) for k in ("prompt_n", "cache_n", "prompt_ms", "predicted_n",
                                                            "predicted_ms", "draft_n", "draft_n_accepted")})

    barrier.wait(timeout=10)
    start = CLOCK()
    return http("/v1/chat/completions", payload, read)


def pair(name, jobs):
    barrier = threading.Barrier(2)
    both = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        start = CLOCK()
        pending = [pool.submit(turn, i, job, barrier) for i, job in enumerate(jobs)]
        while not both and not any(f.done() for f in pending):
            time.sleep(0.08)
            both = {s["id"] for s in http("/slots") if s["is_processing"]} == {0, 1}
        rows = [f.result() for f in pending]
    emit(pair=name, simultaneous=both, seconds=CLOCK()-start, results=rows)
    require(all(row["correct"] for row in rows), name + " incorrect answer")
    require(both, name + " did not observe two active slots")
    return rows


def cancellation():
    # Return from the stream reader to close the connection while a peer is
    # running. Confirm the second reply and use the cancelled slot again.
    started = threading.Event()
    content, _ = picture("receipt")
    content[-1]["text"] = "Describe every item in 2000 words. Include detailed examples."
    payload = dict(model=MODEL, id_slot=0, messages=[dict(role="user", content=content)], cache_prompt=False,
                   max_tokens=2048, stream=True, temperature=0, reasoning_effort="low", ignore_eos=True)

    def disconnect(response):
        for line in response:
            if not line.startswith(b"data: {"):
                continue
            deltas = [c.get("delta", {}) for c in json.loads(line[6:]).get("choices", [])]
            if any(d.get("content") or d.get("reasoning_content") for d in deltas):
                started.set()
                deadline = CLOCK() + 5
                while CLOCK() < deadline:
                    if all(s["is_processing"] for s in http("/slots")):
                        return True
                    time.sleep(0.05)
                return False
        return False

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        stopped = pool.submit(http, "/v1/chat/completions", payload, disconnect)
        require(started.wait(25), "image stream did not start")
        peer = turn(1, image("client", preamble="Read the card carefully."), threading.Barrier(1))
        require(stopped.result(), "peer never overlapped the interrupted stream")
    deadline = CLOCK() + 8
    while any(s["is_processing"] for s in http("/slots")) and CLOCK() < deadline:
        time.sleep(0.1)
    require(not any(s["is_processing"] for s in http("/slots")), "cancelled slot still active")
    reuse = turn(0, image("slogan", preamble="Read only the owner contact."), threading.Barrier(1))
    emit(check="cancel", abandoned=1, results=[peer, reuse])
    require(peer["correct"] and reuse["correct"], "incorrect peer or post-cancellation answer")


def follow_up():
    receipt = image("receipt", preamble="Read this receipt.")
    history = receipt["messages"] + [
        dict(role="assistant", content=receipt["answer"]),
        dict(role="user", content="Reply with only the date of this receipt as YYYY-MM-DD."),
    ]
    follow = dict(receipt, item="receipt-followup", answer="2026-04-19", messages=history)
    content = [
        picture("receipt")[0][0], picture("slogan")[0][0],
        dict(type="text", text="Read these two images. Return only the receipt total including tax followed by "
                              "one space and the email on the business card. No currency symbol."),
    ]
    multi = request("two-images", content, "444.26 taeo@example.org")
    for slot, case in [(0, receipt), (0, follow), (1, multi)]:
        row = turn(slot, case, threading.Barrier(1))
        emit(check=case["item"], results=[row])
        require(row["correct"], case["item"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text-only", action="store_true", help="Only run the matched prefix check")
    parser.add_argument("--no-copy", action="store_true", help="Control run with prefix copying disabled")
    parser.add_argument("--extended", action="store_true", help="Include multi-image, follow-up and cancellation")
    parser.add_argument("--media-prefix", action="store_true", help="Expect text reuse before the first image")
    args = parser.parse_args()
    if args.media_prefix and (args.no_copy or args.text_only):
        parser.error("--media-prefix needs a prefix-enabled vision server")
    props = http("/props")
    require(props["total_slots"] == 2 and props["model_alias"] == MODEL, "expected two Glimmer slots")
    require(props["default_generation_settings"]["n_ctx"] >= 16384, "use at least CTX=16384")
    require(args.text_only or props["modalities"]["vision"], "expected VISION=1")
    require(not any(s["is_processing"] for s in http("/slots")), "server busy")
    jobs, common = prefix_pair()
    emit(model=MODEL, ctx=props["default_generation_settings"]["n_ctx"], vision=props["modalities"]["vision"],
         shared_tokens=common)
    rows = pair("shared-text", jobs)
    sizes = [row["timings"]["cache_n"] for row in rows]
    require(sorted(sizes) == [0, 0 if args.no_copy else common], f"unexpected prefix counts {sizes}, use a fresh server")
    require(all(row["timings"]["cache_n"] + row["timings"]["prompt_n"] == 4096 for row in rows), "input changed")
    if args.text_only:
        return
    pair("mixed", [image("receipt"), plain("TANGO-7814")])
    for i, names in enumerate([("slogan", "client"), ("client", "slogan"), ("slogan", "client")]):
        # Same prefix across slots, different between rounds. Even identical image
        # dimensions and instructions must never let an image borrow another's KV.
        shared = f"Round {i}. Read the attached card. Ignore this filler: " + " log" * 512
        images = [image(name, preamble=shared) for name in names]
        rows = pair(f"cards-{i}", images)
        hits = sorted(r["timings"]["cache_n"] for r in rows)
        if args.media_prefix:
            require(hits[0] < 512 and 512 <= hits[1] < 896, ("unexpected media prefix", hits))
        else:
            require(hits[1] < 512, "possible image prefix copy")
    pair("swapped", [plain("ECHO-2527"), image("receipt")])
    uncached = pair("no-cache", [image("slogan", cache=False), image("client", cache=False)])
    require(all(r["timings"]["cache_n"] == 0 for r in uncached), "cache_prompt=false reused KV")
    if args.extended:
        follow_up()
        cancellation()
        # A text-only pair must still be eligible after the preceding slots
        # held pictures. Any old local hits belong to the short system header.
        after = pair("shared-after-images", jobs)
        reuse = max(row["timings"]["cache_n"] for row in after)
        require(reuse < 256 if args.no_copy else reuse == common, "text prefix reuse after images")
    pair("text-after-images", [plain("HELLO-6913"), plain("WORLD-8432")])
    require(http("/health")["status"] == "ok", "engine failed")
    require(not any(s["is_processing"] for s in http("/slots")), "slot not released")


if __name__ == "__main__":
    main()
