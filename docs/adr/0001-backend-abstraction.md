# ADR-0001: Adopt a backend abstraction layer

- **Status:** accepted
- **Date:** 2026-05-14
- **Deciders:** AgentStack maintainers (see [MAINTAINERS](../../.github/MAINTAINERS.md))
- **Related:** [the roadmap](../roadmap.md) "Now — v0.3.x",
  [CHANGELOG.md](../../CHANGELOG.md) §0.3.0 *Added*,
  [docs/backends.md](../backends.md), [docs/architecture.md](../architecture.md)

## Context

Through v0.2, every model class talked directly to `mlx_lm` —
[src/models/glm_brain.py](../../src/models/glm_brain.py),
[src/models/qwen_coder.py](../../src/models/qwen_coder.py), and the older
`src/models/qwen_vision.py` all called `from mlx_lm import load, generate,
stream_generate` at module top and stored `(self._model, self._tokenizer)` on
the instance. This was fine when AgentStack was a personal tool running on a
single Apple Silicon machine, but it created three concrete problems as the
project moved toward public release:

1. **Mac-only lockup.** `mlx_lm` is unimportable on Linux and Windows. The
   model classes would `ImportError` at construction time on any non-Mac
   machine, which made the project untestable in CI, undocumentable for
   non-Mac users, and unusable on the dominant developer platform.
2. **No path to remote inference.** Users with a beefy desktop running
   Ollama, or a paid OpenAI subscription, had no way to use AgentStack
   without rewriting the model classes themselves. Every model class
   embedded its own loader, its own generation call, and its own
   tokenizer-handling — three places to change for each new backend.
3. **Resource management was scattered.** `mlx.core.metal.clear_cache()`
   appeared in three different `unload` methods with three slightly
   different error-handling stories. The pattern was clearly an
   abstraction trying to escape.

We considered three alternatives before settling on this one:

- **Continue with direct `mlx_lm` calls and a per-model branch on a
  `backend` env var.** Rejected as combinatorial: every new backend would
  multiply the conditionals in every model class.
- **Wrap each model class in a thin adapter and keep the backend coupling
  inside.** Rejected as cosmetic: it would have moved the problem without
  solving it, and made each model a two-file change.
- **Hand model loading off to a single, framework-style "engine" class.**
  Rejected as overreach: the model classes still need to own their prompt
  templating, mode handling, and slot identity. We wanted to abstract
  *inference*, not the whole pipeline.

## Decision

Introduce a `Backend` abstract base class
([src/backends/base.py](../../src/backends/base.py)) with a minimal,
text-in/text-out contract, plus three concrete implementations and a
registry:

- **`Backend` ABC** (`src/backends/base.py:31`) — five required methods
  (`name`, `is_available`, `load`, `generate`, `stream_generate`, `unload`)
  with an opaque-tuple handle as the unit of state. The contract is small
  enough that any HTTP-or-process-based inference engine can implement it
  in a screen of code.
- **`MLXBackend`** (`src/backends/mlx_backend.py:31`) — wraps `mlx_lm`,
  clears the Metal allocator on unload, gates itself on `is_available()`
  so the import failure on non-Mac machines is contained.
- **`OllamaBackend`** (`src/backends/ollama_backend.py:29`) — cross-platform
  daemon, no in-process weights, verifies the model is pulled at `load`
  time and yields a clear error if not.
- **`OpenAIBackend`** (`src/backends/openai_backend.py:29`) — any
  OpenAI-compatible HTTP endpoint (official API, LM Studio, vLLM,
  llama.cpp's server, hosted gateways).
- **Registry** (`src/backends/registry.py:28`) — name-based factory with an
  auto-detection order (MLX → Ollama → OpenAI), overridable via the
  `AGENTSTACK_BACKEND` environment variable.

Each model class is updated to delegate inference through `get_backend()`
and to keep a per-backend `_BACKEND_MODEL_IDS` map for slot-to-model
resolution. The legacy `mlx_lm`-direct code paths are kept as fallbacks
behind an explicit `_legacy_mlx_mode` flag for now (see
`src/models/glm_brain.py:101`), so a half-applied merge never leaves the
project in a worse state than the current main.

## Consequences

### Positive

- **Cross-platform out of the box.** Linux and Windows users can install
  the package, point at Ollama or an OpenAI-compatible endpoint, and use
  AgentStack without touching source. Mac users keep MLX as the default.
- **CI is meaningful.** With backends as optional dependencies, our CI
  matrix
  ([.github/workflows/ci.yml](../../.github/workflows/ci.yml)) can run on
  every supported Python on Linux and exercise the OpenAI backend against
  a mock, the Ollama backend against a stub client, and the MLX backend
  via import-skip. We never lose coverage just because GitHub doesn't run
  Apple Silicon runners.
- **One place for resource management.** `Backend.unload` is the single
  place where Metal cache clears, daemon-side unloads, or HTTP-client
  teardowns live. Model classes call `self.backend.unload(handle)` and
  forget about it.
- **Future backends are cheap.** Adding a fourth backend (e.g. an MCP-style
  remote, see [the roadmap](../roadmap.md)) is one new file plus one
  line in the registry's `_BACKENDS` map.

### Negative

- **Extra indirection.** A `model.generate(prompt)` call now goes
  `model_class → BaseModel → Backend.generate → engine SDK`. For tight
  generation loops, that's a handful of Python frames per call; the
  inference time dominates, but it is a real cost.
- **Opaque-tuple handles are easy to misuse.** A `Backend.load` returns a
  tuple whose shape is backend-specific. Code that unpacks the tuple
  outside the backend itself is broken by construction. Reviewers must
  watch for this; lint cannot.
- **Per-backend model ID maps duplicate intent.** Every model class now
  carries a `_BACKEND_MODEL_IDS` dict mapping `"mlx" → "...", "ollama" →
  "...", "openai" → "..."`. We accept the duplication for v0.3 and plan to
  externalize these into `agentstack.config.yaml` in v0.4 (see
  [the roadmap](../roadmap.md) "Next").

### Neutral

- **Model classes have a legacy fallback.** The `_legacy_mlx_mode` path in
  `src/models/glm_brain.py:101` and its siblings keeps the old
  direct-`mlx_lm` behavior available when `src.backends.registry` cannot
  be imported. It is dead code on a complete install; it costs one branch
  on cold start. We will remove it once 0.4 ships and the registry is
  proven in the wild.
- **`is_available()` is import-time only.** A backend reports availability
  based on whether its SDK imports, not whether the runtime can actually
  reach a server. The Ollama backend, for instance, returns `True` even
  if the daemon is down — the failure surfaces at `load`. This is
  deliberate (a network probe at import is too expensive) but worth
  remembering when triaging "available but not working" reports.
- **Configuration surface grows.** The `AGENTSTACK_BACKEND` env var,
  `OLLAMA_HOST`, `OPENAI_BASE_URL`, and `OPENAI_API_KEY` all participate
  in backend selection. See [docs/configuration.md](../configuration.md)
  for the canonical list.
