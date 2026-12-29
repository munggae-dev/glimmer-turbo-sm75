# Concurrent text requests on TITAN RTX

One NVIDIA TITAN RTX, Linux, driver 580.196.07, CUDA Toolkit 12.4 and GCC 12. The previous local engine used the v0.3.0 text settings with one slot. The candidate includes the 68-SM eligibility change and the multi-slot port. The 72-SM TITAN RTX already qualified for shared tiles.

## Matched fixed workload

| Build | Slots | Aggregate output tok/s | Per-request decode tok/s | P95 first token (s) | P95 reply (s) | Peak card MiB |
|---|---:|---:|---:|---:|---:|---:|
| Previous | 1 | 137.18 | 147.49 | 0.280 | 5.138 | 19,338 |
| Candidate | 1 | 141.76 | 152.84 | 0.274 | 5.097 | 19,186 |
| Candidate | 2 | 212.48 | 129.76 | 0.614 | 5.868 | 19,420 |
| Candidate | 3 | 238.74 | 98.07 | 0.910 | 6.931 | 19,504 |
| Candidate | 4 | 270.81 | 84.27 | 1.214 | 8.137 | 19,600 |

The [request timings](fixed.csv) cover three sets of 12 synthetic coding prompts, 512 input tokens each, with a 512-token output target and EOS ignored. Prompt reuse was disabled. All five runs used the same 36 token sequences. The model, draft and Q8 KV fit on one GPU. Each run used a 262,144-token total context, 1,536 batch and microbatch, temperature zero, seed 42, low effort, 16 nodes per tree and a target budget of 32 nodes per step. The previous engine did not support the shared tree budget. Host prompt cache was disabled.

Aggregate rate divides all generated tokens by the sum of **group** wall times. Count each group once. Wall time starts when the first client submits its request and ends when the last reply finishes. Per-request decode divides the sum of output counts minus one token per request by the sum of server decode seconds. The first token belongs to prompt evaluation. Time to first token measures the first nonempty streamed chunk, which may include reasoning. P95 uses nearest rank over all 36 requests. Model startup and warm-up are excluded. Timing includes thermal slowdown on this card. Different prompts, clocks and client arrival patterns can change the result.

Four slots provided the highest aggregate rate. One slot gave the lowest first-token latency and the fastest individual decode.

## Reproduce the workload

Build in a fresh directory using the [installation guide](../../README.md). Start a dedicated server in one terminal. Replace 3 with the same value from 1 through 4 in both commands and restart between runs.

```bash
CHAT_DATE=2026-12-29 CTX=262144 SLOTS=3 CACHE_RAM=0 ./run.sh
```

In another terminal run the [concurrent client](../../tests/parallel.py). The original measurements used a private local socket. The public client uses loopback HTTP.

```bash
python3 tests/parallel.py --slots 3 --benchmark
```

To check the arithmetic offline, run `python3 tests/check_parallel.py`. The test checks matching prompts and table totals. To test session isolation separately, omit `--benchmark`.

## Quality and cache scope

The fixed output lengths above measure throughput. For quality we used a separate, temperature-zero suite of 226 tasks with 231 requests including tool rounds. With one slot, the previous build and the candidate both scored 214/226 and returned identical final answers, tool calls and stop reasons. The previous warm run took 261.74 s and the candidate took 261.98 s. These are small local checks. We do not distribute the underlying evaluation prompts in this directory.

| Concurrent clients | Score | Identical final outputs | Lost passes | Gained passes |
|---|---:|---:|---:|---:|
| 2 | 212/226 | 221/226 | 2 | 0 |
| 3 | 213/226 | 218/226 | 3 | 2 |
| 4 | 218/226 | 217/226 | 1 | 5 |

Concurrent scores reflect one run per setting. The single-slot run took 262.0 s, compared with 188.4, 168.6 and 158.2 s for two, three and four clients respectively. The concurrent wall times include client-side scheduling and grading. A different batch order can affect rounding, tool arguments and follow-up inputs. Use one slot when matching the single-client behavior matters.

A separate four-slot session ran for 23.4 minutes with a 2,048 MiB host cache. It combined 128K, 32K, 8K and 2K prompts in each of three rounds, checked edits at 32K and 128K and exercised stream cancellation. The last four repeated short batches spanned 0 MiB of sampled GPU usage and 59.5 MiB of anonymous host memory. This is a finite stability check. Long prompts can delay other replies. Across three mixed batches (174,080 input and 11,264 generated tokens each), the group took 310.1 to 329.5 s. The 32K requests took 238 to 242 s end to end while sharing the GPU with a 128K prompt.
