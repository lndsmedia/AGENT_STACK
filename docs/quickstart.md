# Quickstart

A five-minute walkthrough that takes you from a fresh checkout to a working
AgentStack session. The transcripts below are illustrative; real output will vary
slightly depending on your backend and model versions.

## 1. Install

Pick the path that matches your hardware from
[installation](installation.md). For this walkthrough we assume a Mac with
MLX:

```bash
git clone https://github.com/<org>/agentstack.git
cd agentstack
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[mlx]"
```

## 2. Set the workspace

The workspace is the directory the coder agent is allowed to read and write.
It defaults to `~/agentstack-workspace`, but you can pin it explicitly:

```bash
export AGENTSTACK_WORKSPACE="$HOME/projects/agentstack-sandbox"
mkdir -p "$AGENTSTACK_WORKSPACE"
```

Anything outside the workspace is off-limits to the agent. See
[file-tools](file-tools.md) for the full set of guardrails.

## 3. Launch the TUI

```bash
agentstack
```

You should see the splash, a model-loading progress bar, and then the main
chat view:

```
+---------------------------- AgentStack 0.3 ----------------------------+
| brain    : qwen3-14b-instruct-4bit    [ready]                     |
| coder    : qwen2.5-coder-14b-4bit     [idle ]                     |
| vision   : qwen2.5-vl-7b-4bit         [idle ]                     |
| retrieval: bge-m3                     [ready]                     |
+-------------------------------------------------------------------+
| mode: auto    workspace: ~/projects/agentstack-sandbox                  |
| > _                                                               |
+-------------------------------------------------------------------+
```

Press `ctrl+m` to cycle through agent modes (auto / ask / plan / build).
See [agent-modes](agent-modes.md) for what each does.

## 4. Ask a coding question

Type a prompt and hit return:

```
> write a python function that returns the nth fibonacci number, memoized

[router]   confidence=0.92  -> coder
[coder]    streaming...

def fib(n: int, _memo: dict[int, int] | None = None) -> int:
    """Return the nth Fibonacci number, memoized."""
    if _memo is None:
        _memo = {0: 0, 1: 1}
    if n not in _memo:
        _memo[n] = fib(n - 1, _memo) + fib(n - 2, _memo)
    return _memo[n]

[coder]    done. 287 tokens, 14.2 tok/s.
```

In `build` mode the same prompt would have written the function directly to
a file in your workspace. Try it:

```
> /mode build
mode: build

> save that fibonacci function to fib.py and add a quick unit test

[plan]
 - write fib.py with fib() implementation
 - write test_fib.py with a few asserts
 - run the test

[build]    write_file fib.py          ok
[build]    write_file test_fib.py     ok
[build]    run pytest test_fib.py     2 passed in 0.04s
```

Files now exist under `$AGENTSTACK_WORKSPACE`:

```bash
ls "$AGENTSTACK_WORKSPACE"
# fib.py  test_fib.py
```

## 5. Ask about an image

Drop a PNG into the workspace and use `/image`:

```
> /image diagram.png what does this diagram show?

[router]   slash command -> vision
[vision]   loading qwen2.5-vl-7b-4bit...
[vision]   The diagram shows a three-tier web architecture: a load
           balancer at the top, two stateless web servers in the
           middle tier, and a single PostgreSQL database at the
           bottom. Arrows indicate request flow downward and the
           replica relationship between the web servers.
```

The vision model is loaded on demand and unloaded again afterward to keep
memory free. See [architecture](architecture.md#memory-management) for the
details.

## 6. Ingest a document into the knowledge base

```
> /ingest ~/Documents/papers/attention-is-all-you-need.pdf

[ingest]   extracted 11 pages, 23,418 characters
[ingest]   chunked into 21 pieces (1500 chars / 200 overlap)
[ingest]   embedded with bge-m3
[ingest]   stored 21 chunks in collection `default`
```

Now ask a question and AgentStack will pull from the store automatically:

```
> what does scaled dot-product attention compute?

[router]    confidence=0.71 -> brain (retrieval-augmented)
[retrieval] top 3 chunks: attention-is-all-you-need.pdf:p2,p3,p4
[brain]     Scaled dot-product attention computes the softmax of the
            dot products of queries and keys, scaled by the square
            root of the key dimension, and uses the result to weight
            a sum over the values:

                Attention(Q,K,V) = softmax(QK^T / sqrt(d_k)) V

            The scaling factor prevents the softmax from saturating
            at large key dimensions.
```

`/ingest` works on directories too, and supports `.md`, `.txt`, `.py`,
`.rst`, `.pdf`, `.html`, and a few more. See [retrieval](retrieval.md) for
the full list and how to inspect the store.

## 7. Headless one-shots

If you do not want the TUI, the same engine is available through
`agentstack-cli`:

```bash
agentstack-cli ask "summarize the change history of this repo" --mode ask
agentstack-cli ask "rename FooBar to BazBar throughout" --mode build
agentstack-cli chain code_review --file src/router.py
```

## Where to go next

- [configuration](configuration.md) - tune defaults, log paths, model slots.
- [agent-modes](agent-modes.md) - pick the right mode for each kind of work.
- [retrieval](retrieval.md) - build a private knowledge base.
- [architecture](architecture.md) - understand what is happening behind the
  scenes.
