"""
File operation tools for AgentStack.

These tools let AI models read, write, move, rename, delete, and list files
anywhere within the configured workspace (default: ~/agentstack-workspace).

Cross-platform: supports Windows, Linux, and macOS.

Safety rules:
  - All paths must resolve inside FILE_WORKSPACE_ROOT
  - OS-specific system / credential directories are always blocked
  - Sensitive file types (.env, .pem, .key, etc.) are blocked
  - Files inside known credential dirs (.ssh, .gnupg, .aws, ...) are blocked
  - Path traversal (".." segments) is rejected before resolution
  - Every parent component of a path is checked for symlink escape
  - delete_file routes to the OS-appropriate trash location
"""

import os
import platform
import shutil
from datetime import datetime

from src.config import BLOCKED_PATHS, FILE_WORKSPACE_ROOT
from src.logger import log_event

# Optional dependency: send2trash for proper OS-level trash semantics.
# Falls back to a manual trash directory if not installed.
try:
    import send2trash as _send2trash  # type: ignore

    _SEND2TRASH_AVAILABLE = True
except ImportError:
    _send2trash = None
    _SEND2TRASH_AVAILABLE = False

# Workspace root — all file operations must be within this directory
WORKSPACE_ROOT = FILE_WORKSPACE_ROOT


def _build_blocked_system_paths() -> tuple:
    """
    Return a tuple of resolved absolute paths that are always blocked,
    tailored to the current OS.

    Windows: C:\\Windows, C:\\Program Files, %USERPROFILE%\\.ssh, %USERPROFILE%\\AppData
    Linux:   /etc, /usr, /bin, /sbin, /sys, /proc, /root, /boot, ~/.ssh
    macOS:   /etc, /usr, /bin, /sbin, /var/db, /System, /Library/Keychains,
             /private/etc, /private/var, /dev, ~/.ssh
    """
    system = platform.system()
    home = os.path.expanduser("~")
    candidates: list[str] = []

    if system == "Windows":
        # Use environment vars where possible (handles non-C: installs)
        windir = os.environ.get("WINDIR", r"C:\Windows")
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        candidates.extend(
            [
                windir,
                program_files,
                program_files_x86,
                program_data,
                os.path.join(home, ".ssh"),
                os.path.join(home, "AppData"),
            ]
        )
    elif system == "Linux":
        candidates.extend(
            [
                "/etc",
                "/usr",
                "/bin",
                "/sbin",
                "/sys",
                "/proc",
                "/root",
                "/boot",
                "/dev",
                os.path.join(home, ".ssh"),
            ]
        )
    else:  # Darwin / macOS / fallback Unix
        candidates.extend(
            [
                "/etc",
                "/usr",
                "/bin",
                "/sbin",
                "/var/db",
                "/System",
                "/Library/Keychains",
                "/private/etc",
                "/private/var",
                "/dev",
                os.path.join(home, ".ssh"),
            ]
        )

    # Merge any user-supplied additions from config
    candidates.extend(BLOCKED_PATHS or [])

    resolved = []
    for p in candidates:
        try:
            real = os.path.realpath(p)
            resolved.append(real)
        except (OSError, ValueError):
            # If the path can't be resolved, store its normalized form so we
            # still block prefix matches against it.
            resolved.append(os.path.normpath(p))
    return tuple(resolved)


# Computed once at import; per-OS list of always-blocked paths
_BLOCKED_SYSTEM_PATHS = _build_blocked_system_paths()

# File extensions that should never be read, written, or moved.
BLOCKED_EXTENSIONS = {
    # Certificates / private keys
    ".env",
    ".pem",
    ".key",
    ".secret",
    ".keychain",
    ".p12",
    ".pfx",
    ".cer",
    ".crt",
    # Credential / config files (treat extension match defensively even
    # though some of these are usually dotfile *names* not extensions)
    ".gnupg",
    ".aws",
    ".kube",
    ".docker",
    ".gitconfig",
    ".netrc",
    ".npmrc",
    ".pypirc",
    # Shell / tool history
    ".bash_history",
    ".zsh_history",
    ".python_history",
    ".psql_history",
}

# Directory names that, if they appear *anywhere* in a path, mark the file
# as blocked regardless of extension. Match is on a normalized path component.
_BLOCKED_PATH_COMPONENTS = {
    ".ssh",
    ".gnupg",
    ".aws",
    # Nested under .config/
    # We match these as a 2-component prefix below
}

