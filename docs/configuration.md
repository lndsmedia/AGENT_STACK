# Configuration

AgentStack reads its configuration from three sources, applied in this order:

1. Defaults compiled into `src/config.py`.
2. Values in a `.env` file in the project root (loaded by `python-dotenv`).
3. Environment variables in the current shell.

Later sources override earlier ones. A YAML config file
(`agentstack.config.yaml`) is also supported via the config loader and applies
between (1) and (2). Anything you set in the shell wins.

## Environment variables

These are the variables AgentStack reads at startup.

| Variable             | Required | Default                   | Purpose |
| -------------------- | -------- | ------------------------- | ------- |
| `AGENTSTACK_BACKEND`       | no       | auto-detect               | Which backend to use: `mlx`, `ollama`, or `openai`. |
| `AGENTSTACK_WORKSPACE`     | no       | `~/agentstack-workspace`        | Directory the coder agent is allowed to read/write. |
| `AGENTSTACK_LOG_DIR`       | no       | `~/.agentstack/logs`            | Where session logs and rotating files are written. |
| `AGENTSTACK_API_TOKEN`     | no       | unset                     | Bearer token required by the optional HTTP server (see [api-server](api-server.md)). |
| `AGENTSTACK_API_PORT`      | no       | `8765`                    | Port for the optional HTTP server. |
| `ANTHROPIC_API_KEY`  | no       | unset                     | Enables the Claude API fallback layer. AgentStack never sends data without this set. |
| `OPENAI_API_KEY`     | maybe    | unset                     | Required if `AGENTSTACK_BACKEND=openai`. For local endpoints, any non-empty string is accepted. |
| `OPENAI_BASE_URL`    | maybe    | `https://api.openai.com/v1` | Required if `AGENTSTACK_BACKEND=openai` and you are pointing at a local server. |
| `OLLAMA_HOST`        | no       | `http://localhost:11434`  | Ollama base URL. Honors Ollama's own variable. |
| `HF_HOME`            | no       | `~/.cache/huggingface`    | Hugging Face cache path. Standard upstream variable. |
| `HF_HUB_OFFLINE`     | no       | `0`                       | Set to `1` to forbid network access at runtime. |

### Auto-detection of `AGENTSTACK_BACKEND`

If `AGENTSTACK_BACKEND` is unset, AgentStack probes in this order:

1. If `mlx` is importable and the platform reports Apple Silicon, use `mlx`.
2. If `http://localhost:11434` answers, use `ollama`.
3. If `OPENAI_API_KEY` is set, use `openai`.
4. Abort with a clear error pointing at this document.

You can override at any time:

```bash
AGENTSTACK_BACKEND=ollama agentstack
```

## `src/config.py` constants

`src/config.py` is the canonical place for compile-time defaults that are
not naturally environment variables. You can edit them directly or
override via the YAML config.

```python
# src/config.py

# --- Workspace --------------------------------------------------------
FILE_WORKSPACE_ROOT: Path = Path(
    os.environ.get("AGENTSTACK_WORKSPACE", Path.home() / "agentstack-workspace")
)

# --- Memory management ------------------------------------------------
# Soft cap on resident model memory. The orchestrator evicts the largest
# idle specialist when this would otherwise be exceeded.
MEMORY_BUDGET_GB: float = 24.0

# --- Routing ----------------------------------------------------------
# When the weighted router's top score is below this, we ask the brain
# to disambiguate instead of guessing.
ROUTER_AMBIGUITY_THRESHOLD: float = 0.55

# --- Fallback to hosted API ------------------------------------------
FALLBACK_ENABLED: bool = True
FALLBACK_MODEL: str = "claude-3-5-sonnet-20241022"
FALLBACK_MAX_TOKENS: int = 4096

# --- Robustness -------------------------------------------------------
MAX_RETRIES: int = 3
RETRY_BACKOFF_SECONDS: float = 1.5

# --- Logging ----------------------------------------------------------
LOG_ROUTER_DECISIONS: bool = True
LOG_TOKEN_COUNTS: bool = True
LOG_TOOL_CALLS: bool = True
LOG_FULL_PROMPTS: bool = False     # noisy; off by default
```

### What each one does

- **`FILE_WORKSPACE_ROOT`** - The single source of truth for the sandbox.
  All file tools resolve paths against this root. See
  [file-tools](file-tools.md).
