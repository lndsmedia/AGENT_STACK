"""
OpenAI-compatible backend.

Talks to any HTTP endpoint that implements the OpenAI chat completions
API: the official OpenAI service, LM Studio, vLLM, llama.cpp's server,
LocalAI, Together, Groq, etc. Configured via two env vars:

    OPENAI_BASE_URL  e.g. http://localhost:1234/v1 for LM Studio
    OPENAI_API_KEY   any non-empty string is fine for most local servers

If either is missing, the official OpenAI defaults apply (the SDK reads
OPENAI_API_KEY directly; base URL defaults to api.openai.com).
"""

import os
from collections.abc import Iterator
from typing import Any

from src.backends.base import Backend

try:
    from openai import OpenAI as _OpenAI

    _OPENAI_OK = True
    _OPENAI_IMPORT_ERROR = None
except ImportError as e:  # pragma: no cover - depends on install
    _OPENAI_OK = False
    _OPENAI_IMPORT_ERROR = e


class OpenAIBackend(Backend):
    """Backend that targets any OpenAI-compatible chat completions endpoint."""

    @property
    def name(self) -> str:
        return "openai"

    @classmethod
    def is_available(cls) -> bool:
        return _OPENAI_OK

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        """
        Build a client. Explicit `base_url` / `api_key` arguments win;
        otherwise OPENAI_BASE_URL / OPENAI_API_KEY env vars are used.
        Local servers usually accept any non-empty key — we default to
        "not-needed" so users pointing at LM Studio / vLLM don't need
        to set anything.
        """
        if not _OPENAI_OK:
            raise ImportError(
                f"OpenAIBackend is unavailable: openai package not importable "
                f"({_OPENAI_IMPORT_ERROR}). Install with `pip install openai`."
            )
        resolved_base = base_url or os.environ.get("OPENAI_BASE_URL")
        resolved_key = api_key or os.environ.get("OPENAI_API_KEY") or "not-needed"

        # Only pass base_url if set — otherwise let the SDK use its default
        # (so plain OpenAI use just works with OPENAI_API_KEY).
        if resolved_base:
            self._client = _OpenAI(api_key=resolved_key, base_url=resolved_base)
        else:
            self._client = _OpenAI(api_key=resolved_key)

    def load(self, model_id: str) -> tuple[Any, ...]:
        """
        No-op load. OpenAI-compatible endpoints don't expose a "warm up"
        call we can lean on portably (some servers do, but it isn't
        guaranteed). We return a handle containing the model name and the
        client so subsequent calls have everything they need.
        """
        return (model_id, self._client)

    def generate(self, model_handle: Any, prompt: str, max_tokens: int) -> str:
        """Blocking chat completion. Treats `prompt` as a single user turn."""
        model_id, client = model_handle
        response = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            stream=False,
        )
        try:
            return response.choices[0].message.content or ""
        except (AttributeError, IndexError):
            return ""

    def stream_generate(self, model_handle: Any, prompt: str, max_tokens: int) -> Iterator[str]:
        """Stream chat completion chunks. Yields delta.content fragments."""
        model_id, client = model_handle
        stream = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            stream=True,
        )
        for chunk in stream:
            try:
                delta = chunk.choices[0].delta
                token = getattr(delta, "content", None) or ""
            except (AttributeError, IndexError):
                token = ""
            if token:
                yield token

    def unload(self, model_handle: Any) -> None:
        """No-op — remote endpoints manage their own model lifetime."""
        del model_handle
