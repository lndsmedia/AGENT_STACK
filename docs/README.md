# AgentStack Documentation

AgentStack is a local-first AI orchestration platform. It routes user requests to
specialist models (reasoning, code, vision, retrieval), runs them on your own
hardware, and falls back to a hosted API only if you opt in.

These docs cover installation, configuration, and the moving parts under the
hood. Pick a starting point based on where you are.

## New here

- [installation](installation.md) - Mac/MLX, Linux/Ollama, Windows install paths.
- [quickstart](quickstart.md) - Five-minute walkthrough from `pip install` to
  asking the first question.
- [faq](faq.md) - Answers to the most common questions about scope, safety, and
  hardware requirements.

## Configuration and operation

- [configuration](configuration.md) - Environment variables, `src/config.py`
  constants, and an annotated `.env` example.
- [backends](backends.md) - MLX, Ollama, and OpenAI-compatible backends and
  when to pick which.
- [agent-modes](agent-modes.md) - The `auto`, `ask`, `plan`, and `build` modes
  and the contracts that each one enforces.
- [file-tools](file-tools.md) - The filesystem tools the coder agent can call,
  plus the workspace sandbox.
- [retrieval](retrieval.md) - The RAG layer: ingest, chunking, and search.

## Internals

- [architecture](architecture.md) - Orchestrator, router, specialist slots,
  chains, and memory management.
- [api-server](api-server.md) - The optional HTTP server.
- [plugins](plugins.md) - The plugin system (in progress).
- [development](development.md) - How to hack on AgentStack locally.
