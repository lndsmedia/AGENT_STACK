# Agent modes

AgentStack runs every turn inside one of four modes. The mode determines what
the agent is *allowed* to do, not which specialist handles the turn -
the router still picks the slot the same way regardless. Pick the mode
that matches the trust level you want for the current job.

| Mode    | Reads files | Writes files | Multi-step | Asks for confirmation |
| ------- | ----------- | ------------ | ---------- | --------------------- |
| `ask`   | yes         | no           | no         | n/a                   |
| `auto`  | yes         | yes          | one shot   | no                    |
| `plan`  | yes         | yes (after `/go`) | yes  | yes (before executing) |
| `build` | yes         | yes          | yes        | no                    |

## `ask`

Read-only conversational mode. The agent can read your workspace, search
the knowledge base, and produce text, but it cannot call any tool that
mutates state. File-writing tools are not even surfaced to the model in
this mode.

**Use it for:**

- Asking questions about a codebase.
- Reviewing or explaining a function.
- Brainstorming.
- Any session where you don't want the agent touching disk.

**Behavioral contract:**

- `write_file`, `edit_file`, `move_file`, `delete_file`, and
  `make_directory` are not available.
- `read_file`, `read_lines`, `list_files` are available.
- The system prompt explicitly tells the model it is in read-only mode.

## `auto`

The default. The agent does whatever the turn needs in one pass: read a
file, answer a question, maybe write a file. There is no second step.

**Use it for:**

- Quick fixes ("rename this variable").
- "Make me a file that does X" prompts.
- Day-to-day coding once you trust the workspace boundary.

**Behavioral contract:**

- All file tools are available.
- The agent must produce a final answer in one model call. If it makes
  tool calls, they happen in a single tool-use round, then the model
  delivers the answer.
- No interactive confirmation.

## `plan`

Two-step mode for anything you don't want to run unsupervised.

**Step 1 - planning.** The agent produces a numbered plan with
intended tool calls. No tools run yet.

```
> reorganize src/ into a package layout

[plan]
  1. read_file src/main.py
  2. read_file src/router.py
  3. make_directory src/agentstack
  4. move_file src/main.py -> src/agentstack/__main__.py
  5. move_file src/router.py -> src/agentstack/router.py
  6. edit_file pyproject.toml (entry point)

(approve with /go, reject with /no, edit with /plan ...)
```

**Step 2 - execution.** When you `/go`, the orchestrator runs the
plan exactly as approved, with a single tool-use round per step.

**Use it for:**

- Anything that touches many files.
- Refactors.
- Changes you can't easily undo.
- When you don't fully trust the prompt.

**Behavioral contract:**

- The first model call produces only the plan, never a tool call.
- The orchestrator parses the plan into structured steps. If parsing
  fails, the user is told and asked to retry.
- After `/go`, each step runs in sequence. Any failure halts the plan
  and reports the partial state.

## `build`

The "let me cook" mode. Like `auto` but the agent can chain tool calls
until it considers the job done. Used when the work is intrinsically
multi-step but you trust the boundary.

**Use it for:**

- "Implement feature X end to end."
- "Set up scaffolding for a new module."
- Any task where stopping after one tool call would be useless.

**Behavioral contract:**

- All file tools are available.
- The agent may make multiple tool-use rounds in one turn (up to a
  hard cap defined in `src/config.py`, default 12).
- After each round, the orchestrator either continues or, if the model
  emits a final answer, ends the turn.
- The agent runs without per-step confirmation. If you want
  confirmation, use `plan`.

## Switching modes

### TUI

- The mode is shown in the status bar.
- Click the mode chip to cycle.
- Or press `ctrl+m` to cycle: `auto` -> `ask` -> `plan` -> `build` ->
  `auto`.
- Or type `/mode <name>` and hit return.

### `agentstack-cli`

```bash
agentstack-cli ask "what does this function do?" --mode ask
agentstack-cli ask "rename FooBar to BazBar everywhere" --mode plan
agentstack-cli ask "scaffold a fastapi app under src/api" --mode build
```

`--mode auto` is the default and can be omitted.

### HTTP API

```http
POST /v1/process
Authorization: Bearer ...
Content-Type: application/json

{"prompt": "...", "mode": "plan"}
```

See [api-server](api-server.md) for the full schema.

## When to pick which

- **Reading code or asking questions?** `ask`.
- **One-line change you can eyeball?** `auto`.
- **More than a couple of files?** `plan`.
- **Greenfield scaffolding or a clearly bounded task?** `build`.

Modes are per-session: the value persists until you change it. There is
no notion of "remember this user prefers plan" - that would be a
preference, set in [configuration](configuration.md).

## How the contract is enforced

The mode is a string the orchestrator injects into the system prompt and
also into the tool registry it hands to the model:

- The system prompt explains the contract in plain language ("you are in
  ask mode; do not write to disk").
- The tool registry literally omits tools the mode does not allow, so
  the model cannot call them even if it tries.

Both layers exist because we don't trust a single layer to be perfectly
robust. The tool registry is the load-bearing one; the prompt is for
quality of response.

See [architecture](architecture.md#system-prompt-injection) for the
prompt composition details.