# Two-component prefixes (parent, child) that block everything underneath.
_BLOCKED_PATH_COMPONENT_PAIRS = {
    (".config", "gh"),
    (".config", "git"),
    (".config", "anthropic"),
}

# Safety limits
MAX_FILE_SIZE_BYTES = 5_000_000  # 5MB max for writes
MAX_READ_SIZE_BYTES = 1_000_000  # 1MB max for reads
MAX_LIST_ENTRIES = 5000  # Cap list_files output to avoid DoS


def _path_has_dotdot(raw_path: str) -> bool:
    """
    Fast pre-resolution check for '..' segments. We split on both POSIX
    and Windows separators to catch attacks that smuggle traversal across
    OS conventions.
    """
    # Normalize separators for inspection only — don't normalize away ..
    candidate = raw_path.replace("\\", "/")
    parts = [p for p in candidate.split("/") if p]
    return ".." in parts


def _any_parent_is_escape_symlink(resolved_path: str, workspace_real: str) -> bool:
    """
    Walk every parent component of `resolved_path` and verify that no parent
    is a symlink whose realpath escapes the workspace. os.path.realpath()
    catches the *terminal* path, but a nested symlink in a parent dir can
    still resolve oddly on some platforms — so we double-check defensively.
    """
    # Start at the resolved path itself and walk up.
    current = resolved_path
    seen = set()
    while True:
        if current in seen:
            break  # safety: never loop forever
        seen.add(current)

        try:
            if os.path.islink(current):
                target = os.path.realpath(current)
                if not (target == workspace_real or target.startswith(workspace_real + os.sep)):
                    return True
        except OSError:
            # If we can't stat it, treat conservatively as "no escape" —
            # the realpath workspace check above is the primary guard.
            pass

        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return False


def _is_blocked_by_component(resolved_path: str) -> bool:
    """
    Check whether any component of the resolved path matches a blocked
    directory name (e.g. .ssh, .gnupg) or a blocked 2-component pair
    (e.g. .config/gh).
    """
    # Build list of normalized path components.
    norm = os.path.normpath(resolved_path)
    parts = []
    head, tail = os.path.split(norm)
    while tail:
        parts.insert(0, tail)
        new_head, tail = os.path.split(head)
        if new_head == head:
            # We've hit the root (e.g. "C:\\" or "/")
            if new_head and new_head not in ("/", "\\"):
                parts.insert(0, new_head)
            break
        head = new_head

    # Single-component matches
    for p in parts:
        if p in _BLOCKED_PATH_COMPONENTS:
            return True

    # Two-component (parent, child) matches
    for i in range(len(parts) - 1):
        if (parts[i], parts[i + 1]) in _BLOCKED_PATH_COMPONENT_PAIRS:
            return True

    return False


