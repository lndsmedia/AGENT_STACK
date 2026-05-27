"""
Shared Conversation Context for the Local Agentic AI System.

This module provides a unified memory that ALL models share.
When the coder builds something, the brain knows about it.
When the brain analyzes a task, the coder can see the analysis.

Features:
- Shared conversation history across all models
- Per-model action logs (what each model did)
- Image path tracking for vision tasks
- Context summarization for prompt injection
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ContextEntry:
    """A single entry in the shared context."""

    timestamp: str
    role: str  # "user", "assistant", "system"
    model_key: str  # "brain", "coder", "vision", "retrieval", or "user"
    model_name: str  # Human-readable model name
    content: str  # The actual text
    task_type: str = ""  # What type of task this was
    actions: list[Any] = field(default_factory=list)  # Tool actions taken (for coder)
    image_path: str = ""  # Image path if vision task


class SharedContext:
    """
    Shared memory across all models.

    This replaces the isolated conversation histories that each model
    maintained separately. Now every model can see what happened before,
    regardless of which model handled it.
    """

    entries: list[ContextEntry]
    max_entries: int
    _pending_image: str | None

    def __init__(self, max_entries: int = 50) -> None:
        self.entries = []
        self.max_entries = max_entries
        self._pending_image = None  # Image path for next vision request

    def add(
        self,
        role: str,
        content: str,
        model_key: str = "user",
        model_name: str = "User",
        task_type: str = "",
        actions: list[Any] | None = None,
        image_path: str = "",
    ) -> None:
        """Add an entry to the shared context."""
        entry = ContextEntry(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            role=role,
            model_key=model_key,
            model_name=model_name,
            content=content[:2000],  # Truncate very long outputs
            task_type=task_type,
            actions=actions or [],
            image_path=image_path,
        )
        self.entries.append(entry)

        # Trim to max
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries :]

    def set_pending_image(self, path: str) -> None:
        """Set an image path to be used by the next vision request."""
        self._pending_image = path

    def consume_pending_image(self) -> str | None:
        """Get and clear the pending image path."""
        path = self._pending_image
        self._pending_image = None
        return path

    def get_summary(self, last_n: int = 5) -> str:
        """
        Get a text summary of recent context for injection into prompts.
        Useful for models that don't use chat templates.
        """
        if not self.entries:
            return ""

        recent = self.entries[-last_n:]
        parts = ["Recent conversation:"]

        for entry in recent:
            if entry.role == "user":
                parts.append(f"  User: {entry.content[:200]}")
            elif entry.role == "assistant":
                label = entry.model_name
                parts.append(f"  {label}: {entry.content[:200]}")
                if entry.actions:
                    for a in entry.actions[:3]:
                        parts.append(f"    → {a}")

        return "\n".join(parts)

    def get_last_response(self) -> ContextEntry | None:
        """Get the last assistant response."""
        for entry in reversed(self.entries):
            if entry.role == "assistant":
                return entry
        return None

    def get_last_model_key(self) -> str | None:
        """Get the model key that handled the last request."""
        last = self.get_last_response()
        return last.model_key if last else None

    def clear(self) -> None:
        """Clear all context."""
        self.entries.clear()
        self._pending_image = None
