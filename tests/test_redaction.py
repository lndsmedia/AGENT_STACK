"""
Tests for src/redaction.py — pre-log sanitization of sensitive data.

Covers each redaction pattern (positive + negative case), the dict walker,
the runtime toggle, the AGENTSTACK_LOG_REDACTION env var, and graceful
handling of non-string input.
"""

from __future__ import annotations

import importlib

import pytest

import src.redaction as redaction
from src.redaction import REDACTED, REDACTION_PATTERNS, redact, redact_dict


@pytest.fixture(autouse=True)
def _redaction_enabled():
    """
    Ensure each test starts with redaction enabled, regardless of what a
    previous test or the host's environment may have done. We snapshot the
    initial state and restore it on teardown.
    """
    previous = redaction.is_enabled()
    redaction.set_enabled(True)
    yield
    redaction.set_enabled(previous)


# ---------------------------------------------------------------------------
# API key patterns
# ---------------------------------------------------------------------------


def test_redacts_anthropic_api_key():
    secret = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
    text = f"my key is {secret} please hide it"
    out = redact(text)
    assert secret not in out
    assert REDACTED in out
    assert "my key is" in out  # surrounding text preserved


def test_redacts_openai_api_key():
    secret = "sk-" + "A" * 40
    out = redact(f"use {secret} for the call")
    assert secret not in out
    assert REDACTED in out


def test_openai_pattern_does_not_double_match_anthropic_key():
    # The Anthropic pattern fires first; the OpenAI pattern's lookbehind/
    # lookahead must prevent it from re-matching the residual "sk-..." tail.
    secret = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
    out = redact(secret)
    # Exactly one redaction marker, no leftover key fragment.
    assert out.count(REDACTED) == 1
    assert "A1b2" not in out


def test_redacts_aws_access_key_id():
    secret = "AKIA" + "ABCDEFGHIJKLMNOP"  # 4 + 16 chars
    out = redact(f"AWS_ACCESS_KEY_ID={secret}")
    assert secret not in out
    assert REDACTED in out


def test_does_not_redact_aws_lookalike():
    # AKIA-prefixed string that's too short — should pass through untouched.
    text = "AKIASHORT and AKIA12345 are not real keys"
    assert redact(text) == text


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------


def test_redacts_jwt():
    jwt = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
        ".eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4ifQ"
        ".SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    out = redact(f"token: {jwt}")
    assert jwt not in out
    assert REDACTED in out


def test_does_not_redact_short_dotted_string():
    # Looks structurally similar to a JWT but segments are too short.
    text = "version is 1.2.3 and module is a.b.c"
    assert redact(text) == text


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------


def test_redacts_email_address():
    out = redact("contact me at alice@example.com please")
    assert "alice@example.com" not in out
    assert REDACTED in out


def test_does_not_redact_at_symbol_alone():
    text = "decorators like @staticmethod are fine"
    assert redact(text) == text


# ---------------------------------------------------------------------------
# Home paths
# ---------------------------------------------------------------------------


def test_redacts_unix_home_username_only():
    out = redact("file at /Users/alice/secret.txt was opened")
    assert "/Users/alice/" not in out
    assert f"/Users/{REDACTED}/secret.txt" in out


def test_redacts_linux_home_username_only():
    out = redact("see /home/bob/.ssh/config for details")
    assert "/home/bob/" not in out
    assert f"/home/{REDACTED}/.ssh/config" in out


def test_redacts_windows_user_path():
    out = redact(r"file C:\Users\charlie\Documents\notes.txt deleted")
    assert "charlie" not in out
    assert REDACTED in out
    assert r"C:\Users" in out  # drive + Users segment preserved
    assert r"Documents\notes.txt" in out  # tail preserved


def test_does_not_redact_non_user_unix_path():
    text = "config at /etc/hosts and /var/log/system.log"
    assert redact(text) == text


# ---------------------------------------------------------------------------
# SSH private key block
# ---------------------------------------------------------------------------


def test_redacts_full_ssh_private_key_block():
    key_block = (
        "-----BEGIN OPENSSH PRIVATE KEY-----\n"
        "b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAAB\n"
        "AAAAMwAAAAtzc2gtZWQyNTUxOQAAACBleGFtcGxlZXhhbXBsZQ==\n"
        "-----END OPENSSH PRIVATE KEY-----"
    )
    text = f"here is the key:\n{key_block}\nplease store it"
    out = redact(text)
    assert "BEGIN OPENSSH" not in out
    assert "b3BlbnNzaC1r" not in out
    assert REDACTED in out
    assert "here is the key:" in out
    assert "please store it" in out


