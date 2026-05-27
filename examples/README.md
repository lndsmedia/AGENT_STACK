# AgentStack Examples Cookbook

This directory contains runnable, well-commented examples that walk you through
AgentStack's core features. Each script is self-contained and can be executed
directly from the repository root:

```bash
python examples/01_quickstart.py
```

All examples handle missing optional dependencies gracefully. If `mlx`,
`anthropic`, or other extras are not installed, the orchestrator will run in
placeholder mode and the examples will still produce valid output (responses
will simply be labeled `placeholder_mode: true`).

## Index

| # | File | Summary |
|---|------|---------|
| 01 | [01_quickstart.py](./01_quickstart.py) | The minimum viable AgentStack script: construct an `Orchestrator`, ask one question, print the response. |
| 02 | [02_streaming.py](./02_streaming.py) | Same as quickstart but uses `set_stream_callback` to print tokens as they arrive. |
| 03 | [03_chains.py](./03_chains.py) | Run a multi-step chain (`code_review`) with `mode="plan"` and inspect per-step output. |
| 04 | [04_rag.py](./04_rag.py) | Ingest documents into the retrieval model and query them; see how context flows into the brain. |
| 05 | [05_custom_plugin.py](./05_custom_plugin.py) | Implement a `Plugin` subclass, register a custom tool, and inspect `hub.tools`. |
| 06 | [06_http_client.py](./06_http_client.py) | Stdlib `urllib` client calling the AgentStack HTTP server with bearer auth. |
| 07 | [07_curl_examples.sh](./07_curl_examples.sh) | Curl-based snippets covering every public HTTP endpoint. |
| 08 | [08_yaml_config.py](./08_yaml_config.py) | Load `agentstack.config.yaml` and override defaults at runtime. |
| 09 | [09_multi_mode_workflow.py](./09_multi_mode_workflow.py) | Compare the four agent modes (`auto`, `ask`, `plan`, `build`). |

## Prerequisites

From the repository root, install AgentStack in editable mode:

```bash
pip install -e .
```

For full functionality (Apple Silicon inference, retrieval, Anthropic fallback)
install the optional extras:

```bash
pip install -e ".[mlx,rag,anthropic]"
```

## Running the HTTP examples (06, 07)

Start the server in one terminal:

```bash
agentstack-cli serve --host 127.0.0.1 --port 8000
```

Optionally protect it with a token:

```bash
export AGENTSTACK_API_TOKEN="your-secret-token"
agentstack-cli serve
```

Then run the client examples in another terminal. Both `06_http_client.py` and
`07_curl_examples.sh` will pick up `AGENTSTACK_API_TOKEN` automatically if it
is set in the environment.

## Conventions used in the examples

- Each script inserts the repository root onto `sys.path` so it works without
  installation.
- Optional imports are wrapped in `try`/`except` with hints to install the
  relevant extras.
- Output is plain text; no third-party formatting libraries are used.
- Network calls fall back gracefully when the server isn't running.

## Where to go next

After working through these examples, see:

- `docs/` for the full API reference.
- `tests/` for additional usage patterns covered by the suite.
- `.github/CONTRIBUTING.md` if you want to add a new example or feature.