def _validate_path(file_path: str) -> str:
    """
    Resolve and validate a path is safe to operate on.
    - Rejects '..' segments before resolution (fail fast)
    - Expands ~ and relative paths
    - Ensures path is within WORKSPACE_ROOT (via realpath)
    - Rejects escapes via nested symlink parents
    - Blocks OS-specific system / credential directories
    - Blocks sensitive file extensions
    - Blocks files anywhere under known credential directories
    Returns the resolved absolute path on success, raises ValueError on failure.
    """
    raw = file_path.strip()

    # Fail fast on obvious traversal attempts
    if _path_has_dotdot(raw):
        raise ValueError(f"Access denied: path '{file_path}' contains '..' segments.")

    # Expand ~ and make absolute
    expanded = os.path.expanduser(raw)
    if not os.path.isabs(expanded):
        expanded = os.path.join(WORKSPACE_ROOT, expanded)

    resolved = os.path.realpath(expanded)
    workspace_real = os.path.realpath(WORKSPACE_ROOT)

    # Must be inside workspace
    if not (resolved.startswith(workspace_real + os.sep) or resolved == workspace_real):
        raise ValueError(
            f"Access denied: '{file_path}' is outside the workspace.\n"
            f"The AI can only work within: {WORKSPACE_ROOT}"
        )

    # Defensive nested-symlink check
    if _any_parent_is_escape_symlink(resolved, workspace_real):
        raise ValueError(
            f"Access denied: '{file_path}' resolves through a symlink that escapes the workspace."
        )

    # Block OS system paths — but only when the workspace itself isn't
    # already inside one of them. If the user has explicitly pointed
    # AGENTSTACK_WORKSPACE at a path that lives under a sensitive parent
    # (e.g. CI temp dirs land under ~/AppData/Local/Temp on Windows),
    # that is their informed choice. The path-component check below
    # still catches credential directories like .ssh inside the workspace.
    workspace_under_blocked = any(
        workspace_real == blocked or workspace_real.startswith(blocked + os.sep)
        for blocked in _BLOCKED_SYSTEM_PATHS
    )
    if not workspace_under_blocked:
        for blocked in _BLOCKED_SYSTEM_PATHS:
            if resolved == blocked or resolved.startswith(blocked + os.sep):
                raise ValueError(f"Access denied: cannot operate on system path '{file_path}'.")

    # Block sensitive extensions OR dotfile names.
    # os.path.splitext('.env') returns ('.env', '') — the whole name is treated
    # as the basename, so we have to check the basename too.
    basename = os.path.basename(resolved).lower()
    _, ext = os.path.splitext(resolved)
    if ext.lower() in BLOCKED_EXTENSIONS or basename in BLOCKED_EXTENSIONS:
        raise ValueError(f"Access denied: cannot operate on '{basename}' for security reasons.")

    # Block based on path components (.ssh/, .gnupg/, .config/gh/, etc.)
    if _is_blocked_by_component(resolved):
        raise ValueError(
            f"Access denied: '{file_path}' is inside a protected credential directory."
        )

    return resolved


def _friendly_path(resolved: str) -> str:
    """Return a human-readable path (~/... instead of /Users/name/...)."""
    home = os.path.expanduser("~")
    if resolved.startswith(home):
        return "~" + resolved[len(home) :]
    return resolved


def _trash_destination(resolved: str) -> str:
    """
    Compute the correct trash target path for the current OS when send2trash
    is not available. Returns the destination path to which we should move the
    file. Caller is responsible for creating intermediate directories.

    - macOS:    ~/.Trash
    - Linux:    ~/.local/share/Trash/files (writes a sibling .trashinfo stub)
    - Windows:  <workspace>/.agentstack_trash/    (Recycle Bin requires winshell)
    """
    system = platform.system()
    basename = os.path.basename(resolved)

    if system == "Darwin":
        trash_dir = os.path.expanduser("~/.Trash")
    elif system == "Linux":
        trash_dir = os.path.expanduser("~/.local/share/Trash/files")
    else:  # Windows or fallback
        trash_dir = os.path.join(WORKSPACE_ROOT, ".agentstack_trash")

    os.makedirs(trash_dir, exist_ok=True)
    target = os.path.join(trash_dir, basename)
    if os.path.exists(target):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name, ext = os.path.splitext(basename)
        target = os.path.join(trash_dir, f"{name}_{ts}{ext}")
    return target


def _write_linux_trashinfo(original_path: str, trashed_basename: str) -> None:
    """
    Write a freedesktop.org-compatible .trashinfo stub so the file appears in
    the user's GUI trash. Best-effort — failures are non-fatal.
    """
    info_dir = os.path.expanduser("~/.local/share/Trash/info")
    try:
        os.makedirs(info_dir, exist_ok=True)
        info_path = os.path.join(info_dir, trashed_basename + ".trashinfo")
        deletion_date = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        # URL-encode minimally — keep it simple, callers should not put weird chars
        content = "[Trash Info]\n" f"Path={original_path}\n" f"DeletionDate={deletion_date}\n"
        with open(info_path, "w", encoding="utf-8") as f:
            f.write(content)
    except OSError:
        # Non-fatal — file is still trashed even without the metadata stub.
        pass


# ─── Tools ───────────────────────────────────────────────────────────────────


