# Two concurrent vision slots

A single Glimmer model, its DFlash2 drafter and a vision projector serve both slots. Each request may contain text, images or both. The image encoder can process images sequentially while two requests are active. Two slots do not guarantee simultaneous GPU execution of two encodes.

[TITAN RTX results and limits](../benchmarks/vision/README.md)

## Run locally

Use a fresh checkout with the [Linux build dependencies](../README.md#linux). The launcher binds to loopback. The two requests share a context pool, including their histories, output and speculative verification space.

```bash
VISION=1 ./install.sh
VISION=1 SLOTS=2 CTX=262144 GLIMMER_TRACE_PREFILL=1 ./run.sh
```

To reuse an existing model directory, set `MODELS` to its absolute path for both commands and add `OFFLINE=1` for the installer. Supply the target, draft and matching vision projector listed in [versions.env](../versions.env). Inspect `/props` for `total_slots=2` and `modalities.vision=true`. Clients that declare model capabilities need both `text` and `image` inputs. With OpenClaw, check the media preprocessing policy if you want original images to reach the model without a separate description call.

The 256K example is a pool allocation. Image resolution, long histories and other GPU processes affect available memory. Lower `BATCH` to 1024 or 512 and reduce `CTX` if needed. The text-only launcher still accepts 1–4 slots. Single-slot vision keeps the previous 512-row legacy default. Vision requires `CACHE_RAM=0`. Stock requires one slot. We will work on support for three or four vision slots only [on request](roadmap.md#request-only-todo).

## How it works

- The launcher enables tiled prefill for eligible text projections in the two-slot vision profile. An embedding input on the Glimmer graph marks the Q4_U matrix products in that microbatch. Wide marked projections reconstruct Q4_K. When a microbatch contains both text and embeddings, the conservative choice applies to the whole microbatch. The next text microbatch can use the tiled kernel again.
- This choice is part of the graph's operation parameters. The input layout already participates in llama.cpp graph reuse. Switching input paths never changes process-wide environment variables or the model weights.
- Prefix copying checks the actual media count of both requests, including conversation history. By default, either side containing media disqualifies the copy. With the v0.7.0 [session options](sessions.md), `GLIMMER_MEDIA_PREFIX=1` allows only matching text before the first media chunk in either request. The donor must still be processing a media-free prefix. Target and draft state remain private to each slot. Same-slot conversation reuse remains available.
- `GLIMMER_TRACE_PREFILL=1` logs the first dispatch of each wide path, including CUDA graph capture. For the default profile look for `tiled_prefill=8` and `embedded_prefill=q4_k`. A short input may stay below the wide threshold. Check `glimmer_prefix restored` together with the response's `timings.cache_n` for actual cross-slot copying.

## Optional image cache

Set `GLIMMER_VISION_CACHE_MIB=64` to allow up to 64 MiB of float embedding data **per slot** in host RAM. The default is zero. The supported range is 0 to 256 MiB per slot. Allocator and metadata overhead are additional. This setting is independent of the host prompt cache.

For one still image with a server-generated content digest and `cache_prompt=true`, a slot can reuse its earlier image encoder output. The projector and preprocessing configuration belong to that model instance. The cache checks the digest and row count. It evicts the least recently used data before inserting a new entry. Oversized entries, requests with several media chunks and requests with `cache_prompt=false` bypass this cache. Bypassing it leaves previous entries intact.

A hit skips the encoder. Both language models still evaluate the rows at the new position. No image embedding is written to disk by this cache. A slot can serve more than one conversation. Use trusted clients only and leave the cache disabled for sensitive workloads. Clearing the slot's prompt or destroying the instance releases its entries. The trace shows `glimmer_image_cache store` and `glimmer_image_cache hit` without logging the image or the key.

## Reproduce the checks

With the newly started server idle, run the synthetic suite from a second terminal. Use a dedicated instance because the suite assigns both slots and deliberately disconnects one stream in extended mode. It needs a shared context of at least 16,384 tokens.

```bash
python3 tests/vision.py --extended
```

The first pair compares the measured token prefix with the reuse reported by both slots. Later pairs exercise an image alongside text, swapped business cards, repeated images with different leading text, a cache bypass and text after images. Extended mode adds history replay, two images in one request, cancellation and slot reuse. With `GLIMMER_MEDIA_PREFIX=1` add `--media-prefix` to the extended test. For a negative control, leave the new session options off and launch a fresh instance with `GLIMMER_PREFIX_COPY=0` and run `python3 tests/vision.py --no-copy`. For a text-only comparison use `python3 tests/vision.py --text-only`.

For a matched timing check, run `python3 tests/vision_timing.py` once against a dedicated two-slot text server and once with the projector loaded. The test assigns each input to a specific slot and delays the second submission by 50 ms to stabilize admission order. It records input and output digests, first-token latency, prompt and decode timings, and wall time for each pair. The 256-token continuations ignore EOS and are for timing only. Use `benchmarks/driver.py vision` for the separate ten-case accuracy check.

Run the launcher checks and the cache tests without a GPU after preparing the source tree.

```bash
python3 tests/check_profiles.py
g++ -std=c++17 -Illama.cpp/tools/server tests/test-vision.cpp -o build/test-vision
./build/test-vision
```

The idea of restricting a fast path only where image rows affect it was informed by [Shale's image overlap checks](https://github.com/2954-ly/shale/blob/v0.8.2-tp2/engine/src/poly/qwen4.cpp#L4570-L4577). This implementation uses Glimmer's own input graph and llama.cpp's media chunks.
