"""
Backend abstraction for AgentStack.

A Backend is responsible for loading a model identified by some string ID,
running text-in/text-out generation against it (blocking or streaming), and
releasing the resources when done. Concrete implementations wrap a specific
inference engine — MLX (Apple Silicon), Ollama (local cross-platform daemon),
or any OpenAI-compatible HTTP endpoint (LM Studio, vLLM, hosted APIs).

The contract is intentionally minimal — these models all do plain text
generation. Vision-language wiring is vendor-specific and lives in the
model classes that need it (e.g. qwen_vision.py), not in this layer.

Typical lifecycle::

    backend = MLXBackend()
    if not backend.is_available():
        raise RuntimeError("MLX not installed")
    handle = backend.load("mlx-community/GLM-4-32B-0414-4bit")
    text = backend.generate(handle, prompt, max_tokens=2048)
    # or:
    for chunk in backend.stream_generate(handle, prompt, max_tokens=2048):
        ...
    backend.unload(handle)
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any


class Backend(ABC):
    """
    Abstract base class for inference backends.

    Concrete subclasses wrap a specific inference engine. The `model_handle`
    passed to `generate`, `stream_generate`, and `unload` is whatever opaque
    object was returned from `load` — it's backend-specific (e.g. an
    `(mlx_model, tokenizer)` tuple for MLX, or a model name string for
    Ollama). Callers should treat it as opaque.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier for this backend — e.g. "mlx", "ollama", "openai"."""

    @classmethod
    @abstractmethod
    def is_available(cls) -> bool:
        """
        Return True if this backend's required SDK is importable on this
        machine. Implementations should check at import time (via a top-level
        try/except) and surface that result here. Callers use this to decide
        whether to instantiate the backend at all.
        """

    @abstractmethod
    def load(self, model_id: str) -> tuple[Any, ...]:
        """
        Load a model identified by `model_id` and return an opaque handle.

        The return value is a tuple — backends may pack a model object,
        tokenizer, client reference, or other state into it. The handle
        is passed back to `generate`, `stream_generate`, and `unload`.

        Raises a clear exception on failure (e.g. missing model, network
        unreachable). It is the caller's responsibility to translate that
        into a user-facing message or to fall back to another backend.
        """

    @abstractmethod
    def generate(self, model_handle: Any, prompt: str, max_tokens: int) -> str:
        """
        Run blocking text generation. Returns the complete response string.

        `model_handle` must be a value previously returned by `load`. The
        prompt is expected to be a fully-formatted prompt string (chat
        templating, system prompt, etc. happen upstream in the model class).
        """

    @abstractmethod
    def stream_generate(self, model_handle: Any, prompt: str, max_tokens: int) -> Iterator[str]:
        """
        Run streaming text generation. Yields incremental text chunks
        (typically token-sized, but backends may yield larger pieces).

        Consumers concatenate the chunks to reconstruct the full response.
        Stop tokens / cancellation are the caller's responsibility — break
        out of the iterator to abort early.
        """

    @abstractmethod
    def unload(self, model_handle: Any) -> None:
        """
        Release resources associated with `model_handle`. After this call
        the handle is invalid. Implementations should be best-effort —
        suppress and log non-fatal errors (e.g. cache-clear failures) so
        the caller doesn't have to wrap this in try/except.
        """
