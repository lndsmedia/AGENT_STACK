# Architecture

AgentStack is a thin orchestration layer over a pool of local language models.
Its job is to route each user request to the right specialist, keep memory
under control, and produce a single coherent answer.

This document covers the moving parts top to bottom.

## High-level view

```
                    +-------------------------------+
                    |             User              |
                    | (TUI, agentstack-cli, HTTP API)     |
                    +---------------+---------------+
                                    |
                                    v
                    +-------------------------------+
                    |        Orchestrator           |
                    |  - session state              |
                    |  - mode contract enforcement  |
                    |  - chain runner               |
                    +---------------+---------------+
                                    |
                          +---------+---------+
                          |                   |
                          v                   v
                  +---------------+   +-----------------+
                  |    Router     |   |   Chain runner  |
                  | keywords/regex|   | code_review, ...|
                  |  + brain LLM  |   +-----------------+
                  +-------+-------+
                          |
            +-------------+--------------+----------------+
            |             |              |                |
            v             v              v                v
       +--------+   +---------+   +---------+      +-------------+
       | brain  |   |  coder  |   | vision  |      | retrieval   |
       | (heavy)|   | (heavy) |   | (heavy) |      | (light, on) |
       +---+----+   +----+----+   +----+----+      +------+------+
           |             |             |                  |
           +------+------+------+------+                  |
                  |             |                         |
                  v             v                         v
            +------------+ +-----------+         +-----------------+
            | MLXBackend | |OllamaBack.|   ...   | ChromaDB store  |
            +------------+ +-----------+         +-----------------+
                                                          ^
                                                          |
                                                +-------------------+
                                                | BGE-M3 embeddings |
                                                +-------------------+

                  optional, behind FALLBACK_ENABLED
                  +---------------------------------+
                  |   Hosted API safety net         |
                  |   (Anthropic by default;        |
                  |    any OpenAI-compat provider)  |
                  +---------------------------------+
```

The rest of this document walks through each box.

## Orchestration layer

The orchestrator sits between the user-facing surfaces (TUI, `agentstack-cli`,
the optional HTTP server) and the inference layer. It owns:

- The **session**: scrollback, the active mode, the active workspace, any
  pinned context, and any retrieval results carried across turns.
- The **mode contract**: each agent mode imposes a different shape on the
  loop. The orchestrator is responsible for enforcing it, not the
  models. See [agent-modes](agent-modes.md).
- The **chain runner**: pre-baked multi-model sequences such as
  `code_review`, `vision_then_code`, and `deep_explain` (described
  below).
- **Retry and fallback**: if a backend call fails transiently, the
  orchestrator retries up to `MAX_RETRIES` times with backoff, then
  optionally escalates to a hosted-API safety net (Anthropic by default;
  any OpenAI-compatible provider is wirable via configuration).

The orchestrator is intentionally stateless beyond the session object. A
crash mid-call loses at most the active turn; the conversation history and
the knowledge base are durable.

## The router

The router decides which specialist handles each turn. It produces both a
**target slot** and a **confidence score** in `[0, 1]`.

### Three layers, evaluated in order

```
       user query
           |
           v
   +---------------+         hit, high
   | keyword pass  +----------------+
   | (weighted)    |                |
   +-------+-------+                |
           | miss / low             |
           v                        |
   +---------------+   hit, high    |
   |  regex pass   +----------------+
   +-------+-------+                |
           | miss / low             |
           v                        |
   +---------------+                |
   | brain as judge|                |
   +-------+-------+                |
           |                        |
           v                        v
        slot, confidence  -->  Orchestrator
```

1. **Weighted keyword pass.** A small dictionary maps tokens and short
   phrases to slot scores. "function", "class", "compile", "stack trace"
   bump the `coder` score. "show me", "what's in this image", "diagram"
   bump `vision`. Several hits on the same slot accumulate.
2. **Regex pass.** A handful of high-confidence patterns route directly:
   slash commands like `/image` and `/ingest`, file paths with code
   extensions, code fences with language hints.
3. **Brain as router.** If neither pass yields a top score above
   `ROUTER_AMBIGUITY_THRESHOLD` (default 0.55), the orchestrator asks
   the brain model to pick a slot. The brain is shown the query and the
   list of available slots and returns a short JSON object with `slot`
   and `reasoning`. This costs one cheap brain call but is reliable for
   ambiguous prompts.

### Confidence

