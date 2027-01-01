# v0.6.3 experiments on one TITAN RTX

Linux, TITAN RTX 24 GiB, Muse Glimmer 1.5 INT4, DFlash2, two slots and a total context allocation of 262,144 tokens. All controls are optional. See the [English guide](../../docs/experiments.md), [한국어 안내](../../docs/experiments.ko.md) and [per-request timing data](requests.csv). The development experiments below used small synthetic workloads. A [separate follow-up](comparison.md) covers 226 tasks, two-slot timing, the combined options and repeated images. Neither run filled the full context pool.

## Scheduling

In one development comparison with v0.6.0, a 476-token side request shared its header with a 5,080-token chat. Slot protection let the returning chat reuse 5,079 tokens. Its latency fell from 2.973 to 0.315 seconds. The side request itself took 0.615 seconds versus 0.395 seconds.

An 8,192-token input was already in progress when a 512-token question arrived. With bounded yielding, the short question's first visible answer arrived in 2.202 seconds versus 4.045 seconds with the long prompt on slot 0, and 1.289 versus 4.336 seconds with it on slot 1. The long requests took 5.236 versus 4.840 seconds and 5.287 versus 5.306 seconds respectively. Each order was tested once. Some early tests overlapped CPU compilation.

In repeatability mode four greedy inputs each gave one output digest over four runs with different slots and submission times. This mode partitions the KV cache, uses linear drafts and gives each of two slots 131,072 tokens. The eight pairs took 41.48 seconds in the text development run versus 31.21 seconds on v0.6.0 defaults. The final build also passed with the projector loaded. Results may vary across inputs and hardware.

## Split prefill and graph capture

Both runs started at 68°C. The suite enabled graph tracing on both servers, tested eleven lengths twice and then alternated single and paired generation. The combined options reduced summed prompt time by 2.48% across the four eligible lengths (513, 1,025, 1,409 and 1,472). Captures fell from 47 to 42, with six direct executions in the tuned run. All 22 tile and six graph outputs matched the control. The test does not isolate each option's contribution.

## Adaptive verification

The default and adaptive runs both started at 68°C. Each used the same six input arrays and generated 384 tokens per request, ignoring EOS. Each cell below is one group run. Throughput includes prefill and divides total output tokens by the group duration.

| Input per request | Concurrent requests | Default tok/s | Adaptive tok/s |
|---:|---:|---:|---:|
| 512 | 1 | 95.44 | 91.40 |
| 512 | 2 | 112.94 | 115.04 |
| 4,096 | 1 | 64.96 | 67.19 |
| 4,096 | 2 | 68.53 | 68.20 |

Draft candidates fell from 9,809 to 8,427. Total time changed from 27.942 to 27.853 seconds. Another run moved slightly in the opposite direction. Only two of six fixed-length output digests matched. There is no consistent speedup. In the CSV, group duration repeats for each member, so count it once per trial and profile.

A separate text and tool suite scored 15/16 with both settings, with identical final replies, tool calls and stop reasons. Both missed the same SQL task. With vision and the compatible options enabled, all 23 completed checks passed alongside one deliberately interrupted stream. Peak sampled whole-card memory in that run was 21,522 MiB.
