# Installation

AgentStack runs on macOS, Linux, and Windows. The fastest experience is on Apple
Silicon with MLX. Linux and Windows users typically run Ollama, or point AgentStack
at any OpenAI-compatible endpoint (LM Studio, vLLM, llama.cpp server,
OpenRouter, etc.).

Pick the path that matches your hardware and follow it end to end.

## Prerequisites (all platforms)

- Python 3.10 or newer.
- A working `pip` and `venv`.
- Git, if you are installing from source.
- At least 16 GB of system memory. 32 GB strongly recommended.

Check Python:

```bash
python3 --version
# Python 3.11.7
```

## Path A: macOS + MLX (recommended on Apple Silicon)

This is the original target platform. MLX runs models natively on the unified
memory of M-series Macs, which is both fast and energy-efficient.

### 1. Create a virtual environment

```bash
git clone https://github.com/<org>/agentstack.git
cd agentstack
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install AgentStack with the MLX extras

```bash
pip install --upgrade pip
pip install -e ".[mlx]"
```

The `[mlx]` extra pulls in `mlx`, `mlx-lm`, and `mlx-vlm`.

### 3. Set environment variables

```bash
export AGENTSTACK_BACKEND=mlx
export AGENTSTACK_WORKSPACE="$HOME/agentstack-workspace"
# Optional: enables the hosted Claude fallback
# export ANTHROPIC_API_KEY=sk-ant-...
```

Persist these in your shell profile (`~/.zshrc` or `~/.bashrc`) once you are
happy with them.

### 4. First-run model download

On the first launch, AgentStack downloads the four default specialist models from
the Hugging Face hub. The total download is roughly **41 GB**:

| Slot      | Default model (MLX)          | Approx. size |
| --------- | ---------------------------- | ------------ |
| brain     | Qwen3 14B Instruct (4-bit)   | ~9 GB        |
| coder     | Qwen2.5-Coder 14B (4-bit)    | ~9 GB        |
| vision    | Qwen2.5-VL 7B (4-bit)        | ~7 GB        |
| retrieval | BGE-M3 (full precision)      | ~1.5 GB      |
| fallback  | Llama 3.1 8B Instruct (8-bit) | ~9 GB       |

The download happens once. Files are cached under
`~/.cache/huggingface/hub`.

### 5. Launch

```bash
agentstack        # full TUI
agentstack-cli ask "hello"   # headless one-shot
```

## Path B: Linux + Ollama

Ollama is the simplest cross-platform backend. It handles model downloads,
quantization, and a local HTTP server.

### 1. Install Ollama

Follow the official instructions at <https://ollama.com/download>. Verify:

```bash
ollama --version
ollama serve   # if not already running as a service
```

### 2. Pull the default specialist models

```bash
ollama pull qwen2.5:14b
ollama pull qwen2.5-coder:14b
ollama pull llava:13b
ollama pull bge-m3
```

You can substitute any other Ollama-tagged model; see
[backends](backends.md) for the mapping from AgentStack slots to Ollama tags.

### 3. Install AgentStack

```bash
git clone https://github.com/<org>/agentstack.git
cd agentstack
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[ollama]"
```

### 4. Configure

```bash
export AGENTSTACK_BACKEND=ollama
export AGENTSTACK_WORKSPACE="$HOME/agentstack-workspace"
```

### 5. Launch

```bash
agentstack
```

## Path C: Windows + Ollama or OpenAI-compatible

Windows works the same way as Linux, but PowerShell is the default shell.

### 1. Install Python 3.10+

Use the official installer from <https://www.python.org/downloads/>. Tick
"Add python.exe to PATH" during setup.

### 2. Install Ollama for Windows

Grab the installer from <https://ollama.com/download/windows> and run it.
The Ollama service starts automatically.

Pull the same models as Path B.

### 3. Install AgentStack

```powershell
git clone https://github.com/<org>/agentstack.git
cd agentstack
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -e ".[ollama]"
```

### 4. Configure

```powershell
$env:AGENTSTACK_BACKEND = "ollama"
$env:AGENTSTACK_WORKSPACE = "$HOME\agentstack-workspace"
```

To make these persistent across sessions:

```powershell
setx AGENTSTACK_BACKEND "ollama"
setx AGENTSTACK_WORKSPACE "$HOME\agentstack-workspace"
```

### Alternative: OpenAI-compatible endpoint

If you already run LM Studio, vLLM, or another OpenAI-compatible server:

```powershell
$env:AGENTSTACK_BACKEND = "openai"
$env:OPENAI_BASE_URL = "http://localhost:1234/v1"
$env:OPENAI_API_KEY = "lm-studio"   # any non-empty string is fine for local
```

See [backends](backends.md) for endpoint-specific notes.

## Optional extras

AgentStack ships several optional dependency groups:

```bash
pip install -e ".[mlx]"        # Apple Silicon MLX backend
pip install -e ".[ollama]"     # Ollama backend
pip install -e ".[openai]"     # OpenAI-compatible backend
pip install -e ".[server]"     # HTTP API server
pip install -e ".[dev]"        # tests, linters, pre-commit
pip install -e ".[all]"        # everything
```

## Troubleshooting

### `ImportError: No module named 'mlx'`

You installed without the `[mlx]` extra, or you are on a non-Apple-Silicon
machine. Either reinstall with `pip install -e ".[mlx]"` or switch to
another backend with `AGENTSTACK_BACKEND=ollama`.

### `ConnectionError: failed to reach Ollama at http://localhost:11434`

Ollama is not running. Start it:

```bash
ollama serve
```

On macOS and Windows it is normally installed as a background service; on
Linux you may need to enable a `systemd` unit (`systemctl --user enable
--now ollama`).

### Model not pulled

```
model "qwen2.5-coder:14b" not found
```

Run the corresponding `ollama pull` command. AgentStack never downloads Ollama
models on your behalf to avoid surprises.

### `OSError: [Errno 48] Address already in use` on port 11434 or 8765

Another instance of Ollama or AgentStack is bound to that port. Either kill the
other process or pick a new port (`OLLAMA_HOST=127.0.0.1:11500` for
Ollama, `AGENTSTACK_API_PORT=8766` for the optional AgentStack server).

### Hugging Face download is slow or fails

The first-run download is large. If your network drops, MLX picks up where
it left off. To pre-populate the cache manually:

```bash
huggingface-cli download mlx-community/Qwen2.5-14B-Instruct-4bit
```

### Permission denied writing to workspace

Make sure `AGENTSTACK_WORKSPACE` points somewhere writable. The default
`~/agentstack-workspace` is created on first run if it does not exist.

## Next steps

- [quickstart](quickstart.md) for a guided first session.
- [configuration](configuration.md) to tune every knob.
- [backends](backends.md) to pick or swap a backend.
