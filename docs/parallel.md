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

## Controls

| Setting | Default | Effect |
|---|---:|---|
| `SLOTS` | 1 | One to four text slots. The launcher enables unified KV automatically above one. |
| `SPEC_TREE_TOTAL` | 32 | Target number of nodes across the active draft trees. Multiples of eight from 8 through 64. The server reserves at least eight per generating slot when space allows. |
| `NODES` | 16 | Per-tree cap. Actual trees may be smaller. |
| `CACHE_RAM` | 0 | Host prompt cache limit in MiB from 0 through 8192. Zero disables this cache. Per-slot SWA checkpoints and model buffers use additional memory. |
| `GLIMMER_CHAT_CACHE` | 1 with RAM cache | With a positive cache limit, set to 0 to compare the standard cache rules. |
| `GLIMMER_SWA_PERIODIC` | 1 for optimized text | Periodic checkpoints for edits in the same slot. Independent of the host cache limit. |

A batch with two generating slots can verify up to 16 nodes each at the defaults. Three can verify up to ten each and four up to eight each. If there is insufficient KV space for the entire verification step the server can fall back to linear drafts. Verify real tree activity in the per-slot `glimmer_verify` logs. For a slower diagnostic run, set `LLAMA_TREE_CHECK=1` to check committed positions.

The server uses the same Q8 KV format, target and DFlash2 draft GGUFs. The port keeps its own SM75 prefill kernels. On a mixed batch the input width can trigger 8-bit activations for rows from a generating request too. Concurrent requests can change generated text and tool calls. Slots share a server and provide no access control. Keep the listener on loopback and use trusted clients. For sensitive workloads leave `CACHE_RAM=0`. Vision and the stock baseline retain single-slot operation.

The implementation combines [KarmaKomodo's multi-slot trees](https://github.com/NevermindNilas/glimmer-turbo/pull/8) and [chat cache](https://github.com/NevermindNilas/glimmer-turbo/pull/5) with the [long-chat restore fix](https://github.com/NevermindNilas/glimmer-turbo/commit/61394a6f0b39f3323e7820e6b04cbd800b418193) reported by router0mail. See the [SM75 implementation notes](architecture.md) for the tiled attention eligibility check.
