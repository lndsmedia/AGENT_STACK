# AgentStack Plugins

AgentStack can be extended with **plugins** — small Python modules that add custom
tools, model backends, or chain definitions without you having to fork the
AgentStack codebase. This document is the author's guide. If you just want to use
plugins someone else wrote, skip to [Installing plugins](#installing-plugins).

---

## Where plugins live

AgentStack looks in two places at startup:

### 1. User-level directory (single machine)

```
~/.agentstack/plugins/
```

On Windows this resolves to `C:\Users\<you>\.agentstack\plugins\`. On macOS and
Linux it's `/Users/<you>/.agentstack/plugins/` and `/home/<you>/.agentstack/plugins/`
respectively.

**You must create this directory yourself** — AgentStack will not create it for
you, and it is silently ignored if missing. Any `.py` file you drop inside
is imported once at startup. Files whose names start with `_` are skipped
(so `__init__.py` and `_helpers.py` are safe to keep alongside real plugins).

### 2. Installed Python packages (distribute via pip)

If you publish your plugin as a pip-installable package, declare it as an
entry point in the `agentstack.plugins` group. In `pyproject.toml`:

```toml
[project.entry-points."agentstack.plugins"]
my_plugin = "my_package.my_module:MyPlugin"
```

The right-hand side may resolve to either a `Plugin` subclass directly, or
a module containing one or more `Plugin` subclasses. AgentStack uses
`importlib.metadata.entry_points` to find them.

---

## The Plugin API

The entire surface lives in `src/plugins/__init__.py`. The two classes you
care about are `Plugin` and `PluginHub`.

### `Plugin` (abstract base class)

```python
class Plugin(ABC):
    name: str = ""           # required — must be set on the subclass
    version: str = "0.1.0"   # recommended
    description: str = ""    # recommended

    def register(self, hub: PluginHub) -> None:
        ...
```

`register` is called exactly once at AgentStack startup. Use it to wire your
callables/classes into the hub. **Do not do heavy work there** — AgentStack is
still booting. Just register names; the orchestrator will call your code
lazily when a user actually needs it.

### `PluginHub`

The hub exposes three registration methods, one per extension point:

| Method | Purpose |
| --- | --- |
| `register_tool(name, func)` | Add a callable to the tool registry |
| `register_chain(name, chain_def)` | Add a chain definition (a `dict`) |
| `register_backend(name, backend_cls)` | Add a model backend class |

Names are last-write-wins, but AgentStack logs a `plugin_warning` event when one
plugin overwrites another's name, so conflicts are visible.

The hub also exposes `tools`, `chains`, and `backends` as plain dicts if
you need to inspect what's loaded.

---

## A complete example

See [`example_plugin.py`](./example_plugin.py) in this directory. It
implements a stub `get_weather(city)` tool and is the canonical reference
for the shape of a plugin file.

The short version:

```python
from src.plugins import Plugin, PluginHub

def get_weather(city: str) -> str:
    return f"Weather in {city}: sunny"

class WeatherPlugin(Plugin):
    name = "weather"
    version = "0.1.0"
    description = "Stub weather tool."

    def register(self, hub: PluginHub) -> None:
        hub.register_tool("get_weather", get_weather)
```

Drop that in `~/.agentstack/plugins/weather.py` and you're done.

---

## Installing plugins

For a user-level plugin:

1. Create the directory (AgentStack does NOT create it):
   - **Windows:** `mkdir %USERPROFILE%\.agentstack\plugins`
   - **macOS/Linux:** `mkdir -p ~/.agentstack/plugins`
2. Copy or symlink the `.py` file into it.
3. Restart AgentStack. Look for a `plugin_loaded` line in the log.

For a pip-installable plugin, just `pip install` it into the same
environment as AgentStack and restart.

---

## Error handling

Plugin discovery is robust:

- If `~/.agentstack/plugins/` doesn't exist, discovery returns silently.
- If a plugin file has a `SyntaxError`, `ImportError`, or raises during
  import, AgentStack logs a `plugin_error` event and skips it. Other plugins
  continue to load.
- If a plugin's `register()` raises, AgentStack logs the failure and skips that
  plugin; everything else still loads.

So a bad plugin can never crash AgentStack itself. Check the logs (the
`plugin_error` event type) when something doesn't show up.

---

## Security considerations

**Plugins are arbitrary Python code running inside the AgentStack process with
your user's permissions.** A plugin can read your files, make network
calls, exec shell commands, and so on. AgentStack does no sandboxing today.

Practical guidance:

- **Only install plugins from sources you trust** — typically your own code,
  or pip packages from authors with a reputation.
- **Read the source.** Plugins are usually small. Skim `register()` and any
  callables it wires up.
- **Audit before updating.** A plugin you trusted at v1.0 is not
  automatically trustworthy at v2.0.
- **Prefer the entry-point path for shared plugins** — it gives you a
  package version, a signed wheel, and a clear publisher, all of which the
  user-dir path lacks.

A future AgentStack release may add subprocess-based sandboxing for plugins; see
`PLUGINS_DESIGN.md` for the current thinking. Until then, treat installing
a plugin as equivalent to running an unknown Python script.

---

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Plugin not loaded, no log line | File starts with `_`, or `~/.agentstack/plugins/` doesn't exist |
| `plugin_error` on import | Syntax error or missing dependency in plugin |
| `plugin_error: empty name` | Your `Plugin` subclass forgot to set `name` |
| Two plugins with same tool name | Last one wins; check `plugin_warning` events |
