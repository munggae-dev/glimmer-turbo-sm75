# TITAN RTX measurements

[Compare single-slot decode](demo/decode-en.md) and [two simultaneous stories](demo/pair-en.md) at 1×. [한국어 단일 슬롯](demo/decode-ko.md) · [한국어 2슬롯](demo/pair-ko.md) · [Method and earlier recordings](demo/README.md)

**v0.7.0 · Two text slots** · [Stock Glimmer and Turbo](two-slot/README.md) · [한국어 비교](two-slot/README.ko.md) · [Fixed-length replay](demo/pair-fixed-en.gif)

**v0.7.0 · Session checks** · [Session reuse, two-slot long images and assignment diagnostics](sessions/README.md)

**v0.6.3** · [Stock, v0.5.0 and v0.6.3 on 226 tasks, concurrent latency and image reuse](experiments/comparison.md) · [Scheduling, split prefill, CUDA graphs and adaptive verification](experiments/README.md)

**v0.6.0** · [Two-slot vision, text timing and reproducibility](vision/README.md)

**v0.5.0** · [Shared prefix length, concurrent batch times and single-slot quality](prefix/README.md)

[Concurrent text serving on TITAN RTX](parallel/README.md) covers the v0.4.0 slot comparison, response latency and quality checks.

**v0.3.0** · [128K coding and document edits](long-context/README.md)

**v0.2.0** · [Tiled prefill, 226 paired tasks and replay instructions](prefill/README.md)

## Historical v0.1.0 results

One Linux host, one NVIDIA TITAN RTX (SM75, 24 GiB), Ryzen 5 5600, 32 GB RAM, driver 580.196.07. Measured on 2026-12-23. All models ran locally. Both sides used Meta's same INT4 target and DFlash2 draft weights, the same Jinja template and date, Q8_0 KV, Flash Attention, one 8K slot and low reasoning effort. Each request started with prompt caching disabled. Startup and warm-up are excluded.

## Timing

| Profile | Batch | Tree cap | Median tok/s | Pooled tok/s | Prompt s | Decode s | Wall s | VRAM MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| stock | 512 | chain | 103.6 | 110.3 | 25.92 | 25.74 | 51.82 | 16,988 |
| chain | 512 | chain | 218.1 | 227.9 | 31.05 | 12.48 | 43.61 | 15,924 |
| hybrid16 | 512 | 16 | 230.1 | 252.1 | 31.27 | 11.29 | 42.63 | 15,930 |
| hybrid32 | 512 | 32 | 231.1 | 251.2 | 31.51 | 11.32 | 42.91 | 15,934 |
| wide16 (v0.1.0 default) | 1536 | 16 | 230.2 | 249.1 | 26.92 | 11.44 | **38.44** | 17,066 |

This table covers 16 fixed requests, four each for Korean data tasks, tool calls, retrieval and SQLite. Temperature 0, seed 42, output cap 1,024 tokens including reasoning. Each profile passed 15/16 and returned identical final answers and parsed calls. The failing SQL query included an order group with a NULL customer ID. The benchmark executes SQL on an in-memory, read-only test database with a restricted authorizer.

- **stock** is the llama-server from Ollama 0.40.25-rc0 (22089e2be), launched independently. It already uses DFlash2. For the closest measure of the tree's contribution compare **chain** and **hybrid16**, which share the port, batch size and packing settings. Larger batches also change the weight restoration threshold from 128 to 65 rows.
- Median uses the server's per-request predicted tokens per second. Pooled uses total generated tokens divided by summed decode seconds, including the first token in the count. Client wall time includes input, output and transport. VRAM is the highest server process reading immediately after a request. Load-time spikes are outside that measurement.
- In the v0.1.0 default run, 223 of 325 tree steps actually branched. The verifier took 99 edges to a child other than its parent's first child. Output length can differ even if the final answer matches, because reasoning counts toward generated tokens.

| Profile | Eight public prompts, pooled tok/s | Eight prompts, wall s | Two Korean conversations, wall s |
|---|---:|---:|---:|
| stock | 44.5 | 49.11 | 11.69 |
| chain | 89.4 | 26.75 | 6.84 |
| hybrid16 | 115.6 | 21.57 | 5.88 |
| hybrid32 | 117.9 | 21.23 | 6.09 |
| wide16 | 115.1 | 21.65 | 5.91 |

