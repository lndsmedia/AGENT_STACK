"""
Headless CLI for AgentStack (`agentstack-cli`).

A non-TUI command-line interface for scripting and CI usage. Uses only the
Python standard library (argparse, json, sys, os, pathlib) so this module
itself stays import-safe even when optional heavy deps (Textual, Rich, MLX,
Anthropic, ChromaDB, FastAPI) aren't installed. All such imports happen
inside the subcommand that needs them.

Subcommands:
    ask        Run a one-shot prompt through the orchestrator
    chain      Invoke a named multi-model chain
    status     Print model status as a table
    ingest     Ingest a file or directory into the knowledge base
    knowledge  List sources or search the knowledge base
    version    Print version + backend info
    serve      Run the HTTP server (requires `pip install agentstack[server]`)

Environment variables consumed elsewhere in the codebase (e.g. AGENTSTACK_BACKEND,
AGENTSTACK_WORKSPACE, ANTHROPIC_API_KEY) are honoured naturally because we just
import the existing modules — we don't override them here.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# ─── Entry helpers ──────────────────────────────────────────────────────────


def _ensure_project_root_on_path() -> None:
    """Make sure `src.*` imports work when invoked as a script."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)


def _apply_quiet(quiet: bool) -> None:
    """Flip src.config.LOG_TO_CONSOLE off when --quiet is passed."""
    if not quiet:
        return
    try:
        from src import config

        config.LOG_TO_CONSOLE = False
    except Exception:
        # Config import failures are reported by the subcommand that needs it.
        pass


# ─── version ────────────────────────────────────────────────────────────────


def _get_version_info() -> dict:
    """Pull version + backend info, falling back to safe defaults."""
    info = {"name": "agentstack", "version": "0.3.0", "backend": "unknown"}

    try:
        from src import branding

        info["name"] = getattr(branding, "NAME", "agentstack")
        info["version"] = getattr(branding, "VERSION", "0.3.0")
    except Exception:
        # branding may not be importable in a minimal install — that's fine.
        pass

    info["backend"] = os.environ.get("AGENTSTACK_BACKEND", "auto")

    return info


def cmd_version(args: argparse.Namespace) -> int:
    info = _get_version_info()
    if getattr(args, "json", False):
        print(json.dumps(info, indent=2))
    else:
        print(f"{info['name']} {info['version']}")
        print(f"backend: {info['backend']}")
    return 0


# ─── ask ────────────────────────────────────────────────────────────────────


def cmd_ask(args: argparse.Namespace) -> int:
    from src.orchestrator import Orchestrator

    orchestrator = Orchestrator()

    streamed = {"any": False}

    if not args.no_stream and not args.json:

        def _stream(token: str) -> None:
            streamed["any"] = True
            sys.stdout.write(token)
            sys.stdout.flush()

        orchestrator.set_stream_callback(_stream)

    result = orchestrator.process(args.prompt, mode=args.mode)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("success") else 1

    if streamed["any"]:
        # Streaming already wrote the body — just terminate the line.
        sys.stdout.write("\n")
        sys.stdout.flush()
    else:
        response = result.get("response", "")
        print(response)

    if not result.get("success"):
        return 1
    return 0


# ─── chain ──────────────────────────────────────────────────────────────────


def cmd_chain(args: argparse.Namespace) -> int:
    from src.orchestrator import Orchestrator

    orchestrator = Orchestrator()

    if not args.no_stream and not args.json:

        def _stream(token: str) -> None:
            sys.stdout.write(token)
            sys.stdout.flush()

        orchestrator.set_stream_callback(_stream)

    result = orchestrator.run_chain(args.chain_name, args.prompt, mode=args.mode)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("success") else 1

    # Chains build a combined multi-section response; print it verbatim.
    print(result.get("response", ""))
    return 0 if result.get("success") else 1


# ─── status ─────────────────────────────────────────────────────────────────


