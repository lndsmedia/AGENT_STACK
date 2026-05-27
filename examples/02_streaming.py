"""
02_streaming.py — Token streaming with `set_stream_callback`.

`Orchestrator.process()` returns the full response only after generation
completes. For long replies that feels sluggish. `set_stream_callback(fn)` lets
you hook into the model's token stream and render each chunk as it arrives —
the same UX trick the AgentStack TUI uses.

Run from the repository root:

    python examples/02_streaming.py
"""

import os
import sys
import time

# Make AgentStack importable without installation.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.orchestrator import Orchestrator


def main() -> None:
    orchestrator = Orchestrator()

    # --- Define a streaming callback --------------------------------------
    # The callback receives each token (or token chunk) as a string. Print
    # without a trailing newline and flush so the user sees characters appear
    # in real time. We also keep a list so we can show stats at the end.
    received_chunks: list[str] = []

    def on_token(chunk: str) -> None:
        # Some backends emit empty keep-alive chunks; skip them.
        if not chunk:
            return
        received_chunks.append(chunk)
        # `flush=True` is critical — otherwise stdout buffers until newline.
        print(chunk, end="", flush=True)

    # Register the callback. From this point forward, every `process` call
    # streams tokens through `on_token` in addition to returning the final
    # dict.
    orchestrator.set_stream_callback(on_token)

    # --- Ask a question that produces a longer response -------------------
    user_input = "Explain how a Python generator works and show a short example."
    print("Streaming response (tokens appear as they are generated):\n")
    print("-" * 72)
    start = time.perf_counter()
    result = orchestrator.process(user_input, mode="auto")
    elapsed = time.perf_counter() - start
    print("\n" + "-" * 72)

    # --- Stats ------------------------------------------------------------
    # Compare the streamed chunk count against the final response length.
    print(f"\nChunks received : {len(received_chunks)}")
    print(f"Total characters : {len(result.get('response', ''))}")
    print(f"Elapsed seconds : {elapsed:.2f}")
    print(f"Model used      : {result.get('model_used')}")
    print(f"Placeholder     : {result.get('placeholder_mode', False)}")

    # To stop streaming, pass None. Subsequent calls will only return the
    # final dict.
    orchestrator.set_stream_callback(None)

    orchestrator.shutdown()


if __name__ == "__main__":
    main()
