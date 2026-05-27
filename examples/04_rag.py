"""
04_rag.py — Retrieval-Augmented Generation with the built-in retrieval model.

AgentStack ships a retrieval model that any other model can consult. The flow:

    1. Ingest documents via `orchestrator.models["retrieval"].add_document(...)`.
    2. Query directly with `.run(query)` to see raw results, or
    3. Let the orchestrator pull context automatically during `process()`.

This example covers all three. If the `rag` extra isn't installed, the
retrieval model runs in placeholder mode — calls still succeed, they just
return canned text.

Run from the repository root:

    python examples/04_rag.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from src.orchestrator import Orchestrator
except ImportError as exc:  # pragma: no cover - defensive
    raise SystemExit(
        f"Could not import AgentStack: {exc}\n"
        "Install with: pip install -e .\n"
        'For full RAG features: pip install -e ".[rag]"'
    ) from exc


# A few short snippets that will form our miniature knowledge base. In real
# use you'd ingest README sections, design docs, runbooks, etc.
SNIPPETS = [
    (
        "AgentStack ships with a Mixture-of-Experts router that classifies "
        "every prompt into one of: code, knowledge, planning, or chat.",
        "router_overview",
    ),
    (
        "The default code model is Qwen2.5-Coder-7B when MLX is available, "
        "and falls back to a placeholder otherwise.",
        "code_model_default",
    ),
    (
        "Chains are defined in src/chains.py and accept the same `mode` "
        "parameter as `process`: auto, ask, plan, or build.",
        "chains_modes",
    ),
]


def main() -> None:
    orchestrator = Orchestrator()

    # Reach into the model registry to grab the retrieval model. Most users
    # never need to do this — `process()` consults retrieval automatically.
    retrieval = orchestrator.models.get("retrieval")
    if retrieval is None:
        raise SystemExit(
            "No retrieval model registered. Install the extra:\n" '    pip install -e ".[rag]"'
        )

    # --- 1. Ingest --------------------------------------------------------
    print("Ingesting snippets...")
    for text, source in SNIPPETS:
        retrieval.add_document(text, source=source)
    print(f"  Stored {len(SNIPPETS)} documents.\n")

    # --- 2. Direct retrieval query ---------------------------------------
    query = "What is the default code model?"
    raw = retrieval.run(query)
    print("Raw retrieval result for the query:")
    print(f"  Q: {query}")
    print(f"  A: {raw}\n")

    # --- 3. End-to-end: ask the orchestrator a question that should pull
    #        the snippets in as context for the brain model.
    print(
        "Now asking the orchestrator the same question — it should weave\n"
        "the retrieved snippets into the answer:\n"
    )
    result = orchestrator.process(query, mode="ask")
    print("-" * 72)
    print(result.get("response", "<no response>"))
    print("-" * 72)
    print(f"Model used: {result.get('model_used')}")
    print(f"Placeholder mode: {result.get('placeholder_mode', False)}")

    orchestrator.shutdown()


if __name__ == "__main__":
    main()