def cmd_status(args: argparse.Namespace) -> int:
    from src.orchestrator import Orchestrator

    orchestrator = Orchestrator()
    status = orchestrator.get_status()

    if args.json:
        print(json.dumps(status, indent=2, default=str))
        return 0

    headers = ("key", "name", "role", "loaded", "placeholder", "memory_gb")
    rows = []
    for key, info in status.items():
        rows.append(
            (
                key,
                str(info.get("name", "")),
                str(info.get("role", "")),
                "yes" if info.get("loaded") else "no",
                "yes" if info.get("placeholder") else "no",
                f"{info.get('memory_gb', 0):.1f}",
            )
        )

    widths = [max(len(h), max((len(r[i]) for r in rows), default=0)) for i, h in enumerate(headers)]

    def _fmt(cells):
        return "  ".join(c.ljust(widths[i]) for i, c in enumerate(cells))

    print(_fmt(headers))
    print(_fmt(tuple("-" * w for w in widths)))
    for row in rows:
        print(_fmt(row))

    # Surface placeholder/load errors so users know why MLX isn't running.
    for key, info in status.items():
        err = info.get("load_error")
        if info.get("placeholder") and err:
            print(f"  note: {key} in placeholder mode — {err}", file=sys.stderr)

    return 0


# ─── ingest ─────────────────────────────────────────────────────────────────


def cmd_ingest(args: argparse.Namespace) -> int:
    from src.ingest import ingest_directory, ingest_file
    from src.orchestrator import Orchestrator

    target = Path(args.path).expanduser()
    if not target.exists():
        print(f"error: path does not exist: {target}", file=sys.stderr)
        return 2

    orchestrator = Orchestrator()
    orchestrator._ensure_model_loaded("retrieval")
    retrieval = orchestrator.models["retrieval"]

    if retrieval.placeholder_mode:
        print(
            "Retrieval model is in placeholder mode — install RAG deps with "
            "`pip install agentstack[rag]` to ingest into a real vector store.",
            file=sys.stderr,
        )

    if target.is_dir():
        summary = ingest_directory(str(target), retrieval, recursive=args.recursive)
        if args.json:
            print(json.dumps(summary, indent=2, default=str))
        else:
            if summary.get("error"):
                print(f"error: {summary['error']}", file=sys.stderr)
                return 1
            print(
                f"Ingested {summary['ingested']}/{summary['total_files']} files "
                f"({summary['total_chunks']} chunks, {summary['skipped']} skipped)"
            )
        return 0 if not summary.get("error") else 1

    result = ingest_file(str(target), retrieval)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        if result["skipped"]:
            print(f"skipped: {result['path']} — {result['error']}")
            return 1
        print(f"Ingested {result['path']} ({result['chunks']} chunks)")
    return 0


# ─── knowledge ──────────────────────────────────────────────────────────────


def cmd_knowledge(args: argparse.Namespace) -> int:
    from src.orchestrator import Orchestrator

    orchestrator = Orchestrator()
    orchestrator._ensure_model_loaded("retrieval")
    retrieval = orchestrator.models["retrieval"]

    if retrieval.placeholder_mode:
        print(
            "Retrieval model is in placeholder mode — install RAG deps with "
            "`pip install agentstack[rag]` for full functionality.",
            file=sys.stderr,
        )

    if not args.query:
        sources = retrieval.get_sources()
        if args.json:
            print(json.dumps(sources, indent=2, default=str))
            return 0

        if not sources:
            print("Knowledge base is empty.")
            return 0

        name_w = max((len(s) for s in sources), default=6)
        name_w = max(name_w, len("source"))
        print(f"{'source'.ljust(name_w)}  chunks")
        print(f"{'-' * name_w}  ------")
        for source, count in sources.items():
            print(f"{source.ljust(name_w)}  {count}")
        return 0

    query = " ".join(args.query) if isinstance(args.query, list) else args.query
    result = retrieval.run(query)

    if args.json:
        print(json.dumps({"query": query, "result": result}, indent=2, default=str))
    else:
        print(result if result else "(no matches)")
    return 0


