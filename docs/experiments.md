# Experimental SM75 controls

The release defaults remain available with no new variables. Start a fresh server for each configuration. Use a dedicated test instance with the matching target and DFlash2 draft. The checks below run against loopback, port 18279 by default.

## 0.6.1 · Scheduling

- `GLIMMER_SLOT_PROTECT=1` protects an idle history of at least 2,048 tokens from a small, unrelated completion. When the new prompt is at most 2,048 tokens, at most half that history and retains at most a quarter of it, prefer an idle slot shorter than 2,048. A continuation that reaches the recorded user boundary keeps its normal choice. Explicit slot IDs always win.
- `GLIMMER_BYIELD=1` lets a new short prompt use an input boundary and up to six generation steps while another long prompt is being read. The long request can give way only once, with at least one full batch of input left. The short prompt must fit in half a batch. Two independent text tasks must be active. Prefix handoffs, preemption and media prompts keep normal scheduling. This can increase long-request latency.
- `GLIMMER_REPRO=1` is for repeatability tests with greedy requests. Independent slots take turns at batch boundaries so peer tokens do not change the shape of a model call. They share the model and can both remain active, but lose batched throughput. Prompt reuse, prefix copying and yielding are disabled. Multiple slots use separate KV partitions, so a two-slot server at CTX=262144 gets 131,072 tokens per slot. DFlash2 uses linear drafts in this mode. Leave both host caches off. Use the same inputs, sampler, hardware and weights. This is not a guarantee across drivers or workloads.

```bash
# In one terminal
SLOTS=2 CTX=262144 GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 ./run.sh
# In another
python3 tests/experiments.py protect
python3 tests/experiments.py yield
```

Repeat with both switches off for a control. For the replay check start with `SLOTS=2 CTX=262144 GLIMMER_REPRO=1 ./run.sh` and run `python3 tests/experiments.py repro`. Compare output digests for the same input as slot IDs and arrival order vary. These fixed-length continuations are timing cases.

## 0.6.2 · Split prefill and CUDA graph reuse

- `GLIMMER_SPLIT_PREFILL=1` uses the 16-warp kernel on full 128-column groups and a compact eight-warp kernel on the remaining 1–64 columns. Both launches read one quantized buffer. The tail reads the original pitch with a shorter register lifetime and writes at the full columns' offset for each projection. This applies to eligible 8-bit text batches over 512 rows. Smaller batches, larger tails, 12-bit projections and image embeddings retain the previous route.
- `GLIMMER_GRAPH_BUCKETS=1` keeps separate CUDA graph keys for 8, 16, 24 and 32 rows in the first packed projection found near the start of an SM75 graph. Only the common 16- and 32-row cases retain immediate capture. Other narrow projections must repeat before capture. The existing graph compatibility tests, scratch invalidation and eviction rules remain in effect. Retaining more graph instances can cost memory.
- `GLIMMER_GRAPH_TRACE=1` logs direct execution, capture and replay for narrow packed graphs. Tracing affects timings. Turn it off for throughput comparisons. `GLIMMER_TRACE_PREFILL=1` logs the first split dispatch.

Run `python3 tests/experiments.py tile` to exercise inputs on both sides of tile boundaries. Run `python3 tests/experiments.py graph` for alternating single and paired requests. Compare digests and elapsed times against a server with the switches off. Use `tests/validate.sh` for the integer reference tests.
