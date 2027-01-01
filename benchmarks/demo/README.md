# Glimmer on one TITAN RTX

## One slot · Decode only

[![Single-slot English generation at 1×](decode-en.gif)](decode-en.md)

[English excerpts](decode-en.md) · [한국어 단일 슬롯](decode-ko.md) · [All twelve trials](decode.csv) · [Recorder](record_decode.py)

Each server ran one text slot with shared model files, DFlash2, Q8 KV, a 262,144-token allocation, batch 1,536, temperature zero, seed 42 and no prompt reuse. The recorder renders the same chat prompt with low effort, completes the public answer header in the input and streams a 512-token continuation from `/completion`. The replay aligns the first generated tokens. The engine generates that first token during prefill, so the rate is 511 divided by server decode seconds. No prefill or network wait is added to this rate.

| Text | Stock Glimmer | Turbo v0.7.0 |
|---|---:|---:|
| Korean | 24.35 tok/s | 59.60 tok/s |
| English | 33.97 tok/s | 87.48 tok/s |

These are medians of three runs per engine and prompt. Each GIF shows the corresponding median run. Tokenized inputs matched within each language, and outputs differed between engines. A UTF-8 character may span several tokens. Each recorded chunk stores its arrival time in microseconds, cumulative token count and the text actually delivered. These excerpts end at the output cap. No quality score is assigned.

