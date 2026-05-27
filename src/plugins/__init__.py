"""
AgentStack Plugin System.

This module defines the public Plugin API used by third parties to extend AgentStack
with custom file tools, custom model backends, and custom chains, without
forking the codebase.

Two discovery paths are supported:

1. **User-level plugins** — any ``*.py`` file dropped into ``~/.agentstack/plugins/``
   is imported and scanned for subclasses of :class:`Plugin`. This is intended
   for ad-hoc, single-machine extensions.

2. **Package entry points** — installed Python distributions can expose
   plugins by declaring an entry point in the ``agentstack.plugins`` group. This is
   the recommended path for plugins that are pip-installable.

Both paths are robust: a malformed plugin will be logged via
``src.logger.log_event`` and skipped, never crashing the host process.

Hook-up to the orchestrator is intentionally out-of-scope for this module;
that integration is planned for v0.4. For now, plugins simply populate the
:class:`PluginHub` registries and callers may inspect them.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import sys
import traceback
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Avoid circular imports at runtime; only needed for type checking.
    pass

try:
    # Importing the logger lazily inside functions would also work, but
    # importing at module load lets us fail loudly if the logger itself is
    # broken (which is a real bug, unrelated to plugins).
    from src.logger import log_event
except Exception:  # pragma: no cover - fallback for unusual import contexts

    def log_event(event_type: str, message: str, details: dict | None = None):
        # Best-effort fallback so the plugin system is still usable in
        # environments where the project logger is not importable (e.g. tests).
        print(f"[{event_type.upper()}] {message} {details or ''}")


# Entry-point group name used by pip-installed plugins.
ENTRY_POINT_GROUP = "agentstack.plugins"

# User-level plugin directory. Resolved lazily via Path.home() so the value
# stays correct cross-platform and respects env overrides at call time.
USER_PLUGIN_DIRNAME = ".agentstack/plugins"


def _user_plugin_dir() -> Path:
    """Return the cross-platform user plugin directory."""
    return Path.home() / ".agentstack" / "plugins"


class Plugin(ABC):
    """
    Base class for all AgentStack plugins.

    Subclasses MUST set the ``name`` class attribute. They SHOULD set
    ``version`` and ``description``. They MUST implement :meth:`register`,
    which is called exactly once at load time and is the place to wire
    tools/backends/chains into the supplied :class:`PluginHub`.

    Example::

        class MyPlugin(Plugin):
            name = "my_plugin"
            version = "1.0.0"
            description = "Does a thing."

            def register(self, hub):
                hub.register_tool("my_tool", lambda x: x.upper())
    """

    name: str = ""
    version: str = "0.1.0"
    description: str = ""

    @abstractmethod
    def register(self, hub: PluginHub) -> None:
        """Wire this plugin's capabilities into the given :class:`PluginHub`."""
        raise NotImplementedError


class PluginHub:
    """
    Central registry that plugins write to during :meth:`Plugin.register`.

    The hub keeps three independent namespaces — tools, chains, and backends —
    each a plain ``dict`` keyed by string name. Registration is last-write-wins
    but emits a log event when a name is overwritten so conflicts are visible.

    The hub deliberately does NOT validate the shape of registered values; it
    is the orchestrator's job to type-check tools and backends when it
    eventually consumes the registry (see ``PLUGINS_DESIGN.md``).
    """

    def __init__(self) -> None:
        self.tools: dict[str, Callable] = {}
        self.chains: dict[str, dict] = {}
        self.backends: dict[str, type] = {}

    def _warn_if_overwriting(self, kind: str, name: str, registry: dict) -> None:
        if name in registry:
            log_event(
                "plugin_warning",
                f"Plugin {kind} '{name}' is being overwritten",
                {"kind": kind, "name": name},
            )

    def register_tool(self, name: str, func: Callable) -> None:
        """Register a callable tool under ``name``."""
        if not callable(func):
            raise TypeError(f"Tool '{name}' must be callable, got {type(func)!r}")
        self._warn_if_overwriting("tool", name, self.tools)
        self.tools[name] = func

    def register_chain(self, name: str, chain_def: dict) -> None:
        """Register a chain definition (a plain dict) under ``name``."""
        if not isinstance(chain_def, dict):
            raise TypeError(f"Chain '{name}' must be a dict, got {type(chain_def)!r}")
        self._warn_if_overwriting("chain", name, self.chains)
        self.chains[name] = chain_def

    def register_backend(self, name: str, backend_cls: type) -> None:
        """Register a backend class under ``name``."""
        if not isinstance(backend_cls, type):
            raise TypeError(f"Backend '{name}' must be a class, got {type(backend_cls)!r}")
        self._warn_if_overwriting("backend", name, self.backends)
        self.backends[name] = backend_cls


def _import_file_as_module(path: Path) -> object | None:
    """
    Import a standalone ``.py`` file as a module, returning the module object
    or None on failure. Failures are logged but do not propagate.
    """
    # Synthesise a unique module name so two plugins with the same filename
    # in different directories don't collide in ``sys.modules``.
    mod_name = f"_agentstack_plugin_{path.stem}_{abs(hash(str(path)))}"
    try:
        spec = importlib.util.spec_from_file_location(mod_name, path)
        if spec is None or spec.loader is None:
            log_event(
                "plugin_error",
                f"Could not build import spec for {path}",
                {"path": str(path)},
            )
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)
        return module
    except (ImportError, SyntaxError, AttributeError, Exception) as exc:
        # Catching bare Exception is intentional: a plugin's top-level code is
        # untrusted and may raise anything (ValueError, RuntimeError, etc.).
        # We never want a bad plugin to crash discovery.
        log_event(
            "plugin_error",
            f"Failed to import plugin file {path}: {exc}",
            {
                "path": str(path),
                "error": str(exc),
                "traceback": traceback.format_exc(),
            },
        )
        # Don't leave a half-initialised module in sys.modules.
        sys.modules.pop(mod_name, None)
        return None


