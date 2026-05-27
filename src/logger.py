"""
Logging system for the Local Agentic AI System.

Logs every interaction as structured JSON for:
- debugging
- training data generation
- routing optimization
- system improvement

Logs are stored in the /logs directory as JSONL (one JSON object per line).
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any

import src.config as _config


def _ensure_log_dir() -> None:
    """Create log directory if it doesn't exist."""
    os.makedirs(_config.LOG_DIR, exist_ok=True)


def _get_log_filepath() -> str:
    """Return the log file path for today's date."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return os.path.join(_config.LOG_DIR, f"system-log-{today}.jsonl")


def log_interaction(
    user_input: str,
    task_type: str,
    model_used: str,
    output: str,
    retrieved_context: str = "",
    fallback_used: bool = False,
    success: bool = True,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Log a complete interaction to the system log.

    Parameters:
        user_input:       The original user input
        task_type:        Classified task type (general, code, vision, retrieval, fallback)
        model_used:       Which model handled the task
        output:           The generated response
        retrieved_context: Any context retrieved from RAG (if applicable)
        fallback_used:    Whether an API fallback was used
        success:          Whether the interaction completed successfully
        metadata:         Any additional data to store
    """
    entry: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "epoch": time.time(),
        "user_input": user_input,
        "task_type": task_type,
        "model_used": model_used,
        "output": output,
        "retrieved_context": retrieved_context,
        "fallback_used": fallback_used,
        "success": success,
        "metadata": metadata or {},
    }

    if _config.LOG_TO_CONSOLE:
        print(f"[LOG] task={task_type} model={model_used} success={success}")

    if _config.LOG_TO_FILE:
        _ensure_log_dir()
        filepath = _get_log_filepath()
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry


def log_event(
    event_type: str, message: str, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    Log a system event (startup, shutdown, error, etc.).

    Parameters:
        event_type: Category of event (e.g., "startup", "error", "route")
        message:    Human-readable description
        details:    Optional extra data
    """
    entry: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "message": message,
        "details": details or {},
    }

    if _config.LOG_TO_CONSOLE:
        print(f"[{event_type.upper()}] {message}")

    if _config.LOG_TO_FILE:
        _ensure_log_dir()
        filepath = _get_log_filepath()
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry
