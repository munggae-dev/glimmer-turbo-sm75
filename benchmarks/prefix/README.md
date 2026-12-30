# Shared prompt prefixes on TITAN RTX

**The 67.3% reduction was the best observed time saving for a batch of four simultaneous requests.** It came from one run with 7,675 identical leading tokens out of 8,192 per request. All four replies finished in 8.335 s versus 25.526 s on v0.4.0. This result describes end-to-end batch time. Individual generation speed and ordinary single-client use are separate measurements.

## How much of the input matches?

One Linux TITAN RTX 24 GiB, four text slots on both versions. Each trial sent four requests concurrently. The clock ran from the first submission to the last reply. The table reports mean batch duration across trials.

| Input per request | Identical leading tokens | Trials | v0.4.0 | v0.5.0 | Time saved |
|---|---:|---:|---:|---:|---:|
| 4,096 · different documents | 150 | 3 | 12.248 s | 12.054 s | 1.6% |
| 4,096 | 270 | 1 | 12.087 s | 11.579 s | 4.2% |
| 4,096 | 2,043 | 3 | 12.707 s | 8.773 s | 31.0% |
| 4,096 | 3,835 | 3 | 13.065 s | 4.842 s | 62.9% |
| 8,192 | 7,675 | 1 | 25.526 s | 8.335 s | 67.3% |
| 512 | 379 | 3 | 2.383 s | 1.966 s | 17.5% |
| 4,096 · two independent pairs | 3,835 per pair | 1 | 12.437 s | 7.048 s | 43.3% |
| 2,048 · identical prompts | 2,048 | 1 | 6.849 s | 2.950 s | 56.9% |

- With 3,835 shared tokens, each batch evaluated 4,879 input tokens instead of 16,384. The four clients received their first visible text in a median of 4.748 s versus 12.786 s. Total output, including reasoning, was 1,653 versus 1,674 tokens across three trials. Aggregate output rose from 42.71 to 113.79 tok/s. The same four prompts **sent sequentially to one v0.4.0 slot** took 6.441 s on average, as the slot could already reuse previous work. Relative to that baseline, four v0.5.0 slots saved 24.8%.
- Different 4K documents reused zero tokens across slots. Their median first streamed token took 10.448 s versus 9.600 s. A one-slot v0.4.0 server completed the four prompts sequentially in 10.589 s on average. Outcomes depend on workload, arrival order and output length.
- The separate uncached coding control generated 512 tokens per request, with 12 requests at each slot setting. Aggregate throughput was 138.56 → 138.54 tok/s with one slot and 272.81 → 261.86 tok/s with four slots (−4.0%). Four-slot timings varied across runs. Replaying the first four inputs took 7.554 → 7.507 s. The replay is excluded from the table and CSV.
- In additional four-client checks using automatic slot assignment, tool selection took 3.068 → 1.804 s. Four lookups against one log took 10.629 → 3.901 s. Each group ran once. Both versions passed all eight checks. Tools were simulated.

## Configuration and quality

The test used the same Muse Glimmer 1.5 30B INT4 target, DFlash2 draft, Q8 KV, 1,536-token batch, 32-node tree budget, zero host prompt cache and **262,144 tokens of shared context capacity**. The longest individual input in this sweep had 8,192 tokens. The model was warm. Each case started with cleared slots. The client used local Unix sockets, temperature 0, seed 42 and low reasoning effort. Measurements include any thermal throttling.

For the prefix sweep, the client sent synthetic build records with a release code and a request number. We checked both numbers in order with a 256-token output cap. Prompts were identical across builds after templating. v0.4.0 passed 130/131 checks. One four-slot request in the 2,043-token case exhausted its output budget before visible text. We counted the miss and its full duration. Restricting that case to the two fully completed trials gives 30.4% time saved. v0.5.0 passed 131/131. In a separate cancellation check, a receiver kept its answer when the donor disconnected after copying, and the next request on the released slot returned its own updated code.

**The v0.5.0 single-slot rows in the sweep deliberately enable the optional `GLIMMER_SWA_EARLY=1`.** With the first 2,043 tokens matching, four sequential 4K requests took 11.495 → 9.183 s on average. Median time to first visible text on the nine follow-up requests fell from 2.703 to 1.914 s. With the first 3,835 tokens matching, both versions reused the entire prefix and took about 6.44 s per batch.

We separately repeated 226 scored tasks (231 calls) with prompt caching enabled. The default one-slot configuration matched v0.4.0 on final text, tool calls, stop reasons, lengths and reuse counts, scoring **214/226**. With early reuse enabled the score fell to **211/226** (four losses and one gain). Repeating the full sequence after cooling gave the same outputs and scores. The optional setting reduced input processing time by 29.1% but increased output length by 1,335 tokens. Total client time fell only 1.9%, from 253.78 to 248.89 s. The scored inputs were all below the early checkpoint threshold. The changed answers occurred with direct reuse of live state. These checks do not establish a general accuracy rate.

## Inspect the measurements

[requests.csv](requests.csv) includes the 310 synthetic requests across both builds. The automatic-slot checks and the separate 226-task suite are excluded. The `fixed` rows use the uncached coding control. The other cases use `cache_prompt=true` and explicit slot IDs. Four requests ran sequentially for a single slot, or one per active slot for 2–4 slots. The two- and three-slot cases ran once each. Timing excludes loading and warm-up.

`match_limit` is the longest exact prefix with an eligible earlier or concurrent input, including the template. `cached` counts tokens actually skipped. Identical prompts retain one private token. `first_token_s` can include reasoning, while `first_visible_s` measures reply text where available. `batch_s` is repeated across the members of a batch. Count it once per version, slot count, case and trial. Divide total generated tokens by summed batch time for aggregate throughput. For per-request decode, subtract one output token per request and divide by summed server decode time.

From the repository root, run `python3 tests/check_prefix.py` to verify the input pairs and recompute the figures without a GPU. See [launcher settings](../../docs/parallel.md) and the [copy policy](../../docs/architecture.md#prompt-prefix-reuse).
