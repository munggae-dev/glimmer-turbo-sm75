#!/usr/bin/env bash
# One slot by default. All slots share the context pool.
set -euo pipefail
cd "$(dirname "$0")"
. ./versions.env
models=${MODELS:-models}
runner=build/bin/llama-server
mode=${MODE:-tree}
ctx=${CTX:-8192}
port=${PORT:-18279}
slots=${SLOTS:-1}
vision=${VISION:-0}
case "$vision" in 0|1) ;; *) echo 'VISION must be 0 or 1' >&2; exit 2;; esac
# Keep the original single-slot vision profile. Two slots use the text
# schedule with conservative wide projections for embedded microbatches.
batch=${BATCH:-1536}
if [[ $vision == 1 && $slots == 1 && -z ${BATCH:-} ]]; then batch=512; fi
prefill=128
if [[ $batch == 1536 ]]; then prefill=65; fi
case "$batch" in 512|1024|1536) ;; *) echo "BATCH must be 512, 1024, or 1536" >&2; exit 2;; esac
ram=${CACHE_RAM:-0}
export SPEC_TREE_TOTAL=${SPEC_TREE_TOTAL:-32}
case "$slots" in 1|2|3|4) ;; *) echo 'SLOTS must be 1, 2, 3 or 4' >&2; exit 2;; esac
for key in GLIMMER_SLOT_PROTECT GLIMMER_REPRO GLIMMER_BYIELD GLIMMER_SPLIT_PREFILL GLIMMER_GRAPH_BUCKETS GLIMMER_GRAPH_TRACE GLIMMER_TREE_TRACE \
           GLIMMER_DEVICE_COPY GLIMMER_MEDIA_PREFIX GLIMMER_SLOT_TRACE; do
    case "${!key:-0}" in 0|1) ;; *) echo "$key must be 0 or 1" >&2; exit 2;; esac
done
export GLIMMER_TREE_POLICY=${GLIMMER_TREE_POLICY:-static}
case "$GLIMMER_TREE_POLICY" in
    static) ;;
    adaptive)
        if [[ $mode != tree || ${NODES:-16} != 16 || ${GLIMMER_REPRO:-0} == 1 ]]; then
            echo 'Adaptive tree requires MODE=tree NODES=16 GLIMMER_REPRO=0' >&2
            exit 2
        fi ;;
    *) echo 'GLIMMER_TREE_POLICY must be static or adaptive' >&2; exit 2 ;;
esac
if [[ ${GLIMMER_REPRO:-0} == 1 ]]; then
    if [[ $ram != 0 || ${GLIMMER_VISION_CACHE_MIB:-0} != 0 ]]; then
        echo 'GLIMMER_REPRO requires both host caches off' >&2; exit 2
    fi
    export GLIMMER_PREFIX_COPY=0 GLIMMER_SWA_EARLY=0 GLIMMER_BYIELD=0 GLIMMER_SLOT_PROTECT=0
fi
case "$SPEC_TREE_TOTAL" in 8|16|24|32|40|48|56|64) ;; *) echo 'SPEC_TREE_TOTAL must be a multiple of 8 from 8 to 64' >&2; exit 2;; esac
if [[ ! $ram =~ ^(0|[1-9][0-9]{0,3})$ ]] || (( ram > 8192 )); then
    echo 'CACHE_RAM must be 0..8192 MiB' >&2; exit 2
fi
if [[ $mode == stock && ($slots != 1 || $ram != 0) ]]; then
    echo 'Stock requires SLOTS=1 and CACHE_RAM=0' >&2; exit 2
fi
if [[ $vision == 1 && ($slots -gt 2 || $ram != 0) ]]; then
    echo 'Vision requires SLOTS=1 or 2 and CACHE_RAM=0' >&2; exit 2
fi
export GLIMMER_VISION_CACHE_MIB=${GLIMMER_VISION_CACHE_MIB:-0}
if [[ ! $GLIMMER_VISION_CACHE_MIB =~ ^(0|[1-9][0-9]{0,2})$ ]] || (( GLIMMER_VISION_CACHE_MIB > 256 )); then
    echo 'GLIMMER_VISION_CACHE_MIB must be 0..256 per slot' >&2; exit 2
fi
if [[ $GLIMMER_VISION_CACHE_MIB != 0 && ($vision != 1 || $mode == stock) ]]; then
    echo 'The image cache requires VISION=1 on the patched server' >&2; exit 2
fi
parallel=(-np "$slots")
if [[ ${GLIMMER_REPRO:-0} == 1 && $slots != 1 ]]; then
    # Shared KV positions varied with submission order, even without co-batching.
    parallel+=(--no-kv-unified)
elif (( slots > 1 )); then
    parallel+=(-kvu)