The confidence number is exposed in logs and in the TUI. It is the source
of trust for downstream decisions:

- Below the ambiguity threshold: the brain decides.
- Above the threshold but below 0.8: the response is annotated with
  "I routed this to coder because ..." in `ask` mode.
- Above 0.8: the response goes straight through.

## The four specialist slots

Each slot has a single responsibility and a fixed system prompt.

| Slot        | Role                                                            | Resident? |
| ----------- | --------------------------------------------------------------- | --------- |
| `brain`     | General reasoning, summarization, planning, router tiebreaker.  | swappable |
| `coder`     | Code generation, edits, refactors. Holds the file tools.        | swappable |
| `vision`    | Image understanding, OCR, diagram interpretation.               | swappable |
| `retrieval` | Embedding + vector store. Provides context to the others.       | always on |

Three are "heavy" specialists - large generative models. The retrieval
slot is a small embedding model and a ChromaDB process. It is always
loaded because it is cheap, frequently used, and must be responsive even
while a heavy model is generating.

The slot interface is uniform:

```python
class Specialist(Protocol):
    name: str
    def generate(self, messages: list[Message], **kw) -> Iterator[str]: ...
    def features(self) -> Features: ...   # vision, tools, streaming
    def load(self) -> None: ...
    def unload(self) -> None: ...
```

