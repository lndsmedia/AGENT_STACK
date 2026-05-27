#!/usr/bin/env python3
"""Repo-root launcher — a thin delegate to ``src.main:main``.

Behaviour is identical whether users run ``python main.py`` or the
``agentstack`` console script declared in ``pyproject.toml``.

Why the import is inside ``main()`` rather than at module top:

* It keeps ``python main.py --help`` (and any ``argparse``-style early
  exit) cheap — argparse parses the args inside ``src.main`` before any
  model code runs, but importing this file at all should not pull MLX,
  sentence-transformers, ChromaDB, Textual, or any other heavy
  dependency.
* It means tools that merely *introspect* this script (e.g. ``python -c
  "import runpy; runpy.run_path('main.py', run_name='__not_main__')"``,
  packaging tools, or static analysers) don't pay the import cost.
* It mirrors the lazy-import discipline used in ``src/cli.py``, where
  every heavy dependency is imported inside the subcommand function
  that actually needs it.

See ``docs/performance.md`` for the full lazy-import strategy and
measured cold-start numbers.
"""

from __future__ import annotations


def main() -> None:
    # Import inside the function so this module stays import-cheap.
    from src.main import main as _main

    _main()


if __name__ == "__main__":
    main()
