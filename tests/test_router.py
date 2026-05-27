"""
Tests for src/router.py — task classification, follow-up detection,
and model key mapping.

The router classifies user input into one of: general, code, vision, retrieval.
It uses weighted keyword scoring + regex intent patterns and flags ambiguous
cases so the orchestrator can ask the brain to break the tie.
"""

from __future__ import annotations

import pytest

from src.router import (
    classify_task,
    get_model_key_for_task,
    is_followup,
)

# ─── Code routing ────────────────────────────────────────────────────────────


class TestClassifyCode:
    def test_python_function_routes_to_code(self):
        result = classify_task("write a python function to parse JSON")
        assert result["task_type"] == "code"
        assert 0.0 <= result["confidence"] <= 1.0

    def test_debug_keyword_routes_to_code(self):
        result = classify_task("can you debug this script for me?")
        assert result["task_type"] == "code"

    def test_refactor_routes_to_code(self):
        result = classify_task("refactor this class to use async/await")
        assert result["task_type"] == "code"

    def test_fix_bug_pattern_routes_to_code(self):
        result = classify_task("please fix the bug in my code")
        assert result["task_type"] == "code"


# ─── Vision routing ──────────────────────────────────────────────────────────


class TestClassifyVision:
    def test_describe_image_routes_to_vision(self):
        result = classify_task("describe this image please")
        assert result["task_type"] == "vision"

    def test_screenshot_keyword_routes_to_vision(self):
        result = classify_task("analyze this screenshot and tell me what's wrong")
        assert result["task_type"] == "vision"

    def test_image_path_routes_to_vision_with_high_confidence(self):
        result = classify_task("what is in /Users/me/Desktop/screenshot.png ?")
        assert result["task_type"] == "vision"
        assert result["confidence"] == pytest.approx(0.95)
        assert result["ambiguous"] is False
        assert "Image file path detected" in result["reason"]

    def test_image_path_alone_routes_to_vision(self):
        result = classify_task("/tmp/photo.jpg")
        assert result["task_type"] == "vision"
        assert result["confidence"] == pytest.approx(0.95)


# ─── Retrieval routing ───────────────────────────────────────────────────────


class TestClassifyRetrieval:
    def test_remember_routes_to_retrieval(self):
        result = classify_task("remember what I told you about the project last week")
        assert result["task_type"] == "retrieval"

    def test_search_my_notes_routes_to_retrieval(self):
        result = classify_task("search my notes for the meeting summary")
        assert result["task_type"] == "retrieval"


# ─── Ambiguity ───────────────────────────────────────────────────────────────


class TestClassifyAmbiguous:
    def test_ambiguous_flag_is_a_bool(self):
        # Whatever the classification, the ambiguous flag is always boolean.
        result = classify_task("look at this image of code that has a bug")
        assert isinstance(result["ambiguous"], bool)
        assert "scores" in result
        # Mixed-signal inputs touch multiple categories.
        scores = result["scores"]
        assert scores.get("code", 0) > 0
        assert scores.get("vision", 0) > 0

    def test_ambiguity_consistent_with_score_gap(self):
        # When ambiguous=True, the top two scores should be reasonably close.
        # When ambiguous=False with strong signal, the top score dominates.
        result = classify_task(
            "write a python function to parse JSON with unittest tests using pytest"
        )
        assert result["task_type"] == "code"
        # Strong code signal, very weak (or zero) vision/retrieval.
        assert result["ambiguous"] is False


# ─── Follow-up detection ─────────────────────────────────────────────────────


class TestIsFollowup:
    @pytest.mark.parametrize(
        "phrase",
        [
            "yes",
            "ok",
            "okay",
            "go ahead",
            "do it",
            "continue",
            "do that",
            "sounds good",
            "yep",
        ],
    )
    def test_known_followup_phrases(self, phrase):
        assert is_followup(phrase) is True

    def test_followup_with_trailing_punctuation(self):
        assert is_followup("Yes!") is True
        assert is_followup("ok.") is True

    def test_short_input_is_followup(self):
        # Anything under 4 chars is treated as a follow-up.
        assert is_followup("hi") is True

    def test_long_unrelated_input_is_not_followup(self):
        assert is_followup("write me a python script to crawl a website") is False


# ─── Model key mapping ───────────────────────────────────────────────────────


class TestGetModelKeyForTask:
    @pytest.mark.parametrize(
        "task_type,expected",
        [
            ("general", "brain"),
            ("code", "coder"),
            ("vision", "vision"),
            ("retrieval", "retrieval"),
        ],
    )
    def test_known_task_types_map_correctly(self, task_type, expected):
        assert get_model_key_for_task(task_type) == expected

    def test_unknown_task_type_falls_back_to_brain(self):
        assert get_model_key_for_task("nonexistent") == "brain"
        assert get_model_key_for_task("") == "brain"
