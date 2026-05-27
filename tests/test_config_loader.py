"""
Tests for ``src/config_loader.py`` — YAML configuration loading and merging.

Most tests use ``pytest.importorskip("yaml")`` so the suite still passes on
machines where PyYAML hasn't been installed. The "graceful degradation"
test explicitly exercises the no-yaml path by monkeypatching the loader's
module-level flag.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import src.config_loader as config_loader


# ─── Fixtures ───────────────────────────────────────────────────────────────
@pytest.fixture
def isolated_cwd(tmp_path, monkeypatch):
    """Run the test with CWD set to a temp dir and ``~`` pointing elsewhere.

    This stops the loader from accidentally picking up the developer's real
    ``~/.agentstack/config.yaml`` or a stray ``agentstack.yaml`` in the
    project root.
    """
    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()

    monkeypatch.chdir(cwd_dir)
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))  # Windows
    # Clear any AGENTSTACK_* env vars that may have leaked in from the
    # developer's shell so we get a clean baseline.
    for key in list(os.environ):
        if key.startswith("AGENTSTACK_"):
            monkeypatch.delenv(key, raising=False)
    # Reset the one-time "PyYAML missing" warning flag between tests.
    monkeypatch.setattr(config_loader, "_warned_no_yaml", False, raising=False)
    return {"cwd": cwd_dir, "home": home_dir}


# ─── Tests ──────────────────────────────────────────────────────────────────
def test_load_config_from_explicit_path(tmp_path, isolated_cwd):
    """``load_config(path)`` returns the parsed YAML body."""
    pytest.importorskip("yaml")
    cfg_file = tmp_path / "agentstack.config.yaml"
    cfg_file.write_text(
        "backend: ollama\n"
        "workspace: ~/workspace\n"
        "fallback:\n"
        "  enabled: false\n"
        "  max_tokens: 1024\n",
        encoding="utf-8",
    )

    data = config_loader.load_config(cfg_file)

    assert data["backend"] == "ollama"
    assert data["workspace"] == "~/workspace"
    assert data["fallback"]["enabled"] is False
    assert data["fallback"]["max_tokens"] == 1024


def test_load_config_searches_default_paths_in_cwd(isolated_cwd):
    """The loader picks up ``./agentstack.config.yaml`` from CWD."""
    pytest.importorskip("yaml")
    cwd = isolated_cwd["cwd"]
    (cwd / "agentstack.config.yaml").write_text("backend: mlx\n", encoding="utf-8")

    data = config_loader.load_config()
    assert data == {"backend": "mlx"}


def test_load_config_prefers_canonical_filename_over_short(isolated_cwd):
    """``agentstack.config.yaml`` outranks ``agentstack.yaml`` in CWD."""
    pytest.importorskip("yaml")
    cwd = isolated_cwd["cwd"]
    (cwd / "agentstack.config.yaml").write_text("backend: mlx\n", encoding="utf-8")
    (cwd / "agentstack.yaml").write_text("backend: ollama\n", encoding="utf-8")

    data = config_loader.load_config()
    assert data["backend"] == "mlx"


def test_load_config_returns_empty_when_no_file(isolated_cwd):
    """No file anywhere -> ``{}`` (never raises)."""
    # PyYAML may or may not be installed — either way, no file -> empty dict.
    data = config_loader.load_config()
    assert data == {}


def test_load_config_returns_empty_when_pyyaml_missing(monkeypatch, isolated_cwd, tmp_path):
    """``{}`` is returned and a warning is logged when PyYAML is absent."""
    cfg_file = tmp_path / "agentstack.config.yaml"
    cfg_file.write_text("backend: mlx\n", encoding="utf-8")

    # Simulate PyYAML not being installed.
    monkeypatch.setattr(config_loader, "_YAML_AVAILABLE", False, raising=False)
    monkeypatch.setattr(config_loader, "_yaml", None, raising=False)

    warnings: list[tuple[str, str]] = []

    def fake_log_event(event_type: str, message: str) -> None:
        warnings.append((event_type, message))

    monkeypatch.setattr(config_loader, "_safe_log_event", fake_log_event, raising=False)

    data = config_loader.load_config(cfg_file)
    assert data == {}
    # First call emits the warning.
    assert len(warnings) == 1
    assert warnings[0][0] == "config"
    assert "PyYAML" in warnings[0][1]

    # Subsequent calls suppress duplicate warnings.
    config_loader.load_config(cfg_file)
    assert len(warnings) == 1


def test_env_var_overrides_yaml(tmp_path, isolated_cwd, monkeypatch):
    """Env vars beat YAML values when both are set."""
    pytest.importorskip("yaml")
    cfg_file = tmp_path / "agentstack.config.yaml"
    cfg_file.write_text("backend: mlx\nworkspace: /from/yaml\n", encoding="utf-8")

    monkeypatch.setenv("AGENTSTACK_BACKEND", "ollama")
    monkeypatch.setenv("AGENTSTACK_WORKSPACE", "/from/env")

    merged = config_loader.merged_config(path=cfg_file)

    assert merged["backend"] == "ollama"
    assert merged["workspace"] == "/from/env"


def test_overrides_beat_env_and_yaml(tmp_path, isolated_cwd, monkeypatch):
    """The optional ``overrides`` dict has highest priority."""
    pytest.importorskip("yaml")
    cfg_file = tmp_path / "agentstack.config.yaml"
    cfg_file.write_text("backend: mlx\n", encoding="utf-8")
    monkeypatch.setenv("AGENTSTACK_BACKEND", "ollama")

    merged = config_loader.merged_config(path=cfg_file, overrides={"backend": "openai"})
    assert merged["backend"] == "openai"


def test_bool_coercion_for_env_string_values(isolated_cwd, monkeypatch):
    """``"true"``/``"false"``/``"1"``/``"0"`` env values coerce to bool."""
    # The fallback_enabled flat key isn't normally set via env, so we feed
    # it through ``overrides`` (which also goes through _coerce).
    merged = config_loader.merged_config(
        overrides={"fallback_enabled": "true", "fallback_max_tokens": "256"}
    )
    assert merged["fallback_enabled"] is True
    assert merged["fallback_max_tokens"] == 256

    merged2 = config_loader.merged_config(overrides={"fallback_enabled": "0"})
    assert merged2["fallback_enabled"] is False


def test_cors_origins_csv_env_var_becomes_list(isolated_cwd, monkeypatch):
    """``AGENTSTACK_CORS_ORIGINS`` accepts a comma-separated string."""
    monkeypatch.setenv(
        "AGENTSTACK_CORS_ORIGINS",
        "http://localhost:3000, https://example.com",
    )
    merged = config_loader.merged_config()
    assert merged["server_cors_origins"] == [
        "http://localhost:3000",
        "https://example.com",
    ]


def test_validate_config_flags_known_bad_inputs():
    """``validate_config`` returns specific errors for invalid fields."""
    errors = config_loader.validate_config(
        {
            "backend": "tensorflow",  # not in the allowed set
            "log_format": "xml",  # not json/text
            "fallback_max_tokens": -1,  # not positive
            "fallback_enabled": "yes",  # not actually bool
            "slots": {
                "brain": {"memory_gb": 18},  # missing model
            },
        }
    )

    # We expect one error per invalid field.
    joined = " | ".join(errors)
    assert "backend" in joined
    assert "log_format" in joined
    assert "fallback.max_tokens" in joined or "max_tokens" in joined
    assert "fallback.enabled" in joined or "fallback_enabled" in joined
    assert "brain" in joined and "model" in joined


def test_validate_config_accepts_valid_input(tmp_path):
    """A well-formed config passes with zero errors."""
    cfg = {
        "backend": "mlx",
        "workspace": str(tmp_path),
        "log_format": "json",
        "fallback_enabled": True,
        "fallback_max_tokens": 2048,
        "slots": {
            "brain": {"model": "mlx-community/GLM-4-32B-0414-4bit"},
            "coder": {"model_id": "mlx-community/Qwen3.6-35B-A3B-4bit"},
        },
    }
    assert config_loader.validate_config(cfg) == []


def test_default_search_paths_order(isolated_cwd):
    """The search order is CWD canonical -> CWD short -> ``~/.agentstack``."""
    paths = config_loader._default_search_paths()
    assert len(paths) == 3
    assert paths[0].name == "agentstack.config.yaml"
    assert paths[0].parent == Path.cwd()
    assert paths[1].name == "agentstack.yaml"
    assert paths[1].parent == Path.cwd()
    assert paths[2].name == "config.yaml"
    assert paths[2].parent.name == ".agentstack"
    assert paths[2].parent.parent == Path.home()


def test_get_convenience_accessor(tmp_path, isolated_cwd):
    """``get(key, default)`` returns merged values with a default."""
    pytest.importorskip("yaml")
    cfg = isolated_cwd["cwd"] / "agentstack.config.yaml"
    cfg.write_text("backend: openai\n", encoding="utf-8")
    assert config_loader.get("backend") == "openai"
    assert config_loader.get("nonexistent", "fallback") == "fallback"
