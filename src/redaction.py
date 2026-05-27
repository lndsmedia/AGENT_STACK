"""
Log redaction for AgentStack.

The logger writes user input, retrieved context, and model output verbatim to
JSONL files on disk. If a user pastes an API key, an absolute home path, or
PII into a prompt, that data ends up persisted in plain text. This module
provides a conservative, regex-based redaction pass that the logger can apply
before writing each entry.

Design goals:
- Conservative: over-redaction is acceptable, under-redaction is not.
- Stdlib only (re, os, typing) — no new runtime dependencies.
- Import-safe: no I/O at import time beyond reading one env var.
- Toggleable at runtime via set_enabled(), and at process start via
  AGENTSTACK_LOG_REDACTION=off.

Patterns covered:
- Anthropic API keys (sk-ant-...)
- OpenAI API keys (sk-...)
- AWS access key IDs (AKIA...)
- JWTs (header.payload.signature, URL-safe base64)
- Email addresses
- Absolute Unix home paths (/Users/<name>/, /home/<name>/) — redacts the
  username component only, keeping the rest of the path so log readers can
  still tell which subtree the file came from.
- Windows user paths (C:\\Users\\<name>\\) similarly.
- SSH private key blocks (the entire armored block).
- Bearer tokens in Authorization headers.
"""

from __future__ import annotations

import os
import re
from re import Pattern
from typing import Any

REDACTED = "[REDACTED]"

# Env var read at module import. Subsequent changes to the environment do not
# affect _enabled; callers should use set_enabled() instead.
_ENV_FLAG = "AGENTSTACK_LOG_REDACTION"


def _env_says_off() -> bool:
    value = os.environ.get(_ENV_FLAG, "").strip().lower()
    return value == "off"


_enabled: bool = not _env_says_off()


def is_enabled() -> bool:
    """Return whether redaction is currently active."""
    return _enabled


def set_enabled(enabled: bool) -> None:
    """Turn redaction on or off at runtime. Affects subsequent redact() calls."""
    global _enabled
    _enabled = bool(enabled)


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------
#
# Each entry is (compiled_pattern, replacement). The replacement may be either
# a literal string or a backreference template (e.g. r"/Users/[REDACTED]/")
# that preserves surrounding context. Patterns are applied in order; earlier
# patterns get first crack at the text, which matters for the OpenAI-key
# pattern (it deliberately excludes the sk-ant- prefix already consumed by
# the Anthropic pattern).

# SSH private key armored block. Matched first so we don't accidentally
# pick out emails or base64 chunks inside it.
_SSH_KEY_RE = re.compile(
    r"-----BEGIN (?:OPENSSH|RSA) PRIVATE KEY-----"
    r"[\s\S]*?"
    r"-----END (?:OPENSSH|RSA) PRIVATE KEY-----",
    re.MULTILINE,
)

# Bearer token in an Authorization header. Captures the token itself; the
# header label is preserved so log readers can still see that auth was set.
_BEARER_RE = re.compile(
    r"(Authorization:\s*Bearer\s+)[A-Za-z0-9._\-+/=]+",
    re.IGNORECASE,
)

# Anthropic API keys. Must come before the generic OpenAI sk- pattern so
# its prefix is consumed first.
_ANTHROPIC_KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{32,}")

# OpenAI-style keys. Negative lookbehind excludes the sk-ant- prefix and a
# negative lookahead avoids re-matching "ant-..." literals.
_OPENAI_KEY_RE = re.compile(r"(?<!ant-)sk-(?!ant-)[A-Za-z0-9]{20,}")

# AWS access key IDs.
_AWS_KEY_RE = re.compile(r"\bAKIA[0-9A-Z]{16}\b")

# JWT — three URL-safe-base64 segments joined by dots. Each segment must be
# at least 10 characters to avoid false-positives on things like "a.b.c" or
# semantic version strings. Word boundaries (\b on the outside) prevent the
# pattern from grabbing trailing punctuation.
_JWT_RE = re.compile(r"\b[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")

# Email addresses. Conservative pattern; matches the common shapes without
# trying to be RFC 5322 compliant.
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Unix home paths: /Users/<name>/ and /home/<name>/ . The username segment
# is captured so it can be replaced while preserving the rest of the path.
_UNIX_HOME_RE = re.compile(r"(/(?:Users|home)/)([^/\s\\:\"']+)(/)")

# Windows user paths: C:\Users\<name>\ . Drive letter is preserved; only the
# username segment is redacted. We accept both literal backslash and forward
# slash to be robust to messages that have already been path-normalized.
_WINDOWS_HOME_RE = re.compile(r"([A-Za-z]:[\\/]Users[\\/])([^\\/\s:\"'<>|]+)([\\/])")


def _sub_unix_home(match: re.Match[str]) -> str:
    return f"{match.group(1)}{REDACTED}{match.group(3)}"


def _sub_windows_home(match: re.Match[str]) -> str:
    return f"{match.group(1)}{REDACTED}{match.group(3)}"


def _sub_bearer(match: re.Match[str]) -> str:
    return f"{match.group(1)}{REDACTED}"


# Public, exported list. Order matters — see notes above.
REDACTION_PATTERNS: list[tuple[Pattern[str], Any]] = [
    (_SSH_KEY_RE, REDACTED),
    (_BEARER_RE, _sub_bearer),
    (_ANTHROPIC_KEY_RE, REDACTED),
    (_OPENAI_KEY_RE, REDACTED),
    (_AWS_KEY_RE, REDACTED),
    (_JWT_RE, REDACTED),
    (_EMAIL_RE, REDACTED),
    (_UNIX_HOME_RE, _sub_unix_home),
    (_WINDOWS_HOME_RE, _sub_windows_home),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def redact(text: str) -> str:
    """
    Return text with sensitive substrings replaced by [REDACTED].

    Non-string and falsy inputs are returned unchanged so callers can pass
    log fields blindly without type-checking each one.
    """
    if not _enabled:
        return text
    if not isinstance(text, str) or not text:
        return text

    result = text
    for pattern, replacement in REDACTION_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def redact_dict(d: dict, *, deep: bool = True) -> dict:
    """
    Return a new dict with every string value redacted.

    When deep=True (the default), nested dicts and lists/tuples are walked
    recursively. Non-container, non-string values pass through unchanged.
    The input dict is never mutated.
    """
    if not isinstance(d, dict):
        return d

    return {k: _redact_value(v, deep=deep) for k, v in d.items()}


def _redact_value(value: Any, *, deep: bool) -> Any:
    if isinstance(value, str):
        return redact(value)
    if not deep:
        return value
    if isinstance(value, dict):
        return {k: _redact_value(v, deep=True) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(v, deep=True) for v in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(v, deep=True) for v in value)
    return value