def write_file(file_path: str, content: str) -> dict:
    """
    Create or overwrite a file with the given content.

    Args:
        file_path: Path to the file (absolute, ~-relative, or relative to workspace).
        content:   The text content to write.
    """
    try:
        resolved = _validate_path(file_path)

        content_bytes = content.encode("utf-8")
        if len(content_bytes) > MAX_FILE_SIZE_BYTES:
            return {
                "status": "error",
                "message": f"Content too large ({len(content_bytes)} bytes, max {MAX_FILE_SIZE_BYTES})",
            }

        os.makedirs(os.path.dirname(resolved), exist_ok=True)

        with open(resolved, "w", encoding="utf-8") as f:
            f.write(content)

        # Make scripts executable on POSIX. chmod is a no-op on Windows for the
        # bits we care about, but guard anyway to keep intent explicit.
        if (
            platform.system() != "Windows"
            and resolved.endswith((".sh", ".py"))
            and content.startswith("#!")
        ):
            os.chmod(resolved, 0o755)

        friendly = _friendly_path(resolved)
        log_event("file_write", f"Wrote {len(content_bytes)} bytes to {friendly}")
        return {"status": "success", "path": friendly, "bytes_written": len(content_bytes)}

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Write failed: {e!s}"}


def read_file(file_path: str) -> dict:
    """
    Read the contents of a file.

    Args:
        file_path: Path to the file.
    """
    try:
        resolved = _validate_path(file_path)

        if not os.path.exists(resolved):
            return {"status": "error", "message": f"File not found: {file_path}"}

        if not os.path.isfile(resolved):
            return {"status": "error", "message": f"Not a file: {file_path}"}

        size = os.path.getsize(resolved)
        if size > MAX_READ_SIZE_BYTES:
            return {
                "status": "error",
                "message": f"File too large ({size} bytes, max {MAX_READ_SIZE_BYTES}). Use read_lines() for partial reads.",
            }

        with open(resolved, encoding="utf-8") as f:
            content = f.read()

        friendly = _friendly_path(resolved)
        log_event("file_read", f"Read {len(content)} chars from {friendly}")
        return {"status": "success", "path": friendly, "content": content}

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except UnicodeDecodeError:
        return {"status": "error", "message": f"Cannot read binary file: {file_path}"}
    except Exception as e:
        return {"status": "error", "message": f"Read failed: {e!s}"}


