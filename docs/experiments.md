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

## 0.6.3 · Per-request verification budget

`GLIMMER_TREE_POLICY=adaptive` chooses an 8- or 16-node cap on the existing DFlash2 verification tree. It leaves the draft model's 15-token proposal block intact. The sampler and acceptance rules are unchanged. A change in verification width can still change rounding and generated text. The default `static` keeps v0.6.0's configured ceiling, context-aware growth and shared tree budget.

Use `MODE=tree NODES=16`, greedy text completions and a fixed seed. `GLIMMER_REPRO=1` excludes adaptation. During prefill, mixed workloads involving media or sampling, and steps with less room than a full draft, the normal ceiling applies. If the existing slot share or available KV space cannot support a 16-node tree, the controller never overrides those limits.

The controller compares elapsed time per committed token from proposal preparation through tree acceptance. Shared steps include the peer's work. Each request keeps separate histories for solo and concurrent generation. It starts with 16 rounds at the 16-node cap. When this tree commits over four tokens per round on average, it stays on that cap for another 16 rounds. Otherwise the controller samples the other cap for four rounds and compares total elapsed time divided by total committed tokens. It requires over 8% lower cost to switch and then holds the chosen cap for 32 rounds before reassessing. Cancellation, completion or slot reuse resets the controller. Optional `GLIMMER_TREE_TRACE=1` prints timing, cap and actual node counts without prompt content. The summary line `glimmer_budget` counts measured rounds per cap.

```bash
SLOTS=2 CTX=262144 GLIMMER_TREE_POLICY=adaptive ./run.sh
# In a second terminal
python3 tests/experiments.py draft
```

Compare against a fresh default server and a separate `NODES=8` server. The script uses one or two requests, 512 and 4,096 input tokens and a fixed output of 384 tokens. Compare elapsed time and output hashes separately. For accuracy use the benchmark driver in addition to this timing check.

## Scope

All new scheduling and kernel controls are optional. For concurrent interactive use, try slot protection and yielding independently first. To investigate timing-sensitive differences, run the repeatability check separately. The repeatability profile halves the per-slot limit at two slots, so adjust any client's advertised per-request context accordingly. The server's host-side image cache and the shared chat cache are separate from the model's KV memory.
