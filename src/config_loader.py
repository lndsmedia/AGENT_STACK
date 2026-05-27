"""
YAML configuration loader for AgentStack.

This module implements the ``agentstack.config.yaml`` mechanism described in
``docs/configuration.md``. The legacy module-level constants in
``src/config.py`` continue to work; downstream modules will migrate to
``merged_config()`` over time.

Priority order (lowest to highest):

1. YAML file values (from one of the well-known search paths, or an explicit
   path passed to :func:`load_config`).
2. Environment variables (``AGENTSTACK_*``, ``ANTHROPIC_API_KEY``, etc.).
3. Optional ``overrides`` dict passed by the caller of :func:`merged_config`.

PyYAML is an *optional* dependency. If it is not installed, :func:`load_config`
returns an empty dict and emits a one-time warning via ``src.logger``. To
enable YAML config support::

    pip install pyyaml

The loader is intentionally read-only: it never writes to the filesystem.

Cross-platform: paths are normalized through :mod:`pathlib`, ``~`` is
expanded via :meth:`Path.expanduser`, and Windows backslashes are accepted.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

# PyYAML is optional. We probe it lazily so that import-time failures don't
# break callers that never load a YAML file.
try:
    import yaml as _yaml  # type: ignore[import-not-found]

    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised in tests via monkeypatch
    _yaml = None  # type: ignore[assignment]
    _YAML_AVAILABLE = False


# ─── Search Path Order ───────────────────────────────────────────────────────
# Exposed so tests and tooling can introspect / document the resolution order.
# Resolved lazily in :func:`_default_search_paths` so that test fixtures that
# monkeypatch ``Path.home()`` or ``os.getcwd()`` are honored.
def _default_search_paths() -> list[Path]:
    """Return the ordered list of config paths the loader checks."""
    cwd = Path.cwd()
    return [
        cwd / "agentstack.config.yaml",
        cwd / "agentstack.yaml",
        Path.home() / ".agentstack" / "config.yaml",
    ]


# A "snapshot" of the default paths at import time. Mostly useful for
# documentation / debugging; runtime resolution uses ``_default_search_paths``.
DEFAULT_CONFIG_PATHS: list[Path] = _default_search_paths()


# ─── Type Schema ─────────────────────────────────────────────────────────────
# Maps the flat ("dotless") keys exposed by :func:`merged_config` to the
# type each value should be coerced to. Used by :func:`_coerce` and the
# env-var ingestion step.
_TYPE_SCHEMA: dict[str, type] = {
    "backend": str,
    "workspace": str,
    "log_dir": str,
    "log_format": str,
    "log_to_file": bool,
    "log_to_console": bool,
    "fallback_enabled": bool,
    "fallback_provider": str,
    "fallback_model": str,
    "fallback_max_tokens": int,
    "max_retries": int,
    "router_min_confidence": float,
    "router_ambiguity_threshold": float,
    "server_host": str,
    "server_port": int,
    "server_cors_origins": list,
    "api_token": str,
    "anthropic_api_key": str,
    "openai_api_key": str,
    "openai_base_url": str,
    "ollama_host": str,
    "brain_model": str,
    "coder_model": str,
}

# Mapping of environment variable name -> flat config key.
_ENV_MAP: dict[str, str] = {
    "AGENTSTACK_BACKEND": "backend",
    "AGENTSTACK_WORKSPACE": "workspace",
    "AGENTSTACK_LOG_DIR": "log_dir",
    "AGENTSTACK_API_TOKEN": "api_token",
    "AGENTSTACK_CORS_ORIGINS": "server_cors_origins",
    "AGENTSTACK_BRAIN_MODEL": "brain_model",
    "AGENTSTACK_CODER_MODEL": "coder_model",
    "ANTHROPIC_API_KEY": "anthropic_api_key",
    "OPENAI_API_KEY": "openai_api_key",
    "OPENAI_BASE_URL": "openai_base_url",
    "OLLAMA_HOST": "ollama_host",
}

_VALID_BACKENDS = {"mlx", "ollama", "openai", "auto"}
_VALID_LOG_FORMATS = {"json", "text"}
_REQUIRED_MODEL_KEYS = {"model"}

# One-time warning suppression so we don't spam the log when callers invoke
# load_config repeatedly without PyYAML installed.
_warned_no_yaml = False


# ─── Public API ──────────────────────────────────────────────────────────────
def load_config(path: str | Path | None = None) -> dict:
    """
    Load and return the YAML configuration as a plain dict.

    Parameters
    ----------
    path:
        Optional explicit path to a YAML file. If ``None``, the loader checks
        the locations in :data:`DEFAULT_CONFIG_PATHS` (re-resolved against
        the current CWD / home dir) and uses the first one that exists.

    Returns
    -------
    dict
        Parsed YAML contents, or ``{}`` if no config was found, the file
        is empty, or PyYAML is not installed. The function never raises
        for "missing file" — only for explicit-path-not-found and for YAML
        parse errors.
    """
    if not _YAML_AVAILABLE:
        global _warned_no_yaml
        if not _warned_no_yaml:
            _warned_no_yaml = True
            _safe_log_event(
                "config",
                "PyYAML not installed; YAML config files will be ignored. "
                "Install with: pip install pyyaml",
            )
        return {}

    resolved = _resolve_path(path)
    if resolved is None:
        return {}

    try:
        with resolved.open("r", encoding="utf-8") as f:
            data = _yaml.safe_load(f)
    except OSError as exc:
        _safe_log_event(
            "config",
            f"Failed to read config file {resolved}: {exc}",
        )
        return {}

    if data is None:
        return {}
    if not isinstance(data, dict):
        _safe_log_event(
            "config",
            f"Config file {resolved} did not contain a mapping at the top "
            f"level (got {type(data).__name__}); ignoring.",
        )
        return {}
    return data


def merged_config(
    path: str | Path | None = None,
    overrides: dict | None = None,
    env: dict[str, str] | None = None,
) -> dict:
    """
    Build the effective configuration dict.

    Merge order (later sources win):

    1. YAML file (via :func:`load_config`).
    2. Environment variables (defaults to :data:`os.environ`).
    3. Explicit ``overrides`` dict.

    All values are coerced to their declared types (see ``_TYPE_SCHEMA``).
    The returned dict combines both nested ("slots", "fallback", "server")
    and flat ("backend", "workspace", ...) keys so callers can index into
    whichever shape is convenient.
    """
    yaml_data = load_config(path)
    flat_from_yaml = _flatten_yaml(yaml_data)

    env_data = env if env is not None else os.environ
    flat_from_env = _flatten_env(env_data)

    flat_from_overrides = _flatten_yaml(overrides or {})

    flat: dict[str, Any] = {}
    flat.update(flat_from_yaml)
    flat.update(flat_from_env)
    flat.update(flat_from_overrides)

    coerced = {k: _coerce(k, v) for k, v in flat.items()}

    # Preserve the original nested YAML structure too. This is helpful for
    # callers that want to iterate over e.g. ``cfg["slots"]``.
    merged: dict[str, Any] = {}
    if isinstance(yaml_data, dict):
        merged.update(yaml_data)
    if overrides:
        _deep_merge(merged, overrides)
    merged.update(coerced)

    return merged


def get(key: str, default: Any = None) -> Any:
    """Convenience accessor: ``merged_config().get(key, default)``."""
    return merged_config().get(key, default)


def validate_config(cfg: dict) -> list[str]:
    """
    Return a list of human-readable validation errors for ``cfg``.

    An empty list means the config is valid. We validate the *merged* config
    shape — i.e. the dict returned by :func:`merged_config`.

    Checks performed:

    * ``backend`` is one of ``mlx``, ``ollama``, ``openai``, ``auto``.
    * ``workspace`` expands to an existing directory or a path whose parent
      can be created (we don't try to create it, just verify it's plausible).
    * ``log_format`` is ``json`` or ``text``.
    * ``fallback_max_tokens`` is a positive int.
    * ``fallback_enabled`` is a bool.
    * Every entry in ``slots`` / ``models`` declares at least a ``model`` key.
    """
    errors: list[str] = []

    backend = cfg.get("backend")
    if backend is not None and backend not in _VALID_BACKENDS:
        errors.append(f"backend must be one of {sorted(_VALID_BACKENDS)}, got {backend!r}")

    workspace = cfg.get("workspace")
    if workspace is not None:
        try:
            ws_path = Path(str(workspace)).expanduser()
            # The path must either exist as a directory, or its parent must
            # exist (so it can be created later).
            if not ws_path.exists():
                if not ws_path.parent.exists():
                    errors.append(
                        f"workspace path {ws_path} does not exist and its "
                        f"parent {ws_path.parent} does not either"
                    )
            elif not ws_path.is_dir():
                errors.append(f"workspace path {ws_path} exists but is not a directory")
        except (OSError, ValueError) as exc:
            errors.append(f"workspace path is invalid: {exc}")

    log_format = cfg.get("log_format")
    if log_format is not None and log_format not in _VALID_LOG_FORMATS:
        errors.append(
            f"log_format must be one of {sorted(_VALID_LOG_FORMATS)}, " f"got {log_format!r}"
        )

    fb_enabled = cfg.get("fallback_enabled")
    if fb_enabled is None:
        # Also check the nested form for users who only set fallback.enabled
        fb_block = cfg.get("fallback")
        if isinstance(fb_block, dict):
            fb_enabled = fb_block.get("enabled")
    if fb_enabled is not None and not isinstance(fb_enabled, bool):
        errors.append(f"fallback.enabled must be a bool, got {type(fb_enabled).__name__}")

    fb_tokens = cfg.get("fallback_max_tokens")
    if fb_tokens is None:
        fb_block = cfg.get("fallback")
        if isinstance(fb_block, dict):
            fb_tokens = fb_block.get("max_tokens")
    if fb_tokens is not None and (
        not isinstance(fb_tokens, int) or isinstance(fb_tokens, bool) or fb_tokens <= 0
    ):
        errors.append(f"fallback.max_tokens must be a positive int, got {fb_tokens!r}")

    # Slot / model entries must each declare a model id.
    for container_key in ("slots", "models"):
        container = cfg.get(container_key)
        if container is None:
            continue
        if not isinstance(container, dict):
            errors.append(f"{container_key} must be a mapping, got " f"{type(container).__name__}")
            continue
        for slot_name, slot in container.items():
            if not isinstance(slot, dict):
                errors.append(
                    f"{container_key}.{slot_name} must be a mapping, got " f"{type(slot).__name__}"
                )
                continue
            # Either "model" (new schema) or "model_id" (legacy) is fine.
            if not (_REQUIRED_MODEL_KEYS & set(slot.keys()) or "model_id" in slot):
                errors.append(f"{container_key}.{slot_name} is missing required key 'model'")

    return errors


# ─── Internal helpers ────────────────────────────────────────────────────────
def _resolve_path(path: str | Path | None) -> Path | None:
    """Resolve the YAML path to use, or ``None`` if none exists."""
    if path is not None:
        p = Path(path).expanduser()
        if p.exists():
            return p
        # An explicit path that doesn't exist is a soft error: we don't raise,
        # but we do log it so the user notices the typo.
        _safe_log_event("config", f"Config file not found at explicit path: {p}")
        return None

    for candidate in _default_search_paths():
        if candidate.exists():
            return candidate
    return None


_TOP_LEVEL_SCALARS = ("backend", "workspace", "log_dir", "version")
_NESTED_BLOCKS = ("fallback", "router", "server", "logging", "slots", "models")


def _flatten_yaml(data: dict | None) -> dict[str, Any]:
    """Translate the nested YAML schema into the flat schema used by env vars."""
    out: dict[str, Any] = {}
    if not isinstance(data, dict):
        return out

    # Top-level scalars pass through directly.
    for key in _TOP_LEVEL_SCALARS:
        if key in data:
            out[key] = data[key]

    # Any flat key the caller passed that matches our type schema (e.g.
    # callers using merged_config(overrides={"fallback_enabled": "true"}))
    # is passed through verbatim.
    for key, value in data.items():
        if key in _TOP_LEVEL_SCALARS or key in _NESTED_BLOCKS:
            continue
        if key in _TYPE_SCHEMA:
            out[key] = value

    fallback = data.get("fallback")
    if isinstance(fallback, dict):
        if "enabled" in fallback:
            out["fallback_enabled"] = fallback["enabled"]
        if "provider" in fallback:
            out["fallback_provider"] = fallback["provider"]
        if "model" in fallback:
            out["fallback_model"] = fallback["model"]
        if "max_tokens" in fallback:
            out["fallback_max_tokens"] = fallback["max_tokens"]

    router = data.get("router")
    if isinstance(router, dict):
        if "min_confidence" in router:
            out["router_min_confidence"] = router["min_confidence"]
        if "ambiguity_threshold" in router:
            out["router_ambiguity_threshold"] = router["ambiguity_threshold"]

    server = data.get("server")
    if isinstance(server, dict):
        if "host" in server:
            out["server_host"] = server["host"]
        if "port" in server:
            out["server_port"] = server["port"]
        if "cors_origins" in server:
            out["server_cors_origins"] = server["cors_origins"]

    logging = data.get("logging")
    if isinstance(logging, dict):
        if "format" in logging:
            out["log_format"] = logging["format"]
        if "to_file" in logging:
            out["log_to_file"] = logging["to_file"]
        if "to_console" in logging:
            out["log_to_console"] = logging["to_console"]

    # Convenience flat aliases for the most common slot models.
    slots = data.get("slots") or data.get("models")
    if isinstance(slots, dict):
        brain = slots.get("brain")
        if isinstance(brain, dict) and "model" in brain:
            out["brain_model"] = brain["model"]
        elif isinstance(brain, dict) and "model_id" in brain:
            out["brain_model"] = brain["model_id"]
        coder = slots.get("coder")
        if isinstance(coder, dict) and "model" in coder:
            out["coder_model"] = coder["model"]
        elif isinstance(coder, dict) and "model_id" in coder:
            out["coder_model"] = coder["model_id"]

    return out


def _flatten_env(env: Iterable | dict[str, str]) -> dict[str, Any]:
    """Extract recognized env vars into the flat schema."""
    out: dict[str, Any] = {}
    for env_name, flat_key in _ENV_MAP.items():
        if env_name in env:
            value = env[env_name]
            if value == "":
                continue
            out[flat_key] = value
    return out


def _coerce(key: str, value: Any) -> Any:
    """Coerce ``value`` to the type declared in ``_TYPE_SCHEMA`` for ``key``."""
    if value is None:
        return None
    expected = _TYPE_SCHEMA.get(key)
    if expected is None:
        return value

    if expected is bool:
        return _coerce_bool(value)
    if expected is int:
        try:
            if isinstance(value, bool):
                # bool is a subclass of int — but the user probably meant 0/1.
                return int(value)
            return int(value)
        except (TypeError, ValueError):
            return value
    if expected is float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return value
    if expected is list:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            # Allow comma-separated strings (e.g. AGENTSTACK_CORS_ORIGINS).
            return [item.strip() for item in value.split(",") if item.strip()]
        return [value]
    if expected is str:
        return str(value)
    return value


_TRUE_LITERALS = {"true", "1", "yes", "on"}
_FALSE_LITERALS = {"false", "0", "no", "off"}


def _coerce_bool(value: Any) -> bool:
    """Best-effort boolean coercion. Unknown values fall through to ``bool(value)``."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUE_LITERALS:
            return True
        if lowered in _FALSE_LITERALS:
            return False
    return bool(value)


def _deep_merge(base: dict, updates: dict) -> None:
    """In-place recursive merge of ``updates`` into ``base``."""
    for key, value in updates.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def _safe_log_event(event_type: str, message: str) -> None:
    """
    Emit a log event, but never let logging itself break config loading.

    src.logger imports src.config at module-load time, which is fine in
    production but can produce circular-import hazards if config_loader is
    pulled in early. We swallow any error here to keep config_loader resilient.
    """
    try:
        from src.logger import log_event

        log_event(event_type, message)
    except Exception:  # pragma: no cover - defensive
        pass
