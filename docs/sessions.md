# v0.7.0 long contexts and session management

[한국어](sessions.ko.md) · [Roadmap](roadmap.md) · [Scheduling options](experiments.md) · [Test results](../benchmarks/sessions/README.md)

Use a fresh checkout of the v0.7.0 development sources on Linux. The v0.6.3 binaries predate these controls. If you reuse model files, pass the same `MODELS` directory to the installer and launcher.

```bash
VISION=1 ./install.sh
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh
```

All new features default to off. Try one change at a time. The two slots share the 256K context pool, including inputs, output and speculative verification.

| Workload | Setting to try | Where state lives |
|---|---|---|
| Repeated system instructions and tools after an idle unload | `GLIMMER_WARM_DIR` and the registration tool | One approved prefix on disk across restarts |
| Returning to an evicted long chat on a different slot | `GLIMMER_SESSION_MIB=512` | Process RAM, with least-recently-used eviction |
| Host transfers during cross-slot prefix copying | `GLIMMER_DEVICE_COPY=1` | Independent cells on the same GPU |
| Different images after a common document | `GLIMMER_MEDIA_PREFIX=1` | Only shared text before the first image in either request |
| Investigating order-sensitive continuations | `GLIMMER_SLOT_TRACE=1` | Requested slot, assigned slot, common length and input boundaries in the server log |

## 1. Register a static prefix and restart

Warm start reduces the input to recompute after a reload. The model and projector still have to load. If a client such as OpenClaw uses a separate process manager, give each new worker the same directory and launch settings.

Use a dedicated private directory per profile, server and trust boundary. `GLIMMER_WARM_MIB=256` limits the snapshot file size. It accepts 1–2,048 MiB. With no directory set, persistence stays disabled.

```bash
export GLIMMER_WARM_DIR="$HOME/.cache/glimmer-static"
mkdir -p -m 700 "$GLIMMER_WARM_DIR"
VISION=1 SLOTS=2 CTX=262144 GLIMMER_WARM_MIB=256 ./run.sh
```

In another terminal, use the same path. Replace the example with approved static instructions and optionally an OpenAI-style `tools` array of function definitions. Keep credentials, chat history, user attachments and tool results out of this profile.

```bash
export GLIMMER_WARM_DIR="$HOME/.cache/glimmer-static"
printf '%s\n' '{"system":"Return only the requested number.","reasoning_effort":"low"}' > "$GLIMMER_WARM_DIR/profile.json"
python3 tools/warm_prefix.py "$GLIMMER_WARM_DIR/profile.json"
curl -fsS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"system","content":"Return only the requested number."},{"role":"user","content":"Reply with 42."}],"cache_prompt":true,"reasoning_effort":"low","temperature":0,"max_tokens":256}'
```

1. The tool renders a synthetic user turn on the loopback server. It writes only the token count and SHA-256 of the prefix ending just before the first user message to `prefix.id`. Use `--port` if the server port differs.
2. On a cold matching input, the server stops at that exact boundary, saves the target and DFlash2 states to `prefix.kv` and continues with the private suffix. Look for `glimmer_warm store`.
3. Stop the server, restart it with the same settings and change just the user question. Check `glimmer_warm hit` and `timings.cache_n`. Requests with `cache_prompt=false` bypass reuse.
4. Re-register if changes to the model, template, date, tools, system text or reasoning effort change the prefix. Restart after replacing a previously loaded approval. A mismatch or damaged snapshot triggers recomputation.

KV data may reveal instructions. The file is unencrypted. Use an absolute, owner-only directory (0700) and keep untrusted snapshots out. Unset `GLIMMER_WARM_DIR` and restart to disable persistence. Existing files remain on disk.

## 2. Returning to long prompts

```bash
VISION=1 SLOTS=2 CTX=262144 GLIMMER_SESSION_MIB=512 ./run.sh
```

`GLIMMER_SESSION_MIB` reserves a separate budget of 0–8,192 MiB for snapshots in host RAM. The server can keep a text prefix of at least 2,048 tokens, stopping before any image. For inputs under 16,384 tokens, one token remains for logits. Longer inputs leave the last 128 tokens for private evaluation so an edit near the end can still reuse the saved state. It chooses the longest exact match that improves on live reuse. It checks the positions and sliding windows of the target and the draft and recomputes if the restore fails.

The cache accounts for the tokens and both models' states. Oversized entries are skipped. Temporary buffers and normal checkpoints can require additional RAM. The first request pays the cost of saving state. Use trusted clients only. The cache disappears on shutdown. Keep `CACHE_RAM=0` for vision. `GLIMMER_REPRO=1` excludes both this cache and warm start.

Enabling either the session cache or warm start also checks both sliding windows on short text requests. Live reuse and batch boundaries can change even without a snapshot hit. Compare answer quality as well as output lengths.

## 3. GPU copies and image boundaries

```bash
VISION=1 SLOTS=2 CTX=262144 GLIMMER_PREFIX_COPY=1 \
  GLIMMER_DEVICE_COPY=1 GLIMMER_MEDIA_PREFIX=1 ./run.sh
```

These two settings can be enabled separately. They require multi-slot prefix copying. `GLIMMER_MEDIA_PREFIX` also requires vision. Both requests must permit prompt reuse and the donor must still be reading its input.

- Device copy moves target and draft KV rows directly to private cells in the other slot. Position metadata stays on the host. Check `glimmer_prefix restored` for `path=device` and the byte count. If the fast path fails, the server tries a host copy, then recomputes if needed.
- The earlier of the two first image positions ends the copy. Image rows and text after them stay private even for identical images. The [same-slot encoder cache](vision.md#optional-image-cache) is a separate feature.

## 4. Checks

Use a dedicated server and synthetic inputs. Start fresh for each group. The clients use loopback port 18279 by default.

| Configuration | Test in another terminal |
|---|---|
| Built source tree, no inference | `python3 tests/check_profiles.py` and `./tests/session.sh` |
| Empty private warm directory, set the same path in both terminals | `python3 tests/sessions.py warm`, restart the server, then `python3 tests/sessions.py reload` |
| Two slots and a 512 MiB session budget | `python3 tests/sessions.py ram` or `python3 tests/sessions.py edits` |
| Two vision slots with pre-image text sharing | `python3 tests/sessions.py media` or `python3 tests/vision.py --extended --media-prefix` |
| Two vision slots and `CTX=262144` | `python3 tests/long_vision.py --length 32768`. Also accepts 131072 and 258048 |
| Two slots with `GLIMMER_SLOT_TRACE=1` | `python3 tests/slot_diagnostics.py` for token differences. Add `--recall-only` to check answers |

`glimmer_assign` logs the requested and actual slots. `glimmer_chunk` records input start and row counts. The diagnostic's `first_difference` is the zero-based index of the first token that differs from that input's first pinned run, or `null` for a match. Use the separate recall test to assess correctness.
