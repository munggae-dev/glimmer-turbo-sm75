# Glimmer v0.6.3 follow-up on TITAN RTX

[Option guide](../../docs/experiments.md) · [한국어 옵션 안내](../../docs/experiments.ko.md) · [Paired timing CSV](comparison-timing.csv) · [Development experiments](README.md)

**For two-slot vision, start with the defaults.** The v0.6.3 vision server and v0.5.0 text server gave the same final answers on 226 sequential tasks. Their pooled generation rates differed by 0.32%. If short requests wait behind long ones, test the scheduling switches on your own traffic.

## What ran

One Linux TITAN RTX 24 GiB, Muse Glimmer 1.5 30B INT4, DFlash2 with up to 15 draft tokens, Q8 KV, batch 1,536, a 262,144-token context allocation, temperature zero, seed 42 and low reasoning effort. The template date was fixed at 2026-12-24. Timings exclude model load, warm-up, cooling pauses and any client gateway. The tests did not fill the context pool.

- **Stock** uses the unmodified llama-server bundled with Ollama. Its 2026-12-24 run used one text slot with prompt reuse off. It already used DFlash2.
- **v0.5.0** used two text slots. **v0.6.3** used two slots with the vision projector loaded. Both Turbo runs used the same weights and template on 2027-01-01, a shared KV pool and `CACHE_RAM=0`. The v0.6.3 build and tag differ only in documentation and the original experiment CSV.
- **v0.6.3 + options** used the same two-slot vision configuration with `GLIMMER_SLOT_PROTECT=1`, `GLIMMER_BYIELD=1`, `GLIMMER_SPLIT_PREFILL=1`, `GLIMMER_GRAPH_BUCKETS=1`, `GLIMMER_TREE_POLICY=adaptive` and `GLIMMER_VISION_CACHE_MIB=64`. Repeatability mode was off. See the [launch commands](../../docs/experiments.md). The follow-up used `GLIMMER_TRACE_PREFILL=1` for path checks.

## Sequential quality and timing

The fixed suite includes 16 work tasks, 72 sampled public questions and 138 Korean language, code and tool tasks. Three simulated tool workflows bring the total to 231 calls. Each Turbo server used slot 0, one request at a time. The longest input was 3,334 tokens. Output caps were 1,024 for 34 calls and 2,048 for 197. None hit the cap.

| Configuration | Strict passes | Output tokens | Pooled decode tok/s | Summed request time |
|---|---:|---:|---:|---:|
| Stock | 212/226 | 41,593 | 85.01 | 611.54 s |
| v0.5.0 | 212/226 | 42,662 | 195.91 | 264.11 s |
| v0.6.3 | 212/226 | 42,662 | 195.28 | 265.92 s |
| v0.6.3 + options | 212/226 | 42,434 | 193.94 | 266.63 s |

Pooled decode divides the sum of output tokens **after the first token of each call** by the sum of engine decode times. Both Turbo defaults measured about 2.30× the stock generation rate. All used 83,080 input tokens in total. Turbo reused 15,970 input tokens while stock reused none. The stock run also differs in date, slot count and output length. On the 225 tasks with matching original prompts, input lengths and limits at every step, stock decoded at 84.94 tok/s, v0.5.0 at 195.69 tok/s and v0.6.3 at 195.06 tok/s. One multi-step tool conversation differed in two follow-up requests.

The two Turbo defaults matched on all 231 request bodies, input lengths and output limits. All 226 final texts, parsed calls, finish categories and output lengths matched. With the six options, final responses still matched but output lengths changed on six tasks. Internal reasoning text was not compared. The two default Turbo runs started at 29°C and 58°C respectively. These single runs do not establish a speed advantage between versions.

## Two independent clients

| Input per client | Pairs | v0.5.0 | v0.6.3 | v0.6.3 + options |
|---|---:|---:|---:|---:|
| 512 tokens | 3 | 155.03 tok/s | 155.49 tok/s | 150.81 tok/s |
| 4,096 tokens | 2 | 67.68 tok/s | 67.12 tok/s | 67.64 tok/s |
| Median time to first token, 512 | 3 | 395 ms | 394 ms | 392 ms |
| Median time to first token, 4,096 | 2 | 3,617 ms | 3,600 ms | 3,617 ms |

The runs started at 58°C, 59°C and 58°C respectively. [The timing client](../../tests/vision_timing.py) pins the slots, delays slot 1 by about 50 ms, disables prompt caching and generates exactly 256 tokens per client with EOS ignored. The first token can include reasoning. Aggregate throughput includes prefill. In the [CSV](comparison-timing.csv), divide total output by summed `pair_s`, counting that column **once per profile, input length and trial**.

All ten input token digests matched. Only two output digests matched between the two Turbo defaults in this round. In the earlier v0.6.3 run at 56°C, all ten matched v0.5.0 and the rates were 155.86 and 68.79 tok/s. The ordering at 4K changed between rounds. These fixed-length continuations have no answer key.

## Responsiveness and image reuse

| Workload | v0.5.0 | v0.6.3 | v0.6.3 + options |
|---|---:|---:|---:|
| Return to 5,080-token conversation | 3.03 s | 3.03 s | 0.29 s |
| Intervening 476-token side request | 0.41 s | 0.41 s | 0.61 s |
| First visible text of short request | 4.35 s | 4.35 s | 1.78 s |
| Long request completion | 5.24 s | 5.25 s | 5.27 s |
| Repeated card pair, median completion | — | 5.56 s | 3.91 s |

- The [protection test](../../tests/experiments.py) sent a long chat, a separate short chat, a side request sharing the long header and a return to the original chat. Each configuration ran once in this round. The option combination reused 5,079 tokens on return. Both defaults reused zero.
- The yielding test sent a 512-token question after processing began on an 8,192-token input. The table shows medians for the two slot orders. First visible text excludes reasoning.
- Both vision configurations passed 14/14 replies in seven pairs, with both slots observed active. The test mixed text and images, swapped two cards across slots for four rounds and bypassed caching for one pair. The repeated-card row uses the last two of the four card rounds. The configuration with caching logged four encoder-cache hits. Two active slots can still encode pictures sequentially.
- A separate strict extraction check scored 8/10 on v0.5.0 with one vision slot and both v0.6.3 configurations with two. It used two receipt formats and eight synthetic cards with prompt caching off.

These latency results measure a combination of switches. Use [the individual experiments](README.md) and compare one option at a time before selecting settings for another workload.
