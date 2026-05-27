"""
MLX backend — Apple Silicon native inference via mlx-lm.

Mirrors the load/generate/stream patterns used historically in
src/models/glm_brain.py and src/models/qwen_coder.py. On unload we
also call mlx.core.metal.clear_cache() so Metal releases its
allocator pool — important when the orchestrator swaps between
large models on a memory-constrained machine.

If mlx_lm is not importable (i.e. not on Apple Silicon, or not
installed), `is_available()` returns False and the constructor
raises so callers don't end up with a half-initialized backend.
"""

from collections.abc import Iterator
from typing import Any

from src.backends.base import Backend

# Try to import mlx_lm at module top so is_available() reflects reality.
try:
    from mlx_lm import generate as _mlx_generate
    from mlx_lm import load as _mlx_load
    from mlx_lm import stream_generate as _mlx_stream_generate

    _MLX_OK = True
    _MLX_IMPORT_ERROR = None
except ImportError as e:  # pragma: no cover - depends on host platform
    _MLX_OK = False
    _MLX_IMPORT_ERROR = e


class MLXBackend(Backend):
    """Apple Silicon backend using the mlx-lm package."""

    @property
    def name(self) -> str:
        return "mlx"

    @classmethod
    def is_available(cls) -> bool:
        return _MLX_OK

    def __init__(self):
        if not _MLX_OK:
            raise ImportError(
                f"MLXBackend is unavailable: mlx_lm not importable ({_MLX_IMPORT_ERROR}). "
                "Install mlx-lm on Apple Silicon, or use a different backend."
            )

    def load(self, model_id: str) -> tuple[Any, Any]:
        """
        Load an MLX model by HuggingFace ID. Returns (model, tokenizer).

        The tuple is the handle every other method expects back. The
        tokenizer is included because mlx-lm's generate/stream_generate
        require it explicitly.
        """
        model, tokenizer = _mlx_load(model_id)
        return (model, tokenizer)

    def generate(self, model_handle: Any, prompt: str, max_tokens: int) -> str:
        """Blocking generate. Returns the full completion as a string."""
        model, tokenizer = model_handle
        return _mlx_generate(model, tokenizer, prompt=prompt, max_tokens=max_tokens)

    def stream_generate(self, model_handle: Any, prompt: str, max_tokens: int) -> Iterator[str]:
        """
        Yield incremental text chunks as mlx-lm produces tokens.

        mlx-lm's stream_generate yields GenerationResult objects with a
        `.text` attribute (older versions yielded bare strings). We normalize
        to plain strings so consumers don't have to care.
        """
        model, tokenizer = model_handle
        for result in _mlx_stream_generate(model, tokenizer, prompt=prompt, max_tokens=max_tokens):
            text = result.text if hasattr(result, "text") else str(result)
            if text:
                yield text

    def unload(self, model_handle: Any) -> None:
        """
        Drop references to the model/tokenizer and clear Metal's allocator
        cache so the resident set actually shrinks. Errors from
        metal.clear_cache are suppressed — they're best-effort.
        """
        # The handle is a tuple; we don't keep state on the backend itself,
        # so freeing the caller's reference is enough. We still clear Metal.
        del model_handle
        try:
            import mlx.core as mx

            mx.metal.clear_cache()
        except Exception:
            pass
