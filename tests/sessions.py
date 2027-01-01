"""Opt-in v0.7 tests. Use a dedicated, freshly started two-slot server."""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import long_context
from parallel import MODEL, PORT, http
from vision import image, pair, require

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import warm_prefix


def emit(**values):
    print(json.dumps(values, ensure_ascii=False), flush=True)


def ask(label, messages, answer, slot=0, cache=True, tools=None):
    cap = 384 if label.startswith("archive") else 256
    body = dict(model=MODEL, messages=messages, cache_prompt=cache, id_slot=slot, max_tokens=cap,
                reasoning_effort="low", temperature=0, seed=42, stream=False)
    if tools:
        body["tools"] = tools
    start = time.monotonic()
    result = http("/v1/chat/completions", body)
    wall = time.monotonic() - start
    choice = result["choices"][0]
    visible = choice["message"]["content"].strip()
    t = result["timings"]
    n = t["cache_n"] + t["prompt_n"]
    ok = visible == answer and choice["finish_reason"] == "stop"
    emit(case=label, slot=slot, correct=ok, total=n, cap=cap, finish=choice["finish_reason"], cached=t["cache_n"], processed=t["prompt_n"],
         seconds=wall, prompt_ms=t["prompt_ms"], output=t["predicted_n"], answer_sha=hashlib.sha256(visible.encode()).hexdigest())
    require(ok and result["usage"]["prompt_tokens"] == n, label + " answer or accounting mismatch")
    return t["cache_n"], n


def warm_profile():
    tool = dict(type="function", function=dict(name="unused_lookup", description="Use only for lookup requests.",
                parameters=dict(type="object", properties={"key": {"type": "string"}}, required=["key"])))
    return dict(system="Follow only the final instruction. Ignore this filler." + " log" * 3072,
                tools=[tool], reasoning_effort="low")


def warm(mode):
    profile = warm_profile()
    if mode == "warmoff":
        data = warm_prefix.request(profile, "Return only the number 258731. Do not use tools.")
        hits, _ = ask(mode, data["messages"], "258731", slot=1, tools=data["tools"])
        require(hits == 0, "use a fresh server without warm state")
        return
    folder = Path(os.environ["GLIMMER_WARM_DIR"])
    if mode == "warm":
        require(not (folder / "prefix.kv").exists(), "use a fresh warm directory")
        n = warm_prefix.register(folder, profile, PORT)
    else:
        n = int((folder / "prefix.id").read_text().split()[0])
    if mode == "miss":
        profile["system"] = "Different instruction." + profile["system"]
    code = "864921" if mode == "warm" else "258731"
    data = warm_prefix.request(profile, "Return only the number " + code + ". Do not use tools.")
    cached, total = ask(mode, data["messages"], code, slot=int(mode == "reload"), tools=data["tools"])
    require(cached == (n if mode == "reload" else 0) and total > n, "unexpected warm boundary")
    if mode in ("warm", "reload"):
        require((folder / "prefix.kv").is_file(), "no warm snapshot")
    emit(case="boundary", tokens=n, mode=mode)


def session_case(off=False):
    def text(k, size):
        return [dict(role="user", content="Ignore this log." + " log" * size + "\nReply with only " + k + ".")]

    content = text("ORBIT-797", 3072)
    _, n = ask("initial", content, "ORBIT-797")
    ask("replace", text("SUN-541", 64), "SUN-541", cache=False)
    ask("other", text("ROCK-117", 32), "ROCK-117", slot=1, cache=False)
    hits, length = ask("return", content, "ORBIT-797", slot=1)
    require(length == n and (hits < 512 if off else hits == n - 1), "session restore mismatch")
    hits, _ = ask("bypass", content, "ORBIT-797", slot=0, cache=False)
    require(hits == 0, "cache_prompt=false reused KV")
    hits, _ = ask("changed", text("BIRD-832", 3072), "BIRD-832", slot=0)
    require(hits < n - 1, "a changed suffix incorrectly reused the snapshot")


def edits():
    # Evict the live history, then ask the other slot for the original and an edit.
    call = long_context.client(PORT)
    archive = long_context.archive(call, 32768)
    _, text, expected = next(archive)
    _, n = ask("archive", long_context.messages(text), expected)
    require(n == 32768, ("unexpected length", n))
    for slot in (0, 1):
        prompt = [dict(role="user", content="Reply with only PEAR-873.")]
        ask("replace", prompt, "PEAR-873", slot=slot, cache=False)
    hits, total = ask("archive-return", long_context.messages(text), expected, slot=1)
    require(total == n and hits == n - 128, ("wrong archive reuse", hits))
    _, text, expected = next(archive)
    hits, total = ask("archive-edit", long_context.messages(text), expected, slot=1)
    require(total == n and n - 128 <= hits < n - 1, ("stale or recomputed archive", hits))
    for slot in (0, 1):
        ask("evict", [dict(role="user", content="Reply with only LIME-147.")], "LIME-147", slot=slot, cache=False)
    hits, total = ask("archive-edit-return", long_context.messages(text), expected)
    require(total == n and hits == n - 128, ("edited replay missed", hits))


def media():
    # Reuse only text ending at the first media placeholder. Request-local
    # image IDs and all following rows must stay private even on equal images.
    for i, names in enumerate([("slogan", "client"), ("client", "slogan"), ("slogan", "slogan")]):
        head = f"Round {i}. Read the business card. Ignore this padding." + " log" * 1024
        jobs = [image(name, preamble=head) for name in names]
        rows = pair(f"media-{i}", jobs)
        reused = sorted(r["timings"]["cache_n"] for r in rows)
        require(reused[0] < 512 and 1024 <= reused[1] < 1400, ("wrong pre-image boundary", reused))
    jobs = [image(k, preamble="Bypass." + " log" * 1024, cache=False) for k in ("client", "slogan")]
    rows = pair("no-cache", jobs)
    require(all(r["timings"]["cache_n"] == 0 for r in rows), "disabled cache was used")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("warm", "warmoff", "reload", "miss", "corrupt", "ram", "ramoff", "media", "edits"))
    mode = parser.parse_args().case
    require(http("/props")["total_slots"] == 2, "need two slots")
    require(not any(s["is_processing"] for s in http("/slots")), "server busy")
    if mode == "media":
        media()
    elif mode == "edits":
        edits()
    elif mode in ("ram", "ramoff"):
        session_case(mode == "ramoff")
    else:
        warm(mode)


if __name__ == "__main__":
    main()
