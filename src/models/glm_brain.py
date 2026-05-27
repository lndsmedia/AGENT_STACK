"""
Main Brain — Orchestrator model (GLM-4-32B-0414).

General reasoning model. Handles conversation, planning, analysis,
and brain-as-router decisions for ambiguous queries.

Mode-aware: accepts a mode parameter that modifies the system prompt
via a YAML front matter instruction block injected before the base prompt.
See src/modes.py for mode definitions and instruction strings.

Model history for this slot:
- v0.1.0: Qwen2.5-7B-Instruct-4bit (~4.5GB)
- v0.1.2+: GLM-4-32B-0414-4bit (~18GB) — stronger reasoning, better routing

Falls back to placeholder mode if mlx-lm is not installed.
"""

import os

from src.models.base import BaseModel
from src.logger import log_event

# Model config — default (MLX) model ID. Overridden per-backend via _BACKEND_MODEL_IDS.
MODEL_ID = "mlx-community/GLM-4-32B-0414-4bit"
MEMORY_ESTIMATE_GB = 18.0


class GLMBrain(BaseModel):
    """Main brain / orchestrator model (GLM-4-32B, backend-dispatched)."""

    # Per-backend model identifiers — selected at load time based on the
    # active backend's name. OpenAI is configurable via env for cost control.
    _BACKEND_MODEL_IDS = {
        "mlx": "mlx-community/GLM-4-32B-0414-4bit",
        "ollama": "glm4:32b",
        "openai": os.environ.get("AGENTSTACK_BRAIN_MODEL", "gpt-4o-mini"),
    }

    def __init__(self):
        super().__init__(
            name="GLM-4-32B-0414",
            model_id=MODEL_ID,
            role="orchestrator",
        )
        # Legacy direct-MLX handles, kept only for the import-error fallback path.
        self._model = None
        self._tokenizer = None
        # Backend-managed handle returned by Backend.load(); opaque to this class.
        self._model_handle = None
        # True when running on the legacy direct-mlx_lm path (backends module missing).
        self._legacy_mlx_mode = False

    def load(self):
        """
        Load via the backend abstraction. If src.backends.registry is missing
        (e.g. during partial merge), fall back to the legacy direct mlx_lm path.
        """
        # Try the backend abstraction first
        try:
            from src.backends.registry import get_backend
        except ImportError as e:
            log_event(
                "model_load",
                f"{self.name}: backends module unavailable ({e}); using legacy mlx_lm path",
            )
            self._legacy_mlx_mode = True
            self._legacy_load()
            return

        try:
            self.backend = get_backend()
            backend_model_id = self._BACKEND_MODEL_IDS.get(
                self.backend.name, MODEL_ID
            )
            self.model_id = backend_model_id

            log_event(
                "model_load",
                f"Loading {self.name} via backend={self.backend.name} model={backend_model_id}...",
            )
            self._model_handle = self.backend.load(backend_model_id)
            self.is_loaded = True
            self.placeholder_mode = False
            log_event(
                "model_load",
                f"{self.name} loaded successfully via {self.backend.name}",
            )

        except ImportError as e:
            self.load_error = f"backend dependencies missing: {e}"
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

        except Exception as e:
            self.load_error = f"Load failed: {e}"
            log_event("error", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

    def _legacy_load(self):
        """Direct mlx_lm load — fallback when the backends module is not present."""
        try:
            from mlx_lm import load as mlx_load

            log_event("model_load", f"Loading {self.name} from {MODEL_ID} (legacy)...")
            self._model, self._tokenizer = mlx_load(MODEL_ID)
            self.is_loaded = True
            self.placeholder_mode = False
            log_event("model_load", f"{self.name} loaded (legacy MLX mode)")

        except ImportError as e:
            self.load_error = f"mlx-lm not importable: {e}"
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

        except Exception as e:
            self.load_error = f"Load failed: {e}"
            log_event("error", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

    def unload(self):
        """Unload model and free backend resources."""
        # Backend-managed unload
        if self.backend is not None and self._model_handle is not None:
            try:
                self.backend.unload(self._model_handle)
            except Exception as e:
                log_event("warning", f"{self.name} backend unload failed: {e}")
        self._model_handle = None

        # Legacy MLX cleanup (only when running the legacy path)
        self._model = None
        self._tokenizer = None
        if self._legacy_mlx_mode:
            try:
                import mlx.core as mx
                mx.metal.clear_cache()
            except Exception:
                pass

        super().unload()

    def run(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Process a general reasoning task.

        mode: active agent mode (auto/ask/plan/build) — injected into system prompt
              to modify how the model approaches clarification, planning, and execution.
        """
        if not self.is_loaded:
            self.load()

        if self.placeholder_mode:
            return self._placeholder_response(user_input, context)

        return self._real_inference(user_input, context, mode)

    # Special tokens that signal end-of-response for GLM-4
    _STOP_TOKENS = frozenset([
        "<|endoftext|>", "<|im_end|>", "<|im_start|>",
        "<|user|>", "<|assistant|>", "<|system|>", "<|observation|>",
    ])

    def _build_prompt(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Build the full prompt string from messages.

        For the MLX backend (and legacy mlx_lm path) we apply the GLM chat
        template via the tokenizer. For Ollama/OpenAI, chat templating is
        the backend's responsibility — we hand back a plain composite of
        system + user content and let the backend wrap it. Mode instruction
        is prepended first so it takes priority over the base prompt rules.
        """
        from src.modes import get_mode_instruction

        # ── Mode instruction (prepended, takes priority) ───────────────────
        # get_mode_instruction returns "" for "auto" — no change to base behavior.
        mode_block = get_mode_instruction(mode)

        base_prompt = (
            "---\n"
            "role: brain/orchestrator\n"
            "model: GLM-4-32B-0414\n"
            "hw: M5-Pro/64GB\n"
            "style: [concise, direct, accurate]\n"
            "rules:\n"
            "  - answer clearly, no filler or padding\n"
            "  - admit uncertainty rather than guess\n"
            "  - use bullet points for lists, prose for explanations\n"
            "  - be specific and actionable\n"
            "---"
        )

        system_msg = mode_block + base_prompt
        if context:
            system_msg += f"\n\nContext:\n{context}"

        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_input},
        ]

        # Non-MLX backends handle their own chat formatting — just give them
        # a clearly-delimited system/user composite. The backend is expected
        # to translate this for its native protocol (Ollama chat API, OpenAI
        # chat completions, etc.).
        backend_name = getattr(self.backend, "name", None) if self.backend else None
        if not self._legacy_mlx_mode and backend_name and backend_name != "mlx":
            return f"{system_msg}\n\n{user_input}"

        # MLX path (backend or legacy) — apply GLM's chat template.
        # The backend handle for MLX wraps the tokenizer; legacy path uses
        # the tokenizer attribute directly.
        tokenizer = self._tokenizer
        if tokenizer is None and self._model_handle is not None:
            tokenizer = getattr(self._model_handle, "tokenizer", None)
            if tokenizer is None and isinstance(self._model_handle, tuple) and len(self._model_handle) >= 2:
                tokenizer = self._model_handle[1]

        if tokenizer is not None:
            try:
                return tokenizer.apply_chat_template(
                    messages,
                    tokenize=False,
                    add_generation_prompt=True,
                )
            except Exception:
                pass

        # Manual fallback prompt format
        return (
            f"<|system|>\n{system_msg}<|endoftext|>\n"
            f"<|user|>\n{user_input}<|endoftext|>\n"
            f"<|assistant|>\n"
        )

    def _clean_response(self, text: str) -> str:
        """Strip any leaked special tokens from a completed response."""
        text = text.strip()
        for token in self._STOP_TOKENS:
            if token in text:
                text = text.split(token)[0].strip()
        return text

    def _real_inference(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Run actual inference. Routes through the backend abstraction when
        one is attached; otherwise uses the legacy direct mlx_lm path.

        Uses stream_generate when a stream callback is set (live token output),
        otherwise falls back to the blocking generate call.
        """
        prompt = self._build_prompt(user_input, context, mode)

        if self._stream_callback:
            return self._stream_inference(prompt)

        # Backend dispatch
        if self.backend is not None and self._model_handle is not None:
            response = self.backend.generate(
                self._model_handle, prompt, max_tokens=2048
            )
            return self._clean_response(response)

        # Legacy direct mlx_lm path
        from mlx_lm import generate
        response = generate(
            self._model, self._tokenizer, prompt=prompt, max_tokens=2048
        )
        return self._clean_response(response)

    def _stream_inference(self, prompt: str) -> str:
        """
        Stream tokens one at a time, emitting each via the stream callback.
        Returns the complete response string when done.

        Routes through the backend's stream_generate when a backend is
        attached, falling back to direct mlx_lm.stream_generate otherwise.
        """
        full_response = ""

        # Pick the appropriate token iterator
        if self.backend is not None and self._model_handle is not None:
            token_iter = self.backend.stream_generate(
                self._model_handle, prompt, max_tokens=2048
            )
        else:
            from mlx_lm import stream_generate
            token_iter = stream_generate(
                self._model,
                self._tokenizer,
                prompt=prompt,
                max_tokens=2048,
            )

        for result in token_iter:
            # Backends yield raw strings; legacy mlx_lm yields GenerationResult
            # objects with a .text attribute. Handle both.
            if isinstance(result, str):
                token = result
            else:
                token = result.text if hasattr(result, "text") else str(result)

            # Check for stop tokens — cut off cleanly
            stop_hit = False
            for stop in self._STOP_TOKENS:
                if stop in token:
                    token = token.split(stop)[0]
                    stop_hit = True
                    break

            if token:
                full_response += token
                self._emit_token(token)

            if stop_hit or self._is_cancelled():
                break

        return full_response.strip()

    def _placeholder_response(self, user_input: str, context: str = "") -> str:
        """Return a structured placeholder when real model is unavailable."""
        reason = self.load_error if self.load_error else "unknown reason"
        return f"Placeholder mode — {reason}"

    def get_memory_estimate_gb(self) -> float:
        return MEMORY_ESTIMATE_GB
