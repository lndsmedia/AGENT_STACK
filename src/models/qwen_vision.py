"""
Qwen2.5-VL 3B Instruct — Vision Specialist.

Uses mlx-vlm for vision-language inference on Apple Silicon.
Lightweight model (~2-3GB) that can coexist with other models in memory.

FIXED: Now properly validates image paths and passes them to mlx-vlm.
The previous version would hallucinate image content when no real image
was provided — this version explicitly checks the file exists.

Falls back to placeholder mode if mlx-vlm is not installed.
"""

import os
import platform
from src.models.base import BaseModel
from src.logger import log_event

# Model config
MODEL_ID = "Qwen/Qwen2.5-VL-3B-Instruct"
MEMORY_ESTIMATE_GB = 3.0

# Supported image formats
SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}


def _is_mlx_vision_available() -> bool:
    """
    Vision is currently MLX-only (mlx-vlm). Return True only when we're
    on a platform where mlx-vlm can plausibly run and the package imports.
    """
    # mlx-vlm requires Apple Silicon (macOS, arm64)
    if platform.system() != "Darwin":
        return False
    try:
        import mlx_vlm  # noqa: F401
    except ImportError:
        return False
    return True


class QwenVision(BaseModel):
    """Vision specialist model (Qwen2.5-VL 3B via mlx-vlm)."""

    def __init__(self):
        super().__init__(
            name="Qwen2.5-VL 3B Instruct",
            model_id=MODEL_ID,
            role="vision_specialist",
        )
        self._model = None
        self._processor = None
        self._config = None

    @staticmethod
    def is_available() -> bool:
        """
        True when MLX-VLM vision can run on this machine.
        Vision is currently MLX-only (Apple Silicon); other platforms are
        placeholder-only until Ollama llava support lands.
        """
        return _is_mlx_vision_available()

    def load(self):
        """Load the model via mlx-vlm. MLX-only — placeholder elsewhere."""
        # Short-circuit on non-Mac so users get a clear, actionable message
        # instead of a confusing ImportError stack.
        if platform.system() != "Darwin":
            self.load_error = (
                "Vision is currently MLX-only. On Linux/Windows, vision tasks "
                "will return this message. Vision support for Ollama (llava etc.) "
                "is on the roadmap."
            )
            log_event("model_load", f"{self.name} → placeholder: non-Mac platform")
            self.is_loaded = True
            self.placeholder_mode = True
            return

        try:
            from mlx_vlm import load as vlm_load

            log_event("model_load", f"Loading {self.name} from {MODEL_ID}...")
            self._model, self._processor = vlm_load(MODEL_ID)
            self.is_loaded = True
            self.placeholder_mode = False
            log_event("model_load", f"{self.name} loaded successfully (real MLX-VLM mode)")

        except ImportError as e:
            self.load_error = (
                f"mlx-vlm not importable: {e}. Vision is currently MLX-only. "
                "Install with: pip install mlx-vlm (Apple Silicon required)."
            )
            log_event("model_load", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

        except Exception as e:
            self.load_error = f"Load failed: {e}"
            log_event("error", f"{self.name} → placeholder: {self.load_error}")
            self.is_loaded = True
            self.placeholder_mode = True

    def unload(self):
        """Unload model and free MLX Metal memory."""
        self._model = None
        self._processor = None
        self._config = None
        try:
            import mlx.core as mx
            mx.metal.clear_cache()
        except Exception:
            pass
        super().unload()

    def _validate_image_path(self, path: str) -> tuple[bool, str]:
        """
        Validate that an image path exists and is a supported format.
        Returns (is_valid, message).
        """
        if not path:
            return False, "No image path provided"

        # Expand user home dir and resolve path
        expanded = os.path.expanduser(path.strip())

        if not os.path.exists(expanded):
            return False, f"Image file not found: {expanded}"

        if not os.path.isfile(expanded):
            return False, f"Path is not a file: {expanded}"

        ext = os.path.splitext(expanded)[1].lower()
        if ext not in SUPPORTED_FORMATS:
            return False, f"Unsupported image format '{ext}'. Supported: {', '.join(sorted(SUPPORTED_FORMATS))}"

        return True, expanded

    def _extract_image_path(self, text: str) -> tuple[str, str]:
        """
        Extract an image path from user input text.
        Returns (clean_query, image_path).

        Handles formats like:
        - "analyze /path/to/image.png"
        - "what is in this image: /path/to/image.jpg"
        - "/path/to/screenshot.png what do you see?"
        """
        words = text.split()
        image_path = ""
        clean_words = []

        for word in words:
            # Check if this word looks like a file path with an image extension
            expanded = os.path.expanduser(word.strip())
            ext = os.path.splitext(expanded)[1].lower()
            if ext in SUPPORTED_FORMATS:
                image_path = expanded
            else:
                clean_words.append(word)

        clean_query = " ".join(clean_words).strip()
        if not clean_query:
            clean_query = "Describe what you see in this image. Be specific and detailed."

        return clean_query, image_path

    def run(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Process a vision task.

        The 'context' parameter is used to pass an image file path.
        If context is empty, we try to extract a path from user_input.
        If no valid image is found, we return a clear error instead of hallucinating.

        mode is accepted for interface consistency — vision behavior is not mode-modified.
        """
        if not self.is_loaded:
            self.load()

        if self.placeholder_mode:
            return self._placeholder_response(user_input, context)

        # Determine image path — context takes priority, then extract from input
        image_path = context.strip() if context else ""

        if image_path:
            query = user_input
        else:
            query, image_path = self._extract_image_path(user_input)

        # Validate the image
        if image_path:
            is_valid, result = self._validate_image_path(image_path)
            if is_valid:
                image_path = result  # Use the expanded/resolved path
            else:
                return f"⚠ Vision Error: {result}\n\nPlease provide a valid image path. Use: /image <path> <question>"
        else:
            return (
                "⚠ No image provided.\n\n"
                "To analyze an image, use:\n"
                "  /image /path/to/image.png What do you see?\n"
                "  /image ~/Desktop/screenshot.png Describe this UI\n\n"
                "I need a real image file to analyze — I won't guess or make things up."
            )

        return self._real_inference(query, image_path)

    def _real_inference(self, user_input: str, image_path: str) -> str:
        """Run actual vision inference via mlx-vlm with a validated image."""
        from mlx_vlm import generate as vlm_generate
        from mlx_vlm.prompt_utils import apply_chat_template
        from mlx_vlm.utils import load_config

        log_event("vision", f"Analyzing image: {image_path}")

        # ── YAML front matter prompt ─────────────────────────────────────
        # Prepend compact metadata so the model knows its role without
        # a lengthy prose preamble — token-efficient and clear.
        front_matter = (
            "---\n"
            "role: vision_specialist\n"
            "model: Qwen2.5-VL-3B\n"
            "rules: [be specific, describe what you actually see, no guessing]\n"
            "---\n\n"
        )
        augmented_query = front_matter + user_input

        try:
            # Load config if needed
            if self._config is None:
                self._config = load_config(MODEL_ID)

            # Build the prompt using proper chat template
            prompt = apply_chat_template(
                self._processor,
                self._config,
                augmented_query,
                num_images=1,
            )

            response = vlm_generate(
                self._model,
                self._processor,
                prompt=prompt,
                image=image_path,
                max_tokens=1024,
                verbose=False,
            )
        except Exception as e:
            log_event("error", f"Vision inference failed: {e}")
            # Try simpler call format as fallback
            try:
                response = vlm_generate(
                    self._model,
                    self._processor,
                    prompt=user_input,
                    image=image_path,
                    max_tokens=1024,
                )
            except Exception as e2:
                return f"⚠ Vision inference error: {str(e2)}\n\nThe image was found but the model failed to process it."

        # Clean up output — remove special tokens that leak into output
        response = response.strip()
        for token in ["<|endoftext|>", "<|im_end|>", "<|im_start|>", "<|vision_start|>", "<|vision_end|>"]:
            if token in response:
                response = response.split(token)[0].strip()
        return response

    def _placeholder_response(self, user_input: str, context: str = "") -> str:
        """Return a structured placeholder when real model is unavailable."""
        # On non-Mac we give a clear, actionable explanation rather than a
        # raw error string — vision is MLX-only at the moment.
        if platform.system() != "Darwin":
            return (
                "Vision is currently MLX-only. On Linux/Windows, vision tasks "
                "will return this message. Vision support for Ollama (llava etc.) "
                "is on the roadmap."
            )
        reason = self.load_error if self.load_error else "unknown reason"
        return (
            f"Vision placeholder mode — {reason}\n\n"
            "Vision is currently MLX-only. Install mlx-vlm on Apple Silicon "
            "to enable: pip install mlx-vlm"
        )

    def get_memory_estimate_gb(self) -> float:
        return MEMORY_ESTIMATE_GB
