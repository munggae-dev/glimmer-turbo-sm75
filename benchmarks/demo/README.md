# Glimmer 1.5 30B on one TITAN RTX

![Token arrivals for the three fixed-length requests played at 3× speed](speed.gif)

One Linux TITAN RTX 24 GiB ran each engine separately with a single slot. The same three coding prompts ran in sequence, one pass per engine. Each request had 512 input tokens and generated 512 tokens. We used the same Muse Glimmer 1.5 30B INT4 target, DFlash2 draft, template, Q8 KV, 8,192-token context allocation, 1,536-token batch, low reasoning effort, temperature 0 and seed 42. We disabled prompt reuse and ignored EOS to keep the lengths fixed. Both models were fully offloaded to the GPU.

| Engine | Request 1 | Request 2 | Request 3 | Total wall time | Output tok/s, including prompt |
|---|---:|---:|---:|---:|---:|
| Stock Glimmer | 9.113 s | 8.806 s | 7.805 s | 25.724 s | 59.71 |
| Turbo v0.5.0 | 3.128 s | 3.375 s | 3.684 s | 10.187 s | 150.78 |

**2.53× end-to-end output throughput** on this workload, or 60.4% less time. Each rate is 1,536 output tokens divided by the sum of the three request durations. The clocks start at client submission and include prompt processing. Model startup, warm-up and time between requests are excluded. Decode alone measured 64.05 and 162.23 tok/s using the server's decode time and excluding the first token of each request.

- **Stock** uses the unmodified llama-server bundled with Ollama, build `22089e2be`, with linear DFlash2. **Turbo** uses [v0.5.0](https://github.com/munggae-dev/glimmer-turbo-sm75/releases/tag/v0.5.0) on llama.cpp `e922afc6` with the SM75 port and 16-node DFlash2 trees. The server implementation libraries had SHA-256 prefixes `9a3baea0afcf` and `71e46469f7ed` respectively.
- This compares two complete configurations. Both new cache features were inactive. The [67.3% shared-prefix result](../prefix/README.md) compares **four concurrent clients on v0.4.0 and v0.5.0** in a different experiment.
- The input token hashes match for all three pairs. The generated texts differ, so the test measures speed only. Results vary with the prompts, accepted drafts, hardware and temperature. The stock engine ran first. The GPU temperatures immediately before startup were 32°C and 46°C, respectively.
- The GIF plays both traces at 3× speed. Each bar follows client-observed token deliveries, including any reasoning tokens. The elapsed clocks display the measured times. The result frame pauses at the loop boundary. The numbers beside the engine names are full-run rates.

## Replay or reproduce

The two input files [stock.jsonl](stock.jsonl) and [turbo.jsonl](turbo.jsonl) contain one record per request, including `arrival_us` (one client timestamp per token relative to submission) and `finish_us` (final event). They contain no prompt or completion text. To regenerate the GIF, run `python3 benchmarks/demo/render.py` with Pillow and Lato installed.

To take a new measurement, use the current repository's client scripts and the [v0.5.0](https://github.com/munggae-dev/glimmer-turbo-sm75/tree/v0.5.0) server. Run one engine at a time, stopping the first before launching the second. For stock, supply a compatible standalone llama-server with its own runtime libraries on the loader path. The example below uses the Linux Ollama CUDA 12 bundle. Change those paths for a different installation.

```bash
export CHAT_DATE=2026-12-30 CTX=8192 SLOTS=1 BATCH=1536 CACHE_RAM=0
LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:/usr/local/lib/ollama \
GGML_BACKEND_PATH=/usr/local/lib/ollama/cuda_v12/libggml-cuda.so \
BASELINE_BIN=/usr/local/lib/ollama/llama-server MODE=stock ./run.sh

# After recording the stock run and stopping its server
MODE=tree NODES=16 ./run.sh
```

While each dedicated server is running, run `python3 benchmarks/demo/record.py > my-stock.jsonl` or `python3 benchmarks/demo/record.py > my-turbo.jsonl` in another terminal. The client uses the loopback port in `PORT` (default 18279). It first warms up on input 999 with a 64-token output target, then records fixture indices 0, 100 and 200 from [tests/parallel.py](../../tests/parallel.py). Run [check.py](check.py) to compare recorded inputs with the public prompt hashes and recalculate the figures.
