"""
API Fallback — hosted-API safety net for the local stack.

V3 feature: when a local model fails (exception, load error, or repeated
poor output), the orchestrator can route to a hosted API instead of
returning an error to the user. This keeps the system resilient even if
a local model is unavailable or crashing.

Two providers are supported, chosen via ``FALLBACK_PROVIDER`` in
:mod:`src.config`:

* ``anthropic`` (default) — uses the Anthropic SDK with
  ``ANTHROPIC_API_KEY``.
* ``openai`` — uses the OpenAI SDK with ``OPENAI_API_KEY`` (and
  optionally ``OPENAI_BASE_URL``), so the fallback works with any
  OpenAI-compatible provider (OpenAI, Groq, Together, DeepSeek, Mistral,
  LM Studio, vLLM, llama.cpp, ...).

The fallback is transparent — the response comes back in the same format
as any other model, and the interaction is logged with
``fallback_used=True`` so you can track how often it triggers.

Setup:
    export ANTHROPIC_API_KEY="sk-ant-..."
  OR
    export OPENAI_API_KEY="sk-..." OPENAI_BASE_URL="https://api.groq.com/openai/v1"

Either may also live in a ``.env`` file at the project root.

Falls back to a placeholder message if the required API key is missing.
"""

import os

from src.config import FALLBACK_MAX_TOKENS, FALLBACK_MODEL, FALLBACK_PROVIDER
from src.logger import log_event
from src.models.base import BaseModel


