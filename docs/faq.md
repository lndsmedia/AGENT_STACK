# FAQ

Honest, short answers to the questions that come up most often.

## General

### Why local-first?

Three reasons:

1. **Privacy.** Your prompts, your files, and your knowledge base never
   leave your machine unless you explicitly opt in to a cloud fallback.
2. **Cost.** Once the models are downloaded, inference is free. Heavy
   users save a lot.
3. **Latency.** A 14B model on M-series Apple Silicon answers in tens
   of milliseconds per token. Round trips to a hosted API are slower
   for short prompts.

The trade-off is hardware: you need a reasonably capable machine. See
[How much memory do I need?](#how-much-memory-do-i-need).

### Does it phone home?

No. AgentStack does not make any outbound network calls on startup or during
normal operation. The two exceptions are:

- The first-run model download from Hugging Face. Use
  `HF_HUB_OFFLINE=1` and pre-populate the cache to avoid even this.
- The hosted Claude fallback, **only** when `ANTHROPIC_API_KEY` is set
  and `FALLBACK_ENABLED` is true and the fallback actually triggers.

There is no analytics, no telemetry, no crash reporting.

### What if I don't have a Mac?

Use Ollama or any OpenAI-compatible server. See
[backends](backends.md). The brain/coder/vision/retrieval design is
backend-agnostic; only the speed and the available model formats differ.

### Can I use my own model?

Yes. Each slot is a string in [configuration](configuration.md).
Replace it with any model your chosen backend can load. For MLX, that
is anything published on `mlx-community` or anything you have converted
yourself with `mlx_lm.convert`. For Ollama, anything `ollama pull` can
fetch. For the OpenAI backend, whatever your upstream serves.

### How much memory do I need?

| Configuration                                      | Minimum | Comfortable |
| -------------------------------------------------- | ------- | ----------- |
| Mac MLX with default 14B specialists               | 24 GB   | 32 GB       |
| Smaller MLX (7B) specialists                       | 16 GB   | 24 GB       |
| Ollama with 14B models, one heavy at a time        | 16 GB   | 32 GB       |
| OpenAI-compatible (remote inference)               | 8 GB    | 16 GB       |

AgentStack enforces the "one heavy specialist at a time" rule (see
[architecture](architecture.md#memory-management)), so you do not need
enough memory for all four heavy models at once.

## Safety and trust

### Is the file tool safe?

Within the documented scope, yes. The agent can only touch
`AGENTSTACK_WORKSPACE`. The tools refuse paths that resolve outside it, even
through symlinks. Writes to dangerous extensions (`.exe`, `.dll`, etc.)
are blocked. Deletes go to the OS trash by default.

What it does **not** protect against:

- Files inside your workspace that the agent shouldn't see. If
  `AGENTSTACK_WORKSPACE` is your home directory, the agent can read
  everything in there.
- Plugins. Plugin code runs with the same trust as the rest of AgentStack.

See [file-tools](file-tools.md) for the complete model.

### Can it edit code in my repo?

Yes, if you point `AGENTSTACK_WORKSPACE` at the repo. We recommend pointing
at a clean checkout you don't mind being modified, especially while you
are learning the system. Once you trust it, run inside the real repo
with `git` available for undo.

### Is there telemetry?

No. We don't ship analytics, ping endpoints, or "anonymous usage
stats". The only thing that goes over the network is a hosted-API
fallback if you've explicitly enabled one. See
[architecture](architecture.md#the-api-fallback-layer).

### Can it browse the web?

Not in the base install. There is a planned `agentstack-plugin-browser`
plugin that adds a read-only fetch tool. Until it lands, the model
cannot reach the network. See [plugins](plugins.md).

### Does it work offline?

Yes, once the models are downloaded. Set `HF_HUB_OFFLINE=1` to make
sure no part of AgentStack tries to reach Hugging Face for updates.

## Operation

### How do I add a new specialist?

Specialists are slots, not individual models. The four built-in slots
(brain/coder/vision/retrieval) cover the typical cases. To add a new
*kind* of specialist - say, a math-tuned model in its own slot - see
[development](development.md#adding-a-specialist). To just point an
existing slot at a different model, change one config line; see
[configuration](configuration.md#swapping-a-model-in-a-slot).

### Is there a Docker image?

There is an official `agentstack:<version>` image targeting Linux + Ollama.
It does **not** include MLX (Apple Silicon only) or any models. Pull
your own with `ollama pull` against the container or against a shared
Ollama instance. The Dockerfile is in `docker/` in the repo.

### Can I run this on a server?

Yes. Use the optional HTTP server (see [api-server](api-server.md)),
set `AGENTSTACK_API_TOKEN`, and put it behind your usual TLS terminator. For
multi-tenant use you will want one `AGENTSTACK_WORKSPACE` per user; the
server does not currently enforce per-token workspaces, so this is a
deployment-time concern.

### How do logs work?

AgentStack writes structured logs to `${AGENTSTACK_LOG_DIR}` (default
`~/.agentstack/logs/`). Files:

- `session-YYYY-MM-DD.jsonl` - one line per turn, with prompt
  metadata, routing decision, and timings.
- `tools.jsonl` - one line per tool call.
- `fallback.log` - hosted-API fallback events.
- `startup.log` - resolved config at boot.

`LOG_FULL_PROMPTS=True` adds the entire prompt to the session log;
useful when debugging, noisy in normal use.

### Is there a JS/TS client?

Not yet. The HTTP server (see [api-server](api-server.md)) speaks plain
JSON, so wrapping it in a TS client is straightforward. We'll point at
a community client here when one stabilises.

## Models and chains

### Can I disable a specialist?

Yes. Set the model ID to `null` in `agentstack.config.yaml`:

```yaml
models:
  vision: null
```

The router will refuse to route to a disabled slot and will fall back
to the brain instead. The disabled slot consumes no memory.

### Can chains span backends?

Yes. Each step runs against whatever backend owns its specialist. A
chain that uses `coder` on MLX and `brain` on OpenRouter is perfectly
valid; the orchestrator handles the swap transparently.

### Why isn't streaming working with my OpenAI-compatible server?

Some upstreams send back non-standard SSE framing. AgentStack expects the
exact format the OpenAI API documents. If your server speaks a
near-OpenAI dialect, file an issue with a sample response and we can
add a compatibility shim.