- **`MEMORY_BUDGET_GB`** - The orchestrator's hint for how much memory it
  may dedicate to loaded specialists. The retrieval slot is excluded from
  this cap because it stays resident. See
  [architecture](architecture.md#memory-management).
- **`ROUTER_AMBIGUITY_THRESHOLD`** - Below this confidence the router
  consults the brain instead of taking its best guess. Lower it for more
  decisive routing, raise it to prefer the brain's judgment.
- **`FALLBACK_ENABLED`** - Master switch for the hosted Claude fallback.
  If `False`, AgentStack never reaches the network for inference even if
  `ANTHROPIC_API_KEY` is set.
- **`FALLBACK_MODEL`** - Which Claude model to call when the fallback
  triggers. Defaults to the latest Sonnet at release time.
- **`FALLBACK_MAX_TOKENS`** - Hard cap on response length for the
  fallback.
- **`MAX_RETRIES`** - How many times to retry a transient backend error
  before surfacing it to the user. Applies per call.
- **`LOG_*` toggles** - Per-channel verbosity. `LOG_FULL_PROMPTS` is the
  only one off by default because it can produce large files.

## Example `.env`

Drop this in the project root, edit, and `source .venv/bin/activate &&
agentstack`:

```dotenv
# === Backend selection =================================================
AGENTSTACK_BACKEND=mlx
# AGENTSTACK_BACKEND=ollama
# AGENTSTACK_BACKEND=openai

# === Workspace =========================================================
AGENTSTACK_WORKSPACE=/Users/me/code/agentstack-sandbox

# === Logging ===========================================================
AGENTSTACK_LOG_DIR=/Users/me/.agentstack/logs

# === Optional fallback to Claude =======================================
# Leave commented out for fully local operation.
# ANTHROPIC_API_KEY=sk-ant-...

# === Optional OpenAI-compatible endpoint ==============================
# OPENAI_API_KEY=local-no-auth
# OPENAI_BASE_URL=http://localhost:1234/v1

# === Optional Ollama override =========================================
# OLLAMA_HOST=http://192.168.1.50:11434
```

`.env` is `.gitignore`d by default. Never commit secrets.

## Swapping a model in a slot

Each specialist is a single string in the YAML config (or a constant in
`src/config.py`). To replace, change exactly one line.

### YAML (`agentstack.config.yaml`)

```yaml
backend: mlx

models:
  brain:    mlx-community/Qwen3-14B-Instruct-4bit
  coder:    mlx-community/Qwen2.5-Coder-32B-Instruct-4bit  # bumped from 14B
  vision:   mlx-community/Qwen2.5-VL-7B-Instruct-4bit
  retrieval: BAAI/bge-m3
```

### `src/config.py`

```python
MODELS = {
    "brain":     "mlx-community/Qwen3-14B-Instruct-4bit",
    "coder":     "mlx-community/Qwen2.5-Coder-32B-Instruct-4bit",
    "vision":   "mlx-community/Qwen2.5-VL-7B-Instruct-4bit",
    "retrieval": "BAAI/bge-m3",
}
```

The string format matches the backend. For Ollama use `qwen2.5:14b`; for
the OpenAI-compatible backend use whatever the upstream server reports
(e.g. `gpt-4o-mini`). See [backends](backends.md#model-id-mapping) for a
complete mapping table.

### Per-call override

You can also override a single slot for a single call from `agentstack-cli`:

```bash
agentstack-cli ask "..." --model brain=mlx-community/Mistral-Small-24B-Instruct-4bit
```

This skips the config entirely. Useful for A/B testing without editing files.

## Validation at startup

AgentStack validates the merged config at boot and exits with a precise message
if anything is wrong. The most common failures:

- `AGENTSTACK_WORKSPACE` does not exist and cannot be created.
- `AGENTSTACK_BACKEND=openai` but `OPENAI_BASE_URL` is unset and the default
  cloud endpoint is unreachable.
- A model ID points at a slot the backend cannot serve (e.g. a vision
  model assigned to the `coder` slot).
- `FALLBACK_ENABLED=True` with no `ANTHROPIC_API_KEY`.

If validation passes, the splash screen confirms the resolved config.
That output is also written to `${AGENTSTACK_LOG_DIR}/startup.log` for later
inspection.

## See also

- [installation](installation.md) for the install paths each backend
  needs.
- [backends](backends.md) for backend-specific options.
- [development](development.md) if you want to add a new config key.
