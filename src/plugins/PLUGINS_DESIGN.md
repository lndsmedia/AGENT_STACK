# Plugin System — Internal Design

Status: **v0.3** (initial implementation). Hook-up to the orchestrator is
planned for v0.4 and is explicitly out of scope here.

This document is for AgentStack maintainers. End-user / plugin-author
documentation lives in `README.md` next to this file.

---

## Goals

1. Let users extend AgentStack (tools, backends, chains) without forking.
2. Two installation paths: a drop-in user directory and pip entry points.
3. **Robustness:** a bad plugin never crashes the host. Discovery is best
   effort and logged.
4. **Zero new runtime dependencies.** Pure stdlib (`importlib`,
   `importlib.metadata`, `pathlib`, `inspect`).
5. Python 3.10+ only. Cross-platform.

## Non-goals (for v0.3)

- Sandboxing. Plugins are arbitrary trusted user code today (see
  [Security](#security-model)).
- Versioning / dependency resolution between plugins.
- Hot reload. Plugins load once at startup. A restart is required.
- Direct orchestrator integration. The orchestrator does not yet read the
  hub. That ships in v0.4.

---

## Discovery flow

```
load_all_plugins(hub)
    discover_plugins()
        _discover_from_user_dir()
            for each *.py in ~/.agentstack/plugins/ (skip files starting with "_"):
                _import_file_as_module()   <-- catches ImportError/SyntaxError/etc
                _instantiate_plugins_from_module()
                    find Plugin subclasses, instantiate, validate name
        _discover_from_entry_points()
            for each ep in entry_points(group="agentstack.plugins"):
                ep.load()                  <-- catches all exceptions
                if class: instantiate
                if module: scan for Plugin subclasses
    for each Plugin instance:
        plugin.register(hub)               <-- catches all exceptions
        log "plugin_loaded" on success
        log "plugin_error" on failure
    return list of loaded plugin names
```

User-dir plugins are loaded **before** entry-point plugins. Because the hub
uses last-write-wins semantics with a warning log, this means a
pip-installed plugin will shadow a same-named user-dir plugin. That ordering
is convenient for users iterating locally on top of an installed plugin.

## File layout

```
src/plugins/
    __init__.py          Plugin, PluginHub, discover_plugins, load_all_plugins
    example_plugin.py    Reference WeatherPlugin
    README.md            Author-facing guide
    PLUGINS_DESIGN.md    This file
```

Only `__init__.py` is part of the runtime API. The example and docs are
informational.

## Module naming

`_import_file_as_module` synthesises module names of the form
`_agentstack_plugin_<stem>_<hash>` to avoid `sys.modules` collisions between two
plugin files that happen to share a basename. The hash is `abs(hash(path))`,
which is stable within a process but not across processes — which is fine,
because we re-import on every startup.

If import fails, we pop the half-initialised module out of `sys.modules` so
a subsequent successful import of a different file with the same generated
name can't pick up stale state.

## Error boundary

We catch a bare `Exception` (not just `ImportError | SyntaxError |
AttributeError`) in import and entry-point loading because plugin top-level
code is genuinely untrusted and may raise anything — `ValueError`,
`RuntimeError`, even `SystemExit` if someone is being very rude. The task
spec lists `ImportError | SyntaxError | AttributeError`; we treat that as
the minimum, not the maximum.

All errors are routed through `src.logger.log_event("plugin_error", ...)`
with the traceback in the `details` dict for postmortem.

A defensive try/except wraps the logger import itself so the plugin system
remains importable in test environments where `src.logger` isn't on the
path; in that fallback it prints to stdout.

## PluginHub semantics

The hub is intentionally minimal:

- Three dicts: `tools`, `chains`, `backends`.
- `register_*` methods do shallow type checks (tool is callable, chain is
  dict, backend is a class) and emit `plugin_warning` on overwrite.
- No removal API. Plugin lifetime equals process lifetime.

Type-checking the actual *shape* of registered objects (e.g. that a backend
class implements the right interface) is the orchestrator's job in v0.4.
The hub is just a typed key-value store.

## Security model

**Today: none.** Plugins are imported into the AgentStack process and run with
the user's full permissions. They can read files, hit the network, spawn
subprocesses, etc.

The README is explicit about this. We mitigate it via:

1. Discoverability — the user dir is opt-in (they have to create it) and
   entry-point plugins require an explicit `pip install`.
2. Logging — every load emits a `plugin_loaded` event with name/version,
   so a user can audit what's running.
3. Last-write-wins warnings — silent shadowing is a phishing vector, so
   conflicts are loud in the log.

### Future work

Options under consideration for a later release:

- **Subprocess isolation.** Run each plugin in its own process with a thin
  IPC protocol. Buys real isolation; costs latency, complexity, and
  Windows-vs-Unix portability headaches.
- **Capability-based API.** Plugins declare what they need (network, fs,
  shell) in a manifest; AgentStack enforces at the hub boundary. Useful even
  without process isolation, as a least-privilege hint.
- **Signing / allowlists.** A `~/.agentstack/plugins/allowed.toml` of known
  hashes, with a confirmation prompt for new ones.

None of these block v0.3.

## Orchestrator hook-up (v0.4 plan)

Out of scope here, but for context:

1. The orchestrator startup will construct a single `PluginHub`, call
   `load_all_plugins(hub)`, and stash the returned name list.
2. The tool router will consult `hub.tools` after its built-in tool table,
   so plugin tools are additive but cannot override core tools.
3. The model registry will consult `hub.backends` similarly.
4. Chain definitions in `hub.chains` will be merged into the orchestrator's
   chain library at boot.

The contract between hub and orchestrator is the dict shapes above. As
long as we don't break those, v0.3 plugins will keep working in v0.4.

## Testing strategy (for v0.3)

The test suite is out of scope for this changeset, but the design admits
straightforward unit tests:

- `PluginHub` registration: assert dicts, assert overwrite warning fires.
- `discover_plugins` with a tmp dir patched into `_user_plugin_dir`: drop
  good/bad files in, assert good ones load and bad ones log+skip.
- `load_all_plugins` with a stub plugin whose `register` raises: assert
  it does not crash and is omitted from the returned list.

We will add these tests in the same PR that wires the orchestrator up in
v0.4.
