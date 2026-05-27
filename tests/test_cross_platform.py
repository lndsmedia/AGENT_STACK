"""
Cross-platform behaviour tests for AgentStack's file-tool sandbox.

These tests focus on properties that differ between Linux, macOS, and
Windows and assert that the right behaviour applies on the *current* OS.
Platform-specific tests are guarded with ``pytest.mark.skipif`` so they
silently skip on irrelevant runners — keeping the suite green across the
full Ubuntu/macOS/Windows x Python 3.10/3.11/3.12 CI matrix.

What's covered:
  - Per-OS blocked system paths (Windows / Linux / macOS each get their own).
  - Default workspace resolution (``~/agentstack-workspace`` everywhere).
  - ``_friendly_path`` and ``_validate_path`` separator handling.
  - Trash-dir resolution per OS.
  - The ``AGENTSTACK_WORKSPACE`` env var name (renamed from ``LOOM_WORKSPACE``
    in v0.3 — this regression-guards against an accidental rename pass).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Per-OS blocked-system-path expectations
# ---------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only blocked paths")
def test_windows_blocked_paths_include_windows_and_appdata():
    """On Windows, ``C:\\Windows`` and ``%USERPROFILE%\\AppData`` are blocked."""
    import src.tools.file_tools as file_tools

    blocked = {os.path.normcase(os.path.normpath(p)) for p in file_tools._BLOCKED_SYSTEM_PATHS}

    windir = os.environ.get("WINDIR", r"C:\Windows")
    appdata = os.path.join(os.path.expanduser("~"), "AppData")

    expected_windir = os.path.normcase(os.path.realpath(windir))
    expected_appdata = os.path.normcase(os.path.realpath(appdata))

    assert (
        expected_windir in blocked
    ), f"Expected {expected_windir!r} in blocked paths, got {sorted(blocked)}"
    assert (
        expected_appdata in blocked
    ), f"Expected {expected_appdata!r} in blocked paths, got {sorted(blocked)}"


@pytest.mark.skipif(sys.platform != "linux", reason="Linux-only blocked paths")
def test_linux_blocked_paths_include_etc_and_usr():
    """On Linux, ``/etc`` and ``/usr`` are always blocked."""
    import src.tools.file_tools as file_tools

    blocked = {os.path.normpath(p) for p in file_tools._BLOCKED_SYSTEM_PATHS}
    assert "/etc" in blocked, f"Expected '/etc' in blocked paths: {sorted(blocked)}"
    assert "/usr" in blocked, f"Expected '/usr' in blocked paths: {sorted(blocked)}"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS-only blocked paths")
def test_macos_blocked_paths_include_system():
    """On macOS, ``/System`` is always blocked."""
    import src.tools.file_tools as file_tools

    blocked = {os.path.normpath(p) for p in file_tools._BLOCKED_SYSTEM_PATHS}
    # /System may resolve to itself on real macOS, but realpath stays /System.
    assert "/System" in blocked, f"Expected '/System' in blocked paths: {sorted(blocked)}"


# ---------------------------------------------------------------------------
# Default workspace location
# ---------------------------------------------------------------------------


@pytest.fixture
def reload_config(monkeypatch, request):
    """Yield a callable that reloads ``src.config`` with patched env vars.

    The callable signature is ``reload_config(env_overrides)`` and returns
    the freshly-resolved ``FILE_WORKSPACE_ROOT``. Whichever env vars are
    passed via ``env_overrides`` are set on the environment (or deleted if
    the value is ``None``) before the reload.

    The fixture snapshots every public attribute on ``src.config`` at the
    moment of the first call and restores them via a finalizer so the rest
    of the suite sees no side-effects from the reload.
    """
    import importlib

    import src.config as config_mod

    snapshot = None

    def _do_reload(env_overrides):
        nonlocal snapshot
        if snapshot is None:
            snapshot = {
                name: getattr(config_mod, name)
                for name in dir(config_mod)
                if not name.startswith("_")
            }

        # Clear any prior workspace env var so the test starts from a
        # clean baseline regardless of what the runner has set.
        for key in ("AGENTSTACK_WORKSPACE", "LOOM_WORKSPACE"):
            monkeypatch.delenv(key, raising=False)

        for key, value in env_overrides.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)

        importlib.reload(config_mod)
        return config_mod.FILE_WORKSPACE_ROOT

    def _restore():
        if snapshot is None:
            return
        for name, value in snapshot.items():
            setattr(config_mod, name, value)

    request.addfinalizer(_restore)
    return _do_reload


def test_default_workspace_is_user_agentstack_workspace(reload_config):
    """When ``AGENTSTACK_WORKSPACE`` is unset, the default resolves to
    ``~/agentstack-workspace`` regardless of OS.
    """
    workspace_root = reload_config({"AGENTSTACK_WORKSPACE": None})

    expected = str(Path("~/agentstack-workspace").expanduser())
    # Path separators may differ on Windows (config uses os.path.expanduser
    # which can leave forward slashes mid-path on Win); normalize for compare.
    assert os.path.normpath(workspace_root) == os.path.normpath(
        expected
    ), f"Default workspace should be {expected!r}, got {workspace_root!r}"


def test_workspace_env_var_is_agentstack_workspace(reload_config, tmp_path):
    """Regression guard for the v0.3 rename from ``LOOM_WORKSPACE`` to
    ``AGENTSTACK_WORKSPACE``. Setting the new var must override the default;
    setting the old var must NOT.
    """
    new_ws = Path(tmp_path) / "new-style"
    new_ws.mkdir()
    old_ws = Path(tmp_path) / "old-style"
    old_ws.mkdir()

    workspace_root = reload_config(
        {"LOOM_WORKSPACE": str(old_ws), "AGENTSTACK_WORKSPACE": str(new_ws)},
    )

    assert workspace_root == str(new_ws)
    assert workspace_root != str(old_ws)


# ---------------------------------------------------------------------------
# Path-helper behaviour
# ---------------------------------------------------------------------------


def test_friendly_path_shortens_home_prefix():
    """``_friendly_path`` should collapse a leading home directory to ``~``."""
    import src.tools.file_tools as file_tools

    home = os.path.expanduser("~")
    nested = os.path.join(home, "agentstack-workspace", "notes.txt")
    friendly = file_tools._friendly_path(nested)
    assert friendly.startswith("~"), f"Expected friendly path to start with '~', got {friendly!r}"


def test_friendly_path_leaves_non_home_paths_untouched():
    """Paths outside home should not be rewritten."""
    import src.tools.file_tools as file_tools

    if sys.platform == "win32":
        external = r"D:\some\other\path.txt"
    else:
        external = "/opt/some/other/path.txt"

    # If the developer's home actually starts with the external path, the
    # helper would legitimately rewrite it. Skip in that exotic case.
    if external.startswith(os.path.expanduser("~")):
        pytest.skip("Developer's home overlaps the test's 'external' path")

    assert file_tools._friendly_path(external) == external


def test_validate_path_accepts_workspace_relative_paths(tmp_workspace):
    """A bare filename should resolve into the workspace, not the CWD."""
    import src.tools.file_tools as file_tools

    resolved = file_tools._validate_path("note.txt")

    # The resolved path must live inside the (resolved) workspace.
    workspace_resolved = os.path.realpath(str(tmp_workspace))
    assert resolved.startswith(
        workspace_resolved
    ), f"Resolved path {resolved!r} should live inside {workspace_resolved!r}"


def test_validate_path_normalises_mixed_separators(tmp_workspace):
    """Mixed POSIX/Windows separators should not allow escape."""
    import src.tools.file_tools as file_tools

    # Forward slashes inside a relative path should still resolve under the
    # workspace on both Windows and POSIX (Windows accepts both).
    resolved = file_tools._validate_path("subdir/leaf.txt")
    workspace_resolved = os.path.realpath(str(tmp_workspace))
    assert resolved.startswith(workspace_resolved)

    # Confirm the leaf basename survives normalisation.
    assert os.path.basename(resolved) == "leaf.txt"


# ---------------------------------------------------------------------------
# Trash directory resolution per OS
# ---------------------------------------------------------------------------


def _redirect_home(monkeypatch, tmp_path):
    """Point ``~`` at a sandbox directory so trash-dir tests don't write to
    the runner's real home. Works on both POSIX and Windows.
    """
    fake_home = Path(tmp_path) / "fakehome"
    fake_home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    if sys.platform == "win32":
        drive = os.path.splitdrive(str(fake_home))[0] or "C:"
        monkeypatch.setenv("HOMEDRIVE", drive)
        without_drive = (
            str(fake_home)[len(drive) :] if str(fake_home).startswith(drive) else str(fake_home)
        )
        monkeypatch.setenv("HOMEPATH", without_drive)
    return fake_home


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS trash dir")
def test_trash_destination_is_user_trash_on_macos(tmp_workspace, monkeypatch, tmp_path):
    """On macOS the manual-trash fallback targets ``~/.Trash``."""
    import src.tools.file_tools as file_tools

    _redirect_home(monkeypatch, tmp_path)

    target = str(tmp_workspace / "delete_me.txt")
    Path(target).write_text("x", encoding="utf-8")
    trash_path = file_tools._trash_destination(target)
    expected_parent = os.path.expanduser("~/.Trash")
    assert os.path.dirname(trash_path) == expected_parent


@pytest.mark.skipif(sys.platform != "linux", reason="Linux trash dir")
def test_trash_destination_is_xdg_trash_on_linux(tmp_workspace, monkeypatch, tmp_path):
    """On Linux the manual-trash fallback targets
    ``~/.local/share/Trash/files`` (freedesktop.org spec).
    """
    import src.tools.file_tools as file_tools

    _redirect_home(monkeypatch, tmp_path)

    target = str(tmp_workspace / "delete_me.txt")
    Path(target).write_text("x", encoding="utf-8")
    trash_path = file_tools._trash_destination(target)
    expected_parent = os.path.expanduser("~/.local/share/Trash/files")
    assert os.path.dirname(trash_path) == expected_parent


@pytest.mark.skipif(sys.platform != "win32", reason="Windows trash dir")
def test_trash_destination_is_workspace_local_on_windows(tmp_workspace, monkeypatch, tmp_path):
    """On Windows the manual-trash fallback targets
    ``<workspace>/.agentstack_trash/`` since the real Recycle Bin requires
    optional deps (winshell / send2trash).
    """
    import src.tools.file_tools as file_tools

    _redirect_home(monkeypatch, tmp_path)

    target = str(tmp_workspace / "delete_me.txt")
    Path(target).write_text("x", encoding="utf-8")
    trash_path = file_tools._trash_destination(target)

    expected_parent = os.path.join(str(tmp_workspace), ".agentstack_trash")
    assert os.path.normcase(os.path.dirname(trash_path)) == os.path.normcase(expected_parent)