fi
if (( ram > 0 )); then
    parallel+=(--cache-ram "$ram" --cache-idle-slots)
    export GLIMMER_CHAT_CACHE=${GLIMMER_CHAT_CACHE:-1}
else
    parallel+=(--cache-ram 0 --no-cache-idle-slots)
    export GLIMMER_CHAT_CACHE=0
fi
case "$GLIMMER_CHAT_CACHE" in 0|1) ;; *) echo 'GLIMMER_CHAT_CACHE must be 0 or 1' >&2; exit 2;; esac
echo "SM75 slots=$slots tree_total=$SPEC_TREE_TOTAL cache_ram_mib=$ram chat_cache=$GLIMMER_CHAT_CACHE"
nodes=${NODES:-16}
export SPEC_TREE_N=0
export SPEC_TREE_SFX=${SFX:-1}
export SPEC_TREE_GROW=${GROW:-0.01,0.5,0.8,0.1}
export GLIMMER_MASK_FREE=${MASK_FREE:-1}
export GGML_CUDA_U4_BITS=${BITS:-12}
export LLAMA_Q4U=1
case "$GGML_CUDA_U4_BITS" in 12|16) ;; *) echo "BITS must be 12 or 16" >&2; exit 2;; esac
export GLIMMER_PREFILL_MIN=${GLIMMER_PREFILL_MIN:-$prefill}
# Select the tiled path for eligible text batches.
prompt_mode=${GLIMMER_PREFILL_MODE:-8}
if [[ $mode == stock || ($vision == 1 && $slots == 1) || $GLIMMER_PREFILL_MIN == 0 ]]; then
    prompt_mode=legacy
fi
case "$prompt_mode" in
    8|12|mixed|legacy) ;;
    *) echo "GLIMMER_PREFILL_MODE must be 8, 12, mixed or legacy" >&2; exit 2 ;;
esac
export GLIMMER_PREFILL_MODE="$prompt_mode"
# Keep single-slot vision and stock defaults unchanged. W8=0 restores the previous
# text schedule. Optional controls allow individual A/B tests.
text_opt=1
if [[ $prompt_mode == legacy ]]; then text_opt=0; fi
export GLIMMER_ATTN_W8=${W8:-$text_opt}
if [[ $GLIMMER_ATTN_W8 == 0 ]]; then text_opt=0; fi
export GLIMMER_KV_TILE=${GLIMMER_KV_TILE:-$text_opt}
export GLIMMER_SWA_PERIODIC=${GLIMMER_SWA_PERIODIC:-$text_opt}
# Keep the original one-slot policy unless explicitly requested. The server
# also checks the model pair, private sequence state and per-request caching.
export GLIMMER_SWA_EARLY=${GLIMMER_SWA_EARLY:-0}
export GLIMMER_PREFIX_COPY=${GLIMMER_PREFIX_COPY:-$text_opt}
case "$GLIMMER_SWA_EARLY" in 0|1) ;; *) echo 'GLIMMER_SWA_EARLY must be 0 or 1' >&2; exit 2;; esac
case "$GLIMMER_PREFIX_COPY" in 0|1) ;; *) echo 'GLIMMER_PREFIX_COPY must be 0 or 1' >&2; exit 2;; esac
if [[ $slots != 1 || $prompt_mode == legacy ]]; then GLIMMER_SWA_EARLY=0; fi
if [[ $slots == 1 || $prompt_mode == legacy ]]; then GLIMMER_PREFIX_COPY=0; fi
# v0.7 session controls are opt-in and apply only to the patched server.
export GLIMMER_SESSION_MIB=${GLIMMER_SESSION_MIB:-0}
export GLIMMER_WARM_MIB=${GLIMMER_WARM_MIB:-256}
if [[ ! $GLIMMER_SESSION_MIB =~ ^(0|[1-9][0-9]{0,3})$ ]] || (( GLIMMER_SESSION_MIB > 8192 )); then
    echo 'GLIMMER_SESSION_MIB must be 0..8192' >&2; exit 2
fi
if [[ ! $GLIMMER_WARM_MIB =~ ^[1-9][0-9]{0,3}$ ]] || (( GLIMMER_WARM_MIB > 2048 )); then
    echo 'GLIMMER_WARM_MIB must be 1..2048' >&2; exit 2
fi
if [[ ${GLIMMER_DEVICE_COPY:-0} == 1 || ${GLIMMER_MEDIA_PREFIX:-0} == 1 ]]; then
    if [[ $GLIMMER_PREFIX_COPY != 1 || $slots == 1 ]]; then
        echo 'Device and media prefix copy require multi-slot prefix copying' >&2; exit 2
    fi
    if [[ ${GLIMMER_MEDIA_PREFIX:-0} == 1 && $vision != 1 ]]; then
        echo 'GLIMMER_MEDIA_PREFIX requires VISION=1' >&2; exit 2
    fi
