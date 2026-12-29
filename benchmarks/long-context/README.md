# v0.3.0 · Long text on a TITAN RTX

These measurements compare local builds of the code shipped in this port on one 24 GiB TITAN RTX (72 SMs), Linux, CUDA 12.4, GCC 12. They cover one request at a time. See the [community reports](../../README.md#community-tested-configurations) for other GPUs and the version tested on each.

## Three coding prompts

Each request used 131,072 actual input tokens, a 65,536-token output ceiling, a 262,144-token context, one slot, a 1,536-token batch and microbatch, Q8 KV, 8-bit prefill activations, 12-bit decode activations, DFlash2 with a 16-node tree, temperature zero and low effort. All stopped naturally. Timing excludes model loading and warm-up. Prompt reuse was disabled. The target and draft GGUFs were identical across runs.

| Configuration | Input tok/s | Decode tok/s | Total client time |
|---|---:|---:|---:|
| v0.2.0 settings | 1,008.2 | 134.1 | 525.0 s |
| W8 only | 1,174.6 | 133.2 | 470.7 s |
| W8 with shared KV tiles | 1,226.3 | 136.9 | 452.9 s |

The input phase fell from 390.0 to 320.6 seconds. The three responses matched byte for byte in all configurations. TypeScript passed 5 of 6 packages (1,422/1,440 checks), JavaScript passed 16 of 20 modules (2,228/2,424 checks), and the React edit failed to build because of a duplicate closing tag. One run per prompt and configuration. The W4 and W8 runs alternated order by task. The shared tile runs followed them and reached 88 °C. Thermal throttling and clock differences limit the precision of small differences.

[Per-request CSV](coding.csv) includes prompt and answer SHA-256 digests. The underlying coding archives are excluded. Times pp, tg and wall are seconds for input, generation and the whole request. Pooled rates divide summed tokens by summed phase time, excluding one token per response from decode. tt_max is peak °C, pp_mhz is the mean input clock, pp_hot is the percentage of input samples with software thermal slowdown, and used is sampled peak card memory in MiB.

On a separate 226-task regression (231 requests), matched reruns scored 214/226 on both builds. All responses, tool calls and termination reasons matched. The historical v0.2.0 score of 215/226 came from a different run. Both new runs missed two of its passes and gained one. The cause of that historical variation is undetermined.

## Editing a cached document

[Edit measurements](edits.csv) used a code archive with three embedded release pins and a changing request ID. All 19 replies returned the current values. Both 32K profiles used W8 and shared tiles. Only periodic checkpointing changed. With a 30,555-token common prefix, reuse rose from 145 to 27,793 tokens and time fell from 20.65 to 4.03 s. With a 16,771-token common prefix, time fell from 20.80 to 15.46 s. Switching to an unrelated prompt discarded most reuse.

At 128K the first request took 109.27 s. A late edit reused 123,025 tokens in 10.26 s and a middle edit reused 61,585 in 69.69 s. There was no 128K edit control. The eight extra snapshots used about 652 MiB of host RAM. The CSV records times in seconds and anonymous resident host memory in MiB. Cache reuse depends on the actual common token prefix, slot contents and available snapshots.

## Run a synthetic edit check

Start a fresh local server in one terminal and run the check in another. The script sends four requests, checks every returned value and verifies token accounting. It uses a generated archive, so timings and edit positions will differ from the CSV. Use a dedicated test slot, since the requests change its cached prompt.

```bash
CTX=262144 CHAT_DATE=2026-12-29 ./run.sh
```

```bash
python3 tests/long_context.py --length 32768
```

For a longer check, restart the server and use `--length 131072`. For the 32K control, restart with `GLIMMER_SWA_PERIODIC=0 CTX=262144 CHAT_DATE=2026-12-29 ./run.sh` and pass `--allow-recompute` to the script. That flag relaxes only the minimum reuse requirement. To reproduce the published table arithmetic without a GPU, run `python3 tests/check_long_results.py`.
