# Backends

A backend is the thing that actually runs inference. AgentStack ships three:

- **MLX** - native Apple Silicon, lowest latency on Macs.
- **Ollama** - cross-platform, single-binary, easy.
- **OpenAI-compatible** - point at any local or hosted endpoint that
  speaks the OpenAI API.

You pick one with `AGENTSTACK_BACKEND`, or let AgentStack auto-detect.

## When to use which

| Backend  | Use it when                                                  |
| -------- | ------------------------------------------------------------ |
| MLX      | You are on an M-series Mac and want the fastest local stack. |
| Ollama   | You are on Linux/Windows, or you want one consistent install on Mac. |
| OpenAI   | You already run LM Studio / vLLM / llama.cpp server, or you want OpenRouter. |

You can also mix and match per slot - see
[architecture](architecture.md#backend-abstraction).

## Auto-detection

If `AGENTSTACK_BACKEND` is unset, the order is:

1. If `mlx` imports cleanly and the platform is Apple Silicon, use `mlx`.
2. If `http://localhost:11434` answers a `GET /api/tags`, use `ollama`.
3. If `OPENAI_API_KEY` is set, use `openai`.
4. Abort with a message pointing at this document.

Force a specific backend:

```bash
AGENTSTACK_BACKEND=ollama agentstack
```

## MLX backend

### Requirements

- macOS 13.5 or newer.
- Apple Silicon (M1/M2/M3/M4 family).
- `pip install -e ".[mlx]"`.

### Configuration

| Variable       | Default                | Notes |
| -------------- | ---------------------- | ----- |
| `AGENTSTACK_BACKEND` | auto                   | Set to `mlx`. |
| `HF_HOME`      | `~/.cache/huggingface` | Where weights are cached. |

### Supported features

| Feature            | Status |
| ------------------ | ------ |
| Streaming          | yes    |
| Vision             | yes (`mlx-vlm`) |
| Tool/function call | yes (handled in orchestrator, not in backend) |
| Quantization       | 4-bit and 8-bit GGML-style; whatever the model card uses |

### Example

```bash
export AGENTSTACK_BACKEND=mlx
agentstack
```

### Picking a model

MLX models live on the `mlx-community` Hugging Face org. Their IDs look
like `mlx-community/Qwen3-14B-Instruct-4bit`. Drop a new ID into the
config and AgentStack will fetch it on next launch.

## Ollama backend

### Requirements

- Ollama installed and running. See <https://ollama.com>.
- `pip install -e ".[ollama]"`.

### Configuration

| Variable       | Default                   | Notes |
| -------------- | ------------------------- | ----- |
| `AGENTSTACK_BACKEND` | auto                      | Set to `ollama`. |
| `OLLAMA_HOST`  | `http://localhost:11434`  | Ollama's own variable. Used for remote Ollama too. |

### Supported features

| Feature            | Status |
| ------------------ | ------ |
| Streaming          | yes    |
| Vision             | yes, model-dependent (LLaVA, MiniCPM-V, qwen2.5vl, etc.) |
| Tool/function call | yes (handled in orchestrator) |
| Quantization       | whatever the Ollama tag includes (`q4_K_M`, etc.) |

### Pulling models

AgentStack does **not** call `ollama pull` for you. Pull the models for the
slots you care about up front:

```bash
ollama pull qwen2.5:14b           # brain
ollama pull qwen2.5-coder:14b     # coder
ollama pull qwen2.5vl:7b          # vision
ollama pull bge-m3                # retrieval embeddings
```

Verify:

```bash
ollama list
```

### Model ID mapping

The string in your AgentStack config is exactly what Ollama would accept on the
command line. A typical mapping:

| Slot      | Ollama tag         |
| --------- | ------------------ |
| brain     | `qwen2.5:14b`      |
| coder     | `qwen2.5-coder:14b`|
| vision    | `qwen2.5vl:7b`     |
| retrieval | `bge-m3`           |
| fallback  | n/a (hosted API)   |

Any tag that Ollama can run is valid. Smaller machine? Use `qwen2.5:7b`
in the brain slot. Bigger machine? Try `qwen2.5-coder:32b`.

### Remote Ollama

You can point AgentStack at a beefier machine on your LAN:

```bash
export AGENTSTACK_BACKEND=ollama
export OLLAMA_HOST=http://workstation.local:11434
agentstack
```

Make sure that machine has the same models pulled.

## OpenAI-compatible backend

The `openai` backend uses the official `openai` Python SDK and works
against anything that speaks the same protocol.

### Requirements

- `pip install -e ".[openai]"`.

### Configuration

| Variable          | Default                       | Notes |
| ----------------- | ----------------------------- | ----- |
| `AGENTSTACK_BACKEND`    | auto                          | Set to `openai`. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1`   | Point at any compatible server. |
| `OPENAI_API_KEY`  | unset                         | Required. Any non-empty string for local. |

### Supported features

| Feature            | Status |
| ------------------ | ------ |
| Streaming          | yes (SSE)            |
| Vision             | yes if upstream supports it |
| Tool/function call | yes if upstream supports it |
| Quantization       | n/a, decided by the upstream |

### LM Studio

LM Studio exposes an OpenAI server on `http://localhost:1234/v1`. Start a
model in LM Studio, then:

```bash
export AGENTSTACK_BACKEND=openai
export OPENAI_BASE_URL=http://localhost:1234/v1
export OPENAI_API_KEY=lm-studio   # any value
agentstack
```

AgentStack uses whatever model name LM Studio reports for that loaded model.
You can check with:

```bash
curl http://localhost:1234/v1/models
```

### vLLM

Run vLLM with the OpenAI server frontend:

```bash
python -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen2.5-14B-Instruct \
  --port 8000
```

Then:

```bash
export AGENTSTACK_BACKEND=openai
export OPENAI_BASE_URL=http://localhost:8000/v1
export OPENAI_API_KEY=vllm
```

Set the slot model IDs to the exact strings vLLM serves
(`Qwen/Qwen2.5-14B-Instruct`).

### llama.cpp server

```bash
./server -m models/qwen2.5-14b-instruct-q4_k_m.gguf --port 8080
export AGENTSTACK_BACKEND=openai
export OPENAI_BASE_URL=http://localhost:8080/v1
export OPENAI_API_KEY=llamacpp
```

Use whatever model name llama.cpp's `--model-alias` reports (or the file
basename if you didn't set one).

### OpenRouter

OpenRouter is hosted but speaks the OpenAI protocol, so it also slots in
here:

```bash
export AGENTSTACK_BACKEND=openai
export OPENAI_BASE_URL=https://openrouter.ai/api/v1
export OPENAI_API_KEY=sk-or-v1-...
```

In `agentstack.config.yaml`:

```yaml
slots:
  brain:  {backend: openai, model: openai/gpt-4o-mini}
  coder:  {backend: openai, model: anthropic/claude-3.5-sonnet}
```

This works but defeats the "local-first" point. Use it when you need
horsepower on the go.

## Mixed deployments

You can mix backends per slot. Common patterns:

- **Local brain + cloud coder.** Keep cheap reasoning local, send hard
  code tasks to a hosted model.
- **MLX vision + Ollama for everything else.** MLX vision is faster on
  Mac than the Ollama equivalent.
- **Single beefy LAN box.** Point all slots at one vLLM instance.

The YAML for the last one:

```yaml
backend: openai
default_base_url: http://workstation.local:8000/v1
default_api_key: vllm

models:
  brain:    Qwen/Qwen3-14B-Instruct
  coder:    Qwen/Qwen2.5-Coder-32B-Instruct
  vision:   Qwen/Qwen2.5-VL-7B-Instruct
  retrieval: BAAI/bge-m3
```

## Troubleshooting

### "model not found" from MLX

Check the spelling against `mlx-community` on Hugging Face. MLX is case
and dash sensitive (`Qwen2.5-Coder-14B-Instruct-4bit`, not
`qwen2.5-coder-14b-instruct-4bit`).

### Ollama times out on the first call

Ollama loads the model on first use; for 14B+ models the first call can
take 30 seconds. Subsequent calls are fast. The TUI shows a "loading"
indicator during this window.

### OpenAI backend says "unsupported feature: vision"

The upstream server you pointed at doesn't support image inputs. Either
load a vision-capable model or move the `vision` slot to a different
backend.

### Backend mix is slow on swap

Mixed deployments can bounce models between processes. Set
`MEMORY_BUDGET_GB` generously (e.g. half your RAM) to let two heavy
specialists coexist when each is on its own backend.
