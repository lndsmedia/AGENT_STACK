"""
Tests for ``src/plugins/bootstrap.py``.

These tests exercise the singleton hub, idempotent ``bootstrap()``,
forced reload, robust error handling, and the convenience iterators.

The tests never touch the developer's real ``~/.agentstack/plugins/``
directory. Instead, ``tmp_path`` plus ``monkeypatch`` redirects every
home-directory lookup (env vars *and* ``pathlib.Path.home``) at the
``src.plugins`` module that does the actual discovery. We belt-and-brace
this because ``Path.home()`` resolves differently on Windows (USERPROFILE)
versus POSIX (HOME), and we want the tests to work everywhere.
"""

from __future__ import annotations

import pathlib
import textwrap

import pytest

import src.plugins as plugins_mod
import src.plugins.bootstrap as bootstrap_mod

# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def _reset_bootstrap_state():
    """
    Ensure every test starts with a fresh hub + cleared 'loaded' flag.

    Without this, ordering between tests would leak (e.g. a test that
    bootstraps a plugin would pollute the singleton seen by the next
    test). The bootstrap module exposes a private ``_reset_for_tests``
    helper specifically for this.
    """
    bootstrap_mod._reset_for_tests()
    yield
    bootstrap_mod._reset_for_tests()


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """
    Point every home-directory lookup at ``tmp_path``.

    Returns the path to ``<tmp_path>/.agentstack/plugins`` (which we do
    NOT pre-create — some tests want the dir missing). Tests that need
    the dir can call ``plugin_dir.mkdir(parents=True)`` themselves.
    """
    # Cover all the ways Python might resolve home on this OS.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    # Defence in depth: monkeypatch the function the plugins module
    # actually calls, in case the OS resolves home via a different env
    # var on this particular machine (Windows is the usual culprit).
    monkeypatch.setattr(pathlib.Path, "home", staticmethod(lambda: tmp_path))

    return tmp_path / ".agentstack" / "plugins"


def _write_plugin(plugin_dir: pathlib.Path, filename: str, body: str) -> pathlib.Path:
    """Drop a plugin source file into ``plugin_dir`` and return its path."""
    plugin_dir.mkdir(parents=True, exist_ok=True)
    path = plugin_dir / filename
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- #
# Singleton hub
# --------------------------------------------------------------------------- #


def test_default_hub_returns_same_instance():
    """Repeated calls return the same hub object — it's a singleton."""
    hub_a = bootstrap_mod.default_hub()
    hub_b = bootstrap_mod.default_hub()
    assert hub_a is hub_b
    # And it really is a PluginHub.
    assert isinstance(hub_a, plugins_mod.PluginHub)


def test_default_hub_starts_empty():
    """A brand-new hub has empty tool/chain/backend registries."""
    hub = bootstrap_mod.default_hub()
    assert hub.tools == {}
    assert hub.chains == {}
    assert hub.backends == {}


# --------------------------------------------------------------------------- #
# bootstrap() — empty / missing user dir
# --------------------------------------------------------------------------- #


def test_bootstrap_with_no_user_dir(fake_home):
    """
    When ``~/.agentstack/plugins/`` doesn't exist, bootstrap silently
    returns an empty list. Importantly: no exception, no crash.
    """
    # Sanity check: the dir really is absent.
    assert not fake_home.exists()

    hub, _names = bootstrap_mod.bootstrap()
    assert isinstance(hub, plugins_mod.PluginHub)
    # Entry-point plugins may exist in the host env (e.g. a pip-installed
    # demo plugin), so we don't assert exactly == []; we assert that no
    # user-dir plugin sneaked in.
    assert "test_tool_from_plugin" not in {n for n, _ in bootstrap_mod.iter_tools()}


def test_bootstrap_is_idempotent(fake_home):
    """
    Calling bootstrap twice without force_reload only loads once.

    We detect this by registering a sentinel manually after the first
    bootstrap and checking that a second bootstrap doesn't wipe it.
    """
    hub1, names1 = bootstrap_mod.bootstrap()
    hub1.register_tool("manual_sentinel", lambda: "stays")

    hub2, names2 = bootstrap_mod.bootstrap()  # no force_reload
    assert hub2 is hub1
    assert "manual_sentinel" in hub2.tools
    assert names2 == names1


# --------------------------------------------------------------------------- #
# bootstrap() — loading a real plugin file
# --------------------------------------------------------------------------- #


_REAL_PLUGIN = """
    from src.plugins import Plugin

    def _test_callable():
        return "hello-from-plugin"

    class TestPlugin(Plugin):
        name = "test_plugin"
        version = "0.0.1"
        description = "Synthesized in the test."

        def register(self, hub):
            hub.register_tool("test_tool", _test_callable)
            hub.register_chain("test_chain", {
                "description": "trivial chain",
                "steps": [{"model": "brain", "prompt_template": "{input}"}],
            })
"""


