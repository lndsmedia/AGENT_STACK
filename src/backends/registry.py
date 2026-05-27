"""
Backend registry — name-based factory + auto-detection.

Resolves a backend name ("mlx", "ollama", "openai") to a constructed
Backend instance. Used by the model classes to pick where inference
runs.

Default selection order, applied when no name is passed and the
AGENTSTACK_BACKEND env var is not set:

    1. MLX, if mlx_lm is importable (Apple Silicon native)
    2. Ollama, if the ollama package is importable
    3. OpenAI-compatible (always available if openai SDK is installed)

AGENTSTACK_BACKEND, when set, takes precedence over auto-detection.
"""

import os

from src.backends.base import Backend
from src.backends.mlx_backend import MLXBackend
from src.backends.ollama_backend import OllamaBackend
from src.backends.openai_backend import OpenAIBackend

# Name -> class map. Add new backends here.
_BACKENDS = {
    "mlx": MLXBackend,
    "ollama": OllamaBackend,
    "openai": OpenAIBackend,
}


def available_backends() -> list[str]:
    """
    Return the names of backends that report `is_available() == True`
    on this machine. Order matches the preference used by `get_backend`
    when no name is supplied.
    """
    return [name for name, cls in _BACKENDS.items() if cls.is_available()]


def _default_backend_name() -> str:
    """
    Pick a sensible default. Honors AGENTSTACK_BACKEND if set, otherwise
    picks the first available backend in preference order. Falls back
    to "openai" if nothing is available (the call will then fail with
    a clear import error when the user actually tries to use it).
    """
    env_choice = os.environ.get("AGENTSTACK_BACKEND")
    if env_choice:
        return env_choice.strip().lower()

    for name in ("mlx", "ollama", "openai"):
        cls = _BACKENDS[name]
        if cls.is_available():
            return name

    return "openai"


def get_backend(name: str | None = None) -> Backend:
    """
    Construct and return a Backend by name.

    If `name` is None, the default is determined by `_default_backend_name`
    (which honors the AGENTSTACK_BACKEND env var). Unknown names raise ValueError.
    If the chosen backend is not available (SDK missing), the constructor
    raises ImportError with a remediation hint.
    """
    chosen = (name or _default_backend_name()).strip().lower()
    if chosen not in _BACKENDS:
        raise ValueError(f"Unknown backend '{chosen}'. Known: {sorted(_BACKENDS)}")
    return _BACKENDS[chosen]()
