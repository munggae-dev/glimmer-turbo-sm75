#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
. ./versions.env
models=${MODELS:-models}
ulimit -c 0
out=${1:-logs/checks}
mkdir -p "$out"
"${CXX:-g++-12}" -std=c++17 -Illama.cpp/tools/server tests/test-vision.cpp -o build/test-vision
./build/test-vision
"${CXX:-g++-12}" -std=c++17 -Illama.cpp/tools/server tests/test-schedule.cpp -o build/test-schedule
./build/test-schedule
"${CXX:-g++-12}" -std=c++17 -Illama.cpp/tools/server tests/test-budget.cpp -o build/test-budget
./build/test-budget
"${CXX:-g++-12}" -std=c++17 -Illama.cpp/tools/server -fsyntax-only tests/test-prefix.cpp
./tests/session.sh
python3 -B tests/check_profiles.py
./build/test-int4 > "$out/int4.log" 2>&1
[[ $(grep -c '^prefill .*mismatches=0/' "$out/int4.log") == 6 ]] || {
    echo 'Missing tiled prefill checks. Rebuild the port and its tests.' >&2
    exit 1
}
[[ $(grep -c '^swiglu .*mismatches=0/' "$out/int4.log") == 10 ]] || {
    echo 'Missing multi-slot SwiGLU checks. Rebuild the port and its tests.' >&2
    exit 1
}
[[ $(grep -c '^split .*mismatches=0/' "$out/int4.log") == 4 ]] || {
    echo 'Missing split prefill checks' >&2; exit 1
}
grep -E '^(prefill|split|swiglu) ' "$out/int4.log"
for flag in 0 15; do
    SMALLOPS=$flag ./build/bin/test-smallops 2560 1 1 1000 1 8 16 32 > "$out/ops-$flag.log" 2>&1
    [[ $(grep -c 'attention .*rms error' "$out/ops-$flag.log") == 4 ]] || { echo "Missing GPU attention checks" >&2; exit 1; }
    if grep -Eiq 'rms error.*(nan|inf)' "$out/ops-$flag.log"; then echo 'Non-finite attention result' >&2; exit 1; fi
done
grep 'attention .*rms error' "$out/ops-15.log"
./build/bin/test-tree 1 16 40 > "$out/tree.log" 2>&1
./build/bin/test-tree-sampling 10000 16 > "$out/sampling.log" 2>&1
grep -E '^tree logits vs one-by-one .*argmax diffs=0$' "$out/tree.log"
tail -n 2 "$out/sampling.log"
if [[ ${REAL:-1} == 1 ]]; then
    [[ $(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -n1) -ge 20500 ]] || { echo "GPU busy" >&2; exit 1; }
    SPEC_TREE_N=16 ROUNDS=16 ./build/bin/test-tree-real \
      -m "$models/$TARGET" -md "$models/$DRAFT" --spec-type draft-dflash --spec-draft-n-max 15 \
      -ngl 999 -ngld 999 --fit off --load-mode mmap -fa on -c 1024 -b 128 -ub 128 \
      --spec-draft-n-ubatch 128 -ctk q8_0 -ctv q8_0 --temp 0 --seed 42 \
      -p 'Implement a Python function to merge sorted intervals. Include three examples and explain the time complexity.' \
      > "$out/tree-real.log" 2>&1
    tail -n 7 "$out/tree-real.log"
    grep -Eq '^accepted path: .*rows +[1-9][0-9]* .+argmax differs 0$' "$out/tree-real.log"
    grep -Eq '^random node: .*rows +[1-9][0-9]* .+argmax differs 0$' "$out/tree-real.log"
fi