def test_bootstrap_loads_user_plugin(fake_home):
    """End-to-end: a real plugin file gets discovered, instantiated, and registered."""
    _write_plugin(fake_home, "test_plugin.py", _REAL_PLUGIN)

    _hub, names = bootstrap_mod.bootstrap()

    assert "test_plugin" in names
    # iter_tools exposes the registered callable.
    tools = dict(bootstrap_mod.iter_tools())
    assert "test_tool" in tools
    assert callable(tools["test_tool"])
    assert tools["test_tool"]() == "hello-from-plugin"

    # get_tool is the same callable.
    assert bootstrap_mod.get_tool("test_tool") is tools["test_tool"]

    # Chain landed in the registry too.
    chains = dict(bootstrap_mod.iter_chains())
    assert "test_chain" in chains
    assert chains["test_chain"]["description"] == "trivial chain"


def test_force_reload_re_runs_discovery(fake_home):
    """force_reload=True wipes the hub and discovers everything again."""
    _write_plugin(fake_home, "p1.py", _REAL_PLUGIN)

    hub1, names1 = bootstrap_mod.bootstrap()
    assert "test_tool" in hub1.tools

    # Inject a manual extra tool so we can prove force_reload cleared it.
    hub1.register_tool("transient_tool", lambda: 1)
    assert "transient_tool" in hub1.tools

    hub2, names2 = bootstrap_mod.bootstrap(force_reload=True)

    assert hub2 is hub1  # same singleton object, just emptied + repopulated
    # The plugin-provided tool is back.
    assert "test_tool" in hub2.tools
    # The hand-injected tool was wiped by the clear().
    assert "transient_tool" not in hub2.tools
    assert names2 == names1  # same plugin loaded again


# --------------------------------------------------------------------------- #
# Error robustness
# --------------------------------------------------------------------------- #


def test_bootstrap_survives_plugin_with_syntax_error(fake_home):
    """A plugin file with a SyntaxError must not crash bootstrap."""
    # Note the dangling colon — this won't even parse.
    _write_plugin(fake_home, "broken.py", "def oops(:\n    pass\n")
    # Also drop a healthy one alongside so we can confirm the rest of
    # discovery still works.
    _write_plugin(fake_home, "good.py", _REAL_PLUGIN)

    hub, names = bootstrap_mod.bootstrap()

    # The healthy one loaded.
    assert "test_plugin" in names
    assert "test_tool" in hub.tools


def test_bootstrap_survives_plugin_whose_register_raises(fake_home):
    """A plugin whose register() throws must not crash bootstrap."""
    _write_plugin(
        fake_home,
        "exploding.py",
        """
        from src.plugins import Plugin

        class Exploding(Plugin):
            name = "exploding"

            def register(self, hub):
                raise RuntimeError("kaboom from register()")
        """,
    )
    _write_plugin(fake_home, "good.py", _REAL_PLUGIN)

    hub, names = bootstrap_mod.bootstrap()

    # The good one is in; the exploding one is logged-and-skipped (not in names).
    assert "test_plugin" in names
    assert "exploding" not in names
    assert "test_tool" in hub.tools


# --------------------------------------------------------------------------- #
# Lookup helpers
# --------------------------------------------------------------------------- #


def test_get_tool_returns_none_for_missing_name():
    """Missing names return None, not raise. Callers fall back to defaults."""
    assert bootstrap_mod.get_tool("definitely_not_a_real_tool_xyz") is None


def test_summary_shape(fake_home):
    """summary() returns a dict with sorted name lists per category."""
    _write_plugin(fake_home, "p.py", _REAL_PLUGIN)
    bootstrap_mod.bootstrap()

    s = bootstrap_mod.summary()
    assert set(s.keys()) == {"tools", "chains", "backends"}
    assert isinstance(s["tools"], list)
    assert isinstance(s["chains"], list)
    assert isinstance(s["backends"], list)
    # Sorted.
    assert s["tools"] == sorted(s["tools"])
    assert s["chains"] == sorted(s["chains"])
    assert s["backends"] == sorted(s["backends"])
    # The plugin we loaded shows up.
    assert "test_tool" in s["tools"]
    assert "test_chain" in s["chains"]


def test_iter_helpers_yield_tuples(fake_home):
    """iter_tools / iter_chains / iter_backends all yield (name, value) tuples."""
    _write_plugin(fake_home, "p.py", _REAL_PLUGIN)
    bootstrap_mod.bootstrap()

    for name, func in bootstrap_mod.iter_tools():
        assert isinstance(name, str)
        assert callable(func)

    for name, chain in bootstrap_mod.iter_chains():
        assert isinstance(name, str)
        assert isinstance(chain, dict)

    # backends iterator is well-formed even when empty.
    backend_items = list(bootstrap_mod.iter_backends())
    for name, cls in backend_items:
        assert isinstance(name, str)
        assert isinstance(cls, type)
