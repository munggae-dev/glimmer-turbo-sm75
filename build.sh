#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
cc=${CC:-gcc-12}
cxx=${CXX:-g++-12}
nvcc=${NVCC:-nvcc}
for c in "$cc" "$cxx" "$nvcc" cmake; do
    command -v "$c" >/dev/null || { echo "Missing $c. See README.md for compiler overrides." >&2; exit 1; }
done
"$nvcc" --list-gpu-code | grep -Fx sm_75 >/dev/null || { echo 'nvcc must support sm_75' >&2; exit 1; }
cmake -S llama.cpp -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_RPATH_USE_ORIGIN=ON -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75-real \
    -DCMAKE_CUDA_COMPILER="$(command -v "$nvcc")" -DCMAKE_CUDA_HOST_COMPILER="$(command -v "$cxx")" \
    -DCMAKE_CXX_COMPILER="$(command -v "$cxx")" -DCMAKE_C_COMPILER="$(command -v "$cc")" \
    -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_UI=OFF \
    -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_SERVER=ON -DLLAMA_OPENSSL=OFF -DGGML_CUDA_FA_ALL_QUANTS=OFF
cmake --build build --target llama-server test-smallops test-tree test-tree-sampling test-tree-real -j"${JOBS:-6}"
"$nvcc" -O3 -std=c++17 -arch=sm_75 -ccbin="$(command -v "$cxx")" --use_fast_math \
    -Illama.cpp/ggml/src/ggml-cuda -Illama.cpp/src -Illama.cpp/ggml/include tests/test-int4.cu -o build/test-int4
