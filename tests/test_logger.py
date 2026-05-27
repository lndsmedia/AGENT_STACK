"""
Tests for src/logger.py — structured JSONL logging.

The logger writes one JSON object per line to a per-day file under
``src.config.LOG_DIR``. The config module reads its default from the
``AGENTSTACK_LOG_DIR`` environment variable (see ``src/config_loader.py``)
but tests must never depend on that variable being set — they patch
``LOG_DIR`` directly onto the config module so a temp directory is used
regardless of the runner's environment.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.config as config
import src.logger as logger


@pytest.fixture
def tmp_log_dir(tmp_path, monkeypatch):
    """Redirect LOG_DIR to a temp directory and ensure file logging is on.

    We patch the cached ``LOG_DIR`` attribute on ``src.config`` (the logger
    reads it dynamically from there on every call). The ``AGENTSTACK_LOG_DIR``
    env var is also cleared so any background config-loader pass cannot
    re-resolve to the developer's real log dir.
    """
    log_dir = Path(tmp_path) / "logs"
    log_dir.mkdir()

    # Clear the env var so nothing else can sneak in a different path.
    monkeypatch.delenv("AGENTSTACK_LOG_DIR", raising=False)

    monkeypatch.setattr(config, "LOG_DIR", str(log_dir), raising=False)
    monkeypatch.setattr(config, "LOG_TO_FILE", True, raising=False)
    monkeypatch.setattr(config, "LOG_TO_CONSOLE", False, raising=False)
    return log_dir


def _read_jsonl(path) -> list[dict]:
    entries = []
    with open(str(path), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
    return entries


def test_log_event_writes_jsonl_file(tmp_log_dir):
    logger.log_event("startup", "AgentStack is starting", details={"version": "0.3.0"})

    files = list(tmp_log_dir.glob("system-log-*.jsonl"))
    assert len(files) == 1
    entries = _read_jsonl(files[0])
    assert len(entries) == 1
    assert entries[0]["event_type"] == "startup"
    assert entries[0]["message"] == "AgentStack is starting"
    assert entries[0]["details"]["version"] == "0.3.0"


def test_log_interaction_writes_jsonl_file(tmp_log_dir):
    logger.log_interaction(
        user_input="hello",
        task_type="general",
        model_used="GLM-4-32B-0414",
        output="hi back",
    )

    files = list(tmp_log_dir.glob("system-log-*.jsonl"))
    assert len(files) == 1
    entries = _read_jsonl(files[0])
    assert len(entries) == 1
    assert entries[0]["user_input"] == "hello"
    assert entries[0]["task_type"] == "general"
    assert entries[0]["model_used"] == "GLM-4-32B-0414"
    assert entries[0]["output"] == "hi back"
    assert entries[0]["success"] is True
    assert entries[0]["fallback_used"] is False


def test_multiple_writes_append_to_same_file(tmp_log_dir):
    logger.log_event("route", "classified as code")
    logger.log_event("dispatch", "sending to coder")
    logger.log_event("done", "response generated")

    files = list(tmp_log_dir.glob("system-log-*.jsonl"))
    assert len(files) == 1
    entries = _read_jsonl(files[0])
    assert len(entries) == 3
    assert [e["event_type"] for e in entries] == ["route", "dispatch", "done"]


def test_log_event_handles_unicode(tmp_log_dir):
    # Ensure ensure_ascii=False roundtrips non-ASCII text correctly.
    logger.log_event("note", "café — naïve façade ✓")

    files = list(tmp_log_dir.glob("system-log-*.jsonl"))
    entries = _read_jsonl(files[0])
    assert "café" in entries[0]["message"]


def test_log_dir_patch_isolates_from_real_log_dir(tmp_log_dir, tmp_path):
    """Sanity check: patching config.LOG_DIR really does redirect writes.

    Writes one event and asserts the file lives inside ``tmp_path`` (not the
    project's real ``logs/`` directory).
    """
    logger.log_event("isolation", "should land in tmp_log_dir")
    files = list(tmp_log_dir.glob("system-log-*.jsonl"))
    assert len(files) == 1
    # The created file must be a descendant of tmp_path (cross-platform check
    # using pathlib).
    assert Path(str(files[0])).is_relative_to(Path(str(tmp_path)))
