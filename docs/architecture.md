# Turing port notes

The build starts with llama.cpp `e922afc6`, applies the five patches from glimmer-turbo `837b16b` in order and then applies [sm75.patch](../patches/sm75.patch). The original DFlash2 tree builder, sampling rules and model template are preserved. GPU code is compiled for SM75 with CUDA Toolkit 12.4. The port has no custom driver or system-level dependency on Ollama.

## Matrix operations

The port decomposes larger warp operations into instructions supported by Turing. Fragment and accumulator order matter, especially when both signs of the packed activations are present. See the [PTX matrix instruction reference](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-instructions-mma).

| Operation | Original tile | Turing implementation |
|---|---|---|
| Packed INT4 weights | m16n8k64 | Four m8n8k32 operations, signed or mixed signed/unsigned |
| INT8 attention scores | m16n8k32 | Four m8n8k16 operations |
| Half precision attention | m16n8k16 | Two m16n8k8 operations, preserving FP16 or FP32 accumulation |

The two optimized attention paths use aligned 16-byte synchronous copies on SM75 and the existing block barriers. The BF16-specialized projection is excluded on this GPU. GGML handles those operations through its normal CUDA implementation. The x86 pause intrinsic uses a narrower header to keep nvcc 12.4 from parsing unrelated AVX-512 declarations.

## Prefill and decoding

The upstream loader checks that all sub-block scales and offsets allow packing. Eligible Q4_K blocks go from 144 bytes to 133 bytes in Q4_U layout, while the original GGUF files remain unchanged. The target and draft together used 113,533,056 packed blocks, saving about 1,191 MiB in weight buffers. Other buffers affect total VRAM.

In v0.1.0, wide operations restored Q4_K integers and scales in GPU scratch space for each matrix. v0.2.0 reads the packed Q4_U fragments directly on SM75. Each block covers 128 output rows and 64 or 128 prompt tokens. The kernel loads the next 256-element group while processing the current one. It splits quantized activations into signed high and unsigned lower nibble planes, then uses FP32 accumulation across groups. Adjacent projections with one input can share its conversion. The scheduler limits this to four matrices and checks for overlapping outputs.

The launcher selects `GLIMMER_PREFILL_MODE=8` for text. `12` uses three planes throughout the tiled path. `mixed` uses two planes for the 6,656-to-19,968 FFN expansion matrices and three on other eligible matrices. These options change activation rounding and can affect answers. Ineligible wide matrices still use Q4_K reconstruction. Narrow operations and tree verification retain the original packed kernels with `BITS=12` by default.

The default 1,536-row batch switches at 65 rows. Smaller supported batches default to 128. With `GLIMMER_PREFILL_MODE=legacy`, the wide path always reconstructs Q4_K. Setting `GLIMMER_PREFILL_MIN=0` turns off the wide path entirely. Single-slot vision uses the legacy policy. With [two vision slots](vision.md), the graph marks wide projections that consume embedded inputs for Q4_K reconstruction.

For the new modes, the server skips context snapshots when a request disables prompt caching. For a cacheable prompt fitting one microbatch and the sliding window, it keeps the end checkpoint and omits the extra split at the user boundary. The server still checks user boundaries and prompt tails. The [paired benchmark](../benchmarks/prefill/README.md) measures both the kernel and the server changes.

## Long text in v0.3.0

W8 allows a block to share a KV load across eight query rows. It does not change the number of bits per weight or the reduction partitioning. The launcher enables it for text, with the existing width conditions for tree verification.