To reproduce the measurement, use the [launch commands](../two-slot/README.md#launch-commands) with `SLOTS=1` on both servers and omit `-kvu` on the stock command. Keep the same template date and context. Run `python3 benchmarks/demo/record_decode.py results/stock-solo` in a second terminal. After switching engines, use `results/turbo-solo`. Pick the median `decode_ms` file of the three for each engine and language, naming it `stock-decode-ko.json`, `turbo-decode-ko.json` or the corresponding `-en.json`.

## Two slots · Concurrent stories

[![Two-slot English generation at 1×](pair-en.gif)](pair-en.md)

[English stories at 1×](pair-en.md) · [한국어 소설과 측정값](pair-ko.md) · [Two-slot benchmark](../two-slot/README.md) · [2슬롯 벤치마크](../two-slot/README.ko.md)

[Separate 512-token fixed-length replay](pair-fixed-en.gif)

[한국어 고정 길이 GIF](pair-fixed-ko.gif) · [Stock trace](stock-pair-fixed.json) · [Turbo trace](turbo-pair-fixed.json)

Each engine ran separately with two active text slots on the same GPU. The clocks align at the first submission. Slot 1 and Slot 2 in the GIF correspond to server IDs 0 and 1. We sent the second request about 50 ms later, observed both slots active in `/slots` and checked the final accounting. All cases use the same INT4 model, DFlash2 draft, template, Q8 KV, 256K shared allocation, 1,536-token batch, low reasoning effort, temperature zero, seed 42 and no prompt reuse. Timings exclude loading and warm-up. The new session features are off.

| Workload | Stock Glimmer | Turbo v0.7.0 | Aggregate throughput ratio |
|---|---:|---:|---:|
| 512 output tokens per slot | 1,024 in 14.053 s · 72.87 tok/s | 1,024 in 5.185 s · 197.48 tok/s | 2.71× |
| Two Korean stories | 1,239 in 29.664 s · 41.77 tok/s | 1,155 in 11.219 s · 102.95 tok/s | 2.46× |
| Two English stories | 796 in 17.365 s · 45.84 tok/s | 793 in 5.914 s · 134.09 tok/s | 2.93× |

The headline rate divides all generated tokens, including reasoning, by the time from first submission to last completion. Each slot's decode rate divides its output count minus one by server decode time. Per-slot first text and completion times start at that slot's own submission. The separate [repeated fixed-length tests](../two-slot/fixed.csv) generate 256 tokens per slot.

The fixed replay counts token IDs as the server delivers them. It uses two different 512-token coding prompts with early stopping disabled. These are timing continuations without an answer key. The story replays show only visible `delta.content`, with no invented intermediate text. Each story finished naturally with a 2,048-token limit. Its length can differ between runs. The text replays sample recorded times every 50 ms. The separate fixed-length counter uses 100 ms. Each holds the last frame for two seconds.

## Reproduce the paired captures

Use a dedicated idle server. [Start each engine](../two-slot/README.md#launch-commands) separately. In another terminal run the matching command once per server. The recorder creates new traces and refuses to overwrite existing files.

```bash
python3 benchmarks/demo/record_pair.py results/stock
# After switching servers
python3 benchmarks/demo/record_pair.py results/turbo
```

Each run writes `pair-fixed.json`, `pair-ko.json` and `pair-en.json`. For a local rendering experiment, copy the recorder's files into a separate directory beside a copy of [render_pair.cjs](render_pair.cjs), prefixing each filename with `stock-` or `turbo-`. The renderer needs Node 20+, `playwright-core`, Chrome, FFmpeg, Lato and Noto Sans CJK KR. Set `CHROME` to override `/usr/bin/google-chrome`.

From the repository root, check the published traces and regenerate the GIFs with the following commands. The renderer replaces its output GIFs. It makes no network requests.

```bash
python3 benchmarks/demo/check_pair.py
for lang in ko en; do
  node benchmarks/demo/render_pair.cjs "$lang" decode
  node benchmarks/demo/render_pair.cjs "$lang" story
  node benchmarks/demo/render_pair.cjs "$lang" fixed
done
```

## Earlier single-slot story comparison

[![Long-form chat output at its original speed, including time to first text](story-en.gif)](story-en.md)

[English text](story-en.md) · [한국어 원속도 GIF](story-ko.gif) · [한국어 소설 전문](story-ko.md)

A lighthouse keeper on the Moon hears ocean waves on the radio. We asked both engines to write a story about the discovery. Each language has its own prompt. Within each pair, the requests and templated input token hashes match. The stories differ in length and content. The times below describe these particular replies.

| Language | Engine and trace | Length | First visible text | Full request | Visible tokens¹ |
|---|---|---:|---:|---:|---:|
| English | [Stock Glimmer](stock-story-en.json) | 571 words | 0.809 s | 26.309 s | 738 |
| English | [Turbo v0.5.0](turbo-story-en.json) | 750 words | 0.378 s | 12.879 s | 960 |
| Korean | [Stock Glimmer](stock-story-ko.json) | 822 characters | 2.720 s | 23.916 s | 475 |
| Korean | [Turbo v0.5.0](turbo-story-ko.json) | 862 characters | 2.368 s | 11.796 s | 503 |

¹ We tokenized the visible replies after timing ended. English word counts use whitespace. Korean character counts include spaces and line breaks. The server's `generated_tokens` also includes reasoning. All replies stopped naturally before the 2,048-token cap.

## Timing and display

The two servers ran separately on one Linux TITAN RTX with identical Muse Glimmer 1.5 30B INT4 and DFlash2 weights, 8,192 tokens of context, one slot, temperature 0, seed 42, low reasoning effort and prompt reuse disabled. Stock uses the unmodified Ollama-bundled llama-server. Turbo uses the [v0.5.0 release](https://github.com/munggae-dev/glimmer-turbo-sm75/releases/tag/v0.5.0). The single-slot demo does not exercise multi-slot prefix copying.

Each clip places the two request submissions at time zero after warm-up. The text comes directly from `delta.content` in the streamed responses. A chunk can contain part of a token or several tokens. The GIF uses a 20 ms display grid, combines events within each interval and skips duplicate frames while preserving elapsed time. It keeps at least four prior lines on screen when the viewport advances. The finished stories stay visible for 1.6 s before the loop repeats. No part of the request is accelerated or skipped.

In a preliminary English prompt asking for about 400 words, the stock server took 23.06 s to start displaying text and 25.42 s to finish. We removed the word target for both engines so the English clip shows a longer stretch of writing. The recordings shown here are complete runs of the revised prompt. The separate fixed-length test below controls output length.

## Earlier example · Python binary search

[Original speed from submission](speed.gif) · [Slow playback from first text](stream.gif)

The same short coding prompt produced identical replies on both engines.

> Write iterative binary search in Python as search(a, x). Return the index or -1. Use short variable names and keep lines under 36 characters. Only the function, no comments or Markdown.

| Engine | First visible code | First text to completion | Full request |
|---|---:|---:|---:|
| [Stock Glimmer](stock-chat.json) | 2.039 s | 0.337 s | 2.376 s |
| [Turbo SM75 v0.5.0](turbo-chat.json) | 0.927 s | 0.171 s | 1.097 s |

Both returned the same 12 lines of Python, byte for byte. The server reported 192 input tokens, zero cached tokens and 288 generated tokens per request, including reasoning. Both stopped naturally before the 1,024-token limit. This is a single example. Timing varies with the task and hardware.

Each JSON file records the request and the visible `delta.content` pieces from `/v1/chat/completions` as `[microseconds since submission, text]`. Only the visible answer is displayed. A streamed piece can contain part of a token or several tokens. The 83 nonempty pieces arrived in six bursts on each engine. The renderer appends those pieces in order, including whitespace and line breaks. It adds syntax colors, a cursor and line numbers. The code sometimes appears several words at once.

The [slow Python clip](stream.gif) starts each side at its own first visible text and slows both by 10×. The [real-time clip](speed.gif) also shows the wait before the first text. Frames sample the traces every 40 ms of playback for the slow clip and 20 ms for the real-time clip. Both pause on the completed answer across the loop boundary. The footer always shows measured request times.

The model, template, GPU, 8K context, single slot, DFlash2 and sampling settings match the configurations described below. We used a warm server and disabled prompt reuse. The comparison includes the entire runtime. Cross-slot prefix copying is inactive with one slot.

## Separate fixed-length benchmark

The following three requests measure throughput under a fixed output budget. They are independent of the chat replay above. The [stock](stock.jsonl) and [Turbo](turbo.jsonl) timing files contain token arrival timestamps and output hashes.

One Linux TITAN RTX 24 GiB ran each engine separately with a single slot. The same three coding prompts ran in sequence, one pass per engine. Each request had 512 input tokens and generated 512 tokens. We used the same Muse Glimmer 1.5 30B INT4 target, DFlash2 draft, template, Q8 KV, 8,192-token context allocation, 1,536-token batch, low reasoning effort, temperature 0 and seed 42. We disabled prompt reuse and ignored EOS to keep the lengths fixed. Both models were fully offloaded to the GPU.

| Engine | Request 1 | Request 2 | Request 3 | Total wall time | Output tok/s, including prompt |
|---|---:|---:|---:|---:|---:|
| Stock Glimmer | 9.113 s | 8.806 s | 7.805 s | 25.724 s | 59.71 |
| Turbo v0.5.0 | 3.128 s | 3.375 s | 3.684 s | 10.187 s | 150.78 |

**2.53× end-to-end output throughput** on this workload, or 60.4% less time. Each rate is 1,536 output tokens divided by the sum of the three request durations. The clocks start at client submission and include prompt processing. Model startup, warm-up and time between requests are excluded. Decode alone measured 64.05 and 162.23 tok/s using the server's decode time and excluding the first token of each request.

- **Stock** uses the unmodified llama-server bundled with Ollama, build `22089e2be`, with linear DFlash2. **Turbo** uses [v0.5.0](https://github.com/munggae-dev/glimmer-turbo-sm75/releases/tag/v0.5.0) on llama.cpp `e922afc6` with the SM75 port and 16-node DFlash2 trees. The server implementation libraries had SHA-256 prefixes `9a3baea0afcf` and `71e46469f7ed` respectively.
- This compares two complete configurations. Both new cache features were inactive. The [67.3% shared-prefix result](../prefix/README.md) compares **four concurrent clients on v0.4.0 and v0.5.0** in a different experiment.
- The input token hashes match for all three pairs. The generated texts differ, so the test measures speed only. Results vary with the prompts, accepted drafts, hardware and temperature. The stock engine ran first. The GPU temperatures immediately before startup were 32°C and 46°C, respectively.

## Reproduce

To take a new measurement, use the current repository's client scripts and the [v0.5.0](https://github.com/munggae-dev/glimmer-turbo-sm75/tree/v0.5.0) server. Run one engine at a time, stopping the first before launching the second. For stock, supply a compatible standalone llama-server with its own runtime libraries on the loader path. The example below uses the Linux Ollama CUDA 12 bundle. Change those paths for a different installation.

```bash
export CHAT_DATE=2026-12-30 CTX=8192 SLOTS=1 BATCH=1536 CACHE_RAM=0
LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:/usr/local/lib/ollama \
GGML_BACKEND_PATH=/usr/local/lib/ollama/cuda_v12/libggml-cuda.so \
BASELINE_BIN=/usr/local/lib/ollama/llama-server MODE=stock ./run.sh

# After recording the stock run and stopping its server
MODE=tree NODES=16 ./run.sh
```

In another terminal, capture a long answer with `python3 benchmarks/demo/record_stream.py --story en > my-stock-story-en.json`. Use `--story ko` for Korean. Repeat with Turbo in a separate run and save to another file. The recorder warms up before each question. It saves only visible text, timings and measurement metadata. Keep new results separate from the published files.

For the Python example, run `python3 benchmarks/demo/record_stream.py > my-stock-chat.json` for stock and `python3 benchmarks/demo/record_stream.py > my-turbo-chat.json` for Turbo. The client uses `PORT` (default 18279) on loopback, warms up with a short question and records one chat completion. It keeps only visible text, arrival times and measurement metadata. Inspect new output before publishing it.

For the separate fixed-length test, restart the corresponding server and run `python3 benchmarks/demo/record.py > my-stock.jsonl` or `python3 benchmarks/demo/record.py > my-turbo.jsonl`. This client warms up on input 999 with a 64-token output target, then records indices 0, 100 and 200 from [tests/parallel.py](../../tests/parallel.py).

From the repository root, `python3 benchmarks/demo/check.py` checks all six chat traces and recomputes the fixed-length results without a GPU. To regenerate the story GIFs, run `python3 benchmarks/demo/render_story.py` with Pillow, Lato and Noto Sans CJK installed. Use `--lang en` or `--lang ko` to render a single language. The older Python GIFs use `python3 benchmarks/demo/render.py` with Pillow, Lato and Ubuntu Mono.