fi
if [[ $GLIMMER_SESSION_MIB != 0 || -n ${GLIMMER_WARM_DIR:-} ]]; then
    if [[ $mode == stock || ${GLIMMER_REPRO:-0} == 1 ]]; then
        echo 'Session reuse requires the patched server with GLIMMER_REPRO=0' >&2; exit 2
    fi
fi
if [[ -n ${GLIMMER_WARM_DIR:-} ]]; then
    if [[ $GLIMMER_WARM_DIR != /* || ! -d $GLIMMER_WARM_DIR || -L $GLIMMER_WARM_DIR ||
          ! -O $GLIMMER_WARM_DIR || $(stat -c '%a' -- "$GLIMMER_WARM_DIR") != 700 ]]; then
        echo 'GLIMMER_WARM_DIR must be a private absolute directory (mode 0700)' >&2; exit 2
    fi
    warm_id=$(
        { sha256sum versions.env patches/sm75.patch llama.cpp/models/templates/muse-glimmer-1.5.jinja
          printf '%s\n' "$ctx" "$slots" "$batch" "$vision" "$GGML_CUDA_U4_BITS" "$prompt_mode" "$GLIMMER_ATTN_W8" "$GLIMMER_KV_TILE" "${GLIMMER_SPLIT_PREFILL:-0}"
        } | sha256sum | cut -d' ' -f1)
    export GLIMMER_WARM_BUILD="$warm_id"
fi
echo "SM75 prefix_copy=$GLIMMER_PREFIX_COPY swa_early=$GLIMMER_SWA_EARLY"
echo "SM75 kv_tile=$GLIMMER_KV_TILE swa_periodic=$GLIMMER_SWA_PERIODIC"
echo "SM75 prefill_mode=$prompt_mode prefill_min=$GLIMMER_PREFILL_MIN batch=$batch"
case "$mode" in
 tree) case "$nodes" in 8|16|24|32) export SPEC_TREE_N="$nodes";; *) echo 'NODES must be 8, 16, 24, or 32' >&2; exit 2;; esac ;;
 chain) ;;
 stock)
    : "${BASELINE_BIN:?Set BASELINE_BIN to your unmodified llama-server binary}"
    runner=$BASELINE_BIN
    ;;
 *) echo 'MODE must be tree, chain, or stock' >&2; exit 2;;
esac
# A v0.1.0 binary ignores the new mode variable and would report misleading timings.
if [[ $mode != stock && -f llama.cpp/.sm75-port ]]; then
    digest=$(cat upstream.sha256 patches/sm75.patch | sha256sum | cut -d' ' -f1)
    if [[ $(cat llama.cpp/.sm75-port) != "$digest" ]]; then
        echo 'Patch version mismatch. Build in a fresh directory as described in README.md.' >&2
        exit 1
    fi
fi
mm=(--no-mmproj)
if [[ $vision == 1 ]]; then
    [[ -r "$models/$VISION_FILE" ]] || { echo 'Run VISION=1 ./models.sh first' >&2; exit 1; }
    mm=(--mmproj "$models/$VISION_FILE")
fi
[[ -x $runner && -r $models/$TARGET && -r $models/$DRAFT ]] || { echo 'Missing server or weights' >&2; exit 1; }
current_date=${CHAT_DATE:-$(date +%F)}
printf 'profile=%s nodes=%s ctx=%s W8=%s bits=%s grow=%s\n' "$mode" "$SPEC_TREE_N" "$ctx" "$GLIMMER_ATTN_W8" "$GGML_CUDA_U4_BITS" "$SPEC_TREE_GROW"
exec "$runner" --offline --no-ui --host 127.0.0.1 --port "$port" --alias muse-glimmer-1.5-30b \
 -m "$models/$TARGET" -md "$models/$DRAFT" --device CUDA0 --spec-draft-device CUDA0 -ngl 999 -ngld 999 \
 --spec-type draft-dflash2 --spec-draft-n-max 15 "${parallel[@]}" -fa on -c "$ctx" -ctk q8_0 -ctv q8_0 \
 --fit off -t "${THREADS:-6}" -b "$batch" -ub "$batch" --load-mode mmap \
 --jinja --chat-template-file llama.cpp/models/templates/muse-glimmer-1.5.jinja \
 --chat-template-kwargs "{\"current_date\":\"$current_date\",\"reasoning_effort\":\"low\"}" \
 --temp 0 --top-k 64 --top-p 0.95 --min-p 0 --seed 42 -lv 4 "${mm[@]}"