class APIFallback(BaseModel):
    """
    Hosted-API fallback model.

    Implements the same BaseModel interface as local models, so the
    orchestrator can use it as a drop-in replacement when local inference
    fails. The upstream provider (Anthropic or any OpenAI-compatible
    endpoint) is chosen by ``FALLBACK_PROVIDER``.
    """

    def __init__(self):
        provider = (FALLBACK_PROVIDER or "anthropic").lower()
        provider_label = {
            "anthropic": "Anthropic API",
            "openai": "OpenAI-compatible API",
        }.get(provider, provider)
        super().__init__(
            name=f"{provider_label} ({FALLBACK_MODEL})",
            model_id=FALLBACK_MODEL,
            role="api_fallback",
        )
        self._provider = provider
        self._client = None
        self._api_key = None
        self._base_url = None

    # ────────────────────────────────────────────────────────────────────
    # Load
    # ────────────────────────────────────────────────────────────────────

    def load(self):
        """Initialize the upstream client. No model weights to download."""
        # Load .env file if present (python-dotenv is optional — env var works too).
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass

        if self._provider == "openai":
            self._load_openai()
        else:
            self._load_anthropic()

    def _load_anthropic(self) -> None:
        self._api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()

        if not self._api_key:
            self.load_error = (
                "ANTHROPIC_API_KEY not set. "
                "Run: export ANTHROPIC_API_KEY='sk-ant-...' "
                "or add it to a .env file in the project root."
            )
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True
            return

        try:
            from anthropic import Anthropic

            self._client = Anthropic(api_key=self._api_key)
            self.is_loaded = True
            self.placeholder_mode = False
            log_event("model_load", f"{self.name} ready (API key found)")

        except ImportError:
            self.load_error = (
                "anthropic package not installed. Run: pip install anthropic"
            )
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

        except Exception as e:
            self.load_error = f"Anthropic client init failed: {e}"
            log_event("error", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

    def _load_openai(self) -> None:
        self._api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        self._base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None

        if not self._api_key:
            self.load_error = (
                "OPENAI_API_KEY not set. "
                "Run: export OPENAI_API_KEY='sk-...' "
                "(and OPENAI_BASE_URL=... for non-OpenAI providers) "
                "or add either to a .env file in the project root."
            )
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True
            return

        try:
            from openai import OpenAI

            kwargs = {"api_key": self._api_key}
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = OpenAI(**kwargs)
            self.is_loaded = True
            self.placeholder_mode = False
            log_event(
                "model_load",
                f"{self.name} ready (base_url={self._base_url or 'default'})",
            )

        except ImportError:
            self.load_error = (
                "openai package not installed. Run: pip install openai"
            )
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

        except Exception as e:
            self.load_error = f"OpenAI client init failed: {e}"
            log_event("error", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

    # ────────────────────────────────────────────────────────────────────
    # Lifecycle
    # ────────────────────────────────────────────────────────────────────

    def unload(self):
        """Nothing to unload — API is stateless."""
        self._client = None
        super().unload()

    # ────────────────────────────────────────────────────────────────────
    # Run
    # ────────────────────────────────────────────────────────────────────

    def run(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Call the hosted API with the user's input and optional context.

        ``mode`` is the active agent mode — injected into the system
        prompt so the upstream model behaves consistently with the user's
        selected mode even when running as the fallback rather than a
        local model.
        """
        if not self.is_loaded:
            self.load()

        if self.placeholder_mode:
            return self._placeholder_response(user_input, context)

        if self._provider == "openai":
            return self._call_openai(user_input, context, mode)
        return self._call_anthropic(user_input, context, mode)

    def _system_prompt(self, mode: str, context: str) -> str:
        from src.modes import get_mode_instruction

        mode_block = get_mode_instruction(mode)
        base_system = (
            "---\n"
            "role: api_fallback/general_assistant\n"
            f"model: {FALLBACK_MODEL}\n"
            "context: local-agentic-ai-system\n"
            "style: [concise, direct, accurate]\n"
            "rules:\n"
            "  - you are helping the user via cloud API because local model was unavailable\n"
            "  - answer clearly and helpfully\n"
            "  - be transparent if a local model would do this better\n"
            "---"
        )
        system_msg = mode_block + base_system
        if context:
            system_msg += f"\n\nContext from local system:\n{context}"
        return system_msg

    def _call_anthropic(self, user_input: str, context: str, mode: str) -> str:
        system_msg = self._system_prompt(mode, context)
        log_event("fallback", f"Calling {FALLBACK_MODEL} via Anthropic API")

        try:
            message = self._client.messages.create(
                model=FALLBACK_MODEL,
                max_tokens=FALLBACK_MAX_TOKENS,
                system=system_msg,
                messages=[{"role": "user", "content": user_input}],
            )
            response = message.content[0].text
            log_event("fallback", f"API response received ({len(response)} chars)")
            return response

        except Exception as e:
            log_event("error", f"Anthropic fallback call failed: {e}")
            return (
                f"⚠ API fallback failed: {str(e)}\n\n"
                "Both local model and API fallback are unavailable. "
                "Check your ANTHROPIC_API_KEY and network connection."
            )

    def _call_openai(self, user_input: str, context: str, mode: str) -> str:
        system_msg = self._system_prompt(mode, context)
        upstream = self._base_url or "api.openai.com"
        log_event("fallback", f"Calling {FALLBACK_MODEL} via {upstream}")

        try:
            completion = self._client.chat.completions.create(
                model=FALLBACK_MODEL,
                max_tokens=FALLBACK_MAX_TOKENS,
                messages=[
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_input},
                ],
            )
            response = completion.choices[0].message.content or ""
            log_event("fallback", f"API response received ({len(response)} chars)")
            return response

        except Exception as e:
            log_event("error", f"OpenAI fallback call failed: {e}")
            return (
                f"⚠ API fallback failed: {str(e)}\n\n"
                "Both local model and API fallback are unavailable. "
                "Check your OPENAI_API_KEY / OPENAI_BASE_URL and network connection."
            )

    def _placeholder_response(self, user_input: str, context: str = "") -> str:
        """Return a helpful message when the API key is missing."""
        reason = self.load_error if self.load_error else "API key missing"
        if self._provider == "openai":
            hint = "To enable: export OPENAI_API_KEY='sk-...' (plus OPENAI_BASE_URL for non-OpenAI providers)"
        else:
            hint = "To enable: export ANTHROPIC_API_KEY='sk-ant-...'"
        return f"⚠ API fallback unavailable: {reason}\n\n{hint}"

    def get_memory_estimate_gb(self) -> float:
        return 0.0  # API is stateless — no local memory cost
