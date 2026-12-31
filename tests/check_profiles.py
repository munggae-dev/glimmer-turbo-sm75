"""Check launcher routing against a disposable stub. Never starts CUDA or opens a port."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name in ("run.sh", "versions.env"):
            shutil.copy2(ROOT / name, root / name)
        models = root / "models"
        models.mkdir()
        for line in (root / "versions.env").read_text().splitlines():
            name, _, value = line.partition("=")
            if name in ("TARGET", "DRAFT", "VISION_FILE"):
                (models / value).touch()
        stub = root / "build/bin/llama-server"
        stub.parent.mkdir(parents=True)
        stub.write_text(
            '#!/usr/bin/env python3\nimport json, os, sys\n'
            'print(json.dumps([sys.argv[1:], {k:v for k,v in os.environ.items() if k.startswith("GLIMMER_")}]))\n'
        )
        stub.chmod(0o700)

        def check(slots, vision, mode, copy="0", batch="1536", **options):
            proc = subprocess.run(
                ["./run.sh"], check=False, cwd=root, text=True, capture_output=True, timeout=10,
                env=dict(PATH=os.environ["PATH"], BASELINE_BIN=str(stub), SLOTS=str(slots), VISION=str(vision), **options)
            )
            if mode == "reject":
                assert proc.returncode == 2 and "GLIMMER_PREFILL_MODE" not in proc.stdout, (proc, options)
                return
            assert proc.returncode == 0, proc.stderr
            args, env = json.loads(proc.stdout.splitlines()[-1])
            assert env["GLIMMER_PREFILL_MODE"] == mode
            assert env["GLIMMER_PREFIX_COPY"] == copy
            assert env["GLIMMER_VISION_CACHE_MIB"] == options.get("GLIMMER_VISION_CACHE_MIB", "0")
            assert ("--mmproj" in args) == bool(vision)
            assert ("--no-mmproj" in args) != bool(vision)
            split = options.get("GLIMMER_REPRO") == "1" and slots > 1
            assert ("--no-kv-unified" in args) == split
            assert ("-kvu" in args) == (slots > 1 and not split)
            assert args[args.index("-np")+1] == str(slots)
            assert args[args.index("-b")+1] == args[args.index("-ub")+1] == batch

        check(1, 0, "8")
        for n in (2, 3, 4):
            check(n, 0, "8", "1")
        check(1, 1, "legacy", batch="512")
        check(2, 1, "8", "1")
        check(2, 1, "8", "1", "512", GLIMMER_VISION_CACHE_MIB="64", BATCH="512")
        check(2, 1, "8", GLIMMER_PREFIX_COPY="0")
        check(2, 1, "legacy", GLIMMER_PREFILL_MODE="legacy", GLIMMER_PREFIX_COPY="1")
        check(1, 0, "legacy", MODE="stock")
        check(2, 0, "reject", MODE="stock")
        check(2, 1, "reject", MODE="stock")
        check(2, 1, "reject", CACHE_RAM="1")
        check(2, 0, "reject", GLIMMER_VISION_CACHE_MIB="1")
        check(2, 1, "reject", GLIMMER_VISION_CACHE_MIB="257")
        check(2, 1, "reject", GLIMMER_VISION_CACHE_MIB="-1")
        check(2, 2, "reject")
        check(3, 1, "reject")
        check(4, 1, "reject")
        check(2, 0, "8", GLIMMER_REPRO="1")
        check(2, 1, "8", GLIMMER_REPRO="1")
        check(2, 0, "reject", GLIMMER_REPRO="1", CACHE_RAM="128")
        check(2, 0, "reject", GLIMMER_SLOT_PROTECT="-1")
        check(2, 0, "reject", GLIMMER_BYIELD="auto")
        check(2, 1, "8", "1", GLIMMER_GRAPH_BUCKETS="1", GLIMMER_SPLIT_PREFILL="1")
        check(2, 0, "reject", GLIMMER_GRAPH_BUCKETS="true")
        check(2, 0, "reject", GLIMMER_SPLIT_PREFILL="2")
        check(2, 1, "8", "1", GLIMMER_TREE_POLICY="adaptive")
        check(2, 0, "reject", GLIMMER_TREE_POLICY="unknown")
        check(2, 0, "reject", GLIMMER_TREE_POLICY="adaptive", GLIMMER_REPRO="1")
        check(2, 0, "reject", GLIMMER_TREE_POLICY="adaptive", NODES="8")
        check(2, 0, "reject", GLIMMER_TREE_POLICY="adaptive", MODE="chain")
        print("32 launcher profiles passed")


if __name__ == "__main__":
    main()