def test_redacts_rsa_private_key_block():
    key_block = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEpAIBAAKCAQEAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n"
        "-----END RSA PRIVATE KEY-----"
    )
    out = redact(key_block)
    assert "BEGIN RSA" not in out
    assert REDACTED in out


# ---------------------------------------------------------------------------
# Bearer token
# ---------------------------------------------------------------------------


def test_redacts_bearer_token_preserves_header_label():
    token = "abc123XYZ_token-value.with.dots"
    out = redact(f"Authorization: Bearer {token}")
    assert token not in out
    assert "Authorization: Bearer" in out
    assert REDACTED in out


# ---------------------------------------------------------------------------
# redact_dict
# ---------------------------------------------------------------------------


def test_redact_dict_walks_nested_structures():
    payload = {
        "user_input": "my email is alice@example.com",
        "metadata": {
            "key": "sk-ant-" + "Z" * 40,
            "tags": ["clean", "see /Users/dave/file"],
        },
        "count": 7,
        "ok": True,
    }
    out = redact_dict(payload)

    # Top-level string redacted.
    assert "alice@example.com" not in out["user_input"]
    assert REDACTED in out["user_input"]

    # Nested dict redacted.
    assert "sk-ant-" not in out["metadata"]["key"]
    assert REDACTED in out["metadata"]["key"]

    # List of strings inside a nested dict redacted.
    assert out["metadata"]["tags"][0] == "clean"
    assert f"/Users/{REDACTED}/file" in out["metadata"]["tags"][1]

    # Non-string scalars pass through untouched.
    assert out["count"] == 7
    assert out["ok"] is True

    # Input not mutated.
    assert payload["user_input"] == "my email is alice@example.com"


def test_redact_dict_returns_input_unchanged_for_non_dict():
    # Defensive: redact_dict shouldn't crash on bad input.
    assert redact_dict("not a dict") == "not a dict"  # type: ignore[arg-type]
    assert redact_dict(42) == 42  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Toggles
# ---------------------------------------------------------------------------


def test_set_enabled_false_makes_redaction_noop():
    secret = "sk-ant-" + "A" * 40
    redaction.set_enabled(False)
    assert redaction.is_enabled() is False
    assert redact(secret) == secret


def test_env_var_off_disables_redaction_on_import(monkeypatch):
    monkeypatch.setenv("AGENTSTACK_LOG_REDACTION", "off")
    reloaded = importlib.reload(redaction)
    try:
        assert reloaded.is_enabled() is False
        # No-op while disabled.
        secret = "sk-ant-" + "A" * 40
        assert reloaded.redact(secret) == secret
    finally:
        # Restore module state for subsequent tests.
        monkeypatch.delenv("AGENTSTACK_LOG_REDACTION", raising=False)
        importlib.reload(redaction)


# ---------------------------------------------------------------------------
# Robustness / non-redaction guarantees
# ---------------------------------------------------------------------------


def test_redact_handles_non_string_input():
    assert redact(None) is None  # type: ignore[arg-type]
    assert redact(123) == 123  # type: ignore[arg-type]
    assert redact("") == ""


def test_does_not_redact_ordinary_prose_or_code():
    samples = [
        "The quick brown fox jumps over the lazy dog.",
        "def add(a, b):\n    return a + b",
        "import os\nimport sys\nprint('hello')",
        "Version 1.0.0 released on 2026-01-15.",
    ]
    for s in samples:
        assert redact(s) == s, f"unexpectedly redacted: {s!r}"


# ---------------------------------------------------------------------------
# Pattern list exposure
# ---------------------------------------------------------------------------


def test_redaction_patterns_is_non_empty_list_of_pairs():
    assert isinstance(REDACTION_PATTERNS, list)
    assert len(REDACTION_PATTERNS) >= 8
    # Each entry must be (compiled-pattern, replacement).
    for pattern, _replacement in REDACTION_PATTERNS:
        assert hasattr(pattern, "sub"), "expected compiled re.Pattern"
