# Changelog

## v0.7.0 · 2027-01-02 · Experimental

[Session guide](docs/sessions.md) · [한국어 안내](docs/sessions.ko.md) · [Roadmap](docs/roadmap.md)

- Restore an explicitly registered system and tool prefix after a server restart on Linux. Reject stale, mismatched and damaged snapshots.
- Keep bounded in-process snapshots for long chats and validate target and draft positions before reuse.
- Copy eligible text prefixes between private GPU cells with a host fallback. In two-slot vision, optionally stop sharing at the first image in either input.
- Compare stock Glimmer with Turbo on two simultaneous text streams. See the [1× replays](benchmarks/demo/README.md) and [paired measurements](benchmarks/two-slot/README.md).
- Add automatic assignment diagnostics, restart and eviction checks, and long-context image tests. All new runtime features default to off.

## v0.6.3 · 2027-01-01 · Experimental

This release includes the v0.6.1 and v0.6.2 development milestones. All new controls are opt-in. [Option guide](docs/experiments.md) · [한국어 안내](docs/experiments.ko.md) · [Development measurements](benchmarks/experiments/README.md) · [Follow-up comparison](benchmarks/experiments/comparison.md)

- Add an optional per-request [DFlash2 tree budget](docs/experiments.md) that compares 8- and 16-node verification costs for greedy text. Keep separate solo and shared estimates. The default is unchanged.

### v0.6.2 · Included in v0.6.3

- Add [opt-in split prefill and CUDA graph buckets](docs/experiments.md) for SM75. Test packed projections at partial tile boundaries.

### v0.6.1 · Included in v0.6.3

- Add [opt-in scheduling controls](docs/experiments.md) for long-history protection, short prompt latency and repeatability.

## v0.6.0 · 2027-01-01 · Experimental

- Serve [two vision slots](docs/vision.md) in one Glimmer process with DFlash2. Keep single-slot vision and text-only launch defaults.
- Keep tiled text prefill and text-only prefix copying available with the projector loaded. Use the Q4_K path for wide embedded projections.
- Add an optional per-slot image embedding cache bounded in host memory. The default is off.
- [TITAN RTX checks](benchmarks/vision/README.md) cover mixed requests, cancellation, slot reuse, accuracy and fixed-length text timing. Automatic slot assignment can change generated text.

## v0.5.0 · 2026-12-30 · Experimental

- Reuse exact input prefixes between overlapping text requests. The Linux launcher enables this on 2–4 optimized text slots. Set `GLIMMER_PREFIX_COPY=0` to disable it. One slot, an 8,192-token context and zero host prompt cache remain the defaults.
- **Best measured batch time reduction of 67.3%** versus v0.4.0 on a TITAN RTX. Four simultaneous 8,192-token prompts shared the first 7,675 tokens (25.526 → 8.335 s, one trial). Four different 4K documents took 1.6% less time on average. Four-slot throughput with caching disabled fell 4.0% in a separate fixed-output test. [Measurements and limits](benchmarks/prefix/README.md)
- Add optional single-slot reuse with `GLIMMER_SWA_EARLY=1`. The default matched v0.4.0 on all 226 final answers, tool calls and stop reasons. Opting in reduced the score from 214 to 211. Use a fresh build directory with the same model files.

- Include [Joemxes's Windows build tooling (#4)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4) and two MSVC test portability fixes. On the v0.4.0 codebase, the contributor ran five GPU tests and a minimal server request on Windows 11, MSVC 14.44, CUDA 13.5 and an RTX 2080 Ti 22 GB. Windows support remains experimental. The v0.5.0 measurements are Linux-only. [Windows build instructions](README.md#windows-experimental)

## v0.4.0 · 2026-12-29 · Experimental

- Add optional [concurrent text slots](docs/parallel.md) using shared KV, per-sequence masks and DFlash2 trees. Set `SLOTS=2`, `3` or `4`. The default remains one slot. All requests share one context pool.
- Add an optional host prompt cache for switching between chats. `CACHE_RAM` defaults to zero. Keep the existing periodic checkpoints for edits within a slot.
- Pin [glimmer-turbo 837b16b](https://github.com/NevermindNilas/glimmer-turbo/commit/837b16bef0c6a4541b36d0df2976450c5dc6f7fd). Keep the same llama.cpp and model revisions and the port's prefill path. Build in a fresh directory.
- Tune 12-bit verification and draft batches on SM75. Add concurrent recall, per-sequence block and SwiGLU output checks.
- Add [matched throughput measurements](benchmarks/parallel/README.md). On a TITAN RTX, four clients reached 270.81 aggregate output tok/s. Single-client latency increased under load. Keep one slot for reproducibility.
- Enable shared KV tiles for eligible prompt batches on SM 7.5 GPUs with at least 68 SMs. The v0.3.0 tag requires exactly 72. [GarminChen (#3)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/3) tested a 22 GB RTX 2080 Ti on Linux. With tiles enabled, the initial request took 21.5 s instead of 23.4 s at 32K and 110.9 s instead of 119.5 s at 128K. The TITAN RTX path is unchanged.
- Document [how to check which KV kernels ran](docs/architecture.md#checking-shared-kv-tiles). Thanks to [Joemxes (#1)](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/1) for the Windows build and recall tests and [DUdotHack (#2)](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/2#issuecomment-8170097985) for comparing v0.2.0 and v0.3.0 on the Tesla T40.

## v0.3.0 · 2026-12-29 · Experimental

- Enable W8 attention for eligible text batches. On 72-SM Turing devices, unpack each KV tile once per layer and prompt batch and skip fully hidden tiles. Preserve the existing reduction partitioning and the persistent Q8 cache.
- Save periodic sliding-window checkpoints during long cacheable prompts. This uses additional host RAM and helps same-slot edits. No cross-session prompt store is enabled.
- Add an [edit regression test and paired measurements](benchmarks/long-context/README.md). Three 128K coding outputs were identical across configurations. Total time fell 13.7% on one TITAN RTX.
- Build in a fresh directory with the existing weights. Use `W8=0 ./run.sh` to select the previous text defaults. Upstream pins, model hashes, draft policy and default context size are unchanged.

## v0.2.0 · 2026-12-25 · Experimental

- Process eligible SM75 prompt matrices directly from packed Q4_U weights and share an activation conversion across up to four projections. Text prefill defaults to 8-bit activations. Decode keeps its existing 12-bit default.
- Add `GLIMMER_PREFILL_MODE=8|12|mixed|legacy`. Preserve the legacy path for vision and allow the previous checkpoint behavior to be selected explicitly.
- Skip snapshots when the request disables prompt reuse. Keep an end checkpoint for short cacheable conversations without a second split at the user message.
- Add multi-projection CUDA tests, cache checks, paired timings for 226 tasks and a [prefill replay guide](benchmarks/prefill/README.md). On one TITAN RTX, four tasks switched to pass and two to fail.
- Keep the v0.1.0 upstream revisions and model hashes. Install in a new directory when upgrading and reuse existing weights via `MODELS`.

## v0.1.0 · 2026-12-23 · Experimental

- Added a Linux SM75 patch on top of glimmer-turbo 37769c2 and llama.cpp e922afc6.
- Ported the INT4, INT8 and FP16 matrix operations, replaced asynchronous copies on Turing and selected the general CUDA path for BF16 projections.
- Added GPU Q4_K reconstruction for wide prompt batches and tree verification counters.
- Included a source installer, SHA-256 verification of model files, loopback launcher, GPU tests and reproducible performance and quality fixtures.
- Validated on one TITAN RTX 24 GiB, with 8K context and a single slot. Vision coverage is limited to synthetic images.
