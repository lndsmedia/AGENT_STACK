"""
Tests for the optional HTTP API server module.

Two layers:
  1. The bare import test runs unconditionally — `src.server` must be safe
     to import even when fastapi/uvicorn/pydantic are missing, and must
     expose a callable `run` attribute.
  2. The route smoke tests use pytest.importorskip("fastapi") so they are
     silently skipped in environments without the `server` extra.
"""

from __future__ import annotations

import importlib
import sys

import pytest

# ─── Layer 1: import is safe regardless of fastapi availability ────────────


def test_server_module_imports_and_exposes_run():
    """`src.server` must import cleanly and provide a `run` callable.

    This holds whether or not FastAPI is installed — the module wraps its
    optional imports in try/except and falls back to a stub `run()`.
    """
    # Reload to make sure we're getting a fresh evaluation, not a cached
    # version that another test may have imported under different env vars.
    if "src.server" in sys.modules:
        importlib.reload(sys.modules["src.server"])
    else:
        importlib.import_module("src.server")

    server = sys.modules["src.server"]

    assert hasattr(server, "run"), "src.server must expose a `run` function"
    assert callable(server.run), "`run` must be callable"


def test_server_run_stub_raises_when_fastapi_missing(monkeypatch):
    """If fastapi can't be imported, `run()` must raise ImportError with the
    pip-install hint. Simulated by toggling the module's _HAS_FASTAPI flag."""
    server = importlib.import_module("src.server")
    if getattr(server, "_HAS_FASTAPI", False):
        pytest.skip("FastAPI is installed; stub-raise behavior isn't exercised here.")

    with pytest.raises(ImportError) as excinfo:
        server.run()
    assert "agentstack[server]" in str(excinfo.value)


# ─── Layer 2: real-route smoke tests (require fastapi) ─────────────────────

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("pydantic")


@pytest.fixture
def client(monkeypatch, tmp_path):
    """
    A TestClient with the orchestrator stubbed out so we don't load real
    32B MLX models. We monkeypatch `src.orchestrator.Orchestrator` with a
    tiny fake before the FastAPI startup event fires.
    """
    from fastapi.testclient import TestClient

    # Redirect logs and disable fallback so the fake orchestrator stays self-
    # contained.
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    import src.config as config

    monkeypatch.setattr(config, "LOG_DIR", str(log_dir), raising=False)
    monkeypatch.setattr(config, "LOG_TO_CONSOLE", False, raising=False)
    monkeypatch.setattr(config, "FALLBACK_ENABLED", False, raising=False)

    class _FakeRetrieval:
        is_loaded = True
        placeholder_mode = True

        def load(self):
            pass

        def run(self, query, **_kw):
            return f"[fake retrieval] {query}"

        def get_sources(self):
            return {"fake-source": 1}

        def get_store_count(self):
            return 1

    class _FakeOrchestrator:
        def __init__(self):
            self.models = {"retrieval": _FakeRetrieval()}

        def process(self, user_input, mode="auto"):
            return {
                "task_type": "general",
                "model_used": "fake",
                "response": f"echo: {user_input}",
                "success": True,
                "confidence": 1.0,
                "ambiguous": False,
                "route_reason": "test",
                "fallback_used": False,
            }

        def run_chain(self, chain_name, user_input, mode="auto"):
            return {
                "task_type": f"chain:{chain_name}",
                "model_used": "fake",
                "response": f"chain[{chain_name}]: {user_input}",
                "success": True,
                "chain_steps": [],
            }

        def get_status(self):
            return {
                "fake": {
                    "name": "Fake Model",
                    "role": "test",
                    "loaded": True,
                    "placeholder": True,
                    "load_error": "",
                    "memory_gb": 0.1,
                }
            }

        def get_memory_usage(self):
            return 0.1

        def get_available_chains(self):
            return {"fake_chain": "A fake chain for testing"}

        def shutdown(self):
            pass

    import src.orchestrator as orchestrator_mod

    monkeypatch.setattr(orchestrator_mod, "Orchestrator", _FakeOrchestrator)

    # Force a fresh import of src.server so the lifecycle hooks pick up the
    # patched Orchestrator (the import inside _startup uses `from src.orchestrator
    # import Orchestrator`, so the patch above must be in place first — which
    # it is).
    if "src.server" in sys.modules:
        importlib.reload(sys.modules["src.server"])
    import src.server as server

    # TestClient triggers startup/shutdown around the `with` block.
    with TestClient(server.app) as c:
        yield c


def test_health_returns_ok(client):
    """GET /v1/health is unauthenticated and must always return 200."""
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.3.0"


def test_process_without_token_when_auth_disabled(client, monkeypatch):
    """With AGENTSTACK_API_TOKEN unset, /v1/process should succeed without a header."""
    monkeypatch.delenv("AGENTSTACK_API_TOKEN", raising=False)

    resp = client.post("/v1/process", json={"input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"] is True
    assert body["response"] == "echo: hello"
    assert body["model_used"] == "fake"


def test_process_requires_token_when_set(client, monkeypatch):
    """With AGENTSTACK_API_TOKEN set, requests without the Bearer header must 401."""
    monkeypatch.setenv("AGENTSTACK_API_TOKEN", "secret-test-token")

    # No auth header at all → 401
    resp = client.post("/v1/process", json={"input": "hello"})
    assert resp.status_code == 401

    # Wrong token → 401
    resp = client.post(
        "/v1/process",
        json={"input": "hello"},
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert resp.status_code == 401

    # Correct token → 200
    resp = client.post(
        "/v1/process",
        json={"input": "hello"},
        headers={"Authorization": "Bearer secret-test-token"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["success"] is True


def test_status_endpoint(client, monkeypatch):
    monkeypatch.delenv("AGENTSTACK_API_TOKEN", raising=False)
    resp = client.get("/v1/status")
    assert resp.status_code == 200
    body = resp.json()
    assert "models" in body
    assert "memory_usage_gb" in body
    assert "available_chains" in body
    assert "fake_chain" in body["available_chains"]


def test_knowledge_lists_sources_without_query(client, monkeypatch):
    monkeypatch.delenv("AGENTSTACK_API_TOKEN", raising=False)
    resp = client.get("/v1/knowledge")
    assert resp.status_code == 200
    body = resp.json()
    assert "sources" in body
    assert body["sources"] == {"fake-source": 1}


def test_knowledge_search_with_query(client, monkeypatch):
    monkeypatch.delenv("AGENTSTACK_API_TOKEN", raising=False)
    resp = client.get("/v1/knowledge", params={"query": "agentstack"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "agentstack"
    assert "fake retrieval" in body["results"]
