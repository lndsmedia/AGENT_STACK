"""
Base model interface for the Local Agentic AI System.

All model implementations (placeholders and real) must follow this interface.
This ensures models can be swapped without changing orchestration logic.
"""

import gc
from abc import ABC, abstractmethod


class BaseModel(ABC):
    """Abstract base class for all models in the system."""

    def __init__(self, name: str, model_id: str, role: str):
        self.name = name
        self.model_id = model_id
        self.role = role
        self.is_loaded = False
        self.placeholder_mode = False  # True if real model unavailable
        self.load_error = ""  # Why placeholder mode, if applicable
        self._status_callback = None  # For live status updates to TUI
        self._stream_callback = None  # For streaming token output to TUI
        self._cancel_event = None     # threading.Event — set by TUI on ESC to interrupt streaming
        # The backend driver for this model (mlx, ollama, openai).
        # Subclasses set this during load().
        self.backend = None

    def set_status_callback(self, callback):
        """Set a callback for live status updates: callback(message, model_key)."""
        self._status_callback = callback

    def _emit_status(self, message: str):
        """Push a status update to the TUI."""
        if self._status_callback:
            try:
                self._status_callback(message, self.role)
            except Exception:
                pass

    def set_stream_callback(self, callback):
        """
        Set a callback for streaming token output: callback(token_text).
        Pass None to disable streaming.
        """
        self._stream_callback = callback

    def set_cancel_event(self, event):
        """
        Set the cancellation event for this model.
        When the event is set (via threading.Event.set()), any active
        streaming loop will break on the next token and return what it has.
        Pass None to clear.
        """
        self._cancel_event = event

    def _is_cancelled(self) -> bool:
        """Check whether the active generation should be interrupted."""
        return self._cancel_event is not None and self._cancel_event.is_set()

    def _emit_token(self, token: str):
        """Push a generated token to the TUI during streaming."""
        if self._stream_callback:
            try:
                self._stream_callback(token)
            except Exception:
                pass

    def load(self):
        """
        Load the model into memory.
        Override this for real MLX model loading.
        """
        self.is_loaded = True
        print(f"[MODEL] Loaded: {self.name}")

    def unload(self):
        """
        Unload the model from memory.
        Important for staying within 64GB constraint.
        Subclasses should override to delete the actual model object.
        """
        self.is_loaded = False
        gc.collect()  # Help free memory after unload
        print(f"[MODEL] Unloaded: {self.name}")

    @abstractmethod
    def run(self, user_input: str, context: str = "") -> str:
        """
        Run inference on the given input.

        Parameters:
            user_input: The user's query or task
            context:    Optional retrieved context (from RAG)

        Returns:
            The model's response as a string
        """
        pass

    def get_memory_estimate_gb(self) -> float:
        """
        Return estimated memory usage in GB when loaded.
        Override in subclasses with real estimates.
        """
        return 0.0

    def __repr__(self):
        status = "loaded" if self.is_loaded else "not loaded"
        mode = " [placeholder]" if self.placeholder_mode else ""
        return f"<{self.name} ({self.role}) [{status}]{mode}>"
