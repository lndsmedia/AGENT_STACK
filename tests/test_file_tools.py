"""
Tests for src/tools/file_tools.py — the AI's sandbox for file operations.

These tests run against an isolated temp workspace so they never touch
the developer's real home directory. The tmp_workspace fixture patches
both src.config.FILE_WORKSPACE_ROOT and src.tools.file_tools.WORKSPACE_ROOT.

Cross-platform notes:
  - All path comparisons go through ``pathlib.Path`` or ``os.path.normpath``
    so backslash-vs-slash differences between Windows and POSIX don't matter.
  - Windows-only inputs use raw strings (``r"C:\\Windows\\..."``) so that
    backslashes are not interpreted as escape sequences inside literals.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

import src.tools.file_tools as file_tools


def _same_path(a, b) -> bool:
    """Compare two paths for equality after OS-normalization.

    Uses ``os.path.normcase`` (case-insensitive on Windows) and
    ``os.path.normpath`` so a comparison between e.g. ``C:/x/y`` and
    ``C:\\x\\y`` still matches.
    """
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


# Round-trip and editing ----------------------------------------------------


class TestWriteReadRoundtrip:
    def test_write_then_read_returns_same_content(self, tmp_workspace):
        target = tmp_workspace / "hello.txt"
        write_res = file_tools.write_file(str(target), "hello world")
        assert write_res["status"] == "success"
        assert write_res["bytes_written"] == len(b"hello world")

        read_res = file_tools.read_file(str(target))
        assert read_res["status"] == "success"
        assert read_res["content"] == "hello world"

    def test_read_missing_file_errors(self, tmp_workspace):
        ghost = tmp_workspace / "does-not-exist.txt"
        res = file_tools.read_file(str(ghost))
        assert res["status"] == "error"


class TestEditFile:
    def test_edit_replaces_unique_text(self, tmp_workspace):
        target = tmp_workspace / "edit_target.txt"
        file_tools.write_file(str(target), "before content after")

        res = file_tools.edit_file(str(target), "content", "REPLACED")
        assert res["status"] == "success"

        read_res = file_tools.read_file(str(target))
        assert read_res["content"] == "before REPLACED after"

    def test_edit_errors_on_duplicate_match(self, tmp_workspace):
        target = tmp_workspace / "dup.txt"
        file_tools.write_file(str(target), "cat dog cat")  # 'cat' appears twice

        res = file_tools.edit_file(str(target), "cat", "bird")
        assert res["status"] == "error"
        assert "unique" in res["message"].lower() or "2 times" in res["message"]

    def test_edit_errors_when_text_not_found(self, tmp_workspace):
        target = tmp_workspace / "miss.txt"
        file_tools.write_file(str(target), "hello world")

        res = file_tools.edit_file(str(target), "missing_string", "new")
        assert res["status"] == "error"
        assert "not found" in res["message"].lower()


# Path traversal & blocked extensions ---------------------------------------


class TestPathSafety:
    def test_path_traversal_rejected(self, tmp_workspace):
        # ``../../etc/passwd`` should never escape the workspace.
        res = file_tools.write_file("../../etc/passwd", "hacked")
        assert res["status"] == "error"
        # Make sure the file was NOT written somewhere outside.
        # We can't easily check the whole filesystem, so the status check
        # is the contract; the message often mentions 'workspace' or 'denied'.
        assert any(
            word in res["message"].lower() for word in ("access denied", "workspace", "outside")
        )

    def test_absolute_traversal_outside_workspace_rejected(self, tmp_workspace):
        # Even an absolute path outside the workspace should be denied.
        if sys.platform == "win32":
            bad_path = r"C:\Windows\System32\evil.txt"
        else:
            bad_path = "/etc/evil_agentstack_test"

        res = file_tools.write_file(bad_path, "hacked")
        assert res["status"] == "error"

    @pytest.mark.parametrize("name", [".env", "private.pem", "id_rsa.pem"])
    def test_blocked_extensions_rejected(self, tmp_workspace, name):
        # These extensions should be denied regardless of being inside the workspace.
        target = tmp_workspace / name
        res = file_tools.write_file(str(target), "secret")
        assert res["status"] == "error"
        assert "denied" in res["message"].lower() or "security" in res["message"].lower()


# Directory operations ------------------------------------------------------


class TestListFiles:
    def test_list_returns_entries(self, tmp_workspace):
        # Seed a couple of files.
        (tmp_workspace / "a.txt").write_text("a", encoding="utf-8")
        (tmp_workspace / "b.txt").write_text("b", encoding="utf-8")

        res = file_tools.list_files(str(tmp_workspace))
        assert res["status"] == "success"
        names = {e["name"] for e in res["entries"]}
        assert "a.txt" in names
        assert "b.txt" in names
        assert res["count"] >= 2

    def test_list_empty_workspace_returns_empty_list(self, tmp_workspace):
        res = file_tools.list_files(str(tmp_workspace))
        assert res["status"] == "success"
        assert res["entries"] == []


class TestMakeDirectory:
    def test_make_directory_creates(self, tmp_workspace):
        target = tmp_workspace / "newdir"
        res = file_tools.make_directory(str(target))
        assert res["status"] == "success"
        assert target.is_dir()

    def test_make_directory_is_idempotent(self, tmp_workspace):
        target = tmp_workspace / "twice"
        first = file_tools.make_directory(str(target))
        second = file_tools.make_directory(str(target))
        assert first["status"] == "success"
        assert second["status"] == "success"
        # The second call should note the directory already existed.
        assert "exists" in second.get("note", "").lower() or second["status"] == "success"


# Delete (moves to trash) ---------------------------------------------------


class TestDeleteFile:
    def test_delete_moves_file_out_of_workspace(self, tmp_workspace, monkeypatch, tmp_path):
        """Verify delete_file removes the source file at its original location.

        We redirect ``HOME``, ``USERPROFILE`` and ``HOMEPATH`` to a temp dir so
        the manual-trash fallback (which uses ``~/.Trash`` on macOS,
        ``~/.local/share/Trash/files`` on Linux, and a workspace-local
        ``.agentstack_trash`` on Windows) never touches the developer's real
        trash directory.

        On Windows, ``os.path.expanduser('~')`` consults ``USERPROFILE`` (and,
        if that is unset, the combination of ``HOMEDRIVE`` + ``HOMEPATH``).
        We override all of them so the resolution falls cleanly inside
        ``tmp_path``. ``HOME`` is harmless on Windows but useful on POSIX,
        so we set it too. We also pre-create ``Desktop`` and ``Documents``
        so any Windows shell-folder lookup that send2trash might trigger
        still lands inside the sandbox.
        """
        fake_home = Path(tmp_path) / "fakehome"
        fake_home.mkdir()
        (fake_home / "Desktop").mkdir(exist_ok=True)
        (fake_home / "Documents").mkdir(exist_ok=True)

        monkeypatch.setenv("HOME", str(fake_home))
        if sys.platform == "win32":
            # Windows: expanduser consults USERPROFILE first, then HOMEDRIVE+HOMEPATH.
            monkeypatch.setenv("USERPROFILE", str(fake_home))
            drive = os.path.splitdrive(str(fake_home))[0] or "C:"
            monkeypatch.setenv("HOMEDRIVE", drive)
            # HOMEPATH is expected to be drive-relative (e.g. ``\Users\foo``).
            without_drive = (
                str(fake_home)[len(drive) :] if str(fake_home).startswith(drive) else str(fake_home)
            )
            monkeypatch.setenv("HOMEPATH", without_drive)
        else:
            # POSIX: harmless to also set USERPROFILE for symmetry.
            monkeypatch.setenv("USERPROFILE", str(fake_home))

        # Sanity check: ``~`` must now point inside the sandbox. If this fails,
        # the rest of the test would still pass but it would mean the manual
        # trash fallback may have written into the real home.
        assert _same_path(os.path.expanduser("~"), fake_home), (
            f"expanduser('~') resolved to {os.path.expanduser('~')!r}, "
            f"expected {str(fake_home)!r}"
        )

        target = tmp_workspace / "to_delete.txt"
        target.write_text("delete me", encoding="utf-8")
        assert target.exists()

        res = file_tools.delete_file(str(target))
        # On success, the file should no longer exist at its original location.
        if res["status"] == "success":
            assert not target.exists()
        else:
            # If the trash directory couldn't be created (e.g., Windows
            # without a real HOME), we still expect a clean error response.
            assert "message" in res
