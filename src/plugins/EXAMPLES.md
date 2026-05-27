# AgentStack Plugin Examples

Three complete, copy-paste-ready plugin examples covering each of the
three extension points the `PluginHub` exposes: **tools**, **chains**,
and **backends**. Drop any of them in `~/.agentstack/plugins/` and
restart AgentStack to see them load.

For the underlying API reference see [`README.md`](./README.md); for
the discovery internals see [`__init__.py`](./__init__.py).

---

## 1. A custom **tool** — `current_time`

The simplest extension point. A tool is just a named callable. Tools
are typically pure functions with no global state. They're useful for
exposing small utilities that a model can call from inside a chain.

Save as `~/.agentstack/plugins/current_time.py`:

```python
"""
current_time plugin — exposes a single tool that returns the local
wall-clock time as an ISO-8601 string. Useful for quick "what time
is it?" probes and for chains that need a timestamp in their prompt.
"""

from __future__ import annotations

from datetime import datetime

from src.plugins import Plugin, PluginHub


def current_time() -> str:
    """Return the current local time, ISO-8601, with seconds precision."""
    return datetime.now().isoformat(timespec="seconds")


class CurrentTimePlugin(Plugin):
    name = "current_time"
    version = "1.0.0"
    description = "Prints the current local time as an ISO-8601 string."

    def register(self, hub: PluginHub) -> None:
        hub.register_tool("current_time", current_time)
```

You can now look up the tool from anywhere AgentStack runs:

```python
from src.plugins.bootstrap import bootstrap, get_tool

bootstrap()
fn = get_tool("current_time")
print(fn())  # → '2026-05-14T11:23:04'
```

---

## 2. A custom **chain** — `brain_coder_brain`

Chains are dicts that describe a fixed multi-step pipeline through
existing models. The shape matches the entries in
[`src/orchestrator.py:CHAINS`](../orchestrator.py): a top-level
`description` string and a `steps` list where each step names a model
(`brain`, `coder`, `vision`, `retrieval`, `fallback`) and a
`prompt_template` that may reference `{input}` (the original user
request) and `{prev_output}` (the previous step's response).

Save as `~/.agentstack/plugins/brain_coder_brain.py`:

```python
"""
brain_coder_brain plugin — a 3-step pipeline that uses the brain to
plan, the coder to implement, and then the brain again to do a
self-review of the produced code.

This is similar to the built-in `code_review` chain but biased
towards short, single-file changes (the prompts are tighter).
"""

from __future__ import annotations

from src.plugins import Plugin, PluginHub


BRAIN_CODER_BRAIN = {
    "description": "Brain plans → Coder implements → Brain reviews.",
    "steps": [
        {
            "model": "brain",
            "prompt_template": (
                "You are planning a small, single-file code change. "
                "Restate the user's request as 3-5 concrete steps:\n\n"
                "{input}"
            ),
        },
        {
            "model": "coder",
            "prompt_template": (
                "Implement the following plan in code. "
                "Produce only the final file contents.\n\n"
                "Original request: {input}\n\n"
                "Plan from brain:\n{prev_output}"
            ),
        },
        {
            "model": "brain",
            "prompt_template": (
                "Review this implementation for correctness, edge cases, "
                "and obvious style issues. Be terse.\n\n"
                "Implementation:\n{prev_output}"
            ),
        },
    ],
}


class BrainCoderBrainPlugin(Plugin):
    name = "brain_coder_brain"
    version = "1.0.0"
    description = "Three-step brain→coder→brain review chain."

    def register(self, hub: PluginHub) -> None:
        hub.register_chain("brain_coder_brain", BRAIN_CODER_BRAIN)
```

The orchestrator picks chains up by name when the user invokes
`/chain brain_coder_brain <prompt>` in the TUI, or via the
`run_chain()` API.

---

## 3. A custom **backend** — `myllm`

Backends wrap an inference engine. To plug a new one in, subclass
[`src.backends.base.Backend`](../backends/base.py) and implement five
methods: `name`, `is_available`, `load`, `generate`, `stream_generate`,
`unload`. The example below points at a fictional `myllm-server` HTTP
endpoint and uses only stdlib (`urllib`) so it has no extra deps.

Save as `~/.agentstack/plugins/myllm_backend.py`:

```python
"""
myllm backend plugin — talks to a fictional `myllm-server` over HTTP.

This is a skeleton; replace the URL and the request/response shape
to match your real server. The example uses only urllib so it stays
dependency-free.
"""

from __future__ import annotations

import json
from typing import Any, Iterator, Tuple
from urllib import request as _urlreq

from src.backends.base import Backend
from src.plugins import Plugin, PluginHub


class MyLLMBackend(Backend):
    """Minimal HTTP-based backend pointing at myllm-server."""

    BASE_URL = "http://127.0.0.1:9876"

    @property
    def name(self) -> str:
        return "myllm"

    @classmethod
    def is_available(cls) -> bool:
        # In a real plugin you would probe `/health`. Here we just
        # claim availability — AgentStack will surface a clear error
        # from generate() if the server is down.
        return True

    def load(self, model_id: str) -> Tuple[Any, ...]:
        # No client state needed — the handle is just the model id.
        return (model_id,)

    def generate(self, model_handle: Any, prompt: str, max_tokens: int) -> str:
        (model_id,) = model_handle
        payload = json.dumps(
            {"model": model_id, "prompt": prompt, "max_tokens": max_tokens}
        ).encode("utf-8")
        req = _urlreq.Request(
            f"{self.BASE_URL}/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with _urlreq.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("text", "")

    def stream_generate(
        self, model_handle: Any, prompt: str, max_tokens: int
    ) -> Iterator[str]:
        # Naive streaming: emit the whole reply in one chunk. A real
        # backend would use server-sent events or chunked transfer.
        yield self.generate(model_handle, prompt, max_tokens)

    def unload(self, model_handle: Any) -> None:
        # Nothing to release — handle is just a string.
        return None


class MyLLMPlugin(Plugin):
    name = "myllm"
    version = "0.1.0"
    description = "HTTP backend for myllm-server."

    def register(self, hub: PluginHub) -> None:
        hub.register_backend("myllm", MyLLMBackend)
```

The orchestrator will be able to instantiate `MyLLMBackend` and pass
its handles to `generate` / `stream_generate` exactly as it does for
the built-in MLX, Ollama, and OpenAI backends.

---

## Testing your plugin locally

```python
from src.plugins.bootstrap import bootstrap, summary

hub, names = bootstrap(force_reload=True)
print("Loaded plugins:", names)
print("Hub summary:", summary())
```

`bootstrap(force_reload=True)` is the dev-loop friend — it re-scans
`~/.agentstack/plugins/` from scratch so you don't have to restart
AgentStack to pick up edits.
