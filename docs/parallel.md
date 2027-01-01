# Concurrent text requests on one Turing GPU

The default launcher still uses one slot and no host prompt cache. Multiple slots let independent clients use the same model process. The sum of their active histories, draft trees and outputs must fit in the context pool. For example, four slots with `CTX=262144` share 262,144 tokens. Leave room for each reply.

Build in a fresh directory. The cache layout, mask format and server code changed together. Reuse the GGUFs from the previous release with `MODELS=/path/to/models`.

## Try it locally

Start a dedicated test server from the repository root.

```bash
CTX=262144 SLOTS=3 ./run.sh
```

In a second terminal, send different conversations concurrently. This checks recall in reverse order and reports aggregate generated tokens per second including the prompt phase. It uses three independent batches of 512-token prompts with 512-token output targets. Fixed output lengths are for timing only.

```bash
python3 tests/parallel.py --slots 3
```

Stop the server before changing settings. The following runs use the same request shape. Use one command per run and repeat the client command each time.

```bash
CTX=262144 SLOTS=3 MODE=chain ./run.sh
CTX=262144 SLOTS=3 MODE=tree ./run.sh
CTX=262144 SLOTS=3 MODE=tree CACHE_RAM=2048 ./run.sh
```

The last run allows up to 2,048 MiB for saved prompts in host memory. Its benefit depends on repeated histories. The fixed-length requests explicitly disable prompt reuse. Test the cache separately by switching among chats with a common system message, then returning to a previous chat. Check `timings.cache_n` alongside the answer. A similar system message alone should not cause the server to restore a large unrelated chat.

## Reusing a common document

On v0.5.0, `SLOTS=4 CTX=262144 ./run.sh` enables cross-slot prefix copying for optimized text. Submit concurrent chat completions with `"cache_prompt": true`. Put shared material first. Different system messages or an early user-specific value shorten the reusable run of tokens. The source request needs to be processing input when the next request can use its state. The server evaluates a private suffix for each recipient.

Look for `glimmer_prefix_copy=1` at startup and `glimmer_prefix restored` in the server log. Check the actual count in `timings.cache_n`. To compare with copying disabled, restart with `SLOTS=4 CTX=262144 GLIMMER_PREFIX_COPY=0 ./run.sh`. The default one-slot server cannot copy from another slot. On the [four-client benchmark](../benchmarks/prefix/README.md), the best batch-time reduction of 67.3% required a shared 7,675-token prefix. Different 4K documents saw a 1.6% difference.

The default copy path uses temporary host memory even when `CACHE_RAM=0`. The [v0.7.0 session guide](sessions.md) covers opt-in on-device copies and separate snapshot budgets. The largest measured transfer for 7,675 tokens needed about 133 MiB. Clients on the same server must trust each other. Disable copying for independent workloads that must avoid cross-request reuse.

## Controls

| Setting | Default | Effect |
|---|---:|---|
| `SLOTS` | 1 | One to four text slots or up to two [vision slots](vision.md). The launcher enables unified KV automatically above one unless repeatability mode is enabled. |
| `GLIMMER_PREFIX_COPY` | 1 for 2–4 optimized text slots | Reuse an identical leading sequence from an active request. Set to 0 to opt out. |
| `GLIMMER_SWA_EARLY` | 0 | Extra reuse within a single slot. May change outputs. |
| `SPEC_TREE_TOTAL` | 32 | Target number of nodes across the active draft trees. Multiples of eight from 8 through 64. The server reserves at least eight per generating slot when space allows. |
| `NODES` | 16 | Per-tree cap. Actual trees may be smaller. |
| `CACHE_RAM` | 0 | Host prompt cache limit in MiB from 0 through 8192. Zero disables this cache. Per-slot SWA checkpoints and model buffers use additional memory. |
| `GLIMMER_CHAT_CACHE` | 1 with RAM cache | With a positive cache limit, set to 0 to compare the standard cache rules. |
| `GLIMMER_SWA_PERIODIC` | 1 for optimized text | Periodic checkpoints for edits in the same slot. Independent of the host cache limit. |

A batch with two generating slots can verify up to 16 nodes each at the defaults. Three can verify up to ten each and four up to eight each. If there is insufficient KV space for the entire verification step the server can fall back to linear drafts. Verify real tree activity in the per-slot `glimmer_verify` logs. For a slower diagnostic run, set `LLAMA_TREE_CHECK=1` to check committed positions.

The server uses the same Q8 KV format, target and DFlash2 draft GGUFs. The port keeps its own SM75 prefill kernels. On a mixed batch the input width can trigger 8-bit activations for rows from a generating request too. Concurrent requests can change generated text and tool calls. Slots share a server and provide no access control. Keep the listener on loopback and use trusted clients. For sensitive workloads leave `CACHE_RAM=0`. The stock baseline requires one slot. The vision profile supports up to two slots and requires `CACHE_RAM=0`.

The implementation combines [KarmaKomodo's multi-slot trees](https://github.com/NevermindNilas/glimmer-turbo/pull/8) and [chat cache](https://github.com/NevermindNilas/glimmer-turbo/pull/5) with the [long-chat restore fix](https://github.com/NevermindNilas/glimmer-turbo/commit/61394a6f0b39f3323e7820e6b04cbd800b418193) reported by router0mail. See the [SM75 implementation notes](architecture.md) for the tiled attention eligibility check.
