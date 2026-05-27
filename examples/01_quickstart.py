"""
01_quickstart.py — The smallest possible AgentStack script.

This example shows the absolute minimum needed to use AgentStack: construct an
Orchestrator, ask a question, print the response. Read every comment — these
five lines of real code are the foundation everything else builds on.

Run from the repository root:

    python examples/01_quickstart.py
"""

# --- Standard library imports ---------------------------------------------
# We use `os` and `sys` to make the example runnable without installing
# AgentStack via pip. The two lines below insert the repository root onto
# `sys.path` so that `from src.orchestrator import Orchestrator` resolves.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --- AgentStack import ----------------------------------------------------
# The Orchestrator is the single entry point you need for most use cases. It
# wraps the router, the model registry, the plugin hub, memory, and chains.
from src.orchestrator import Orchestrator


def main() -> None:
    # Construct the orchestrator. This loads models lazily, reads config, and
    # registers built-in plugins. No network calls happen here.
    orchestrator = Orchestrator()

    # Pose a question. `mode="auto"` lets the router decide whether this is a
    # code task, a knowledge task, or general conversation. The default is
    # already "auto" — we pass it explicitly here for clarity.
    user_input = "Write a Python function that reverses a string."
    result = orchestrator.process(user_input, mode="auto")

    # `process` returns a dict. The most useful keys are:
    #   - "task_type":    the router's classification of the input
    #   - "model_used":   which model produced the response
    #   - "response":     the actual generated text
    #   - "success":      True if generation succeeded
    #   - "confidence":   router confidence in the chosen model
    #   - "fallback_used": True if a backup model handled the request
    print("=" * 72)
    print(f"Task type   : {result.get('task_type')}")
    print(f"Model used  : {result.get('model_used')}")
    print(f"Success     : {result.get('success')}")
    print(f"Confidence  : {result.get('confidence')}")
    print("=" * 72)
    print(result.get("response", "<no response>"))
    print("=" * 72)

    # Always call shutdown when you're done — this flushes memory to disk and
    # releases any model resources.
    orchestrator.shutdown()


if __name__ == "__main__":
    main()
