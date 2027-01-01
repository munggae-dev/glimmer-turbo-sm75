#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
"${CXX:-g++-12}" -std=c++17 -Illama.cpp/tools/server -Illama.cpp/tools/mtmd \
    -Illama.cpp -Illama.cpp/common -Illama.cpp/vendor -Illama.cpp/include -Illama.cpp/ggml/include \
    tests/test-session.cpp -Lbuild/bin -Wl,-rpath,'$ORIGIN/bin' -lllama-server-impl -lllama-common -lmtmd -lllama -lggml -lggml-base \
    build/vendor/hash/libvendor-hash.a -o build/test-session
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
./build/test-session "$tmp"
echo 'Session cache and snapshot checks passed'
