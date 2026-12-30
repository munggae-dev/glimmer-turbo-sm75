# Watch Glimmer write Python

![Both engines streaming Python from the time the request was sent, at normal speed](speed.gif)

**Normal speed, starting at submission.** The two servers ran separately on one Linux TITAN RTX. The replay puts their request clocks side by side. Turbo finished before the first visible text from stock Glimmer. [Slow replay with first text aligned](stream.gif)

## One chat request per engine

> Write iterative binary search in Python as search(a, x). Return the index or -1. Use short variable names and keep lines under 36 characters. Only the function, no comments or Markdown.

| Engine | First visible code | First text to completion | Full request |
|---|---:|---:|---:|
| [Stock Glimmer](stock-chat.json) | 2.039 s | 0.337 s | 2.376 s |
| [Turbo SM75 v0.5.0](turbo-chat.json) | 0.927 s | 0.171 s | 1.097 s |

Both returned the same 12 lines of Python, byte for byte. The server reported 192 input tokens, zero cached tokens and 288 generated tokens per request, including reasoning. Both stopped naturally before the 1,024-token limit. This is a single example. Timing varies with the task and hardware.

Each JSON file records the request and the visible `delta.content` pieces from `/v1/chat/completions` as `[microseconds since submission, text]`. Only the visible answer is displayed. A streamed piece can contain part of a token or several tokens. The 83 nonempty pieces arrived in six bursts on each engine. The renderer appends those pieces in order, including whitespace and line breaks. It adds syntax colors, a cursor and line numbers. The code sometimes appears several words at once.

The [README clip](stream.gif) starts each side at its own first visible text and slows both by 10×. The [real-time clip](speed.gif) also shows the wait before the first text. Frames sample the traces every 40 ms of playback for the slow clip and 20 ms for the real-time clip. Both pause on the completed answer across the loop boundary. The footer always shows measured request times.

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

In another terminal run `python3 benchmarks/demo/record_stream.py > my-stock-chat.json` for stock and `python3 benchmarks/demo/record_stream.py > my-turbo-chat.json` for Turbo. The client uses `PORT` (default 18279) on loopback, warms up with a short question and records one chat completion. It keeps only visible text, arrival times and measurement metadata. Inspect new output before publishing it.

For the separate fixed-length test, restart the corresponding server and run `python3 benchmarks/demo/record.py > my-stock.jsonl` or `python3 benchmarks/demo/record.py > my-turbo.jsonl`. This client warms up on input 999 with a 64-token output target, then records indices 0, 100 and 200 from [tests/parallel.py](../../tests/parallel.py).

From the repository root, `python3 benchmarks/demo/check.py` verifies the two published chat replies and recomputes the fixed-length results without a GPU. To regenerate the two GIFs from the published chat traces, run `python3 benchmarks/demo/render.py` with Pillow, Lato and Ubuntu Mono installed.
