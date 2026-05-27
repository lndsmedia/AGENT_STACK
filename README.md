<div align="center">

<img src="AgentStack_Image3.png" alt="AgentStack" width="480" />

> A local stack of AI specialists

[![CI](https://github.com/lndsmedia/AI_STACK/actions/workflows/ci.yml/badge.svg)](https://github.com/lndsmedia/AI_STACK/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Status: alpha](https://img.shields.io/badge/status-alpha-orange.svg)](#status)
[![PyPI](https://img.shields.io/pypi/v/agentstack)](https://pypi.org/project/agentstack/)
[![Discussions](https://img.shields.io/badge/discussions-join-c2410c.svg)](https://github.com/lndsmedia/AI_STACK/discussions)

[Quickstart](#quickstart) · [Features](#features) · [Architecture](#architecture) · [Configuration](#configuration) · [Docs](docs/README.md) · [Roadmap](docs/roadmap.md)

</div>

> ⚠ **Alpha** — public APIs may change before v1.0. Pin a tag if you depend on it.

## What is AgentStack

AgentStack routes each request to the right specialist model — brain for reasoning, coder for code and files, vision for images, retrieval for your own notes — and keeps them sharing context. Runs entirely on your machine.

A single big model is a generalist. It's fine at everything, slow at niche tasks, and expensive to run when you're really only using one corner of it at a time. Cloud APIs are the inverse: fast and capable, but every prompt leaves your machine, every token costs money, and the system prompt that turned a chat model into "your coding assistant" is one upstream change away from breaking. Prompt-engineering one model to act like five is brittle whether the model lives on your laptop or in someone else's data center.

The stack is the other direction. Four named slots — `brain`, `coder`, `vision`, `retrieval` — each filled by a model that's actually good at that job. A small classifier router scores each prompt and dispatches it to the right slot. Slots share a context store, so the coder can answer a follow-up about something the brain just explained. Each slot is backend-agnostic: any slot can be filled by a local model (MLX, Ollama) **or** a remote API (OpenAI-compatible — works with OpenAI, Anthropic, Groq, Together, LM Studio, vLLM, llama.cpp, anything that speaks the chat-completions format). API-backed slots participate in chains and shared context exactly like local ones — there's no separate "API mode". On top of that, an optional safety-net fallback can route to a hosted model when a slot fails; you can disable it for a strictly air-gapped install.

Day one you get a Textual TUI (cream, dark, or nord themes), a headless CLI (`agentstack-cli`) for scripting, an optional FastAPI server with an OpenAI-compatible health endpoint, retrieval-augmented generation backed by a local ChromaDB store, sandboxed file tools the coder can call to read and write inside a workspace directory, and four agent modes (`auto`, `ask`, `plan`, `build`) that adjust how aggressive the stack is about taking action.

A reranker for retrieval, a polished plugin system, and a multi-agent coordination layer are next. See [the roadmap](docs/roadmap.md) for what's planned and what's tracked.

```bash
pip install agentstack[mlx,rag,anthropic]; agentstack
```

## Features

<table>
<tr>
<td width="50%">

**Smart routing**
A confidence-scored classifier picks the specialist slot per prompt.

</td>
<td width="50%">

**Specialist slots**
Brain, coder, vision, retrieval — each one swappable per backend.

</td>
</tr>
<tr>
<td width="50%">

**Shared context**
Slots write to one context store, so handoffs don't lose state.

</td>
<td width="50%">

**Agent modes**
`auto`, `ask`, `plan`, `build` — pick how much the stack acts on its own.

</td>
</tr>
<tr>
<td width="50%">

**Retrieval (RAG)**
Local ChromaDB + BGE-M3 embeddings. Ingest a folder, query it inline.

</td>
<td width="50%">

**File tools (sandboxed)**
Read, write, edit, and search files inside a workspace directory only.

</td>
</tr>
<tr>
<td width="50%">

**Live streaming**
Tokens stream into the TUI as they're produced; ESC interrupts cleanly.

</td>
<td width="50%">

**Cross-platform backends**
MLX on Apple Silicon, Ollama everywhere else, OpenAI-compatible endpoints anywhere.

</td>
</tr>
</table>

## Quickstart

Pick the install path that matches your hardware. The TUI launches via `agentstack`; everything else is also reachable from `agentstack-cli`.

<details>
<summary><b>macOS (Apple Silicon, MLX)</b></summary>

The recommended path on M1/M2/M3/M4 Macs with 16 GB+ unified memory. MLX runs the models on-device at native speed.

```bash
pip install agentstack[mlx,rag,anthropic,trash]
cp .env.example .env
agentstack
```

The first launch downloads the default 4-bit MLX weights (~40 GB total across all four slots). You can swap any slot for a smaller model in `agentstack.config.yaml`.

</details>

<details>
<summary><b>Linux / Windows (Ollama)</b></summary>

The cross-platform path. AgentStack talks to a local [Ollama](https://ollama.com) server.

```bash
pip install agentstack[ollama,rag,trash]
export AGENTSTACK_BACKEND=ollama        # PowerShell: $env:AGENTSTACK_BACKEND="ollama"
ollama pull llama3.1
agentstack
```

Vision is currently MLX-only; on the Ollama path the vision slot is unavailable until you pull a vision-capable Ollama model and point the slot at it.

</details>

<details>
<summary><b>Docker (zero-setup trial)</b></summary>

The fastest way to kick the tires without installing anything Python-side. Docker support landed in this release; see [docs/docker.md](docs/docker.md) for the production-grade compose file.

```bash
docker compose up -d
docker compose exec ollama ollama pull llama3.1
```

The HTTP server comes up at `http://localhost:8000/v1/health`. From there, `curl` or any OpenAI-compatible client can drive the stack.

</details>

<details>
<summary><b>Headless / scripting</b></summary>

For CI, batch jobs, or anything that doesn't want a TUI. Same engine, no curses.

```bash
agentstack-cli ask "summarize the change history of this repo" --mode ask
agentstack-cli chain code_review --file src/router.py
agentstack-cli ingest ~/Documents/notes --collection notes
```

`ask` is a one-shot prompt. `chain` runs a named multi-model chain. `ingest` adds files to a retrieval collection. See [docs/quickstart.md](docs/quickstart.md) for a full walkthrough.

</details>

## Architecture

```
                +---------------------+
                |     User Input      |
                +----------+----------+
                           |
                           v
                +----------+----------+
                |       Router        |
                |  (confidence score) |
                +----------+----------+
                           |
        +------------------+------------------+
        |                  |                  |
        v                  v                  v
   +----+----+        +----+----+        +----+----+
   |  Brain  |        |  Coder  |        | Vision  |
   |  slot   |        |  slot   |        |  slot   |
   +----+----+        +----+----+        +----+----+
   local or          local or          local or
   API model         API model         API model
        |                  |                  |
        |       +----------+----------+       |
        |       |    Retrieval slot   |       |
        |       |    (RAG context)    |       |
        |       +----------+----------+       |
        |                  |                  |
        +------------------+------------------+
                           |
                  +--------+--------+
              success                on failure
                  |                       v
                  |          +------------+-----------+
                  |          |   API safety net       |
                  |          |   (opt-in fallback)    |
                  |          +------------+-----------+
                  |                       |
                  +--------+--------------+
                           |
                           v
                +----------+----------+
                |   Shared Context    |
                |   (per-session)     |
                +----------+----------+
                           |
                           v
                +----------+----------+
                |      Response       |
                +---------------------+

   Backends per slot:  MLX | Ollama | OpenAI-compatible API
   (the OpenAI-compatible backend talks to OpenAI, Anthropic,
   Groq, Together, LM Studio, vLLM, llama.cpp, ...)

   On multi-step:     Slot --> [ Chain: plan -> code -> verify ] --> Response
```

The router is a small classifier that scores the prompt against the four slot types and dispatches to the highest-confidence one. Below a configurable threshold it defers to the brain. Slots write to a per-session shared context so a follow-up to a coder response can be answered by the brain without re-grounding. Chains are named sequences of slot calls — useful for tasks that always benefit from a plan-then-execute pattern.

Each slot is backend-agnostic. The same brain/coder/vision/retrieval contract is implemented by three backends — MLX (local Apple Silicon), Ollama (local everywhere), and the OpenAI-compatible HTTP backend, which targets any provider that speaks the OpenAI chat-completions protocol (OpenAI, Anthropic, Groq, Together, Mistral, DeepSeek, plus local servers like LM Studio, vLLM, and llama.cpp). API-backed slots are first-class: they share context, participate in chains, and stream tokens to the TUI the same way local models do. You can mix freely — e.g. a local MLX coder paired with a remote Groq brain — and a single config swap moves any slot from local to API or the other way around. The optional opt-in safety-net fallback, on top of all this, fires only when the primary slot fails repeatedly and is configured separately. Full diagrams and the orchestrator's state machine live in [docs/architecture.md](docs/architecture.md).

## Default models

All defaults are slot-swappable from `agentstack.config.yaml`. Sizes are 4-bit quantized where applicable.

| Slot      | Default model       | Size    | Role                                       |
| --------- | ------------------- | ------- | ------------------------------------------ |
| Brain     | GLM-4-32B-0414      | ~18 GB  | General reasoning and conversation         |
| Coder     | Qwen3.6-35B-A3B     | ~18 GB  | Code generation, edits, file operations    |
| Vision    | Qwen2.5-VL 3B       | ~3 GB   | Image understanding (MLX-only today)       |
| Retrieval | BGE-M3              | ~2 GB   | Embeddings for RAG                         |

Per-backend swap recipes (Ollama tags, OpenAI-compatible endpoints, alternative MLX weights) are in [docs/backends.md](docs/backends.md).

## Commands

Slash commands and key bindings in the TUI:

| Command       | Key       | Effect                                              |
| ------------- | --------- | --------------------------------------------------- |
| `/status`     | `ctrl+s`  | Show backend, slot health, and session state        |
| `/help`       | —         | List slash commands                                 |
| `/image`      | —         | Attach an image for the vision slot                 |
| `/chain`      | —         | Run a named multi-model chain                       |
| `/ingest`     | —         | Ingest files or a folder into the retrieval store   |
| `/add`        | —         | Add a single document to the active collection      |
| `/knowledge`  | —         | List, switch, or delete retrieval collections       |
| `/mode`       | `ctrl+m`  | Cycle agent mode: auto → ask → plan → build         |
| `/theme`      | `ctrl+t`  | Cycle TUI theme: cream → dark → nord                |
| `/clear`      | `ctrl+l`  | Clear the current chat view                         |
| —             | `esc`     | Cancel the in-flight generation, keep partial text  |
| `/quit`       | `ctrl+q`  | Exit                                                |

## Configuration

AgentStack reads `agentstack.config.yaml` first (project root or `~/.agentstack/`), then `.env`, then environment variables, then any explicit Python overrides — later sources win. All keys are optional; the defaults work out of the box. Full reference: [docs/configuration.md](docs/configuration.md).

| `agentstack.config.yaml`                          | `.env`                                                |
| ------------------------------------------------- | ----------------------------------------------------- |
| <pre>backend: mlx&#10;workspace: ~/agentstack-workspace&#10;slots:&#10;  brain:&#10;    model: mlx-community/GLM-4-32B-0414-4bit&#10;  coder:&#10;    # Local OR remote — point at any OpenAI-compatible endpoint:&#10;    backend: openai&#10;    model: meta-llama/Llama-3.3-70B-Instruct-Turbo&#10;fallback:&#10;  enabled: true&#10;  model: claude-sonnet-4-6&#10;router:&#10;  min_confidence: 0.15</pre> | <pre>AGENTSTACK_BACKEND=mlx&#10;AGENTSTACK_WORKSPACE=~/agentstack-workspace&#10;AGENTSTACK_LOG_DIR=&#10;&#10;# Any OpenAI-compatible endpoint — works as primary slot&#10;# or fallback. Examples: OpenAI, Groq, Together, LM Studio, vLLM.&#10;OPENAI_API_KEY=&#10;OPENAI_BASE_URL=https://api.groq.com/openai/v1&#10;&#10;# Optional Anthropic safety-net fallback&#10;ANTHROPIC_API_KEY=</pre> |

## Why "AgentStack"?

The name is the metaphor. Each agent is a specialist — a reasoner, a coder, a vision model, a retriever — and the stack is the thin orchestration layer that decides which one handles each request and keeps them sharing context. Together they do what no one of them could do alone.

## Comparison

A short, honest comparison. Each tool below is excellent at what it's built for; AgentStack overlaps on some of those things and not on others.

| Capability                  | AgentStack | Ollama (alone) | LM Studio | LocalAI | ChatGPT |
| --------------------------- | :--------: | :------------: | :-------: | :-----: | :-----: |
| Local-first                 |   yes      |     yes        |   yes     |   yes   |   no    |
| Multi-model routing         |   yes      |     no         |   no      |   no    |   no    |
| File tools (sandboxed)      |   yes      |     no         |   no      |   no    |   yes (Code Interpreter, hosted) |
| RAG (built-in)              |   yes      |     no         |   no      |   yes   |   yes   |
| Agent modes                 |   yes      |     no         |   no      |   no    |   partial (Tools / Tasks)        |
| Plugin system               |  partial (planned)  |     no         |   no      |   partial |   yes (GPTs) |
| License                     |  Apache-2.0 |   MIT          | Proprietary | MIT   | Proprietary |

**Ollama** wins on simplicity — one binary, `ollama run`, done. AgentStack happily uses it as a backend. **LocalAI** wins on its web UI and OpenAI-compatible breadth. **LM Studio** wins on model discovery and a polished GUI. **ChatGPT** wins on raw model quality and a deep integration ecosystem. AgentStack's only claim is in the one row none of them check: routing across multiple local specialists with one shared context. If you only need a single model, use Ollama or LM Studio. If you need a hosted assistant with the best model on tap, use ChatGPT. Pick AgentStack when you want several models, locally, cooperating. The longer per-tool write-up is in [docs/comparison.md](docs/comparison.md).

## Roadmap

- **v0.3 (current)** — public release: backends (MLX / Ollama / OpenAI-compatible), Docker, packaging, docs.
- **v0.4 (planned)** — retrieval reranker, plugin system polish, expanded chain library.
- **v0.5 (planned)** — multi-agent coordination layer.
- **v1.0 (goal)** — stable public API, in-process training pipeline for slot-tuned models.

Full milestones, tracking issues, and design notes are in [docs/roadmap.md](docs/roadmap.md).

## Contributing

Pull requests welcome. The development setup, coding conventions, and review process are in [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md). All contributors are expected to follow the [Code of Conduct](.github/CODE_OF_CONDUCT.md). Open an issue first for anything larger than a one-file change so we can talk about the shape of it.

## Security

If you find a vulnerability, please follow the disclosure process in [.github/SECURITY.md](.github/SECURITY.md) instead of opening a public issue.

## License

Apache License 2.0. See [LICENSE](LICENSE) for the full text.

## Acknowledgements

AgentStack stands on a lot of open work. Thanks to [MLX](https://github.com/ml-explore/mlx) for the on-device array framework, [Textual](https://github.com/Textualize/textual) and [Rich](https://github.com/Textualize/rich) for everything visible in the TUI, [ChromaDB](https://github.com/chroma-core/chroma) for the local vector store, [sentence-transformers](https://github.com/UKPLab/sentence-transformers) for embedding utilities, [Ollama](https://github.com/ollama/ollama) for making local model serving boring in the best way, and the teams behind **GLM**, **Qwen**, and **BGE-M3** for releasing weights the rest of us can build on. Building on giants' shoulders is the only way any of this ships in a year instead of a decade.

---

<div align="center">

Made with care for people who want their AI on their own machine.

`AgentStack`

</div>
