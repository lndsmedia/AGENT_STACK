"""
03_chains.py — Multi-step chains with `run_chain`.

A chain is a named, predefined sequence of orchestrator steps — e.g. analyze
-> draft -> review. `Orchestrator.run_chain(chain_name, user_input, mode)`
executes that sequence and returns the aggregated result plus per-step output.

This example runs the built-in `code_review` chain with `mode="plan"` so the
orchestrator favors a planning-style system prompt for each step.

Run from the repository root:

    python examples/03_chains.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.orchestrator import Orchestrator

# The snippet we want reviewed. Keep it short — the chain will analyze it,
# suggest improvements, and produce a final summary.
SNIPPET = """
def fetch_user(user_id):
    conn = sqlite3.connect("users.db")
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = " + str(user_id))
    return cur.fetchone()
"""


def main() -> None:
    orchestrator = Orchestrator()

    # `get_available_chains()` returns the registry so you can discover what's
    # installed without reading source. We print it for transparency.
    available = orchestrator.get_available_chains()
    print("Available chains:")
    for name, meta in available.items():
        # `meta` may be a dict with a "description" field or just a string.
        desc = meta.get("description") if isinstance(meta, dict) else str(meta)
        print(f"  - {name}: {desc}")
    print()

    if "code_review" not in available:
        print("[!] The 'code_review' chain is not registered in this build.")
        print("    The example will still call it — chains may be loaded on")
        print("    demand. If you see an error below, check your chain config.")
        print()

    # Run the chain. `mode="plan"` injects a planning-oriented system prompt
    # into each step so the model thinks step-by-step rather than jumping to
    # code.
    user_input = f"Please review this code:\n{SNIPPET}"
    result = orchestrator.run_chain("code_review", user_input, mode="plan")

    # The result shape mirrors `process()` but adds a "steps" key with the
    # per-step output. If a build doesn't surface intermediate steps, this
    # falls back to printing only the final response.
    print("=" * 72)
    print(f"Chain success : {result.get('success')}")
    print(f"Model(s) used : {result.get('model_used')}")
    print("=" * 72)

    steps = result.get("steps") or []
    for i, step in enumerate(steps, start=1):
        print(f"\n--- Step {i}: {step.get('name', '(unnamed)')} ---")
        print(step.get("response", step.get("output", "<no output>")))

    print("\n=== Final response ===")
    print(result.get("response", "<no response>"))

    orchestrator.shutdown()


if __name__ == "__main__":
    main()
