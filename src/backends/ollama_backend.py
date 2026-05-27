"""
Ollama backend — cross-platform local inference via the Ollama daemon.

Works on macOS, Linux, and Windows wherever the Ollama server is running.
Requires the `ollama` Python package (and a reachable Ollama daemon, by
default at http://localhost:11434 — override with OLLAMA_HOST).

`load` doesn't actually pull weights into Python memory: Ollama keeps
the model in the daemon. We just verify the model is present via
`client.show(model_id)` and return a lightweight handle. If the model
isn't pulled, we raise with a clear hint that the user should run
`ollama pull <model_id>`.
"""

import os
from collections.abc import Iterator
from typing import Any

from src.backends.base import Backend

try:
    import ollama as _ollama

    _OLLAMA_OK = True
    _OLLAMA_IMPORT_ERROR = None
except ImportError as e:  # pragma: no cover - depends on install
    _OLLAMA_OK = False
    _OLLAMA_IMPORT_ERROR = e


class OllamaBackend(Backend):
    """Backend that talks to a local (or remote) Ollama daemon."""

    @property
    def name(self) -> str:
        return "ollama"

    @classmethod
    def is_available(cls) -> bool:
        return _OLLAMA_OK

    def __init__(self, host: str | None = None):
        """
        Construct a backend pointing at an Ollama daemon.

        `host` overrides the default (http://localhost:11434). Falls back
        to the OLLAMA_HOST environment variable when not given explicitly.
        """
        if not _OLLAMA_OK:
            raise ImportError(
                f"OllamaBackend is unavailable: ollama package not importable "
                f"({_OLLAMA_IMPORT_ERROR}). Install with `pip install ollama`."
            )
        self._host = host or os.environ.get("OLLAMA_HOST") or None
        # Client() with host=None uses the package default.
        self._client = _ollama.Client(host=self._host)

    def load(self, model_id: str) -> tuple[Any, ...]:
        """
        Verify the model is pulled on the daemon. Returns a handle of
        (model_id, client). Does not transfer any weights into Python.
        """
        try:
            self._client.show(model_id)
        except Exception as e:
            raise RuntimeError(
                f"Ollama model '{model_id}' is not available on the daemon. "
                f"Pull it first with `ollama pull {model_id}`. "
                f"(underlying error: {e})"
            ) from e
        return (model_id, self._client)

    def generate(self, model_handle: Any, prompt: str, max_tokens: int) -> str:
        """
        Blocking generation via Ollama's chat API. We wrap the prompt as a
        single user message because callers have already done their own
        chat templating upstream.
        """
        model_id, client = model_handle
        response = client.chat(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            options={"num_predict": max_tokens},
            stream=False,
        )
        # ollama-python returns a dict-like ChatResponse: response["message"]["content"]
        try:
            return response["message"]["content"]
        except (KeyError, TypeError):
            # Newer versions expose attributes
            return getattr(getattr(response, "message", None), "content", "") or ""

    def stream_generate(self, model_handle: Any, prompt: str, max_tokens: int) -> Iterator[str]:
        """Stream chunks from the daemon as they're produced."""
        model_id, client = model_handle
        stream = client.chat(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            options={"num_predict": max_tokens},
            stream=True,
        )
        for chunk in stream:
            try:
                token = chunk["message"]["content"]
            except (KeyError, TypeError):
                msg = getattr(chunk, "message", None)
                token = getattr(msg, "content", "") if msg else ""
            if token:
                yield token

    def unload(self, model_handle: Any) -> None:
        """
        No-op for Ollama — the daemon manages model lifetime. We drop our
        reference to the handle so the caller can let it be garbage
        collected.
        """
        del model_handle
