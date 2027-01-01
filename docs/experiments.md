# Glimmer Turbo v0.6.3 option guide

[한국어](experiments.ko.md) · [Install](../README.md#linux) · [Two-slot vision](vision.md) · [Measured results](../benchmarks/experiments/comparison.md)

**Start with the defaults.** If resuming a conversation takes too long, try `GLIMMER_SLOT_PROTECT`. If a short question waits behind a long document, try `GLIMMER_BYIELD`. Test one change at a time. Vision works with both switches off.

## Choose an option

These are startup settings for the Linux [launcher](../run.sh). A plain `./run.sh` starts one text slot with `CTX=8192 MODE=tree NODES=16`. Boolean switches accept `0` or `1`. The tree policy takes a name and the image cache takes an integer.

| Goal | Setting to try | Default | Trade-off or condition |
|---|---|---|---|
| Resume a long chat after an unrelated request | `GLIMMER_SLOT_PROTECT=1` | `0` | Needs automatic assignment and a spare idle slot. The side request may take longer. |
| Start answering a short question while reading a long prompt | `GLIMMER_BYIELD=1` | `0` | Two independent text jobs must overlap. The long job may finish later. |
| Ask about the same picture repeatedly | `GLIMMER_VISION_CACHE_MIB=64` | `0` | Host RAM per slot. A hit needs the same slot. |
| Investigate differences caused by arrival order | `GLIMMER_REPRO=1` | `0` | Reduces context per slot and can reduce throughput. Test separately. |
| Try shorter prompt processing at specific batch sizes | `GLIMMER_SPLIT_PREFILL=1` | `0` | Only some 8-bit text projections qualify. |
| Reuse CUDA graphs as verification widths alternate | `GLIMMER_GRAPH_BUCKETS=1` | `0` | Retaining more graph instances can cost GPU memory. |
| Adjust DFlash2 verification work per request | `GLIMMER_TREE_POLICY=adaptive` | `static` | Requires `MODE=tree NODES=16`. Output may change. |

## Start, compare and revert

Once you have a patched v0.6.3 build, restart the server to change settings. Assignments before a command apply only to that process. Also check any exported variables or service configuration. The request field `reasoning_effort` controls model reasoning. Set the options below in the server environment.

### 1. Two vision slots as a baseline

Use `VISION=1 ./install.sh` for a new installation. If v0.6.3 is already built, run `VISION=1 ./models.sh` to prepare the matching projector. If reusing a model directory, supply the same `MODELS` path at installation and launch.

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh
```

Both histories, their outputs and verification space **share** the 256K pool. Vision supports one or two slots with `CACHE_RAM=0`. Text supports one to four. If memory is tight, try `BATCH=1024` or `512` and reduce `CTX` if necessary.

Check readiness and the effective configuration in a second terminal.

```bash
curl -fsS http://127.0.0.1:18279/health
curl -fsS http://127.0.0.1:18279/props | python3 -c 'import json, sys; p=json.load(sys.stdin); print(p["total_slots"], p["modalities"]["vision"], p["default_generation_settings"]["n_ctx"])'
```

The second command should print `2 True 262144`. For clients such as OpenClaw, declare text and image inputs and check that the original image reaches the model. Two active slots can still encode their images sequentially.

### 2. Long conversations and short interruptions

Stop the baseline server, then start this configuration. To isolate an effect, enable only one switch first. For a text-only server, use `VISION=0`.

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 \
  GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 ./run.sh
```

**Slot protection** changes the choice of idle slot. Suppose automatic assignment would replace a history of at least 2,048 tokens. The new request must be at most 2,048 tokens, no more than half the history, and share at most a quarter of that history. A continuation reaching the recorded user boundary keeps its original choice. The scheduler redirects an unrelated request only if another idle slot holds fewer than 2,048 tokens. An explicit `id_slot` takes priority. A later request may still evict that history.

**Bounded yielding** changes compute order after both jobs are active. A long text prompt with at least one batch left can give way once to a new prompt of at most half a batch. With `BATCH=1536` those limits are 1,536 remaining and 768 incoming tokens. The short job gets its input turn and up to six generation steps. A speculative step may produce multiple tokens. Three or more active requests, media, prefix handoffs and preemption recovery use normal scheduling.

### 3. Repeated images

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 GLIMMER_VISION_CACHE_MIB=64 ./run.sh
```

Use a single still image and `cache_prompt=true`. The same slot can reuse encoder output for that image. Several media chunks, a disabled prompt cache or an oversized entry bypass this cache. A hit skips the image encoder. The target and draft models still evaluate the image rows.

The allowed range is 0–256 MiB per slot. The example allows up to 128 MiB of embedding data in **host RAM** across two slots, plus overhead. `CACHE_RAM` controls a separate prompt cache. A slot can serve several conversations. Leave image caching at `0` for sensitive inputs. [Cache lifetime and eligibility](vision.md#optional-image-cache)

### 4. Reproduce the measured option combination

These are the [six options tested together](../benchmarks/experiments/comparison.md). Repeatability mode is excluded. For everyday use, enable only the features you need.

```bash
VISION=1 SLOTS=2 CTX=262144 BATCH=1536 CACHE_RAM=0 SPEC_TREE_TOTAL=32 \
  MODE=tree NODES=16 GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 \
  GLIMMER_VISION_CACHE_MIB=64 GLIMMER_SPLIT_PREFILL=1 \
  GLIMMER_GRAPH_BUCKETS=1 GLIMMER_TREE_POLICY=adaptive ./run.sh
```

Measured on one TITAN RTX. These results combine six changes. Test each switch separately to isolate its effect.

| Metric | Two-slot vision baseline | Six options |
|---|---:|---:|
| Return to long chat | 3.03 s | 0.29 s |
| Intervening side request | 0.41 s | 0.61 s |
| First visible answer for a short question during long prefill | 4.35 s | 1.78 s |
| Median completion of a repeated pair of business cards | 5.56 s | 3.91 s |
| Aggregate throughput for paired 512-token inputs | 155.49 tok/s | 150.81 tok/s |
| Sequential quality | 212/226 | 212/226 |

**To revert**, stop the server and repeat step 1 in a shell without extra settings. For a managed service, clear the corresponding configuration and restart it. To return to the original single text slot, run `./run.sh` alone.

## Repeatability checks

```bash
SLOTS=2 CTX=262144 GLIMMER_REPRO=1 GLIMMER_TREE_POLICY=static \
  CACHE_RAM=0 GLIMMER_VISION_CACHE_MIB=0 ./run.sh
```

Use temperature zero and the same seed, inputs, weights and driver. This mode helps investigate whether a peer changing the shape of a computation changes the output. Both slots stay active, but independent requests take turns at batch boundaries. In this two-slot configuration KV is partitioned equally, each slot has **131,072 tokens**, and DFlash2 uses linear drafts. Adjust the client's input and output limits to fit.

- The launcher sets `GLIMMER_PREFIX_COPY`, `GLIMMER_SWA_EARLY`, `GLIMMER_SLOT_PROTECT` and `GLIMMER_BYIELD` to zero. The server also disables prompt reuse for completions.
- The launcher rejects `GLIMMER_TREE_POLICY=adaptive` and either nonzero host cache in this mode. Results can still vary across GPUs and drivers.

## Split prefill and CUDA graph reuse

- **Split prefill** applies to eligible 8-bit text projections with more than 512 input rows and a remainder of 1–64 when divided by 128. For example, 1,025 rows qualify while 1,024 and 1,473 do not. One quantized buffer feeds the 16-warp kernel for full tiles and the eight-warp kernel for the tail. The 12-bit and image embedding paths stay unchanged.
- **Graph buckets** use the first packed projection near the start of an SM75 graph to keep separate keys for 8, 16, 24 and 32 rows. The common 16- and 32-row cases can capture immediately. Other detected narrow widths must repeat first. Existing graph compatibility checks and eviction rules still apply. Compare capture counts, memory usage and request time together.

## Per-request verification budget

```bash
SLOTS=2 CTX=262144 MODE=tree NODES=16 GLIMMER_TREE_POLICY=adaptive ./run.sh
```

The default `static` policy retains the configured ceiling and existing context- and probability-based growth rules. `adaptive` picks a **verification cap** of 8 or 16 nodes per request. The draft model still proposes up to 15 tokens. `SPEC_TREE_TOTAL` sets a separate budget shared across concurrent trees.

- For greedy text generation, the controller measures solo and shared work separately. It skips mixed prefill, media, sampling, steps without room for a full draft and steps where the slot's tree allowance is below 16.
- It starts at 16 nodes for 16 rounds. If more than four tokens are committed per round on average, it stays there for another 16 rounds. Otherwise it samples the alternate cap for four rounds. It divides elapsed time by committed tokens, switches only if cost falls by more than 8%, then holds the choice for 32 rounds.
- Completion, cancellation and slot reuse reset the history. Different widths can affect rounding and generated text. Check total time even if the draft count falls.

## Logs and checks

Set only the trace flags you need to `1` before starting the server. They default to off. Detailed logging can affect timings, so match the logging settings on both sides of a comparison.

| Feature | Log marker | Interpretation |
|---|---|---|
| Slot protection | `glimmer_protect kept=` | Another idle slot was chosen. Check explicit IDs and spare slots if absent. |
| Yielding | `glimmer_schedule repro=0 byield=1`, `glimmer_byield peer=` | The first indicates configuration, the second an actual yield. |
| Image cache | `glimmer_image_cache store`, `glimmer_image_cache hit` | Distinguish insertion from reuse. |
| Repeatability | `glimmer_schedule repro=1 byield=0` | Also check the per-slot `n_ctx` in `/props`. |
| `GLIMMER_TRACE_PREFILL=1` | `glimmer_sm75 split_prefill=128+64` | First dispatch of the split path. |
| `GLIMMER_GRAPH_TRACE=1` | `glimmer_graph rows=` | Compare `action=direct`, `capture` and `replay`. |
| `GLIMMER_TREE_TRACE=1` | `glimmer_step cap=` | Per-step cap, actual nodes, committed tokens and elapsed time. The `glimmer_budget` summary reports `switches`. |

The following tests use both slots. Start a dedicated, idle two-slot server first, then choose a test in another terminal. If you change the default port of 18279, pass the same `PORT` to the test. Start fresh for each configuration and replay the same input.

| Command | What to compare |
|---|---|
| `python3 tests/experiments.py protect` | `utility` and `return` times and `cached` on return |
| `python3 tests/experiments.py yield` | `short.visible` and `long.seconds` with the long request on each slot |
| `python3 tests/experiments.py repro` | `output_hash` for each input across four runs |
| `python3 tests/experiments.py tile` | `prompt_ms` and output hashes near tile boundaries |
| `python3 tests/experiments.py graph` | Solo and paired timings alongside graph traces |
| `python3 tests/experiments.py draft` | Time and hashes for 512- and 4,096-token prompts with 384-token outputs. Run `static` and `adaptive` separately. |
| `python3 tests/vision.py --extended` | Mixed inputs, cancellation and slot reuse on a fresh baseline vision server. Deliberately disconnects one stream. |

For a GPU-free check of launcher settings, run `python3 tests/check_profiles.py`.
