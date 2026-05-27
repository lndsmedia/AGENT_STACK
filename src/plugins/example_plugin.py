"""
Reference plugin for AgentStack.

This file is a working example you can copy as a starting point for your own
plugins. It does nothing useful on its own — it registers a fake ``get_weather``
tool that always returns a stub string — but it demonstrates every moving part
of the plugin API.

How the plugin system finds your code
-------------------------------------

There are two supported ways to ship a plugin:

1. **User-level (single machine).** Drop a ``.py`` file into
   ``~/.agentstack/plugins/``. On Windows this is
   ``C:\\Users\\<you>\\.agentstack\\plugins\\``. AgentStack scans the directory at startup,
   imports each file, and looks for subclasses of :class:`src.plugins.Plugin`.
   You do not need to install anything; the file just has to be there.

2. **Pip-installable package.** In your package's ``pyproject.toml``, declare
   an entry point in the ``agentstack.plugins`` group::

       [project.entry-points."agentstack.plugins"]
       my_plugin = "my_package.my_module:MyPlugin"

   The right-hand side can be either a Plugin subclass or a module containing
   one. AgentStack discovers entry points via ``importlib.metadata``.

What you have to implement
--------------------------

Subclass :class:`src.plugins.Plugin`, set ``name`` (required), ``version`` and
``description`` (recommended), and override :meth:`register`. Inside
``register``, call any combination of:

- ``hub.register_tool(name, func)`` — expose a callable as a named tool.
- ``hub.register_chain(name, chain_def)`` — add a chain definition (dict).
- ``hub.register_backend(name, backend_cls)`` — add a model backend class.

``register`` is called exactly once, at AgentStack startup. Do NOT do expensive work
there — register the names and let the orchestrator call your code lazily.

Security
--------

Plugins run in the host AgentStack process with your user's full permissions. Only
install plugins from sources you trust. See ``README.md`` next to this file.
"""

from __future__ import annotations

from src.plugins import Plugin, PluginHub


def get_weather(city: str) -> str:
    """
    Stub weather tool. Returns a fixed string for any input.

    Real plugins would call a weather API here, validate ``city``, handle
    errors, etc. This stub exists only so tests and demos have something
    deterministic to call.
    """
    if not isinstance(city, str) or not city.strip():
        return "Weather: unknown location"
    return f"Weather in {city.strip()}: sunny, 72F (stub data from example_plugin)"


class WeatherPlugin(Plugin):
    """
    Reference Plugin implementation.

    Registers exactly one tool, ``get_weather``. Look at the ``register``
    method below for the canonical shape of a plugin entry point.
    """

    name = "weather"
    version = "0.1.0"
    description = "Reference plugin that exposes a stub get_weather(city) tool."

    def register(self, hub: PluginHub) -> None:
        # Wire the module-level function into the hub under a stable name.
        # The orchestrator will look it up by this name when it eventually
        # consumes the tool registry.
        hub.register_tool("get_weather", get_weather)
