# Two-slot benchmark on one TITAN RTX

[한국어](README.ko.md) · [Two live stories](../demo/pair-en.md) · [Korean stories](../demo/pair-ko.md) · [Measurements](#fixed-output-throughput) · [Launch commands](#launch-commands)

[![Two slots, 512 tokens in and 512 out per slot. Stock finished in 14.05 s and Turbo in 5.19 s.](../demo/pair-fixed-en.gif)](../demo/README.md)

**Two simultaneous coding prompts, 512 generated tokens each.** In this one warm replay stock generated 1,024 tokens in 14.05 s and Turbo finished in 5.19 s. The aggregate rates were 72.87 and 197.48 tok/s, or 2.71× on this pair. The 1× clock includes input processing and a 50 ms stagger. The [trace and replay notes](../demo/README.md) also cover the variable-length stories in the main README.

## Fixed output throughput

With 256 output tokens per request, v0.7.0 delivered **2.37×** stock throughput at 512 input tokens and **2.24×** at 4,096. The numbers below pool all trials. This is a separate workload from the 512-output-token replay.

| Engine | Input per slot | Pairs | Aggregate tok/s | Pooled decode tok/s | Median TTFT ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock | 512 | 3 | 64.82 | 39.61 | 1,153 |
| v0.6.3 | 512 | 3 | 155.76 | 90.14 | 374 |
| v0.7.0 | 512 | 3 | 153.76 | 89.36 | 392 |
| Stock | 4,096 | 2 | 30.82 | 32.14 | 8,577 |
| v0.6.3 | 4,096 | 2 | 71.12 | 69.12 | 3,441 |
| v0.7.0 | 4,096 | 2 | 68.97 | 67.78 | 3,590 |

- The [timing client](../../tests/vision_timing.py) uses two different coding prompts per trial. Both slots started before the first reply token. Each client generated exactly 256 tokens with early stopping disabled. The input token sequences matched in all ten cases across engines. The two Turbo versions had ten matching output digests. Stock and v0.7.0 had zero. The fixed continuations have no answer key.
- In [fixed.csv](fixed.csv), sum generated tokens and divide by the sum of `pair_s`, counting each pair once. Per-client pooled decode divides total output minus one token per call by summed engine decode seconds. Median time to first token (TTFT) uses the first streamed output and may include reasoning. Both clients share the GPU, so two individual decode rates do not add up to end-to-end throughput.
- The [separate recall test](recall.csv) switched between automatic and pinned slots and reversed arrival order. Each engine answered 16/16 correctly. The fixed runs began at 55°C for stock, 32°C for v0.6.3 and 58°C for v0.7.0. The small differences between the Turbo versions need more samples at matched temperatures.

## Paired accuracy and speed

The two-slot servers processed the same 226 tasks in pairs. Turbo reduced summed pair time by 59.2% and delivered 2.41× the aggregate output rate. Output lengths varied, so the time reduction and throughput ratio use different numerators.

| Engine | Strict passes | Calls | Generated | Sum of pair times (s) | Aggregate tok/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock | 212/226 | 231 | 42,162 | 485.12 | 86.91 |
| v0.7.0 | 213/226 | 231 | 41,431 | 198.08 | 209.17 |

| Subset | Stock | v0.7.0 |
| --- | ---: | ---: |
| Work tasks | 15/16 | 15/16 |
| Sampled public questions | 65/72 | 67/72 |
| Korean, coding and tools | 132/138 | 131/138 |
| JavaScript subtests | 150/150 | 150/150 |
| Length stops | 0 | 0 |

Request body hashes, slots, actual prompt lengths and output caps matched for 231 calls. Final text, parsed tool calls and finish categories matched on 216/226 tasks. Turbo gained history_4862, philosophy_10894, K03, K17 and lost C10b, K08, H12.

Pooled per-request decode was 71.47 tok/s on stock and 160.42 tok/s on Turbo. Aggregate throughput also accounts for prefill and the wait for the slower request.

Engine launch and release logs confirm that both slots were active in all 113 pairs on each server. Both runs began at 58°C. Stock peaked at 85°C and Turbo at 83°C. We sampled thermal slowdown on 6/2,598 and 0/848 GPU readings respectively. The clients paused between hot pairs for a total of 197.1 and 15.0 seconds, excluded from the table. Low-priority CPU work to render the replays overlapped part of the Turbo run. Each engine ran this suite once.

We sent the same 113 pairs in order, with one task per slot. Each pair started slot 1 about 25 ms after slot 0. The next pair waited for both tasks. The last three pairs each included a simulated tool conversation alongside an independent schema task. No external tools ran. On each engine, 34 calls allowed 1,024 output tokens and 197 allowed 2,048, including reasoning. The actual prompts totaled 83,080 tokens per engine with a maximum of 3,334 per call.

[quality.csv](quality.csv) has one row per call and no prompts or model text. Count a multi-step task once for accuracy. Count each `pair_s` once for throughput, including follow-up calls. `start_s` is measured from the start of that pair. The [sequential regression](../sessions/README.md#sequential-regression) used one occupied slot with vision and caching enabled and has different results. The CSV supports recomputing this run's totals. The entire local question set is not bundled.

## Conditions and limits

2027-01-02, Linux, one TITAN RTX (24 GiB, SM75), Muse Glimmer 1.5 30B INT4 Q4_K with the matching DFlash2 draft. Each server ran alone. Both used 2 text slots with unified Q8 KV, a shared 262,144-token allocation, batch and microbatch of 1,536, temperature zero, seed 42, low effort, a template date of 2026-12-24 and prompt reuse disabled. Times exclude model load, warm-up, thermal pauses and inter-pair gaps. Two active clients share the context and compute capacity. The full context window was not exercised.

**Stock** was the unmodified llama-server bundled with Ollama, build `22089e2be`, using linear DFlash2. **Turbo** used a 16-node tree on the pinned llama.cpp build, with no optional session features enabled. The loaded implementation libraries had SHA-256 prefixes `9a3baea0afcf`, `c60832a92137` and `380f58cbe2e0` for stock, v0.6.3 and v0.7.0 respectively. These measurements compare complete engines. They do not isolate an individual release feature.

## Launch commands

Start in the v0.7.0 project directory with [installation](../../README.md#linux) complete. Use a dedicated idle GPU and stop each server before starting the next. Stock requires your own compatible, unmodified llama-server with working multi-slot DFlash2. The stock path in `run.sh` is restricted to one slot. For these measurements we invoked the bundled binary directly. Adjust the library paths for your installation.

```bash
export PORT=18279 CHAT_DATE=2026-12-24 SLOTS=2 CTX=262144 BATCH=1536 CACHE_RAM=0
. ./versions.env
runtime=/usr/local/lib/ollama
LD_LIBRARY_PATH="$runtime/cuda_v12:$runtime" \
GGML_BACKEND_PATH="$runtime/cuda_v12/libggml-cuda.so" \
"$runtime/llama-server" --offline --no-ui --timeout 3660 \
  --host 127.0.0.1 --port "$PORT" --alias muse-glimmer-1.5-30b \
  -m "models/$TARGET" -md "models/$DRAFT" --device CUDA0 --spec-draft-device CUDA0 \
  -ngl 999 -ngld 999 --spec-type draft-dflash2 --spec-draft-n-max 15 \
  -np "$SLOTS" -kvu -fa on -c "$CTX" -ctk q8_0 -ctv q8_0 --fit off \
  -t 6 -b "$BATCH" -ub "$BATCH" --load-mode mmap \
  --cache-ram "$CACHE_RAM" --no-cache-idle-slots --no-mmproj --jinja \
  --chat-template-file llama.cpp/models/templates/muse-glimmer-1.5.jinja \
  --chat-template-kwargs '{"current_date":"2026-12-24","reasoning_effort":"low"}' \
  --temp 0 --top-k 64 --top-p 0.95 --min-p 0 --seed 42 -lv 4
```

Start Turbo separately with the same weights.

```bash
CHAT_DATE=2026-12-24 SLOTS=2 CTX=262144 BATCH=1536 CACHE_RAM=0 VISION=0 ./run.sh
```

From a second terminal run the fixed test and recall test on each instance. Start a fresh instance for the replay recorder. To recheck the published statistics and GIF timing offline, use the last two commands.

```bash
python3 tests/vision_timing.py
python3 tests/slot_diagnostics.py --recall-only
python3 tests/check_two_slot.py
python3 benchmarks/demo/check_pair.py
```
