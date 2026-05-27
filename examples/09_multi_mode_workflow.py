"""
09_multi_mode_workflow.py — Compare the four agent modes.

AgentStack supports four modes that change which system prompt the
orchestrator injects:

    - auto  : let the router pick the most appropriate prompt
    - ask   : Q&A style, concise factual responses
    - plan  : step-by-step planning before any action
    - build : action-oriented, prefers tool calls and code edits

This script sends the same user prompt in each mode and prints the
differences. Useful for understanding how mode affects behavior.

Run from the repository root:

    python examples/09_multi_mode_workflow.py
"""

import os
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.orchestrator import Orchestrator

# A prompt that's deliberately open-ended so the mode actually changes the
# shape of the answer. Try changing this and re-running.
PROMPT = "I want to add a JSON export feature to my CLI tool. " "What should I do?"

MODES = ("auto", "ask", "plan", "build")


def main() -> None:
    orchestrator = Orchestrator()

    results: dict[str, dict] = {}
    for mode in MODES:
        print(f"\n{'=' * 72}")
        print(f"MODE: {mode}")
        print("=" * 72)
        # The same `process` call, only `mode` changes. Internally this
        # selects a different system prompt and may steer the router toward
        # different models (e.g. `plan` favors the brain model over the code
        # model).
        result = orchestrator.process(PROMPT, mode=mode)
        results[mode] = result

        print(f"Task type   : {result.get('task_type')}")
        print(f"Model used  : {result.get('model_used')}")
        print(f"Confidence  : {result.get('confidence')}")
        print(f"Placeholder : {result.get('placeholder_mode', False)}")
        print("-" * 72)
        # Wrap long responses so the terminal output stays readable.
        response = result.get("response", "<no response>")
        print(textwrap.fill(response, width=72))

    # Side-by-side length comparison gives a quick sense of how verbose each
    # mode is on the same input.
    print("\n" + "=" * 72)
    print("Summary (response length in characters):")
    print("=" * 72)
    for mode, result in results.items():
        n = len(result.get("response", ""))
        bar = "#" * (n // 20)
        print(f"  {mode:<6} {n:>6}  {bar}")

    orchestrator.shutdown()


if __name__ == "__main__":
    main()