# ─── serve ──────────────────────────────────────────────────────────────────


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        from src import server  # type: ignore
    except ImportError:
        print("Install with: pip install agentstack[server]", file=sys.stderr)
        return 1
    except Exception as exc:
        # src.server exists but blew up during import — likely missing deps.
        msg = str(exc).lower()
        if any(dep in msg for dep in ("fastapi", "uvicorn", "starlette")):
            print("Install with: pip install agentstack[server]", file=sys.stderr)
            return 1
        print(f"error: failed to import server module: {exc}", file=sys.stderr)
        return 1

    run = getattr(server, "run", None)
    if run is None:
        print(
            "error: src.server does not expose a run() function yet.",
            file=sys.stderr,
        )
        return 1

    try:
        run(host=args.host, port=args.port)
    except TypeError:
        # The server's run() signature may be looser — try a bare call.
        run()
    return 0


# ─── Parser ─────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentstack-cli",
        description="Headless CLI for AgentStack — stack your own local AI.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress non-essential console logs.",
    )

    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    # ask
    p_ask = sub.add_parser("ask", help="Run a one-shot prompt through the orchestrator.")
    p_ask.add_argument("prompt", help="The user prompt.")
    p_ask.add_argument(
        "--mode",
        choices=("auto", "ask", "plan", "build"),
        default="auto",
        help="Agent mode passed to model system prompts (default: auto).",
    )
    p_ask.add_argument(
        "--no-stream",
        action="store_true",
        help="Block until the response is complete instead of streaming tokens.",
    )
    p_ask.add_argument(
        "--json",
        action="store_true",
        help="Print the full result dict as JSON (implies --no-stream).",
    )
    p_ask.set_defaults(func=cmd_ask)

    # chain
    p_chain = sub.add_parser("chain", help="Invoke a named multi-model chain.")
    p_chain.add_argument("chain_name", help="Chain name (e.g. code_review, deep_explain).")
    p_chain.add_argument("prompt", help="The user prompt.")
    p_chain.add_argument(
        "--mode",
        choices=("auto", "ask", "plan", "build"),
        default="auto",
        help="Agent mode passed to model system prompts (default: auto).",
    )
    p_chain.add_argument("--no-stream", action="store_true", help="Disable token streaming.")
    p_chain.add_argument("--json", action="store_true", help="Print full result as JSON.")
    p_chain.set_defaults(func=cmd_chain)

    # status
    p_status = sub.add_parser("status", help="Print model status as a table.")
    p_status.add_argument("--json", action="store_true", help="Print status as JSON.")
    p_status.set_defaults(func=cmd_status)

    # ingest
    p_ingest = sub.add_parser("ingest", help="Ingest a file or directory into the knowledge base.")
    p_ingest.add_argument("path", help="File or directory path to ingest.")
    p_ingest.add_argument(
        "--recursive",
        "-r",
        action="store_true",
        help="Recurse into subdirectories (directory ingest only).",
    )
    p_ingest.add_argument("--json", action="store_true", help="Print ingest summary as JSON.")
    p_ingest.set_defaults(func=cmd_ingest)

    # knowledge
    p_know = sub.add_parser(
        "knowledge",
        help="With no query, list sources. With a query, search the knowledge base.",
    )
    p_know.add_argument(
        "query",
        nargs="*",
        help="Optional search query. Omit to list ingested sources.",
    )
    p_know.add_argument("--json", action="store_true", help="Print results as JSON.")
    p_know.set_defaults(func=cmd_knowledge)

    # version
    p_version = sub.add_parser("version", help="Print version + backend info.")
    p_version.add_argument("--json", action="store_true", help="Print version info as JSON.")
    p_version.set_defaults(func=cmd_version)

    # serve
    p_serve = sub.add_parser("serve", help="Run the HTTP server.")
    p_serve.add_argument("--host", default="0.0.0.0", help="Host interface (default: 0.0.0.0).")
    p_serve.add_argument("--port", type=int, default=8000, help="Port (default: 8000).")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    _ensure_project_root_on_path()
    parser = build_parser()
    args = parser.parse_args(argv)

    _apply_quiet(getattr(args, "quiet", False))

    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except SystemExit:
        raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
