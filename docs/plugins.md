# Plugins

The plugin system lets you add new tools, new backends, and new chains
without forking AgentStack. This page documents the **anticipated** design.
Sections marked **(coming in v0.4)** are not final yet; check
`plugins/` in the repo for the current implementation as it lands.

## Goals

- **Drop-in.** Install a plugin with `pip install agentstack-plugin-<name>`
  and AgentStack picks it up at the next launch. No code changes in AgentStack
  itself.
- **Typed.** Plugins implement small, well-defined Python Protocols.
  Mismatches are caught at startup, not at the first call.
- **Bounded.** Plugins inherit the same sandbox and mode rules as
  built-in tools. A plugin cannot escape `AGENTSTACK_WORKSPACE` or bypass
  the active mode.

## Folder layout

```
plugins/
  agentstack-plugin-shell/
    pyproject.toml
    agentstack_plugin_shell/
      __init__.py
      plugin.py
  agentstack-plugin-vllm-backend/
    pyproject.toml
    agentstack_plugin_vllm/
      __init__.py
      plugin.py
```

You can also drop a single-file plugin into `${AGENTSTACK_PLUGINS_DIR}`,
default `~/.agentstack/plugins/`, for quick experiments.

## Entry point

Plugins register via the `agentstack.plugins` entry point group:

```toml
# pyproject.toml
[project.entry-points."agentstack.plugins"]
shell = "agentstack_plugin_shell.plugin:Plugin"
```

At startup, AgentStack enumerates the group, instantiates each `Plugin`
class, and calls `register()` to collect its contributions.

## Manifest **(coming in v0.4)**

Every plugin exposes a manifest:

```python
class Manifest:
    name: str               # globally unique, kebab-case
    version: str            # semver
    api_version: str        # "1"
    tools: list[type]       # zero or more Tool classes
    backends: list[type]    # zero or more Backend classes
    chains: list[type]      # zero or more Chain classes
    requires_modes: set[str] = {"build"}   # default trust level
```

`requires_modes` is the set of agent modes in which the plugin's tools
are surfaced to the model. A shell-exec plugin should restrict itself to
`build`, for example. See [agent-modes](agent-modes.md).

## Writing a custom tool **(coming in v0.4)**

A tool is a class with a typed `call()`:

```python
from agentstack.plugins import Tool, ToolResult

class HttpGet(Tool):
    name = "http_get"
    description = "Fetch a URL and return its body."

    class Args:
        url: str
        timeout_s: float = 5.0

    def call(self, args: Args, ctx) -> ToolResult:
        import urllib.request
        with urllib.request.urlopen(args.url, timeout=args.timeout_s) as r:
            body = r.read().decode("utf-8", errors="replace")
        return ToolResult.ok(body=body[:65536])
```

Tools see a `ctx` object with:

- `ctx.workspace: Path` - the active workspace root.
- `ctx.mode: str` - the active mode.
- `ctx.session_id: str` - the session ID.
- `ctx.log(event: dict)` - append a structured event to the tool log.

Tools that touch the filesystem **must** use `ctx.workspace`; AgentStack does
not enforce sandboxing inside arbitrary plugin code, only inside the
built-in file tools.

## Writing a custom backend **(coming in v0.4)**

Backends implement the same Protocol the built-in ones use:

```python
from agentstack.plugins import Backend, Model

class TensorRTBackend(Backend):
    name = "tensorrt"

    def load_model(self, model_id: str) -> Model:
        ...

    def unload_model(self, model: Model) -> None:
        ...

    def supports(self, feature: str) -> bool:
        return feature in {"stream", "tool_use"}
```

Once registered, a slot can be assigned to your backend by name:

```yaml
slots:
  brain:
    backend: tensorrt
    model: my-org/qwen2.5-14b-trt
```

## Writing a chain **(coming in v0.4)**

Chains are small Python coroutines that orchestrate specialist calls:

```python
from agentstack.plugins import Chain, step

class SecurityReview(Chain):
    name = "security_review"

    async def run(self, ctx):
        files = await step.coder("list_files", path=".")
        for f in files:
            findings = await step.brain(
                "review the following file for security issues",
                file=f,
            )
            ctx.append(findings)
        return ctx.merged()
```

Once installed, the chain shows up under `agentstack-cli chain
security_review` and in the TUI's `/chain` menu.

## Example plugins (planned)

- `agentstack-plugin-shell` - a sandboxed shell exec tool (`build`-only).
- `agentstack-plugin-browser` - read-only headless web fetch and HTML
  extraction.
- `agentstack-plugin-vllm` - a richer vLLM backend with structured outputs.
- `agentstack-plugin-postgres-rag` - a Postgres/pgvector alternative to the
  built-in Chroma store.

These do not yet exist in the official repo; the names above are the
naming convention to follow.

## Discovery and trust

Plugins are third-party Python packages. Treat them with the same
caution as any other dependency. AgentStack does **not** sandbox plugin code
itself - only the built-in file tools and the inference flow are
sandboxed. A plugin you install can read your home directory, make
network calls, and so on, just like any pip package.

Run plugins you understand. For more on what is sandboxed and what is
not, see [file-tools](file-tools.md).

## Roadmap

- v0.3: manifest format frozen, entry-point discovery, custom Tool
  classes.
- v0.4: custom Backend and Chain classes, per-plugin config schema.
- v0.5: signed manifests, optional capability declarations enforced at
  load time.

This page will be updated as each milestone lands.