def read_lines(file_path: str, start_line: int = 1, end_line: int | None = None) -> dict:
    """
    Read a specific range of lines from a file (1-indexed, inclusive).

    Useful for partial reads of large files that exceed MAX_READ_SIZE_BYTES,
    or to grab a focused window without loading the whole file.

    Args:
        file_path:  Path to the file.
        start_line: First line to return (1-indexed). Defaults to 1.
        end_line:   Last line to return (1-indexed, inclusive). None = to EOF.
    """
    try:
        resolved = _validate_path(file_path)

        if not os.path.exists(resolved):
            return {"status": "error", "message": f"File not found: {file_path}"}
        if not os.path.isfile(resolved):
            return {"status": "error", "message": f"Not a file: {file_path}"}

        if start_line < 1:
            return {"status": "error", "message": "start_line must be >= 1"}
        if end_line is not None and end_line < start_line:
            return {"status": "error", "message": "end_line must be >= start_line"}

        collected: list[str] = []
        total_bytes = 0
        last_seen = 0
        with open(resolved, encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                last_seen = idx
                if idx < start_line:
                    continue
                if end_line is not None and idx > end_line:
                    break
                total_bytes += len(line.encode("utf-8"))
                if total_bytes > MAX_READ_SIZE_BYTES:
                    return {
                        "status": "error",
                        "message": (
                            f"Requested line range exceeds {MAX_READ_SIZE_BYTES} bytes. "
                            "Narrow start_line/end_line."
                        ),
                    }
                collected.append(line)

        friendly = _friendly_path(resolved)
        log_event(
            "file_read_lines",
            f"Read lines {start_line}-{end_line if end_line else last_seen} from {friendly}",
        )
        return {
            "status": "success",
            "path": friendly,
            "start_line": start_line,
            "end_line": end_line if end_line is not None else last_seen,
            "total_lines_seen": last_seen,
            "content": "".join(collected),
        }

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except UnicodeDecodeError:
        return {"status": "error", "message": f"Cannot read binary file: {file_path}"}
    except Exception as e:
        return {"status": "error", "message": f"Read failed: {e!s}"}


def edit_file(file_path: str, old_text: str, new_text: str) -> dict:
    """
    Replace a specific section of text in a file. The old_text must appear exactly once.

    Args:
        file_path: Path to the file.
        old_text:  The exact text to find and replace (must be unique in the file).
        new_text:  The replacement text.
    """
    try:
        resolved = _validate_path(file_path)

        if not os.path.exists(resolved):
            return {"status": "error", "message": f"File not found: {file_path}"}

        with open(resolved, encoding="utf-8") as f:
            content = f.read()

        count = content.count(old_text)
        if count == 0:
            return {"status": "error", "message": "old_text not found in file."}
        if count > 1:
            return {
                "status": "error",
                "message": f"old_text found {count} times — must be unique. Add more surrounding context.",
            }

        new_content = content.replace(old_text, new_text, 1)

        with open(resolved, "w", encoding="utf-8") as f:
            f.write(new_content)

        friendly = _friendly_path(resolved)
        log_event("file_edit", f"Edited {friendly}")
        return {
            "status": "success",
            "path": friendly,
            "chars_removed": len(old_text),
            "chars_added": len(new_text),
        }

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Edit failed: {e!s}"}


def move_file(src_path: str, dst_path: str) -> dict:
    """
    Move or rename a file or folder.

    Can be used to:
    - Rename a file:  move_file("old_name.txt", "new_name.txt")
    - Move a file:    move_file("~/Downloads/file.txt", "~/Documents/file.txt")
    - Move into dir:  move_file("~/Downloads/file.txt", "~/Documents/") — appends filename

    Args:
        src_path: Source path (file or directory).
        dst_path: Destination path or directory.
    """
    try:
        src_resolved = _validate_path(src_path)
        dst_resolved = _validate_path(dst_path)

        if not os.path.exists(src_resolved):
            return {"status": "error", "message": f"Source not found: {src_path}"}

        # If destination is an existing directory, move INTO it
        if os.path.isdir(dst_resolved):
            dst_resolved = os.path.join(dst_resolved, os.path.basename(src_resolved))

        # Create destination parent directories if needed
        os.makedirs(os.path.dirname(dst_resolved), exist_ok=True)

        shutil.move(src_resolved, dst_resolved)

        src_friendly = _friendly_path(src_resolved)
        dst_friendly = _friendly_path(dst_resolved)
        log_event("file_move", f"Moved {src_friendly} → {dst_friendly}")
        return {"status": "success", "src": src_friendly, "dst": dst_friendly}

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Move failed: {e!s}"}


def delete_file(file_path: str) -> dict:
    """
    Move a file or empty folder to the OS trash (recoverable).

    Uses send2trash if installed (preferred — gives true Recycle Bin / Trash
    semantics). Falls back to a manual move into the appropriate per-OS
    location:
        - macOS:   ~/.Trash
        - Linux:   ~/.local/share/Trash/files (with .trashinfo metadata)
        - Windows: <workspace>/.agentstack_trash/   (Recycle Bin needs winshell/send2trash)

    Args:
        file_path: Path to the file or folder to trash.
    """
    try:
        resolved = _validate_path(file_path)

        if not os.path.exists(resolved):
            return {"status": "error", "message": f"Not found: {file_path}"}

        friendly = _friendly_path(resolved)

        # Preferred path: use send2trash for native OS semantics.
        if _SEND2TRASH_AVAILABLE:
            try:
                _send2trash.send2trash(resolved)
                log_event("file_delete", f"Trashed (send2trash) {friendly}")
                return {
                    "status": "success",
                    "trashed": friendly,
                    "method": "send2trash",
                    "recoverable": "Yes — find it in the OS Trash / Recycle Bin.",
                }
            except Exception as e:
                # Fall through to manual fallback if send2trash itself fails.
                log_event("file_delete_warn", f"send2trash failed for {friendly}: {e}")

        # Fallback: manual move to per-OS trash directory.
        trash_path = _trash_destination(resolved)
        shutil.move(resolved, trash_path)

        # On Linux, write the metadata sidecar so it appears in the user's GUI trash.
        if platform.system() == "Linux":
            _write_linux_trashinfo(resolved, os.path.basename(trash_path))

        system = platform.system()
        if system == "Darwin":
            recoverable_msg = "Yes — find it in ~/.Trash (or Finder's Trash)."
        elif system == "Linux":
            recoverable_msg = "Yes — find it in ~/.local/share/Trash/files."
        else:
            recoverable_msg = f"Yes — find it in {_friendly_path(os.path.dirname(trash_path))}/."

        log_event("file_delete", f"Trashed (manual) {friendly} → {trash_path}")
        return {
            "status": "success",
            "trashed": friendly,
            "method": "manual",
            "trash_location": _friendly_path(trash_path),
            "recoverable": recoverable_msg,
        }

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Trash failed: {e!s}"}


def make_directory(dir_path: str) -> dict:
    """
    Create a new directory (including any missing parent directories).

    Args:
        dir_path: Path of the directory to create.
    """
    try:
        resolved = _validate_path(dir_path)

        if os.path.exists(resolved):
            if os.path.isdir(resolved):
                return {
                    "status": "success",
                    "path": _friendly_path(resolved),
                    "note": "Directory already exists",
                }
            return {"status": "error", "message": f"A file already exists at that path: {dir_path}"}

        os.makedirs(resolved, exist_ok=True)

        friendly = _friendly_path(resolved)
        log_event("file_mkdir", f"Created directory {friendly}")
        return {"status": "success", "path": friendly}

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"mkdir failed: {e!s}"}


