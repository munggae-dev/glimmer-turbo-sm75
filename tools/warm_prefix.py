"""Register one explicitly approved static system/tool prefix with a local v0.7 server."""
import argparse
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import stat
import struct
import tempfile


def post(port, route, body):
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=60)) as conn:
        conn.request("POST", route, json.dumps(body).encode(), {"Content-Type": "application/json"})
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(f"{route} returned HTTP {res.status}")
        return json.load(res)


def request(profile, question):
    if not isinstance(profile, dict) or set(profile) - {"system", "tools", "reasoning_effort"}:
        raise ValueError("Expected a static profile with system, optional tools and reasoning_effort")
    system = profile.get("system")
    if not isinstance(system, str) or not system.strip():
        raise ValueError("Supply an explicit static system instruction")
    tools = profile.get("tools", [])
    if not isinstance(tools, list) or any(
        not isinstance(t, dict) or t.get("type") != "function" or not isinstance(t.get("function"), dict)
        for t in tools
    ):
        raise ValueError("Only static function definitions are supported")
    body = dict(messages=[dict(role="system", content=system), dict(role="user", content=question)],
                reasoning_effort=profile.get("reasoning_effort", "low"))
    if tools:
        body["tools"] = tools
    return body


def register(directory, profile, port):
    directory = Path(directory)
    mode = directory.lstat()
    if not directory.is_absolute() or not stat.S_ISDIR(mode.st_mode) or mode.st_uid != os.geteuid() or stat.S_IMODE(mode.st_mode) != 0o700:
        raise ValueError("Supply a private, absolute GLIMMER_WARM_DIR (0700)")
    # Render a synthetic user turn. The saved boundary ends at the system EOT.
    rendered = post(port, "/apply-template", request(profile, "Reply with 42."))["prompt"]
    marker = "<|start|>user<|message|>"
    prefix, sep, _ = rendered.partition(marker)
    if not sep or rendered.count(marker) != 1 or not prefix.endswith("<|eot|>"):
        raise ValueError("Unexpected Glimmer template boundary")

    def tokens(text):
        return post(port, "/tokenize", dict(content=text, add_special=True, parse_special=True))["tokens"]

    ids = tokens(prefix)
    if not ids or len(ids) > 1048576 or tokens(rendered)[:len(ids)] != ids:
        raise ValueError("The system prefix must end on a token boundary")
    digest = hashlib.sha256(struct.pack(f"<{len(ids)}i", *ids)).hexdigest()
    fd, staging = tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd, "w") as out:
            out.write(f"{len(ids)} {digest}\n")
        os.replace(staging, directory / "prefix.id")
    finally:
        Path(staging).unlink(missing_ok=True)
    return len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path, help="JSON file containing approved static instructions")
    parser.add_argument("--dir", type=Path, default=os.getenv("GLIMMER_WARM_DIR"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "18279")))
    args = parser.parse_args()
    if not args.dir:
        parser.error("Set --dir or GLIMMER_WARM_DIR")
    n = register(args.dir, json.loads(args.profile.read_text(encoding="utf-8")), args.port)
    print(f"Registered {n} system tokens. The server saves KV at the next cold matching prefill.")


if __name__ == "__main__":
    main()
