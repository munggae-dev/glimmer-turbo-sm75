# Roadmap

[한국어](roadmap.ko.md) · [Changelog](../CHANGELOG.md) · [Setup and tests](sessions.md) · [Vision guide](vision.md)

## v0.7.0 · Long contexts and session management

The goal is to reprocess less input when resuming long conversations in two slots and to shorten the wait for the first response after an idle unload. See the [session checks](../benchmarks/sessions/README.md) and the [two-slot comparison](../benchmarks/two-slot/README.md).

| Area | Implementation and checks |
|---|---|
| Warm start | Reuse only explicitly designated static system instructions and tool definitions. Compare restoring state after a reload with computing the same prefix again. |
| KV cache management | Track which state can be restored after edits and conversation switches. Recompute if target and DFlash2 draft positions disagree. |
| Text before images | Reuse only matching text before the first image in either prompt. Verify that different images and their answers stay isolated. |
| On-device state copies | Compare direct GPU copies of slot KV with the host transfer path. Measure copy latency and total request time. |
| Long prompts with images | Check 32K, 128K and near the shared 256K limit. Record actual token counts including image positions, space for replies, accuracy and memory use. |
| Automatic slot assignment | Vary slot assignment and arrival order on identical inputs. Compare the first output difference, final correctness and latency. |

## Request-only TODO

- [ ] **Three or four vision slots** are a possible extension. We will start work only upon a [separate request](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/new). Vision currently supports one or two slots and text supports one to four.