The v0.3.0 tag requires compute capability 7.5 and exactly 72 streaming multiprocessors (SMs) for shared KV tiles. On main, [#3](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/3) lowered the threshold to 68 or more SMs. Both versions require position-based masking, 256–1,536 query rows and at most 4,096 tiles per head. The tiled path uses W8 when enabled with at least 768 tiles and a row count divisible by eight. Other batches can still use the upstream W8 path.

For each eligible prompt batch, each layer expands the two KV heads once into temporary tiles. At 64 cells per tile and 27,648 bytes per expanded tile, scratch for the two heads reaches 108 MiB at 128K and 216 MiB at 256K, plus visibility flags. Persistent KV stays in Q8_0. A warp reduces actual cell positions and compares the extrema with each query group. Negative positions mark gaps. Fully hidden tiles skip the load in the attention loop. Mixed tiles still use per-cell masking. This handles wrapped windows without assuming physical order matches token order.

For cacheable text with at least 16,384 tokens, the server also considers snapshots on existing batch boundaries, separated by at least the larger of 8,192 tokens and one ninth of the request length. Existing spacing and checkpoint limits still apply. This spends host memory on sliding-window state within the current slot. The separate RAM prompt cache stays disabled. Changing the document early, switching prompts or unloading the model can lose most reuse. See the [edit measurements](../benchmarks/long-context/README.md).

## Multiple text slots

The [parallel launcher](parallel.md) uses a unified KV pool. Each four-row group can reference a list of 64-cell blocks. The mask still decides which individual cells are visible. When a group crosses a sequence boundary, the batch uses the union of candidate blocks and keeps the per-row mask. The W8 path requires at most one list. Shared expanded tiles require a compact position mask for a single sequence, with cells of other sequences marked hidden. A verification batch with several trees uses the per-sequence tree mask and block lists.

## Prompt prefix reuse

The launcher enables cross-slot copies on optimized multi-slot text runs. The patch checks for a matching Muse Glimmer and DFlash2 pair with sliding windows, a unified KV pool, and 2–4 slots. Each request must allow caching and both prompts must have zero media chunks, including their histories. A donor must have an exact common prefix long enough to save at least 256 tokens beyond what the receiver has. An already processed boundary cannot be rewound for another request.

The server splits input processing at the agreed boundary, saves the target and draft sequence state in host memory and restores independent cells for each receiver. An identical prompt retains its last token for logits. The server rechecks the donor task ID and input position. If the donor is cancelled or the state is unusable, the receiver can evaluate its prompt independently. A successful copy is independent of later donor cancellation.

In a single slot, optional `GLIMMER_SWA_EARLY=1` checks both live sliding windows for cacheable text shorter than 16,384 tokens. When a prompt extends at least one microbatch beyond the first window, the server can save an extra checkpoint on an existing boundary before that window rolls over. In the 4K test this stored 66.9 MiB at token 1,682. The setting also changes direct reuse for short prompts and can change answers. [Quality and timings](../benchmarks/prefix/README.md)

## Runtime evidence

The server records three useful signals. No token contents are needed to count branches.

- `glimmer_q4u` reports packed tensors, blocks and bytes saved.
- `glimmer_verify` reports verification steps, tree batches, total nodes including roots, steps with sibling nodes, and accepted paths using a non-first child. An alternative edge is not a count of extra tokens saved.
- The CUDA loader reports 53/53 target layers and 6/6 draft layers on the GPU. Some auxiliary buffers remain on the host.

### Checking shared KV tiles

The launcher prints the requested settings before it loads the GPU. Even with `kv_tile=1`, the server checks eligibility for each batch. The standalone `tests/kv.sh` calls the kernels directly, so it checks their output independently of the server's selection.

On Linux with NVIDIA Nsight Systems installed, stop the server and run this from the project root. The [smoke test](../tests/smoke.py) starts its own server, sends a fresh wide prompt and stops it. If your installation leaves raw `.qdstrm` files, put the matching `QdstrmImporter` on your `PATH` first.

```bash
trace=$(mktemp -d)
for tile in 1 0; do
  echo "GLIMMER_KV_TILE=$tile"
  W8=1 GLIMMER_KV_TILE=$tile nsys profile --trace=cuda --cuda-graph-trace=node \
    --sample=none --cpuctxsw=none -o "$trace/kv-$tile" python3 tests/smoke.py
  if [[ ! -f "$trace/kv-$tile.nsys-rep" && -f "$trace/kv-$tile.qdstrm" ]]; then
    QdstrmImporter -i "$trace/kv-$tile.qdstrm" -o "$trace/kv-$tile.nsys-rep"
  fi
  nsys stats --report cuda_gpu_kern_sum --format csv "$trace/kv-$tile.nsys-rep" \
    | grep -E 'smallops_(expand_kv|attn_expanded|attn_maskfree)'
done
```

Look for `smallops_expand_kv` and `smallops_attn_expanded` with tiles on. Neither should appear with tiles off. A trace can also contain `smallops_attn_maskfree` for smaller batches. On a 72-SM TITAN RTX, the smoke test recorded 52 calls to each tiled kernel with tiles on and zero with tiles off. To check the GPU model and SM count, run `SELECT name, smCount FROM TARGET_INFO_GPU` in the SQLite database that `nsys stats` exported under `$trace`.

For timing, repeat the same uncached prompt on fresh servers without profiling. Keep `W8=1` and the checkpoint settings fixed and toggle only `GLIMMER_KV_TILE`. This measures the tile option including its choice of warp count. To measure W8 separately, keep `GLIMMER_KV_TILE=0 GLIMMER_SWA_PERIODIC=0` and compare `W8=0` with `W8=1`.

## Validation scope

The [INT4 test](../tests/test-int4.cu) compares 9,552 outputs from nine shapes at 12- and 16-bit activation precisions with CPU integer dot products. It uses inputs with unit scale. It also checks exact Q4_K byte reconstruction for 1,248 and 3,744 synthetic blocks at inner dimensions 6,656 and 19,968, including all 64 offsets.

Six additional tests check 1,753,472 tiled prefill outputs against CPU integer dot products for 8- and 12-bit activations. The inputs include one through four projections, padded row strides, zero groups and partial final tiles. Exact integer fixtures do not measure model quality on real text.

The upstream test programs compare small attention kernels, random model tree verification, a 10,000-trial sampling experiment on a tiny model and a short run with real weights. The original real-model run found zero top-token differences at 138 accepted and 120 random path positions across 16 rounds. This checks a single prompt. Numerical errors, peak memory, large contexts and sampling quality require separate interpretation. See the [benchmark notes](../benchmarks/README.md).
