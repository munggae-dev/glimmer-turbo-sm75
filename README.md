# glimmer-turbo-sm75

[한국어](README.ko.md) · [Decode speed by test case](#decode-speed-by-test-case) · [Benchmarks](benchmarks/README.md) · [CUDA changes](docs/architecture.md) · [Changelog](CHANGELOG.md) · [v0.7.0 scope](docs/roadmap.md)

### One slot · Pure decode speed

[![One slot, 512 generated tokens per engine. Stock Glimmer decoded at 33.97 tok/s and Turbo v0.7.0 at 87.48 tok/s.](benchmarks/demo/decode-en.gif)](benchmarks/demo/decode-en.md)

Stock Glimmer took **15.04 s** to decode and Turbo v0.7.0 took **5.84 s**. Including prompt processing, the requests took 15.35 s and 5.97 s respectively.

Each engine generated 512 tokens from the same prompt three times. The 1× replay starts at the first token of the [run with the median decode rate](benchmarks/demo/decode-en.md).

### Two slots · Two stories in parallel

[![Two concurrent English stories. Stock Glimmer generated 45.84 tok/s combined and Turbo v0.7.0 generated 134.09 tok/s.](benchmarks/demo/pair-en.gif)](benchmarks/demo/pair-en.md)

Stock Glimmer finished both stories in **17.37 s** and Turbo v0.7.0 in **5.91 s**, measured from the first request.

The top rate includes prefill and reasoning across both requests. Each story shows its own decode rate. Output lengths varied between engines. [Full stories](benchmarks/demo/pair-en.md) · [Two-slot benchmark](benchmarks/two-slot/README.md)

Run **Muse Glimmer 1.5 30B INT4 with DFlash2 on a single NVIDIA TITAN RTX**. This is an unofficial port of [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo) for Turing (SM 7.5). It builds a local OpenAI-compatible llama.cpp server. Linux is the maintainer-tested platform; `main` also includes [experimental, community-tested native Windows build support](#windows-experimental).

**v0.7.0 prerelease · Long contexts and sessions.** Warm start, a bounded in-memory session cache, on-device KV copies and reuse of text before images are opt-in. [Setup and tests](docs/sessions.md) · [Scope](docs/roadmap.md)

Both clips use one TITAN RTX, running one engine at a time with prompt reuse off. [Equal-length two-slot run](benchmarks/demo/pair-fixed-en.gif) · [Session reuse](benchmarks/sessions/README.md)

**v0.6.3 · Protect long chats and tune concurrent requests.** The new controls are opt-in. See the [option guide](docs/experiments.md) for launch commands, conflicts, logs and rollback. [Stock Glimmer vs v0.5.0 vs v0.6.3](benchmarks/experiments/comparison.md) · [Individual experiments](benchmarks/experiments/README.md)

Try `GLIMMER_SLOT_PROTECT=1` if returning to a long conversation is slow, or `GLIMMER_BYIELD=1` if short questions wait behind a long prompt. Two-slot vision works with both off.

**v0.6.0 · Two concurrent vision slots on Turing.** Build with `VISION=1 ./install.sh`, then run `VISION=1 SLOTS=2 CTX=262144 ./run.sh`. Text-only requests can still share a prompt prefix while the image projector is loaded. [Setup](docs/vision.md) · [TITAN RTX results and limits](benchmarks/vision/README.md)

**v0.5.0 · Reuse a shared prompt prefix across concurrent requests.** The largest measured reduction was **67.3% in time to finish four requests** (25.526 → 8.335 s versus v0.4.0). This was one run on a Linux TITAN RTX with four simultaneous requests, each sharing the first **7,675 of 8,192 input tokens**. Four different 4K documents took only 1.6% less time on average. A single request cannot use this feature.

The default is still one slot. With 2–4 optimized text slots, `run.sh` enables prefix copying when prompts match from the start and the first request is still processing its input. Set `GLIMMER_PREFIX_COPY=0` to opt out. Single-slot early reuse is a separate experiment, off by default. [Measured cases and limitations](benchmarks/prefix/README.md) · [Configuration](docs/parallel.md)

**v0.4.0 · Concurrent text requests**

[Concurrent request measurements](benchmarks/parallel/README.md) on one TITAN RTX reached **141.8, 212.5, 238.7 and 270.8 aggregate output tokens/s** with one through four slots. This includes the prompt time for 36 fixed-length coding requests per setting. Per-client generation slowed as concurrency rose. Concurrent batching changed some answers in a separate quality test.

**v0.3.0 long-context benchmark**

Three 131,072-token coding requests took **452.9 s combined**, down from 525.0 s with v0.2.0 settings. Pooled prefill rose from **1,008 to 1,226 tokens/s**. All three answers matched byte for byte, including a React build failure. One run per task on a Linux TITAN RTX 24 GiB. [Measurements, limitations and edit test](benchmarks/long-context/README.md)

## Decode speed by test case

Each engine ran 226 tasks on one TITAN RTX, one request at a time. The Turbo v0.7.0 development build decoded at **198.94 tok/s** overall and **194.89 tok/s** on the 217 tasks excluding SQL and JavaScript. The 120 Korean multiple-choice, proofreading and advanced questions together reached **199.52 tok/s**.

| Test case | Tasks | Stock Glimmer (tok/s) | Turbo v0.7.0 (tok/s) | Turbo draft acceptance |
|---|---:|---:|---:|---:|
| SQL | 4 | 121.39 | 284.22 | 58.18% |
| Data transformation | 4 | 133.52 | 281.72 | 58.06% |
| JSON schema | 4 | 126.21 | 277.51 | 57.02% |
| JavaScript | 5 | 110.07 | 263.09 | 53.82% |
| Multi-step tool use | 3 | 104.04 | 242.10 | 49.79% |
| Korean multiple choice | 80 | 104.56 | 232.40 | 46.58% |
| Tool selection | 6 | 94.51 | 229.45 | 46.21% |
| GSM8K math | 24 | 100.35 | 219.83 | 43.79% |
| Tool calls | 4 | 88.03 | 204.21 | 40.45% |
| Advanced Korean | 16 | 76.37 | 201.93 | 39.59% |
| Position tracking | 12 | 85.15 | 201.12 | 39.51% |
| Ordering | 12 | 89.99 | 198.32 | 38.83% |
| Long-context retrieval | 4 | 91.69 | 189.52 | 39.09% |
| Korean proofreading | 24 | 61.86 | 152.59 | 28.49% |
| Philosophy | 8 | 57.53 | 134.23 | 24.08% |
| History | 8 | 54.11 | 132.66 | 23.76% |
| Economics | 8 | 55.04 | 126.17 | 22.28% |
| **Overall** | **226** | **85.01** | **198.94** | **39.03%** |

The 80 Korean multiple-choice tasks use 40 questions with two answer orders each. We excluded the first token of each call and divided the remaining token count by total decode time. It includes reasoning tokens and excludes prompt processing. Draft acceptance is the fraction of tokens proposed by DFlash2 that the model accepted.

[Stock Glimmer](benchmarks/experiments/comparison.md#sequential-quality-and-timing) used one text slot with prompt reuse off. [Turbo](benchmarks/sessions/README.md#sequential-regression) used one of two vision slots with prompt reuse on. Follow-up inputs differed on one multi-step tool task. On the 225 tasks with matching inputs, Stock decoded at **84.94 tok/s** and Turbo at **198.73 tok/s**.

The separate one-slot fiction runs measured 512 tokens of story text only. Stock and Turbo reached **24.35 tok/s** and **59.60 tok/s** in [Korean](benchmarks/demo/decode-ko.md), and **33.97 tok/s** and **87.48 tok/s** in [English](benchmarks/demo/decode-en.md). Each language used one story prompt.

[Decode rates and times for all 226 tasks](benchmarks/sessions/decode-by-task.csv) · [231 Turbo calls](benchmarks/sessions/quality.csv) · [12 fiction trials](benchmarks/demo/decode.csv)

## Community-tested configurations

Thanks to the contributors below for testing on additional SM 7.5 hardware. These are independently reported results, not maintainer-verified benchmarks or a guarantee of platform support.

### Linux on RTX 2080 Ti and Tesla T40

- On a **22 GB RTX 2080 Ti running Linux**, [GarminChen (#3)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/3) tested shared KV tiles on a card with 68 SMs. With tiles enabled, the initial request took about 8% less time at 32K and 7% less at 128K. Both settings returned identical answers in the edit tests.
- On a **24 GB Tesla T40 running Ubuntu 24.04 in LXC**, [DUdotHack (#2)](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/2#issuecomment-8170097985) compared v0.2.0 and v0.3.0. For 98,176 input tokens, prefill rose from 1,045 to 1,268 tok/s. A late edit took 12.4 s instead of 94.0 s and reused 86,161 tokens. The comparison covered one run per version and did not isolate the effect of KV tiles.

### v0.2.0

- **RTX 2080 Ti 22 GB, Windows 11** ([Joemxes, #1](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/1)): MSVC 14.44, CUDA 13.5 and Ninja; all four patches applied, and five GPU tests passed after two small MSVC test-file fixes. The server loaded the Q4_K target and INT4-Q4_K draft with full GPU offload at 524,288 allocated tokens (20,176 MiB VRAM after loading). A 32,190-token recall prompt succeeded; the single run reported 1,463.8 tok/s prefill and 125.6 tok/s decode. A full 512K input, vision and concurrent serving were not tested. See the later [Windows build contribution (#4)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4).
- **Tesla T40 24 GB, Ubuntu 24.04 (LXC)** ([DUdotHack, #2](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/2)): CUDA 12.4.1, GCC 12.4. The contributor resolved a linker failure with a non-default CUDA install by setting both `LD_LIBRARY_PATH` and `LIBRARY_PATH` to the toolkit's `lib64` directory before rebuilding, and retained `LD_LIBRARY_PATH` at runtime. At a 65,536-token allocation, text decode averaged 207.6 tok/s across eight coding prompts; two prefill runs were about 1,500 tok/s. The contributor also reported successful single-image vision tests, including text extraction and a rendered scene. Text mode loaded at 524,288 tokens and answered a short prompt; at 786,432 tokens it loaded and passed the health check. Allocation at 1,048,576 tokens failed with out-of-memory. Full-length context filling was not tested.

See the linked issues for setups, test limits and follow-up discussion. These context sizes describe allocation, not validated usable input length.

## Prompt processing on TITAN RTX (v0.2.0)

| 226 scored tasks · 231 requests | v0.1.0 | v0.2.0 |
|---|---:|---:|
| Pooled prefill | 576.8 tok/s | **1,616.4 tok/s** |
| Time reading 83,080 input tokens | 144.03 s | **51.40 s** |
| Pooled decode | 196.3 tok/s | 192.8 tok/s |
| Total client time | 358.01 s | **266.60 s** |
| Strict passes | 213/226 | 215/226 |

On one GPU, the new path processed input **2.80× faster** and reduced total client time by **25.5%**. Both runs used the same INT4 weights, DFlash2 tree, 1,536-token batch, Q8 KV, 256K context allocation, temperature 0 and low effort. The server was warm and reused zero prompt tokens. The measurement includes changes to both CUDA kernels and checkpoint handling.

The v0.2.0 default uses 8-bit activations for eligible prefill operations. Decode remains at 12 bits. Four previously missed tasks passed and two previous passes failed. The runs produced identical final answers and tool calls on 218 of 226 tasks. These are single runs on a small workload. [Results, changed cases and replay instructions](benchmarks/prefill/README.md) · [Earlier v0.1.0 decode comparison](benchmarks/README.md)

## Build

### Linux

Tested on Ubuntu 26.04, Ryzen 5 5600, 32 GB RAM, driver 580.196.07, CUDA Toolkit 12.4, GCC/G++ 12 and CMake 4.2. The build needs Bash, Git, CMake, a CUDA-compatible C++ compiler, nvcc with sm_75 support, curl and GNU coreutils. Builds use native CPU instructions. Compile on the intended host.

Review [Meta's model card, license and usage policy](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF) before downloading. The installer fetches pinned source revisions, builds the server and tests, then downloads and verifies the 15.69 GB target and 1.88 GB draft model. Allow at least 22 GB of free storage. No root privileges or Ollama installation are required.

```bash
git clone --branch v0.7.0 --depth 1 https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh
./run.sh
```

The server listens on **127.0.0.1:18279** with the web UI disabled. Stop it with Ctrl+C. There is no API key by default. Keep it on loopback.

In a second terminal, try a request.

```bash
curl -sS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"user","content":"Explain cache locality in two sentences."}],"reasoning_effort":"low","max_tokens":512}'
```

### Windows (experimental)

v0.5.0 includes the native Windows build tools from [Joemxes's PR #4](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4). The contributor tested the build on the v0.4.0 codebase. Windows users launch the server manually. The v0.5.0 prefix measurements cover Linux only.

Requirements: Git Bash (or a Bash environment providing Git, curl and GNU coreutils), PowerShell 5.1+, Visual Studio 2022 C++ Build Tools, CMake, Ninja, and a CUDA Toolkit with `sm_75` support. Use a fresh checkout and keep LF line endings for the pinned patches and scripts.

From Git Bash:

```bash
git clone --config core.autocrlf=false --branch v0.7.0 --depth 1 https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh --prepare-only
# Download or verify the two pinned GGUF files in models/ if needed:
./install.sh --models-only
```

From PowerShell in the same checkout:

```powershell
.\build-win.ps1
```

The script locates Visual Studio and CUDA with `vswhere.exe` and `CUDA_PATH` (overrides: `-VsPath`, `-CudaHome`, `-BuildDir`, `-Jobs`). It verifies the source patch digest, applies [patches/msvc-tests.patch](patches/msvc-tests.patch) to two test files, builds `llama-server` and the GPU test executables for SM 7.5, and copies the CUDA runtime DLLs beside the server. It runs `--version` and `--list-devices`; it does not automatically execute the five GPU tests. `-SkipTests` skips building the test executables; `-SkipVerify` skips the version/device checks.

Windows currently has no native launcher equivalent to `run.sh`. For a minimal single-slot text smoke, use the executable directly. The following is an example using the reported configuration and the pinned model names (adjust file paths as needed):

```powershell
.\build-win\bin\llama-server.exe --offline --no-ui --host 127.0.0.1 --port 18280 --alias muse-glimmer-1.5-30b `
  -m models\Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf -md models\dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf `
  -ngl 999 -ngld 999 --spec-type draft-dflash2 --spec-draft-n-max 15 `
  -np 1 -c 8192 -ctk q8_0 -ctv q8_0 -b 1536 -ub 1536 --no-mmproj
```

In a second PowerShell terminal:

```powershell
$body = @{ model = 'muse-glimmer-1.5-30b'; messages = @(@{ role = 'user'; content = 'Reply with exactly WINDOWS_BUILD_OK' }); max_tokens = 64 } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18280/v1/chat/completions' -ContentType 'application/json' -Body $body
```

These commands are a smoke-test example, not a maintainer-verified reproduction. The native executable does not automatically inherit the environment settings of the Linux launcher. Keep it on loopback unless you arrange authentication.

**Community validation:** Windows 11 Enterprise, VS 2022 Build Tools (MSVC 14.44), CUDA 13.5, RTX 2080 Ti 22 GB. Joemxes reports that `test-int4`, `test-smallops`, `test-tree`, `test-tree-sampling` and `test-tree-real` all passed; the server returned `WINDOWS_BUILD_OK` on a 160-token text prompt with an 8,192-token context allocation. See the [PR test report](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4). Vision, concurrent serving, long-context v0.4.0 behavior, packaged binaries and other Windows toolchains have not been validated. Report Windows issues with the commit, GPU, OS, CUDA/MSVC versions and relevant logs.

### Existing weights and compiler overrides

- Put the exact GGUF files named in [versions.env](versions.env) under `models/`, or use the same `MODELS=/path/to/ggufs` for installation and launch. Set `OFFLINE=1` to disable missing model downloads. Initial source checkout still uses GitHub.
- To reuse matching Ollama blobs, run `BLOBS=/path/to/blobs OFFLINE=1 ./install.sh`. This creates verified symlinks. Keep the original blobs while using them.
- Use `CC=gcc-12 CXX=g++-12 NVCC=/path/to/nvcc JOBS=3 ./install.sh` to select compilers or reduce build parallelism. The defaults are gcc-12, g++-12, nvcc and six jobs.
- `./install.sh --prepare-only` fetches and patches source. `--build-only` also compiles. `--models-only` fetches or verifies weights. The scripts preserve existing files on checksum failures. Use a fresh checkout when changing patch versions.
- Optional vision support needs Meta's matching 1.66 GB projector. Run `VISION=1 ./models.sh` and then `VISION=1 ./run.sh`. Only synthetic images have been checked.

### Upgrading and switching modes

Build in a fresh directory. Reuse existing weights with `MODELS=/absolute/path/to/models OFFLINE=1 ./install.sh` and set the same `MODELS` when launching. Run `W8=0 ./run.sh` for the v0.2.0 text settings. The separate `GLIMMER_PREFILL_MODE=legacy` switch selects v0.1.0 prefill behavior. Single-slot vision, stock and legacy modes keep the new defaults off.

### Concurrent requests

Start with `SLOTS=3 CTX=262144 ./run.sh` and run `python3 tests/parallel.py --slots 3` in another terminal. All three histories, their replies and the verification batches share the 256K pool. Concurrency can change the output. Vision supports one or two slots with `CACHE_RAM=0`. We will work on three or four vision slots only [on request](docs/roadmap.md#request-only-todo). Stock requires one slot.

On a text-only server, add `CACHE_RAM=2048` to allow saved prompts in host memory. The default is zero. The same-slot edit checkpoints work independently. Slots share the server and provide no access control. Use trusted clients only.

For requests that share a long document at the start, set `cache_prompt: true` on each request. Later matches after a different token do not count. For an independent comparison, restart with `SLOTS=4 GLIMMER_PREFIX_COPY=0 CTX=262144 ./run.sh`. The launcher defaults apply to `run.sh`. When launching the patched server directly, set `GLIMMER_PREFIX_COPY=1` explicitly with unified KV and 2–4 slots.

### Quick start for scheduling options

After preparing the vision weights, choose one command below. To compare, stop the first server before running the second command. Both slots share `CTX`.

```bash
# Two-slot vision baseline
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh

# Same baseline with long-chat protection and short-request priority
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 ./run.sh
```

[All controls and the measured six-option configuration](docs/experiments.md) · [Image cache behavior](docs/vision.md#optional-image-cache)

### Runtime knobs

| Variable | Default | Purpose |
|---|---|---|
| SLOTS | 1 | 1–4 text slots or 1–2 vision slots. Multiple slots use unified KV unless repeatability mode is on |
| VISION | 0 | Set to 1 to load the matching projector. Requires `CACHE_RAM=0` |
| GLIMMER_WARM_DIR | unset | Private absolute directory for a single approved static prefix across restarts. [Registration](docs/sessions.md) |
| GLIMMER_WARM_MIB | 256 | Warm snapshot file limit in MiB (1–2048). Requires a directory to enable persistence |
| GLIMMER_SESSION_MIB | 0 | In-process budget for long prompt snapshots, 0–8192 MiB |
| GLIMMER_DEVICE_COPY | 0 | Try copying KV directly into a peer's private GPU cells. Fall back through host memory |
| GLIMMER_MEDIA_PREFIX | 0 | Allow matching text before the first image in either request on a two-slot vision server |
| GLIMMER_SLOT_TRACE | 0 | Log requested and selected slots and prefill boundaries |
| GLIMMER_SLOT_PROTECT | 0 | Redirect a small unrelated request to a spare idle slot. Explicit `id_slot` wins |
| GLIMMER_BYIELD | 0 | Give one short text job a turn during a long prefill. The long job can finish later |
| GLIMMER_REPRO | 0 | Repeatability tests. Partitions KV across multiple slots and disables prompt reuse. Incompatible with adaptive verification and host caches |
| GLIMMER_SPLIT_PREFILL | 0 | Process the last partial tile separately on eligible 8-bit projections over 512 rows |
| GLIMMER_GRAPH_BUCKETS | 0 | Keep distinct CUDA graphs by verification width. May use extra GPU memory |
| GLIMMER_TREE_POLICY | static | `adaptive` selects an 8- or 16-node cap per request. Requires `MODE=tree NODES=16` |
| GLIMMER_TRACE_PREFILL | 0 | Log the first dispatch of each prefill path |
| GLIMMER_GRAPH_TRACE | 0 | Log direct execution, capture and replay of CUDA graphs |
| GLIMMER_TREE_TRACE | 0 | Log the cap, actual nodes and cost of each adaptive verification step |
| GLIMMER_VISION_CACHE_MIB | 0 | Per-slot host memory limit for single-image encoder output, 0 to 256 MiB |
| GLIMMER_PREFIX_COPY | 1 for 2–4 optimized text slots | Copy an exact prefix from a request still processing input. Set to 0 to disable |
| GLIMMER_SWA_EARLY | 0 | Opt into extra reuse and an early sliding-window checkpoint with one slot. Output can change (211/226 vs 214/226 in the [local test](benchmarks/prefix/README.md)) |
| SPEC_TREE_TOTAL | 32 | Target node budget across active trees. Reserve at least eight nodes per active tree |
| CACHE_RAM | 0 | Host prompt cache limit in MiB, 0 through 8192. Zero disables it |
| GLIMMER_CHAT_CACHE | 1 with RAM cache | Keep chats with a shared prompt. Set to 0 for the previous cache rules |
| MODE | tree | Use chain for linear DFlash2 verification |
| NODES | 16 | Maximum verification nodes including the root. Options are 8, 16, 24 and 32 |
| BATCH | 1536 | Logical and physical batch. Use 512 to reduce scratch space. Single-slot vision defaults to 512 |
| W8 | 1 | Allow eight query rows per block on eligible text attention. Set to 0 to restore the v0.2.0 schedule and disable both options below unless explicitly overridden |
| GLIMMER_KV_TILE | 1 | Share unpacked KV tiles on SM 7.5 GPUs with 68 or more SMs since v0.4.0, exactly 72 in v0.3.0. [Check which kernels ran](docs/architecture.md#checking-shared-kv-tiles) |
| GLIMMER_SWA_PERIODIC | 1 | Add in-slot checkpoints for cacheable text prompts of at least 16,384 tokens |
| GLIMMER_PREFILL_MODE | 8 | Text prefill activation bits. Choose `8`, `12`, `mixed` (8 for FFN up and gate, 12 elsewhere), or `legacy` (Q4_K reconstruction). Single-slot vision and stock use legacy settings |
| GLIMMER_PREFILL_MIN | 65 | Switch to wide prefill at this many rows, minimum 65. Defaults to 128 for batch 512 or 1024. Zero disables the wide path |
| BITS | 12 | Packed decode and narrow matmuls. Also accepts 16 |
| CTX / PORT | 8192 / 18279 | Context size and loopback port |

## Verify

Stop the server before the GPU tests. `REAL=0` skips the memory-intensive real-model comparison. The full validation uses three drafter contexts and checks for at least 20,500 MiB free.

```bash
python3 tests/check_profiles.py
./tests/validate.sh
python3 tests/smoke.py
./tests/kv.sh
python3 tests/check_results.py
python3 tests/check_long_results.py
python3 tests/check_parallel.py
python3 tests/check_prefix.py
python3 tests/check_sessions.py
python3 tests/check_two_slot.py
python3 benchmarks/demo/check_pair.py
```

`tests/check_profiles.py` checks launcher options without a GPU. The smoke test checks multi-turn recall, cache reuse, fresh prompt evaluation, full layer offload, packed weights and actual branching. The KV test covers expanded tiles, interleaved per-sequence block lists, partially filled row groups and empty lists. The last seven commands check the published tables and two-slot GIF timings without a GPU. See [benchmark instructions](benchmarks/README.md) to run the workloads yourself.

## Credits and license

This repository distributes a small additional patch and local tooling. [NevermindNilas/glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/837b16bef0c6a4541b36d0df2976450c5dc6f7fd) provides the packing format, fused kernels and draft tree algorithm. [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841) provides the engine and server. The SM75 port and evaluation were developed with OpenAI Codex.

[MIT license](LICENSE) · [glimmer-turbo notice](LICENSE.upstream) · [llama.cpp notice](LICENSE.llama.cpp). Model weights are excluded and governed by Meta's terms. This independent project is unaffiliated with the upstream projects, Meta and NVIDIA.