Swapping a model is one config change. See
[configuration](configuration.md#swapping-a-model-in-a-slot).

## Shared context

Specialists don't talk to each other directly. They communicate through a
shared `Context` object the orchestrator maintains across the turn:

```
Context
  .messages         : the rolling conversation
  .system           : mode-dependent system prompt
  .retrieved_chunks : top-k results from retrieval, if any
  .pinned           : user-pinned snippets ("/pin")
  .tool_results     : output of any file tool calls this turn
  .vision_inputs    : image paths or bytes for vision calls
  .meta             : routing decisions, timings, token counts
```

When a chain runs, each step sees the full context plus the outputs of
prior steps. This is how `code_review` is able to combine the brain's
high-level critique with the coder's concrete diff.

## Multi-model chains

Some workflows benefit from multiple specialists in sequence. AgentStack ships
three canned chains and supports user-defined ones.

### `code_review`

```
user file --> coder (read & analyze)
                  \\
                   --> brain (high-level critique)
                  /
              merge --> final report with code-level + design-level notes
```

### `vision_then_code`

```
user image + prompt --> vision (describe / OCR)
                              |
                              v
                          coder (act on the description)
                              |
                              v
                       final answer with optional file edits
```

Used for "implement this UI from the screenshot" or "extract the API
schema from this diagram and write a client".

### `deep_explain`

```
user query --> retrieval (top-k chunks)
                       |
                       v
                  brain (synthesize)
                       |
                       v
                  brain (self-critique pass)
                       |
                       v
                 final answer + sources
```

Used when accuracy matters more than latency.

User-defined chains live in `chains/` and are picked up automatically.
See [development](development.md#writing-a-chain) for the schema.

## Memory management

Heavy models are expensive to hold in memory. The orchestrator enforces a
soft cap (`MEMORY_BUDGET_GB`) by following one rule:

> **Only one heavy specialist is resident at a time. Retrieval stays
> resident.**

When a turn routes to a slot that is not loaded, the orchestrator:

1. Picks the largest currently-loaded heavy specialist that is **not**
   the target.
2. Calls its `unload()` method, which frees the model weights and tells
   the backend to release whatever it holds.
3. Calls `load()` on the target.
4. Runs the turn.

Loads are amortized: a follow-up turn to the same slot is free. The TUI
shows the swap as a one-line status update so you know why a turn took
a second longer than expected.

```
[memory] coder is requested, brain is resident (8.9 GB)
[memory] unloading brain
[memory] loading coder (8.7 GB)
[memory] ready
```

Retrieval is excluded because its memory footprint is small (~1.5 GB for
BGE-M3) and because the heavy specialists frequently consult it.

## Agent modes

Each turn runs inside one of four modes. The mode is a contract that
shapes both the system prompt and the orchestrator's behaviour.

| Mode    | Behaviour |
| ------- | --------- |
| `auto`  | Let the router decide. The selected specialist may use any tools available in its slot. |
| `ask`   | Read-only. No file writes, no shell. The router still picks the specialist. |
| `plan`  | Two-step: first emit a numbered plan, then wait for `/go` before executing. |
| `build` | Same as `auto` but the coder is told it is in a "make changes now" loop and is allowed to chain tool calls until done. |

Modes are switched in the TUI with `ctrl+m`, in `agentstack-cli` with
`--mode`, and over HTTP with the `mode` field. The mode is part of the
session: it persists across turns until you change it.

### System prompt injection

The orchestrator composes the system prompt from three layers:

```
[ base persona      ]   <- shared, identifies the model as a AgentStack specialist
[ slot system text  ]   <- "you are the coder, prefer minimal diffs", etc.
[ mode contract     ]   <- "you may not write to disk in ask mode", etc.
```

Models never see the user's prompt without all three layers attached.
This is how mode rules are enforced without requiring per-model
fine-tuning. The composed prompt is logged when `LOG_FULL_PROMPTS=True`.

## Backend abstraction

The four backend implementations live behind a single interface:

```python
class Backend(Protocol):
    name: str
    def load_model(self, model_id: str) -> Model: ...
    def unload_model(self, model: Model) -> None: ...
    def supports(self, feature: Feature) -> bool: ...
```

### `MLXBackend`

Uses `mlx-lm` (text) and `mlx-vlm` (vision). Streams natively. Loads
weights into unified memory in 4 or 8-bit quantization depending on the
model card. Apple Silicon only.

### `OllamaBackend`

Talks to a running Ollama server (default `http://localhost:11434`).
Streams via Ollama's `/api/generate` endpoint. Vision support depends on
the loaded model (LLaVA, MiniCPM-V, Qwen-VL ports, etc.). Cross-platform.

### `OpenAIBackend`

Uses the official `openai` Python SDK and works against any
OpenAI-compatible server: hosted OpenAI, LM Studio, vLLM, llama.cpp's
server, OpenRouter. Vision and streaming depend on the upstream.

The backend used is chosen by `AGENTSTACK_BACKEND` or auto-detection (see
[configuration](configuration.md)). Slots and backends are independent:
you can run the brain on MLX, the coder on a remote vLLM, and the
vision slot on Ollama if you want. Mixed deployments use the
"per-slot backend" syntax in `agentstack.config.yaml`:

```yaml
slots:
  brain:    {backend: mlx,    model: mlx-community/Qwen3-14B-Instruct-4bit}
  coder:    {backend: openai, model: qwen2.5-coder-32b,
             base_url: http://lm-studio:1234/v1}
  vision:   {backend: ollama, model: qwen2.5vl:7b}
  retrieval:{backend: local,  model: BAAI/bge-m3}
```

## The API fallback layer

When `FALLBACK_ENABLED=True` and a provider key is set, AgentStack can
escalate to a hosted API on failure. Anthropic (`ANTHROPIC_API_KEY`) is
the default, but any OpenAI-compatible provider works — `OPENAI_API_KEY`
plus `OPENAI_BASE_URL` pointed at OpenAI, Groq, Together, DeepSeek,
Mistral, or a local OpenAI-compatible server. The fallback path is
**opt-in by design**: with no key set, AgentStack never makes outbound
calls. Note that API-as-primary is a separate, always-available
capability — any slot in `agentstack.config.yaml` can be set to use the
OpenAI-compatible backend directly, in which case it isn't a "fallback"
at all but the slot's main model.

The fallback triggers in three cases:

1. **Hard failure.** A backend call exhausts `MAX_RETRIES` with
   non-transient errors.
2. **Out-of-domain query.** The router lands below the ambiguity
   threshold *and* the brain itself reports low confidence in its
   answer.
3. **Explicit user request.** `/fallback` or `--fallback=force`.

When the fallback runs, the response is annotated in the TUI so it is
visually distinct, and the event is written to `${AGENTSTACK_LOG_DIR}/
fallback.log` with a redacted prompt summary.

```
[fallback] reason=hard_failure target=coder model=claude-3-5-sonnet
[fallback] prompt_chars=2104  response_chars=1487  duration=4.2s
```

## Failure model

The system is designed so that a single bad turn never corrupts state:

- Tool calls are journalled before they run; if the process dies
  mid-edit, the workspace is left as it was before that turn.
- Retrieval writes are atomic: chunks are added in a single Chroma
  upsert per file.
- The session log is appended in newline-delimited JSON. A truncated
  last line is detected and discarded on next startup.

For the security model of the file tools, see
[file-tools](file-tools.md#security-guardrails).
