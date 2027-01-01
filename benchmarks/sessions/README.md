# v0.7.0 development checks on TITAN RTX

[Session guide](../../docs/sessions.md) · [한국어 안내](../../docs/sessions.ko.md) · [v0.6.3 comparison](../experiments/comparison.md)

Linux, one TITAN RTX 24 GiB, Muse Glimmer 1.5 30B INT4, DFlash2, two vision slots sharing a 262,144-token pool, Q8 KV, batch 1,536, low effort, temperature zero and seed 42. The chat template date was fixed at 2026-12-24. Timings below come from synthetic requests to a local llama-server, excluding server startup and client gateways. These small samples are useful for checking paths and boundaries. They cannot predict the speed of a different workload.

## Restoring a session

[Per-request results](sessions.csv) include two development revisions. The first (r1) left one token for logits. Resuming a 32K document worked, but changing the final request number invalidated the snapshot and forced a full reread. The revised policy (r2) leaves 128 tokens private on inputs of at least 16,384 tokens. The other paths below remained unchanged.

| 32,768-token archive | Reused | Processed | Total request time |
|---|---:|---:|---:|
| Initial read, r2 | 149 | 32,619 | 19.95 s |
| Return in the other slot after replacing both live histories | 32,640 | 128 | 0.81 s |
| Edit the final request number in the live slot | 32,764 | 4 | 0.60 s |
| Repeat the edit after replacing both live histories again | 32,640 | 128 | 0.75 s |

Every archive reply contained the correct three release pins and current request number. The 512 MiB session budget covers retained snapshot data. This run saved the archive in about 148 ms. The two cross-slot restores took about 67 and 59 ms inside the server. Neither saving nor restoring is free. A separate 3,237-token replay reused 3,236 tokens in 0.23 s with the cache enabled. The control without this cache took 1.97 s with zero reuse. A request with `cache_prompt=false` also reused zero.

## Warm start after process exit

[The restart check](../../tests/sessions.py) registered an explicit system instruction and one synthetic function definition. Slot 0 created the snapshot. The server exited and a new process received a different user question in slot 1. A separate fresh process ran the same question without the snapshot. All three used a 512 MiB RAM session budget.

| First call on a fresh server | Prompt | Reused | Generated | Request time |
|---|---:|---:|---:|---:|
| Populate snapshot | 3,755 | 0 | 28 | 3.66 s |
| Restore snapshot | 3,755 | 3,736 | 28 | 1.64 s |
| Same question without warm start | 3,755 | 0 | 28 | 3.19 s |

The last two visible answers matched. Restoring the snapshot took 416 ms inside the server. Server startup still took about nine seconds in these runs. A modified system prompt correctly missed. A separate development test flipped a byte in a private copy of the snapshot and confirmed a cold recomputation. All test data were synthetic.

## Cross-slot copies and vision

[Copy timings](copies.csv) record server work at each handoff. The host path includes saving and restoring. The GPU path batches device copies between private cells. With `GLIMMER_SESSION_MIB=0` and `GLIMMER_MEDIA_PREFIX=1`, both profiles handled the same 4,096-token pair with a 3,835-token common prefix.

| Path | State transfer | Both replies complete |
|---|---:|---:|
| Host | 47.404 + 18.974 = 66.378 ms | 3.79 s |
| Device | 17.368 ms | 3.68 s |

The copy improvement applies to one stage. Arrival order can affect the total. The extended device run passed all 23 completed checks including reuse after a deliberate cancellation. For each path, a separate image test returned all eight correct answers. Three pairs reused 1,188 text tokens each before the first image, including a pair with identical images. The uncached pair reused zero.

## Long text plus two simultaneous image requests

[The mixed workload](../../tests/long_vision.py) asks for a release pin near the start of an audit log and the total on a receipt. The peer reads an email address from a 1,074-token business-card prompt. Both slots were observed active, and prompt reuse was disabled. [Per-run data](long.csv) include the longer input's actual token count, two completion times, memory and thermal samples.

| Actual longer input | Correct answers | Both complete | Peak whole-card use | Highest temperature |
|---:|---:|---:|---:|---:|
| 32,768 | 2/2 | 22.26 s | 21,528 MiB | 74°C |
| 131,072 | 2/2 | 105.36 s | 21,606 MiB | 81°C |
| 258,048 | 2/2 | 274.22 s | 21,706 MiB | 86°C |

The longest pair used 259,122 input tokens in total. Output and verification need room in the same pool. Five of 1,106 samples flagged software thermal slowdown in this run. Sampling at 250 ms can miss short peaks. The peer finished in 10.80 s here but took about 105 s in the 128K run. Two active slots do not guarantee a short wait for the second image.

**Separate stress case.** With `--pattern repeat`, a 32K string of repeated filler exposed a recall failure. A 256-token cap first exhausted the output budget. At 1,024 tokens both the v0.6.3 control and the v0.7 development build returned 4 in place of the archive number, with the receipt total correct. The peer's answer was correct. This case remains available with `--pattern repeat`. It is separate from the varied audit records above. In the CSV, `old` identifies the v0.6.3 control, `dev` the incremental v0.7 development build and `final` the clean r1 build. Both long-image profiles set `cache_prompt=false`, which bypasses the snapshot boundary changed in r2.

## Automatic slot assignment

[The diagnostic](../../tests/slot_diagnostics.py) fixes two inputs per length, tries explicit and automatic slot assignment, and reverses which request arrives first with a 50 ms gap. [Token comparisons](assignment.csv) show the first zero-based difference relative to the pinned, input-0-first run for each input. A blank field means all 128 generated tokens matched.

Eleven of the twelve comparison continuations differed. In this run automatic assignment placed each input in the same slot as the pinned run, so the slot ID alone cannot explain the variation. These continuations ignore EOS. A separate check of short answers at 512 and 4,096 input tokens passed all 16 recall requests across the two policies and arrival orders.

## Sequential regression

The [paired measurements](quality.csv) use the same 226 tasks and 231 calls as the [v0.6.3 follow-up](../experiments/comparison.md), including three simulated multi-step tool workflows. Both runs allocated two vision slots and sent one request at a time to slot 0. The v0.7 run used r2 with a 256 MiB session budget, on-device copy and pre-image text reuse enabled, tracing of slot assignment off, and no warm directory. The v0.6.3 run used the two-slot vision defaults. Input hashes, templated lengths and output limits matched on all 231 calls. The output limits were 1,024 for 34 calls and 2,048 for 197.

| Version | Strict answers | Reused input / 83,080 | Output | Pooled decode | Sum of request times |
|---|---:|---:|---:|---:|---:|
| v0.6.3 | 212/226 | 15,970 | 42,662 | 195.28 tok/s | 265.92 s |
| v0.7.0 development | 214/226 | 43,233 | 41,827 | 198.94 tok/s | 244.15 s |

Final text, parsed calls and finish categories matched on 223/226 tasks. K08 and H12 changed from incorrect to correct. No task changed from correct to incorrect. The code for `code_csvRow` also changed and passed in both runs. Both passed all 150 JavaScript subtests. Pooled decode excludes each call's first token and sums the engine's decode times. Scores in the CSV repeat across steps of a single task. Count each task once.

The context reuse check changed which live prefixes were retained. The sequential run recorded no cross-slot copy, disk restore or RAM snapshot hit. This comparison includes different output lengths. Both runs started at 58°C. The v0.7 run recorded one thermal slowdown sample out of 1,319. Summed request times exclude deliberate cooling pauses. A single run per build does not establish a general accuracy or speed improvement.

Run `python3 tests/check_sessions.py` from the repository root to check the CSVs without a GPU.
