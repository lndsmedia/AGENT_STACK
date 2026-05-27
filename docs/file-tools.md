# File tools

The coder specialist can read and write files inside a single, fixed
workspace. The tools listed here are the entire surface area: AgentStack does
not give the model shell access, network access, or any way out of the
sandbox.

The workspace root is set by `AGENTSTACK_WORKSPACE` and defaults to
`~/agentstack-workspace`. Every tool call below is resolved against that root.

## Tool reference

### `write_file`

Create or overwrite a file.

```
write_file(path: str, content: str) -> {ok: bool, bytes_written: int}
```

- `path` is relative to the workspace root. Absolute paths are rejected.
- `content` is UTF-8 text. Binary writes are not supported through this
  tool.
- Existing files are overwritten without prompting. Use `edit_file` for
  in-place edits when you want to preserve unrelated lines.

Example call (in the orchestrator's tool log):

```json
{"tool": "write_file",
 "args": {"path": "src/utils.py", "content": "def slugify(...): ...\n"},
 "result": {"ok": true, "bytes_written": 184}}
```

### `read_file`

Read a whole file as text.

```
read_file(path: str) -> {ok: bool, content: str, bytes: int}
```

- Files larger than 1 MiB are refused; use `read_lines` for partial
  reads.
- Files that don't decode as UTF-8 are refused with a clear error.

### `edit_file`

Replace one exact string in a file with another.

```
edit_file(path: str, old: str, new: str) -> {ok: bool, replacements: int}
```

- `old` must appear in the file exactly once. If it appears zero or
  multiple times, the call is refused and the file is untouched.
- Newlines and indentation in `old` and `new` must match the file
  exactly. This makes edits deterministic.

### `move_file`

Rename or relocate within the workspace.

```
move_file(src: str, dst: str) -> {ok: bool}
```

- Both `src` and `dst` must resolve inside the workspace.
- If `dst` exists, the call is refused. Delete first or pick a different
  name.

### `delete_file`

Remove a file. Where the OS supports it, the file is moved to the
trash/recycle bin rather than unlinked.

```
delete_file(path: str) -> {ok: bool, method: "trash" | "unlink"}
```

- macOS: uses `osascript` / `Finder` trash.
- Windows: uses the Recycle Bin via `send2trash`.
- Linux: tries XDG trash via `send2trash`, falls back to `unlink`.
- Directories are not removed by this tool; use `make_directory` for
  creation and a follow-up `delete_file` per file.

The `method` field tells the agent (and the log) which path was taken,
so a user can recover if needed.

### `make_directory`

Create a directory, including parents.

```
make_directory(path: str) -> {ok: bool, created: bool}
```

- Idempotent: if the directory already exists, returns `created: false`
  and `ok: true`.

### `list_files`

List the contents of a directory.

```
list_files(path: str = ".", recursive: bool = False) -> {
  ok: bool,
  entries: list[{name: str, kind: "file"|"dir", size: int}]
}
```

- Symlinks are reported as their type (`file` or `dir`) but never
  followed.
- Hidden files (starting with `.`) are included.

### `read_lines`

Read a slice of a file.

```
read_lines(path: str, start: int, end: int) -> {ok: bool, lines: list[str]}
```

- `start` is 1-indexed, inclusive. `end` is inclusive.
- `end - start + 1` is capped at 2000 lines per call.
- Lines longer than 4096 chars are truncated with an explicit marker.

## Security guardrails

The tools above are wrapped by a single guard that runs before any call
reaches disk. The guard enforces the following invariants.

### Workspace sandbox

Every `path` argument is normalised and resolved against the workspace
root. The result must still be inside the workspace.

```
resolved = (workspace / path).resolve()
if not resolved.is_relative_to(workspace.resolve()):
    refuse()
```

This is checked **after** symlink resolution, so a symlink in the
workspace that points outside cannot be used to break out.

### Blocked extensions

Writes to certain extensions are refused outright, regardless of intent.
The list is conservative; the goal is to keep a hostile or confused agent
from creating something automatically dangerous.

```
.exe .dll .so .dylib .bat .cmd .ps1 .vbs .scr
.pkg .msi .deb .rpm
.app  (treated as a directory)
```

### Blocked paths

A short denylist applies even inside the workspace, because some paths
are universal footguns:

```
.git/          # leave version control alone
.venv/         # virtualenv internals
__pycache__/   # build noise
node_modules/  # huge, opaque
.ssh/, .aws/   # secrets, in case the workspace is the home dir
.env, .envrc   # secrets
```

The agent can still **read** these unless they are also extension-blocked;
writing is refused.

### Path traversal protection

`..` segments are allowed in the input string, but only because Python's
`Path.resolve()` collapses them. Any input that resolves outside the
workspace is refused, with a clear "path escapes workspace" error.

### Symlink escape protection

Symlinks are not followed for write operations. Reads follow symlinks
only after the resolved target passes the workspace check. A symlink
inside the workspace pointing at `/etc/passwd` is treated as an outside
path and refused.

### Trash, not unlink

`delete_file` defaults to the OS trash. This is a recoverability feature,
not a security one: an agent can still trash a critical file, but you can
fish it back out. To disable trash and force a hard unlink (rare):

```yaml
file_tools:
  delete_uses_trash: false
```

## Logging

Every tool call is logged to `${AGENTSTACK_LOG_DIR}/tools.jsonl` with:

```json
{"ts": "2026-05-14T10:14:22Z",
 "session": "abc123",
 "tool": "write_file",
 "args": {"path": "src/utils.py", "content_sha256": "..."},
 "result": {"ok": true, "bytes_written": 184},
 "took_ms": 7}
```

`content` is hashed rather than stored to keep logs small. The full
content is recoverable from the file system if needed.

## Widening or narrowing the workspace

The default is a single dedicated directory because that is the
lowest-trust starting point. To work on a real project, point
`AGENTSTACK_WORKSPACE` at it:

```bash
export AGENTSTACK_WORKSPACE="$HOME/code/myrepo"
agentstack
```

Want even tighter scope? Make a subfolder and point at that:

```bash
mkdir -p "$HOME/code/myrepo/agentstack-scratch"
export AGENTSTACK_WORKSPACE="$HOME/code/myrepo/agentstack-scratch"
```

You can also switch workspace mid-session in the TUI with `/workspace
<path>`. The orchestrator validates the new path before accepting it.

## What is intentionally not provided

- No shell execution tool. AgentStack does not give the agent `bash`.
- No network tool. The agent cannot fetch URLs.
- No package manager wrapper. No `pip install`, no `npm install`.
- No `chmod`/`chown`. File modes inherit from the umask.

If you want any of these, build them as a plugin and accept the trust
implications explicitly. See [plugins](plugins.md).
