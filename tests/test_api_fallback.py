"""
Tests for src/models/api_fallback.py — provider dispatch.

We never hit a real upstream here: tests run with no API keys and confirm
the fallback drops cleanly into placeholder mode for whichever provider
is configured. The provider-specific code paths are exercised by patching
the ``FALLBACK_PROVIDER`` module global before instantiating the model.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def _no_api_keys(monkeypatch):
    """Clear every API-key env var that the fallback might read."""
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.delenv(var, raising=False)


def _make_fallback(monkeypatch, provider: str):
    """Instantiate APIFallback with the requested provider."""
    import src.models.api_fallback as api_fallback_mod

    monkeypatch.setattr(api_fallback_mod, "FALLBACK_PROVIDER", provider, raising=False)
    return api_fallback_mod.APIFallback()


def test_anthropic_provider_without_key_lands_in_placeholder(_no_api_keys, monkeypatch):
    fb = _make_fallback(monkeypatch, "anthropic")
    fb.load()
    assert fb.placeholder_mode is True
    assert "ANTHROPIC_API_KEY" in (fb.load_error or "")


def test_openai_provider_without_key_lands_in_placeholder(_no_api_keys, monkeypatch):
    fb = _make_fallback(monkeypatch, "openai")
    fb.load()
    assert fb.placeholder_mode is True
    assert "OPENAI_API_KEY" in (fb.load_error or "")


def test_openai_provider_placeholder_hint_mentions_base_url(_no_api_keys, monkeypatch):
    """The placeholder hint should tell the user about OPENAI_BASE_URL so they
    know how to point the fallback at non-OpenAI providers (Groq, Together, ...)."""
    fb = _make_fallback(monkeypatch, "openai")
    fb.load()
    msg = fb._placeholder_response("hi")
    assert "OPENAI_API_KEY" in msg
    assert "OPENAI_BASE_URL" in msg


def test_anthropic_provider_placeholder_hint_targets_anthropic_key(_no_api_keys, monkeypatch):
    fb = _make_fallback(monkeypatch, "anthropic")
    fb.load()
    msg = fb._placeholder_response("hi")
    assert "ANTHROPIC_API_KEY" in msg


def test_provider_label_appears_in_model_name(monkeypatch):
    """`name` is shown in the TUI / logs, so the provider should be visible."""
    fb_a = _make_fallback(monkeypatch, "anthropic")
    fb_o = _make_fallback(monkeypatch, "openai")
    assert "Anthropic" in fb_a.name
    assert "OpenAI" in fb_o.name
