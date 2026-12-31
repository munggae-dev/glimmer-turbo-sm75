# Two-slot vision on TITAN RTX

The Linux v0.6.0 tests used one TITAN RTX 24 GiB, Muse Glimmer 1.5 30B INT4, DFlash2 and a shared 262,144-token context. This is the allocated pool size. The tests did not fill it or run the full 226-task regression. [Setup and test commands](../../docs/vision.md)

## Mixed inputs

The extended run completed 23 synthetic checks, including nine pairs with both slots active. All 23 replies matched their expected answers. One additional image stream was deliberately cancelled. The peer answered correctly and a new request reused the cancelled slot. Both before and after the image cases, one text request reused 3,835 of 4,096 input tokens from its peer.

The optional image cache stored six entries and served five hits at 64 MiB per slot. It defaults to zero. Peak sampled whole-card memory was 21,520 MiB in the default two-slot vision run and 21,526 MiB in the extended run. Sampling every 250 ms can miss short peaks. These runs used different workloads.

## Matched text timing

[Per-request measurements](requests.csv) compare v0.5.0 text-only with v0.6.0 vision enabled. Both used two slots, 1,536-row batches, temperature zero, no prompt reuse and 256 generated tokens per request with EOS ignored. The pinned test submitted slot 1 about 50 ms after slot 0. Aggregate speed divides total generated tokens by the sum of pair durations, counting each pair once. First-token times include reasoning.

| Input per request | Pairs | v0.5.0 aggregate tok/s | v0.6.0 aggregate tok/s | Median first token, v0.5.0 → v0.6.0 |
|---|---:|---:|---:|---:|
| 512 | 3 | 151.72 | 151.49 | 398 → 401 ms |
| 4,096 | 2 | 69.12 | 68.85 | 3,638 → 3,665 ms |

All ten output digests matched with pinned slot IDs and submission order. In a separate automatic assignment run, only two of ten matched. The automatic run also differed in arrival order and some baseline timing overlapped compilation. These small samples neither isolate the cause nor guarantee reproducible generation. The continuations are timing fixtures and have no accuracy score.

## Accuracy

A separate 16-task text and tool check scored 15/16 on both versions. Both missed the same SQL task. The ten vision checks scored 8/10 on both versions, comparing v0.5.0 single-slot vision at batch 512 with v0.6.0 two-slot vision at batch 1,536. Both used an unexpected field name on the unconstrained receipt and misattributed a partner company on one business card. All 26 final replies, tool calls and stop reasons matched across versions. These are single runs on small fixed fixtures.
