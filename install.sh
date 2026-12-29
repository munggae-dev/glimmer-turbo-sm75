#!/usr/bin/env bash
# Build in this checkout only. Never reset or clean an existing source tree.
set -euo pipefail
cd "$(dirname "$0")"
. ./versions.env
case "${1:-}" in
  --models-only) exec ./models.sh ;;
  --help|-h) echo 'Usage: ./install.sh [--build-only|--models-only|--prepare-only]'; exit 0 ;;
  ''|--build-only|--prepare-only) ;;
  *) echo 'Run ./install.sh --help' >&2; exit 2 ;;
esac
checkout() {
    local dir=$1 repo=$2 rev=$3
    if [[ ! -e $dir ]]; then
        local tmp
        tmp=$(mktemp -d "./$dir.tmp.XXXXXX")
        git init -q "$tmp"
        git -C "$tmp" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 fetch --depth=1 "$repo" "$rev"
        git -C "$tmp" -c advice.detachedHead=false -c core.autocrlf=false checkout -q FETCH_HEAD
        mv -T "$tmp" "$dir"
    fi
    [[ -d $dir/.git && $(git -C "$dir" rev-parse HEAD) == "$rev" ]] || {
        echo "Unexpected source in $dir. Use a fresh checkout." >&2; exit 1
    }
}
checkout upstream https://github.com/NevermindNilas/glimmer-turbo.git "$TURBO_COMMIT"
sha256sum -c upstream.sha256
checkout llama.cpp "$LLAMA_REPO" "$LLAMA_COMMIT"
apply_patch_file() {
    local f="../$1"
    if ! git -C llama.cpp apply -R --check "$f" 2>/dev/null; then
        git -C llama.cpp apply --check "$f"
        git -C llama.cpp apply --whitespace=nowarn "$f"
    fi
}
digest=$(cat upstream.sha256 patches/sm75.patch | sha256sum | cut -d' ' -f1)
if [[ ! -e llama.cpp/.sm75-port ]]; then
    for patch in glimmer-turbo glimmer-w8-attn glimmer-mask-free-attn glimmer-chat-cache glimmer-multi-slot; do
        apply_patch_file "upstream/patches/$patch.patch"
    done
    apply_patch_file patches/sm75.patch
    printf '%s\n' "$digest" > llama.cpp/.sm75-port
fi
[[ $(cat llama.cpp/.sm75-port) == "$digest" ]] || { echo 'Patch changed. Use a fresh checkout.' >&2; exit 1; }
git -C llama.cpp apply -R --check ../patches/sm75.patch
if [[ ${1:-} == --prepare-only ]]; then exit 0; fi
./build.sh
if [[ ${1:-} != --build-only ]]; then ./models.sh; fi