def list_files(directory: str = "", pattern: str = "", recursive: bool = False) -> dict:
    """
    List files and folders in a directory.

    Args:
        directory: Path to list (empty = workspace root).
        pattern:   Optional substring filter on filenames.
        recursive: If True, list files in all subdirectories too.

    Output is capped at MAX_LIST_ENTRIES entries to prevent DoS via huge
    directories. If the cap is hit, the response includes "truncated": True.
    """
    try:
        resolved = _validate_path(directory) if directory else os.path.realpath(WORKSPACE_ROOT)

        if not os.path.exists(resolved):
            return {"status": "error", "message": f"Directory not found: {directory}"}

        if not os.path.isdir(resolved):
            return {"status": "error", "message": f"Not a directory: {directory}"}

        entries: list[dict] = []
        truncated = False

        if recursive:
            for root, dirs, files in os.walk(resolved):
                # Skip hidden dirs and common heavy dirs
                dirs[:] = [
                    d
                    for d in dirs
                    if not d.startswith(".") and d not in ("venv", "__pycache__", "node_modules")
                ]
                for name in sorted(files):
                    if name.startswith("."):
                        continue
                    if pattern and pattern.lower() not in name.lower():
                        continue
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, resolved)
                    try:
                        entries.append(
                            {
                                "name": rel,
                                "type": "file",
                                "size": os.path.getsize(full),
                                "modified": datetime.fromtimestamp(os.path.getmtime(full)).strftime(
                                    "%Y-%m-%d %H:%M"
                                ),
                            }
                        )
                    except OSError:
                        # Skip files that disappear or have permission issues
                        continue
                    if len(entries) >= MAX_LIST_ENTRIES:
                        truncated = True
                        break
                if truncated:
                    break
        else:
            for item in sorted(os.listdir(resolved)):
                if item.startswith(".") or item in ("venv", "__pycache__", "node_modules"):
                    continue
                if pattern and pattern.lower() not in item.lower():
                    continue
                full = os.path.join(resolved, item)
                try:
                    is_dir = os.path.isdir(full)
                    entries.append(
                        {
                            "name": item + ("/" if is_dir else ""),
                            "type": "directory" if is_dir else "file",
                            "size": None if is_dir else os.path.getsize(full),
                            "modified": datetime.fromtimestamp(os.path.getmtime(full)).strftime(
                                "%Y-%m-%d %H:%M"
                            ),
                        }
                    )
                except OSError:
                    continue
                if len(entries) >= MAX_LIST_ENTRIES:
                    truncated = True
                    break

        friendly = _friendly_path(resolved)
        result = {
            "status": "success",
            "directory": friendly,
            "entries": entries,
            "count": len(entries),
        }
        if truncated:
            result["truncated"] = True
            result["note"] = f"Output capped at {MAX_LIST_ENTRIES} entries."
        return result

    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"List failed: {e!s}"}


# ─── Tool registry ────────────────────────────────────────────────────────────

TOOL_FUNCTIONS = {
    "write_file": write_file,
    "read_file": read_file,
    "read_lines": read_lines,
    "edit_file": edit_file,
    "move_file": move_file,
    "delete_file": delete_file,
    "make_directory": make_directory,
    "list_files": list_files,
}
