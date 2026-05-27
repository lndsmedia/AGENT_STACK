"""
Tests for src/context.py — the SharedContext memory used across all models.

SharedContext tracks conversation history, pending image paths for vision
calls, and provides a summary view for prompt injection.
"""

from __future__ import annotations

from src.context import ContextEntry, SharedContext


class TestSharedContextAdd:
    def test_add_creates_entry_with_expected_fields(self):
        ctx = SharedContext()
        ctx.add(role="user", content="hello there")

        assert len(ctx.entries) == 1
        entry = ctx.entries[0]
        assert isinstance(entry, ContextEntry)
        assert entry.role == "user"
        assert entry.content == "hello there"
        # Default model_key/model_name for a user entry.
        assert entry.model_key == "user"
        assert entry.model_name == "User"

    def test_add_truncates_long_content_to_2000_chars(self):
        ctx = SharedContext()
        ctx.add(role="assistant", content="x" * 5000)
        assert len(ctx.entries[0].content) == 2000

    def test_add_trims_to_max_entries(self):
        ctx = SharedContext(max_entries=3)
        for i in range(10):
            ctx.add(role="user", content=f"msg {i}")
        assert len(ctx.entries) == 3
        # The most recent three should be retained.
        assert ctx.entries[0].content == "msg 7"
        assert ctx.entries[-1].content == "msg 9"


class TestPendingImage:
    def test_set_and_consume_pending_image(self):
        ctx = SharedContext()
        ctx.set_pending_image("/tmp/photo.png")

        # Consume returns the path AND clears it.
        assert ctx.consume_pending_image() == "/tmp/photo.png"
        # Second consume returns None.
        assert ctx.consume_pending_image() is None

    def test_consume_empty_returns_none(self):
        ctx = SharedContext()
        assert ctx.consume_pending_image() is None


class TestGetSummary:
    def test_empty_context_returns_empty_string(self):
        ctx = SharedContext()
        assert ctx.get_summary() == ""

    def test_summary_includes_recent_entries(self):
        ctx = SharedContext()
        for i in range(8):
            ctx.add(role="user", content=f"question {i}")
            ctx.add(
                role="assistant",
                content=f"answer {i}",
                model_key="brain",
                model_name="Brain",
            )

        summary = ctx.get_summary(last_n=4)
        # The most recent entries (answer 7) should be present.
        assert "answer 7" in summary or "question 7" in summary
        # Older entries (answer 0) should NOT be in a small window.
        assert "answer 0" not in summary
        assert summary.startswith("Recent conversation:")


class TestGetLastModelKey:
    def test_returns_none_when_empty(self):
        ctx = SharedContext()
        assert ctx.get_last_model_key() is None

    def test_returns_model_key_after_assistant_entry(self):
        ctx = SharedContext()
        ctx.add(role="user", content="write code")
        ctx.add(
            role="assistant",
            content="here is some code",
            model_key="coder",
            model_name="Coder",
        )
        assert ctx.get_last_model_key() == "coder"

    def test_returns_most_recent_assistant_not_user(self):
        ctx = SharedContext()
        ctx.add(role="assistant", content="reply 1", model_key="brain", model_name="Brain")
        ctx.add(role="user", content="another question")
        # Last assistant is still the brain entry — last user shouldn't override.
        assert ctx.get_last_model_key() == "brain"
