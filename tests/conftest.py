"""
Pytest fixtures shared across the AgentStack test suite.

These fixtures keep tests isolated from the developer's real home directory
and ensure heavy MLX models do not get loaded in CI (where mlx-lm is absent
and 64GB of unified memory is not available).

Cross-platform notes:
  - Path objects are used everywhere instead of string concatenation so
    tests behave the same on POSIX and Windows.
  - The workspace env var is ``AGENTSTACK_WORKSPACE`` (renamed from
    ``LOOM_WORKSPACE`` in v0.3). The fixture also patches the cached value
    on src.config and src.tools.file_tools, which both snapshot the env
    var at import time.
  - The placeholder orchestrator fixture forces every backend / network
    dependency off so a fresh CI runner with no optional deps still loads
    each model in placeholder mode cleanly.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

# Make ``import src.*`` work regardless of where pytest is invoked from.
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# ---------------------------------------------------------------------------
# Constants exposed for tests that need to assert on the env var name itself.
# ---------------------------------------------------------------------------
WORKSPACE_ENV_VAR = "AGENTSTACK_WORKSPACE"
LOG_DIR_ENV_VAR = "AGENTSTACK_LOG_DIR"


@pytest.fixture
def tmp_workspace(tmp_path, monkeypatch):
    """
    Provide an isolated workspace directory for file-tool tests.

    Sets the AGENTSTACK_WORKSPACE env var and patches every cached reference to
    FILE_WORKSPACE_ROOT so file_tools.py operates against the temp dir
    instead of the developer's home directory.

    Yields a pathlib.Path pointing at the temp workspace root. The path is
    resolved through ``pathlib.Path.resolve`` so any platform-specific symlink
    redirection (e.g. ``/var`` -> ``/private/var`` on macOS) is applied once
    here and tests can compare resolved paths without re-resolving.
    """
    workspace = pathlib.Path(tmp_path) / "agentstack-workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    workspace = workspace.resolve()

    workspace_str = str(workspace)

    # 1. The environment variable that config.py reads at import time.
    monkeypatch.setenv(WORKSPACE_ENV_VAR, workspace_str)

    # 2. config.py already cached its value at import — overwrite it.
    import src.config as config

    monkeypatch.setattr(config, "FILE_WORKSPACE_ROOT", workspace_str, raising=False)

    # 3. file_tools.py also caches the value in its own module global.
    try:
        import src.tools.file_tools as file_tools

        monkeypatch.setattr(file_tools, "WORKSPACE_ROOT", workspace_str, raising=False)
    except Exception:
        # file_tools may not be importable in some test contexts; that's fine.
        pass

    return workspace


@pytest.fixture
def placeholder_orchestrator(monkeypatch, tmp_path):
    """
    Return an Orchestrator whose models are all in placeholder_mode.

    In CI we don't have mlx-lm / mlx-vlm / sentence-transformers installed,
    so the models' load() methods already drop into placeholder mode. This
    fixture additionally redirects LOG_DIR so test runs don't litter the
    project's real logs directory with JSONL files, and disables every code
    path that could try to reach the network (Anthropic / OpenAI / Ollama).
    """
    log_dir = pathlib.Path(tmp_path) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    import src.config as config

    monkeypatch.setattr(config, "LOG_DIR", str(log_dir), raising=False)
    # Silence console logging during tests.
    monkeypatch.setattr(config, "LOG_TO_CONSOLE", False, raising=False)

    # Disable API fallback so we never try to reach the real Anthropic API.
    monkeypatch.setattr(config, "FALLBACK_ENABLED", False, raising=False)

    # orchestrator.py captured FALLBACK_ENABLED at import time.
    import src.orchestrator as orchestrator_mod

    monkeypatch.setattr(orchestrator_mod, "FALLBACK_ENABLED", False, raising=False)

    # Defensive: clear any API keys that might be set in the developer's
    # real environment so the APIFallback model lands in placeholder mode
    # without ever attempting an outbound call.
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "AGENTSTACK_BACKEND"):
        monkeypatch.delenv(var, raising=False)

    from src.orchestrator import Orchestrator

    return Orchestrator()
