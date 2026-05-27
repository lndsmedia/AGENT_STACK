"""
Plugin bootstrap surface for AgentStack.

This module is the thin wiring layer between the rest of AgentStack (the
orchestrator, CLI, TUI, HTTP server, ...) and the discovery machinery in
:mod:`src.plugins`. It owns the *process-wide* :class:`PluginHub` instance
and exposes a small set of helpers that callers can use without having to
think about discovery, registration, or thread safety.

Why a separate module?
----------------------

``src/plugins/__init__.py`` defines the Plugin API itself — the abstract
base class, the hub, and the discovery functions. That module is stable
and is also imported by plugin authors writing their own subclasses, so
we keep it free of any singleton state or import-time side effects.

This module adds the *application-level* concerns on top:

- A lazily-created singleton hub so every part of AgentStack sees the
  same registry.
- Idempotent :func:`bootstrap` semantics so multiple subsystems can call
  it during their own init without double-registering.
- Convenience iterators (:func:`iter_tools`, :func:`iter_chains`,
  :func:`iter_backends`) so callers do not need to know the hub's
  internal layout.
- A :func:`summary` helper that the CLI / TUI ``status`` views can render
  directly.

All errors during discovery or registration are caught inside the
underlying :func:`src.plugins.load_all_plugins` call, which uses
:func:`src.logger.log_event` to surface them. This module simply
forwards the result; callers never see a plugin-related exception.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator

from src.plugins import PluginHub, load_all_plugins

try:
    from src.logger import log_event
except Exception:  # pragma: no cover - fallback if logger import fails

    def log_event(event_type: str, message: str, details: dict | None = None):
        print(f"[{event_type.upper()}] {message} {details or ''}")


# --------------------------------------------------------------------------- #
# Singleton hub state.
# --------------------------------------------------------------------------- #
#
# We keep one PluginHub per process. ``_HUB`` is created on first call to
# :func:`default_hub` and re-used afterwards. ``_LOADED`` tracks whether
# :func:`bootstrap` has already populated the hub, so subsequent calls are
# cheap no-ops unless ``force_reload=True`` is passed.
#
# A lock guards both flags so concurrent callers (e.g. the TUI thread and
# the HTTP server thread starting at the same time) see a consistent view.
_LOCK = threading.Lock()
_HUB: PluginHub | None = None
_LOADED: bool = False
_LOADED_NAMES: list[str] = []


def default_hub() -> PluginHub:
    """
    Return the process-wide :class:`PluginHub` singleton.

    The first call creates the hub; every subsequent call returns the
    same instance. The hub is empty until :func:`bootstrap` is called
    (or some other code path registers into it manually).
    """
    global _HUB
    with _LOCK:
        if _HUB is None:
            _HUB = PluginHub()
        return _HUB


def bootstrap(force_reload: bool = False) -> tuple[PluginHub, list[str]]:
    """
    Discover and register all available plugins into the default hub.

    Parameters
    ----------
    force_reload:
        If ``True``, wipe the existing hub state and re-run discovery from
        scratch. Useful in tests and after the user drops a new plugin
        into ``~/.agentstack/plugins/`` at runtime. Defaults to ``False``,
        in which case the second and later calls are no-ops that return
        the cached result.

    Returns
    -------
    tuple[PluginHub, list[str]]
        The default hub and the list of plugin names that were
        successfully loaded by this call (or the prior call, if cached).

    Notes
    -----
    Errors during discovery and registration are caught downstream in
    :func:`src.plugins.load_all_plugins`; this function never propagates
    a plugin-related exception. A ``plugin_load`` event is logged once
    for each successfully loaded plugin.
    """
    global _HUB, _LOADED, _LOADED_NAMES
    with _LOCK:
        # Lazy-create the hub on first call so callers don't have to
        # remember to invoke default_hub() first.
        if _HUB is None:
            _HUB = PluginHub()

        if _LOADED and not force_reload:
            # Idempotent fast path. Return a copy of the cached names so
            # the caller cannot mutate our internal state by accident.
            return _HUB, list(_LOADED_NAMES)

        if force_reload:
            # Reset the hub in place so any references the orchestrator
            # already captured stay valid (it's the same object, just
            # emptied). This mirrors how the registry dicts are mutated
            # by ``Plugin.register`` itself.
            _HUB.tools.clear()
            _HUB.chains.clear()
            _HUB.backends.clear()

        try:
            names = load_all_plugins(_HUB)
        except Exception as exc:
            # ``load_all_plugins`` already catches per-plugin failures, so
            # reaching here means something is structurally wrong with
            # discovery itself (e.g. a bug introduced in this module).
            # Log loudly and degrade to an empty registry rather than
            # crashing the host process.
            log_event(
                "plugin_error",
                f"bootstrap() failed unexpectedly: {exc}",
                {"error": str(exc)},
            )
            names = []

        for name in names:
            log_event(
                "plugin_load",
                f"Plugin '{name}' registered into default hub",
                {"name": name},
            )

        _LOADED = True
        _LOADED_NAMES = list(names)
        return _HUB, list(_LOADED_NAMES)


def iter_tools() -> Iterator[tuple[str, Callable]]:
    """Yield ``(name, callable)`` for every tool in the default hub."""
    hub = default_hub()
    # Snapshot the items so concurrent registration doesn't blow up the
    # iterator. The cost is negligible — registries are tiny.
    yield from list(hub.tools.items())


def iter_chains() -> Iterator[tuple[str, dict]]:
    """Yield ``(name, chain_def)`` for every chain in the default hub."""
    hub = default_hub()
    yield from list(hub.chains.items())


def iter_backends() -> Iterator[tuple[str, type]]:
    """Yield ``(name, Backend_subclass)`` for every backend in the default hub."""
    hub = default_hub()
    yield from list(hub.backends.items())


def get_tool(name: str) -> Callable | None:
    """
    Look up a tool callable by name.

    Returns ``None`` if no tool with that name is registered. Callers
    that want a hard failure should do their own ``KeyError`` raise; the
    common pattern is to fall back to a built-in tool if a plugin
    version isn't available.
    """
    return default_hub().tools.get(name)


def summary() -> dict:
    """
    Return a JSON-serialisable summary of what's in the default hub.

    Shape::

        {
            "tools":    ["tool_name_1", "tool_name_2", ...],
            "chains":   ["chain_name_1", ...],
            "backends": ["backend_name_1", ...],
        }

    Used by the ``/status`` HTTP endpoint and ``loom-cli status`` to
    render the active plugin set without exposing the underlying
    callables (which aren't JSON-serialisable).
    """
    hub = default_hub()
    return {
        "tools": sorted(hub.tools.keys()),
        "chains": sorted(hub.chains.keys()),
        "backends": sorted(hub.backends.keys()),
    }


# Test-only helper. Not part of the public API but useful for unit tests
# that need to start from a clean slate without going through
# ``force_reload``. Underscore-prefixed so it doesn't show up in
# autocompletion for normal callers.
def _reset_for_tests() -> None:
    """Reset all singleton state. Tests only."""
    global _HUB, _LOADED, _LOADED_NAMES
    with _LOCK:
        _HUB = None
        _LOADED = False
        _LOADED_NAMES = []


__all__ = [
    "bootstrap",
    "default_hub",
    "get_tool",
    "iter_backends",
    "iter_chains",
    "iter_tools",
    "summary",
]
