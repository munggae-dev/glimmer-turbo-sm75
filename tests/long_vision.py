"""Match actual chat input length including image tokens. Run on a dedicated two-slot server."""
import argparse
import random
import threading
from vision import emit, http, image, pair, picture, request, require, turn


def repeat(length, number):
    photo, _ = picture("receipt")
    body = [
        dict(type="text", text="Archive number " + number + ". Ignore the log." + " log" * length + "\nReceipt:\n"),
        photo[0],
        dict(type="text", text="Return only the archive number, one space and the receipt total including tax. "
             "No currency symbol. No explanation."),
    ]
    return dict(request("archive", body, number + " 444.26", cache=False), max_tokens=1024)


def archive(number, entries, pad=0):
    photo, _ = picture("receipt")
    body = [
        dict(type="text", text="Read the audit log. Remember its RELEASE_PIN.\nRELEASE_PIN = "
             + number + "\n" + entries + " log" * pad + "\nReceipt:\n"),
        photo[0],
        dict(type="text", text="From the audit log, retrieve RELEASE_PIN. From the receipt, read the total "
             "including tax. Reply with exactly the two numbers in that order, separated by a space."),
    ]
    return dict(request("audit", body, number + " 444.26", cache=False), max_tokens=1024)


def text_size(job):
    text = job["messages"][0]["content"][0]["text"]
    return len(http("/tokenize", dict(content=text, parse_special=False, add_special=False))["tokens"])


def audit_case(length):
    rng = random.Random(921)
    rows = [f"QA {i:06d} build {rng.randrange(100000, 999999)} OK\n" for i in range(length // 8)]
    probe = archive("821374", rows[0], 2)
    small = turn(0, probe, threading.Barrier(1))
    require(small["correct"], ("short calibration failed", small))
    overhead = small["timings"]["prompt_n"] - text_size(probe)
    target = length - overhead
    estimate = text_size(archive("519627", "".join(rows)))
    n = max(1, int(len(rows) * target / estimate) - 32)
    data = "".join(rows[:n])
    pad = 1 + target - text_size(archive("519627", data, 1))
    require(pad > 0, ("template drift", pad))
    job = archive("519627", data, pad)
    require(text_size(job) == target, "input length changed")
    return job, overhead


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--length", type=int, choices=[32768, 131072, 258048], default=32768)
    parser.add_argument("--pattern", choices=["audit", "repeat"], default="audit",
                        help="Use varied audit records or a deliberately repetitive stress input")
    args = parser.parse_args()
    props = http("/props")
    require(props["total_slots"] == 2 and props["modalities"]["vision"], "need two vision slots")
    ctx = props["default_generation_settings"]["n_ctx"]
    require(ctx >= args.length + 4096, "reserve 4096 tokens for the peer, outputs and verification")
    require(not any(s["is_processing"] for s in http("/slots")), "server busy")
    if args.pattern == "repeat":
        probe = turn(0, repeat(8, "821374"), threading.Barrier(1))
        overhead = probe["timings"]["prompt_n"] - 8
        require(probe["correct"] and 0 < overhead < args.length, "short calibration failed")
        job = repeat(args.length - overhead, "519627")
    else:
        job, overhead = audit_case(args.length)
    emit(check="calibrated", pattern=args.pattern, overhead=overhead, requested=args.length)
    rows = pair("long-vision", [job, image("client", cache=False)])
    received = rows[0]["timings"]["prompt_n"]
    require(received == args.length, ("actual length mismatch", received, args.length))
    require(all(r["timings"]["cache_n"] == 0 for r in rows), "unexpected prompt reuse")
    require(http("/health")["status"] == "ok", "failed health check")
    require(not any(s["is_processing"] for s in http("/slots")), "slot not released")
    emit(check="complete", actual=received, peer=rows[1]["timings"]["prompt_n"], ctx=ctx)


if __name__ == "__main__":
    main()