The eight short prompts come from the [pinned upstream benchmark](https://github.com/NevermindNilas/glimmer-turbo/blob/37769c21b5dd7a5bb2115a127153a37ac525bb2d/bench/bench.py). Each generated 256 tokens at temperature 1, top-p 0.95, top-k 64. The cap truncates answers and these timings do not measure correctness. The 90,000-character context case was excluded. The two Korean requests used temperature 0, seed 104 and a 4,096-token cap. They produced different text across builds.

One measured pass per profile, without a confidence interval. A small difference between tree sizes may be noise. Upstream's RTX 3090 figures used different workloads and settings. [Per-request CSV](performance/titan-rtx.csv) · [Profile totals](performance/titan-rtx.json)

## Quality

A separate set of 188 tasks per configuration compared stock and wide16. Each ran 193 generation requests because the three simulated tool workflows take multiple turns. No response was empty or truncated. Neither runner made external tool calls.

| Check | Reference | SM75 |
|---|---:|---:|
| Reading, both option orders correct | 40/40 | 40/40 |
| Korean short answer, advanced | 15/16 | 16/16 |
| Korean inflection, spelling, spacing | 18/24 | 19/24 |
| Routing / JSON schema / multi-turn tools | 6/6 · 4/4 · 3/3 | 6/6 · 4/4 · 3/3 |
| JavaScript tasks passing all checks | 5/5 | 5/5 |
| Writing, one blinded AI reviewer | 5.58/6 | 5.67/6 |
| Temperature 1 JSON, both seeds correct | 8/8 | 8/8 |
| Synthetic Korean business cards, whole card | 7/8 | 7/8 |
| Receipt, exact keys | 1/2 | 1/2 |

- **Text (162)** includes 40 reading items each in two answer orders, 24 short answers, 16 advanced items, 24 writing prompts and 18 practical tasks. The target was low effort, temperature 0, seed 42. Korean and JS tasks allowed 2,048 tokens, other text cases 1,024 per turn. Both builds passed 150 original JS execution cases and 500 supplemental cases on the same five generated functions. Tests include return values and input preservation.
- **Writing** was reviewed with engine identities hidden in randomized A/B order. A single AI reviewer scored meaning, Korean expression and instruction following from 0 to 2 each. Fifteen outputs were identical. The small score difference is subjective. Replays leave writing ungraded for independent review using the [Korean rubric](quality/rubric.md).
- **Sampling (16)** repeats eight JSON questions using seeds 17 and 91. Whitespace can differ. The two seeds are paired observations of the same questions.
- **Vision (10)** uses batch 512 on both builds. The two receipt requests use the same image. Free JSON used `till_number` instead of `till` on both builds. Schema-constrained JSON passed. Both extracted 42/42 printed field values on eight synthetic business cards, but filled one absent company with a partner's name. Card limits were 256 tokens with seed 91.
- **Limits** include one hardware configuration, a small sample and shared errors. Of 138 automatically checked main tasks, two changed from fail to pass (H12, K08) and none from pass to fail. These results do not establish identical output distributions. The 16 timing tasks are outside this count.

[Scores by task](quality/titan-rtx.csv) · [Quality summary](quality/titan-rtx.json). In the quality JSON, `tree` denotes the port. Ordered request digests cover the normalized request JSON, or the fixed scenario for a multi-step tool task. The tables omit machine paths, prompts from outside the fixtures, private reasoning and server logs.

## Reproduce v0.1.0

Use the v0.1.0 tag for the original binary or set `GLIMMER_PREFILL_MODE=legacy` on v0.2.0 to use the earlier prefill and checkpoint logic. The historical pooled decode values count the first token. The new [prefill report](prefill/README.md) excludes the first token of each request from decode throughput.

Run commands from the repository root. Use Python 3.11+ with SQLite. The optional JS grader was tested on Python 3.12. In one terminal start a fresh server for each profile.

```bash
export GLIMMER_PREFILL_MODE=legacy
CHAT_DATE=2026-12-23 ./run.sh
# Other profiles, one at a time, after Ctrl+C
CHAT_DATE=2026-12-23 BATCH=512 MODE=chain ./run.sh
CHAT_DATE=2026-12-23 BATCH=512 NODES=16 ./run.sh
CHAT_DATE=2026-12-23 BATCH=512 NODES=32 ./run.sh
CHAT_DATE=2026-12-23 BATCH=512 MODE=stock BASELINE_BIN=/path/to/llama-server ./run.sh
```

For stock supply a Glimmer and DFlash2 capable llama-server with its own CUDA libraries on the loader path. Choose the correct backend using the runner's own environment. The reference binary is not distributed here.

In another terminal, use unique output names per run.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r benchmarks/requirements.txt
python benchmarks/driver.py perf results/default-perf.jsonl
python benchmarks/driver.py text results/default-text.jsonl
python benchmarks/driver.py sample results/default-sample.jsonl
# Restart the server with VISION=1 and the matching projector for this part
python benchmarks/driver.py vision results/default-vision.jsonl
```

To check just the first request add `--limit 1`. The driver targets loopback on `PORT` (default 18279). It saves final answers, parsed calls, timings and request hashes to a new file. For JavaScript scoring, install `benchmarks/requirements-js.txt` and add `--check-js` to the text run. This opt-in flag executes generated code in QuickJS with memory, stack and time limits. Use an isolated environment without sensitive data. Review the writing tasks separately.

Use `python3 tests/check_results.py` to cross-check the published tables offline. GPU timing is never part of that check.
