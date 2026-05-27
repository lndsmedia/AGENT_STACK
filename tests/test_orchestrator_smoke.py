"""
Smoke tests for src/orchestrator.py.

CI doesn't have mlx-lm / mlx-vlm / sentence-transformers installed, so each
model's load() falls into placeholder mode. We exercise the routing and
dispatch pipeline end-to-end with placeholder responses.

These tests must succeed on a fresh CI runner with **zero** optional deps —
the ``placeholder_orchestrator`` fixture (see ``conftest.py``) clears every
backend env var and disables API fallback so the Orchestrator constructor
cannot reach out to the network during ``__init__``.
"""

from __future__ import annotations

EXPECTED_STATUS_KEYS = {"brain", "coder", "vision", "retrieval", "fallback"}
EXPECTED_CHAIN_NAMES = {"code_review", "vision_then_code", "deep_explain"}


def test_orchestrator_get_status_has_expected_model_keys(placeholder_orchestrator):
    status = placeholder_orchestrator.get_status()
    assert isinstance(status, dict)
    assert EXPECTED_STATUS_KEYS.issubset(status.keys())

    # Each per-model entry should expose the documented fields.
    expected_fields = {"name", "role", "loaded", "placeholder", "memory_gb"}
    for key in EXPECTED_STATUS_KEYS:
        assert expected_fields.issubset(
            status[key].keys()
        ), f"Status for '{key}' missing fields: {expected_fields - status[key].keys()}"


def test_orchestrator_get_available_chains_lists_known_chains(placeholder_orchestrator):
    chains = placeholder_orchestrator.get_available_chains()
    assert isinstance(chains, dict)
    assert EXPECTED_CHAIN_NAMES.issubset(chains.keys())
    # Each chain should carry a non-empty description string.
    for name in EXPECTED_CHAIN_NAMES:
        assert isinstance(chains[name], str)
        assert chains[name]


def test_orchestrator_process_returns_expected_keys(placeholder_orchestrator):
    # process() routes through classify_task -> _dispatch_single -> model.run().
    # In placeholder mode the model returns a marker string; the pipeline
    # should still return a well-formed result dict.
    result = placeholder_orchestrator.process("write a python function")

    assert isinstance(result, dict)
    for key in ("task_type", "model_used", "response", "success"):
        assert key in result, f"Missing key '{key}' in process() result"

    # The response should be a non-empty string from the placeholder path.
    assert isinstance(result["response"], str)
    assert result["response"]

    # Coding-flavoured input should be routed to the coder.
    # (Placeholder responses still flow through the chosen model.)
    assert result["task_type"] in ("code", "general")


def test_orchestrator_constructs_without_optional_deps(placeholder_orchestrator):
    """The fixture itself proves construction succeeds without optional deps.

    The orchestrator should have all five models instantiated; each must be
    addressable but is allowed to be unloaded (``is_loaded`` False) since the
    fixture only constructs — it does not eagerly load.
    """
    for key in EXPECTED_STATUS_KEYS:
        assert key in placeholder_orchestrator.models, f"Missing model: {key}"
    # get_memory_usage must work without any model loaded.
    assert placeholder_orchestrator.get_memory_usage() >= 0.0
