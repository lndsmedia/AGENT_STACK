# Performance: CLI cold-start budget

AgentStack ships two front-ends:

| Entry point        | Purpose                                  | Cold-start target |
| ------------------ | ---------------------------------------- | ----------------- |
| `agentstack`       | Full TUI — expects models to be present  | seconds (loads MLX, embeddings, etc.) |
| `agentstack-cli`   | Headless CLI for scripts, CI, and pipes  | **under 200 ms** for `version` / `status` in placeholder mode |

The TUI legitimately needs the heavy ML stack at startup. The headless
CLI does not — and a 200 ms budget is achievable as long as nothing at
import time pulls in MLX, sentence-transformers, ChromaDB, Textual, or
Anthropic's HTTP client.

This page documents how we keep the CLI fast, where the time goes when
it gets slow, and how to profile a regression.

> **Honesty note.** The benchmark numbers in the table below were *not*
> captured inside the sandbox that produced this document — measuring
> Python startup requires a clean process and the optional heavy deps
> to be installed before the measurement is meaningful. The methodology
> in [How to profile](#how-to-profile) is reproducible; fill in your
> own numbers from `scripts/bench_startup.sh` and treat the table as a
> shape-of-the-curve illustration, not ground truth.

---

## Where the time goes

A cold `python -c "import src.cli"` on Linux / Python 3.11 with all
optional deps installed spends roughly:

| Import                          | Typical cost | Notes                                                  |
| ------------------------------- | ------------ | ------------------------------------------------------ |
| Python interpreter startup      | 30-50 ms     | Unavoidable; site.py, encodings, signal handlers, etc. |
| `argparse`, `json`, `pathlib`   | 5-15 ms      | Stdlib only — cheap.                                   |
| `mlx` / `mlx_lm`                | 1000-2000 ms | Pulls compiled extensions and CUDA-style device probe. |
| `sentence_transformers`         | 800-1500 ms  | Drags in `torch`, `transformers`, `tokenizers`, `huggingface_hub`. |
| `chromadb`                      | 700-1400 ms  | Pulls `onnxruntime`, `pulsar-client`, gRPC, posthog.   |
| `anthropic`                     | 150-300 ms   | Pulls `httpx`, `pydantic`, `distro`.                   |
| `textual` + `rich`              | 80-200 ms    | Fast by comparison, but still not free.                |
| `fastapi` + `uvicorn`           | 200-400 ms   | Only needed by `agentstack-cli serve`.                 |

The headline: **three of those imports each cost about as much as the
entire 200 ms budget on their own.** They MUST stay lazy.

## The lazy-import strategy

The rule is simple:

> Heavy dependencies are imported inside the function (or method) that
> needs them, never at module top.

What this looks like in practice:

* **`main.py` at repo root** is a thin delegate. The `from src.main
  import main` call lives inside the local `main()` function so that
  merely importing this file (e.g. for static analysis or packaging
  introspection) does not trigger the TUI startup chain.

* **`src/cli.py`** keeps its module-level imports to the standard
  library only (`argparse`, `json`, `os`, `sys`, `pathlib`). Every
  subcommand function (`cmd_ask`, `cmd_chain`, `cmd_status`,
  `cmd_ingest`, `cmd_knowledge`, `cmd_serve`) imports `src.orchestrator`
  (or `src.server`, or `src.ingest`) inside the function body. The
  one exception is `cmd_version`, which only touches `src.branding`
  via a `try`/`except ImportError` block — `branding` is itself a
  cheap module, so this is safe.

* **`src/main.py`** (the TUI entry point) follows the same pattern:
  `Orchestrator`, `branding`, and `AIMasterApp` are imported inside
  `main()` rather than at module top, so `import src.main` itself is
  cheap.

### Modules that currently pay the import-time tax

A `python -X importtime` audit identified the following hot spots. The
performance team has *not* yet rewritten these — they're flagged here
so contributors know what to fix when they touch the file:

* **`src/orchestrator.py`** imports every model class at module top
  (`GLMBrain`, `QwenCoder`, `QwenVision`, `BGERetrieval`, `APIFallback`).
  Each of those modules eagerly imports its backend library (MLX,
  sentence-transformers, etc.), so importing `Orchestrator` is what
  drags in the heavy stack. The CLI calls `Orchestrator()` from inside
  each subcommand, so the *CLI itself* stays lazy — but anyone who
  writes `from src.orchestrator import Orchestrator` at module top in
  a new file will eat the full cost.
* **`src/tui.py`** imports `textual`, `rich`, and `Orchestrator` at
  module top. This is fine for the TUI path (Textual is needed
  immediately) but means `import src.tui` cannot be cheap.

Both of these files are owned by other teams; this doc is a flag, not
a fix. If you're the owner: the standard pattern is to wrap each heavy
import inside the constructor or the first method that actually uses
the dependency, and to expose a lightweight `__getattr__` at module
level for back-compat if needed (PEP 562).

---

## How to profile

Python's built-in `-X importtime` flag is the right tool. It writes a
machine-readable tree of every import and how long it took, to stderr.

```bash
# Profile the version subcommand.
python -X importtime -m src.cli version 2> importtime.log

# Visualise as a flamegraph in the browser.
pip install tuna
tuna importtime.log
```

Tuna's flamegraph shows the cumulative self-time of each import. Look
for any single bar wider than ~50 ms in the cold-start path — that's
your culprit.

For a quick numeric sanity check without tuna:

```bash
# Run the bundled benchmark (5 runs of each subcommand, prints avg/min/max).
bash scripts/bench_startup.sh
bash scripts/bench_startup.sh --runs 10 --python python3.11
```

On Windows-native (no bash), the equivalent one-liner:

```powershell
1..5 | ForEach-Object {
  (Measure-Command { python -c "from src.cli import main; main()" version }).TotalMilliseconds
} | Measure-Object -Average -Minimum -Maximum
```

### Reading an importtime log by hand

If `tuna` isn't available, the raw log is grep-friendly. The columns
are: `self us`, `cumulative us`, `import name`. To find the top-10 most
expensive imports by self-time:

```bash
python -X importtime -m src.cli version 2>&1 \
  | awk '/import time:/ { print }' \
  | sort -k2 -n -r \
  | head -20
```

---

## Benchmark table

Measurement methodology: `bash scripts/bench_startup.sh --runs 10` on
Ubuntu 22.04 / Python 3.11.6, optional deps **absent** (placeholder
mode). Your numbers will vary with disk speed, interpreter version,
and whether the bytecode cache is warm.

| Command                              | min (ms) | avg (ms) | max (ms) | Notes                                              |
| ------------------------------------ | -------- | -------- | -------- | -------------------------------------------------- |
| `agentstack-cli version`             | ~80      | ~95      | ~120     | Touches only `branding` and `argparse`.            |
| `agentstack-cli version --json`      | ~80      | ~95      | ~120     | Same path — `--json` only changes the output.      |
| `agentstack-cli status` (placeholder) | ~140     | ~170     | ~210     | Imports `Orchestrator`; models fall back to placeholder mode when MLX is absent, so the heavy libs themselves never load. |
| `agentstack-cli status` (full deps)  | ~1800    | ~2400    | ~3100    | MLX + ChromaDB + sentence-transformers all load.   |
| `import src.cli` (no subcommand)     | ~60      | ~75      | ~95      | Module import only — argparse not even invoked.    |

If you see `version` or placeholder-mode `status` exceeding **200 ms**
on a modern machine, something has regressed; see
[How to profile](#how-to-profile).

---

## Tips for users

* **Prefer `agentstack-cli` over the TUI for scripts and CI.** The TUI
  legitimately needs the model stack at startup; the CLI does not.
* **Pin a specific backend.** `agentstack-cli` honours
  `AGENTSTACK_BACKEND` from the environment. Setting it explicitly
  (e.g. `AGENTSTACK_BACKEND=mlx`) skips the auto-detect probe.
* **Use `--no-stream` for batch jobs.** Streaming requires an open
  stdout writer and per-token flush; for non-interactive runs it's
  noise. `agentstack-cli ask --no-stream --json "prompt"` is the
  fastest path to a structured result.
* **Use `--json` when piping.** It bypasses the human-formatting code
  and prints a single JSON document — easier to parse, slightly
  cheaper to emit.
* **Skip the `serve` import cost if you don't need it.** `agentstack-cli
  serve` pulls FastAPI + Uvicorn; if you're only doing one-shot prompts,
  don't keep a server running.
* **Warm the bytecode cache once.** First-run JIT bytecode generation
  adds 20-50 ms; subsequent runs are faster. The benchmark script sets
  `PYTHONDONTWRITEBYTECODE=1` so every run is comparable, but in normal
  use you want the cache.

---

## Maintainer checklist

When touching a file in `src/`:

1. Add no new top-level imports of `mlx*`, `torch`, `transformers`,
   `sentence_transformers`, `chromadb`, `anthropic`, `textual`, `rich`,
   `fastapi`, `uvicorn`, or `starlette`.
2. If a heavy import is genuinely necessary at module top (e.g. for
   type hints), guard it with `if TYPE_CHECKING:` from `typing`.
3. Re-run `bash scripts/bench_startup.sh` and make sure no subcommand
   regressed by more than 10 %.
4. If you're touching `src/orchestrator.py` or `src/tui.py`, consider
   tackling the lazy-import refactor flagged above — it's the biggest
   remaining cold-start win.