def _instantiate_plugins_from_module(module: object) -> list[Plugin]:
    """Find Plugin subclasses inside ``module`` and instantiate them."""
    found: list[Plugin] = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        # Only consider classes defined in (or re-exported from) this module
        # that are proper subclasses of Plugin, excluding Plugin itself.
        if obj is Plugin:
            continue
        if not issubclass(obj, Plugin):
            continue
        if inspect.isabstract(obj):
            # Skip intermediate abstract bases the author left in the file.
            continue
        try:
            instance = obj()
            if not getattr(instance, "name", ""):
                log_event(
                    "plugin_error",
                    f"Plugin class {obj.__name__} has empty name; skipping",
                    {"class": obj.__name__},
                )
                continue
            found.append(instance)
        except Exception as exc:
            log_event(
                "plugin_error",
                f"Failed to instantiate plugin {obj.__name__}: {exc}",
                {
                    "class": obj.__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
    return found


def _discover_from_user_dir() -> list[Plugin]:
    """Discover plugins in ``~/.agentstack/plugins/``. Returns [] if dir missing."""
    plugin_dir = _user_plugin_dir()
    if not plugin_dir.exists() or not plugin_dir.is_dir():
        return []

    plugins: list[Plugin] = []
    for path in sorted(plugin_dir.glob("*.py")):
        if path.name.startswith("_"):
            # Skip dunder/private files like __init__.py or _helpers.py.
            continue
        module = _import_file_as_module(path)
        if module is None:
            continue
        plugins.extend(_instantiate_plugins_from_module(module))
    return plugins


def _discover_from_entry_points() -> list[Plugin]:
    """Discover plugins registered via the ``agentstack.plugins`` entry-point group."""
    plugins: list[Plugin] = []
    try:
        from importlib.metadata import entry_points
    except Exception as exc:  # pragma: no cover - very old Python
        log_event(
            "plugin_error",
            f"importlib.metadata unavailable: {exc}",
            {"error": str(exc)},
        )
        return plugins

    try:
        # Python 3.10+: entry_points() accepts a group= kwarg and returns a
        # selectable view. Older shapes are not supported (project requires
        # 3.10+).
        eps = entry_points(group=ENTRY_POINT_GROUP)
    except TypeError:
        # Some distributions still return a dict on 3.10; handle defensively.
        all_eps = entry_points()
        eps = all_eps.get(ENTRY_POINT_GROUP, []) if isinstance(all_eps, dict) else []
    except Exception as exc:
        log_event(
            "plugin_error",
            f"Failed to enumerate entry points: {exc}",
            {"error": str(exc), "traceback": traceback.format_exc()},
        )
        return plugins

    for ep in eps:
        try:
            obj = ep.load()
        except Exception as exc:
            log_event(
                "plugin_error",
                f"Failed to load entry point {ep.name!r}: {exc}",
                {
                    "entry_point": getattr(ep, "name", "<unknown>"),
                    "value": getattr(ep, "value", "<unknown>"),
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
            continue

        # An entry point may resolve to either a Plugin subclass or a module
        # containing one. Handle both shapes.
        if inspect.isclass(obj) and issubclass(obj, Plugin) and not inspect.isabstract(obj):
            try:
                plugins.append(obj())
            except Exception as exc:
                log_event(
                    "plugin_error",
                    f"Failed to instantiate entry-point plugin {ep.name!r}: {exc}",
                    {"entry_point": ep.name, "error": str(exc)},
                )
        elif inspect.ismodule(obj):
            plugins.extend(_instantiate_plugins_from_module(obj))
        else:
            log_event(
                "plugin_error",
                f"Entry point {ep.name!r} did not resolve to a Plugin class or module",
                {"entry_point": ep.name, "resolved_type": type(obj).__name__},
            )
    return plugins


def discover_plugins() -> list[Plugin]:
    """
    Return every plugin instance discovered on this machine.

    Order: user-dir plugins first (sorted by filename), then entry-point
    plugins. Order matters for last-write-wins semantics inside
    :class:`PluginHub`; a pip-installed plugin will override a same-named
    user-dir plugin.
    """
    plugins: list[Plugin] = []
    plugins.extend(_discover_from_user_dir())
    plugins.extend(_discover_from_entry_points())
    return plugins


def load_all_plugins(hub: PluginHub) -> list[str]:
    """
    Discover all plugins and call ``register()`` on each.

    Returns the list of names of plugins that registered successfully. A
    plugin whose ``register()`` raises is logged and skipped; other plugins
    continue to load.
    """
    loaded: list[str] = []
    for plugin in discover_plugins():
        try:
            plugin.register(hub)
            loaded.append(plugin.name)
            log_event(
                "plugin_loaded",
                f"Loaded plugin '{plugin.name}' v{plugin.version}",
                {
                    "name": plugin.name,
                    "version": plugin.version,
                    "description": plugin.description,
                },
            )
        except Exception as exc:
            log_event(
                "plugin_error",
                f"Plugin '{getattr(plugin, 'name', '<unknown>')}' register() failed: {exc}",
                {
                    "name": getattr(plugin, "name", "<unknown>"),
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
    return loaded


__all__ = [
    "ENTRY_POINT_GROUP",
    "Plugin",
    "PluginHub",
    "discover_plugins",
    "load_all_plugins",
]
