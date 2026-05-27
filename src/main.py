"""
Console-script entry point for AgentStack (`agentstack`).

Mirrors the behaviour of the repo-root `main.py`: pre-loads the brain and
retrieval models so the heavy MLX work is done before Textual takes the
terminal, then launches the TUI.

This module exists so the `agentstack` console script declared in pyproject.toml
(`agentstack = "src.main:main"`) has something to import.
"""

import os
import sys


def main():
    # Make sure the project root is importable when invoked as a script.
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    # Heavy imports happen inside main() so `import src.main` stays cheap
    # and side-effect-free (the CLI entry point relies on that).
    from src.orchestrator import Orchestrator

    # ─── Pre-load models while we still own the terminal ────────────
    try:
        from src.branding import NAME, VERSION

        print(f"Starting {NAME} v{VERSION}...")
    except ImportError:
        print("Starting AgentStack...")
    print("Loading models (this may take a moment)...\n")

    orchestrator = Orchestrator()

    # Pre-load the brain (default model) before Textual takes the terminal
    orchestrator._ensure_model_loaded("brain")
    brain = orchestrator.models["brain"]
    if brain.placeholder_mode:
        print(f"  ! Brain: {brain.load_error}")
    else:
        print(f"  + Brain loaded ({brain.get_memory_estimate_gb()} GB)")

    # Pre-load retrieval (lightweight, stays resident)
    orchestrator._ensure_model_loaded("retrieval")
    retrieval = orchestrator.models["retrieval"]
    if retrieval.placeholder_mode:
        print(f"  ! Retrieval: {retrieval.load_error}")
    else:
        print(f"  + Retrieval loaded ({retrieval.get_memory_estimate_gb()} GB)")

    print("\nLaunching TUI...\n")

    # ─── Launch TUI with pre-loaded orchestrator ────────────────────
    from src.tui import AIMasterApp

    app = AIMasterApp(orchestrator=orchestrator)
    app.run()


if __name__ == "__main__":
    main()
