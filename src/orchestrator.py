"""
Orchestrator V2 for the Local Agentic AI System.

Major upgrade from V1:
- Shared conversation context across all models
- Multi-model chain execution (brain → coder → vision pipelines)
- Smarter routing with confidence scoring and ambiguity handling
- Image path tracking for vision tasks
- Brain-as-router for ambiguous queries

V3 additions:
- API fallback layer: routes to Claude API when a local model fails
- FALLBACK_ENABLED flag in config to toggle on/off

This is the central coordinator that:
1. Takes user input
2. Routes it through the smart classifier
3. Manages model memory (loads/unloads to stay within 64GB)
4. Optionally chains multiple models together
5. Dispatches to the correct model(s)
6. Maintains shared context across all models
7. Logs everything
8. Falls back to API if local model fails (V3)
"""

import contextlib
import gc

from src.config import FALLBACK_ENABLED, SYSTEM_NAME, VERSION
from src.context import SharedContext
from src.logger import log_event, log_interaction
from src.models.api_fallback import APIFallback
from src.models.bge_retrieval import BGERetrieval
from src.models.glm_brain import GLMBrain
from src.models.qwen_coder import QwenCoder
from src.models.qwen_vision import QwenVision
from src.router import classify_task, get_model_key_for_task, is_followup

# Maximum memory budget in GB for loaded models.
MEMORY_BUDGET_GB = 48.0

# Models that are "lightweight" and can stay resident.
LIGHTWEIGHT_KEYS = {"retrieval"}

# ─── Chain Definitions ──────────────────────────────────────────────────────
# Multi-model pipelines: each step gets the output of the previous step
# as context, plus the original user input.

CHAINS = {
    "code_review": {
        "description": "Brain analyzes → Coder implements → Brain reviews",
        "steps": [
            {
                "model": "brain",
                "prompt_template": "Analyze this request and break it down into clear coding steps:\n\n{input}",
            },
            {"model": "coder", "prompt_template": "{input}\n\nPlan from analysis:\n{prev_output}"},
            {
                "model": "brain",
                "prompt_template": "Review this code implementation for correctness and suggest improvements:\n\n{prev_output}",
            },
        ],
    },
    "vision_then_code": {
        "description": "Vision analyzes image → Coder acts on analysis",
        "steps": [
            {"model": "vision", "prompt_template": "{input}"},
            {
                "model": "coder",
                "prompt_template": "Based on this image analysis, implement what's needed:\n\nAnalysis: {prev_output}\n\nOriginal request: {input}",
            },
        ],
    },
    "deep_explain": {
        "description": "Brain explains → Brain reflects and expands",
        "steps": [
            {
                "model": "brain",
                "prompt_template": "Explain the following clearly and thoroughly:\n\n{input}",
            },
            {
                "model": "brain",
                "prompt_template": "You just gave this explanation:\n\n{prev_output}\n\nNow deepen it — add concrete examples, edge cases, or implications the user should know.",
            },
        ],
    },
}


class Orchestrator:
    """
    Main system orchestrator V2.

    Manages the full lifecycle of a request with shared context
    and multi-model chain support.
    """

    def __init__(self):
        self.models = {
            "brain": GLMBrain(),
            "coder": QwenCoder(),
            "vision": QwenVision(),
            "retrieval": BGERetrieval(),
            "fallback": APIFallback(),
        }
        self._active_heavy_model = None
        self.context = SharedContext(max_entries=50)
        self._status_callback = None  # TUI sets this for live status updates
        self._stream_model_callback = None  # TUI sets this to update the stream label
        log_event("startup", f"{SYSTEM_NAME} v{VERSION} initialized")

        if FALLBACK_ENABLED:
            log_event("startup", "API fallback layer: ENABLED (Claude API)")

    def set_status_callback(self, callback):
        """Set a callback for live status updates: callback(message, model_key)."""
        self._status_callback = callback
        # Propagate to all models so they can emit status too
        for model in self.models.values():
            model.set_status_callback(callback)

    def set_stream_callback(self, callback):
        """
        Set a callback for streaming token output: callback(token_text).
        Pass None to disable streaming.
        Applied to brain and coder — both support live token streaming.
        Vision and retrieval are excluded (not token-generative in the same way).
        """
        self.models["brain"].set_stream_callback(callback)
        self.models["coder"].set_stream_callback(callback)

    def set_stream_model_callback(self, callback):
        """
        Set a callback fired right before a model begins generating a response:
            callback(model_name: str, model_key: str)
        The TUI uses this to show the correct model name in the stream label,
        since routing happens inside the orchestrator after the TUI submits input.
        """
        self._stream_model_callback = callback

    def set_cancel_event(self, event):
        """
        Propagate a cancellation event to all models.
        When the event is set (threading.Event.set()), any active streaming
        loop will break on the next token and return the partial response.
        Pass None to clear after a request completes.
        """
        for model in self.models.values():
            model.set_cancel_event(event)

    def _emit_stream_model(self, model_name: str, model_key: str):
        """Notify the TUI which model is about to stream."""
        if self._stream_model_callback:
            with contextlib.suppress(Exception):
                self._stream_model_callback(model_name, model_key)

    def _emit_status(self, message: str, model_key: str = ""):
        """Push a status update to the TUI (if callback is set)."""
        if self._status_callback:
            # Never let status updates break the pipeline
            with contextlib.suppress(Exception):
                self._status_callback(message, model_key)

    # ─── Memory Management ──────────────────────────────────────────────

    def _ensure_model_loaded(self, model_key: str):
        """
        Make sure the requested model is loaded, unloading others if necessary.
        Only one heavy model at a time; lightweight models stay resident.
        """
        model = self.models[model_key]

        if model.is_loaded:
            return

        if model_key in LIGHTWEIGHT_KEYS:
            self._emit_status(f"Loading {model.name}", model_key)
            model.load()
            return

        # Heavy model — unload any other heavy model first
        if self._active_heavy_model and self._active_heavy_model != model_key:
            old_model = self.models[self._active_heavy_model]
            if old_model.is_loaded:
                self._emit_status(f"Swapping to {model.name}", model_key)
                log_event(
                    "memory",
                    f"Swapping: unloading {old_model.name} to make room for {model.name}",
                    {"unloading": self._active_heavy_model, "loading": model_key},
                )
                old_model.unload()

                # Force-free MLX Metal GPU memory before loading the next model.
                # Without this, Metal keeps cached buffers alive and both models
                # end up occupying unified memory simultaneously → OOM crash.
                gc.collect()
                try:
                    import mlx.core as mx

                    mx.metal.clear_cache()
                    log_event("memory", "Cleared MLX Metal cache")
                except Exception:
                    pass

        self._emit_status(f"Loading {model.name}", model_key)
        model.load()
        self._active_heavy_model = model_key

    # ─── Brain-as-Router ────────────────────────────────────────────────

    def _brain_route(self, user_input: str) -> str:
        """
        Use the brain model to decide routing for ambiguous queries.
        Returns a task type string.
        Streaming is disabled for routing calls — they are internal.
        """
        self._ensure_model_loaded("brain")
        brain = self.models["brain"]

        if brain.placeholder_mode:
            return "general"  # Can't use brain for routing in placeholder mode

        routing_prompt = (
            "---\n"
            "task: classify_request\n"
            "output: one word — the category name, nothing else\n"
            "categories:\n"
            "  general: questions, explanations, reasoning, planning, conversation\n"
            "  code: write/edit/debug/read code or files\n"
            "  vision: analyze image, screenshot, photo, UI design\n"
            "  retrieval: search stored notes, knowledge base, documents\n"
            "---\n\n"
            f"Request: {user_input}\n\n"
            "Category:"
        )

        # Temporarily disable streaming — routing is an internal call
        saved_callback = brain._stream_callback
        brain.set_stream_callback(None)

        try:
            response = brain.run(routing_prompt)
            category = response.strip().lower().split()[0] if response else "general"
            if category in ("general", "code", "vision", "retrieval"):
                log_event("route", f"Brain routed to: {category}")
                return category
        except Exception as e:
            log_event("error", f"Brain routing failed: {e}")
        finally:
            brain.set_stream_callback(saved_callback)  # Always restore

        return "general"

    # ─── Single Model Dispatch ──────────────────────────────────────────

    def _dispatch_single(
        self, user_input: str, model_key: str, task_type: str, mode: str = "auto"
    ) -> dict:
        """
        Run a single model and return the result.

        mode: passed through to model.run() so the model's system prompt
              is modified according to the active agent mode.
        """
        model = self.models.get(model_key)

        if model is None:
            log_event("error", f"No model found for key '{model_key}'")
            return {
                "task_type": task_type,
                "model_used": "none",
                "response": "Error: No model available for this task type.",
                "success": False,
            }

        self._ensure_model_loaded(model_key)

        # ─── Context injection ──────────────────────────────────────────
        # Vision gets image path, others get retrieval context + shared history
        retrieved_context = ""
        image_path = ""

        if task_type == "vision":
            # Check for pending image from /image command
            pending = self.context.consume_pending_image()
            if pending:
                image_path = pending
                self._emit_status("Analyzing image", model_key)
        elif task_type != "retrieval":
            # Inject retrieval context if available
            retrieval_model = self.models["retrieval"]
            if (
                retrieval_model.is_loaded
                and not retrieval_model.placeholder_mode
                and retrieval_model.get_store_count() > 0
            ):
                self._emit_status("Searching knowledge base", "retrieval")
                retrieved_context = retrieval_model.run(user_input)
                log_event("retrieval", f"Injecting context for {task_type} task")

        # Inject shared conversation context for continuity
        shared_summary = self.context.get_summary(last_n=5)
        if shared_summary and task_type != "vision":
            if retrieved_context:
                retrieved_context = f"{shared_summary}\n\n{retrieved_context}"
            else:
                retrieved_context = shared_summary

        # For vision, pass image_path as the context parameter
        context_param = image_path if task_type == "vision" else retrieved_context

        # ─── Dispatch ───────────────────────────────────────────────────
        log_event("dispatch", f"Sending to {model.name}", {"task_type": task_type})
        self._emit_status("Generating response", model_key)
        # Signal the TUI which model is about to stream so it can set the correct label
        self._emit_stream_model(model.name, model_key)

        fallback_used = False
        local_error_msg: str | None = None
        try:
            # ── Mode is passed to the model so it can modify its system prompt ──
            response = model.run(user_input, context=context_param, mode=mode)
            self._emit_status("Finishing up", model_key)
            success = True
        except Exception as e:
            response = None
            success = False
            local_error_msg = str(e)
            log_event("error", f"Model execution failed: {local_error_msg}")

        # ─── API Fallback (V3) ───────────────────────────────────────────
        # If local model failed AND fallback is enabled, try Claude API.
        # Vision tasks are excluded — API cannot see local image files.
        if not success and FALLBACK_ENABLED and task_type != "vision":
            self._emit_status("Local model failed — trying API fallback", "fallback")
            log_event("fallback", f"Local model failed ({model.name}) — routing to API fallback")

            fallback_model = self.models["fallback"]
            if not fallback_model.is_loaded:
                fallback_model.load()

            try:
                # Pass mode to fallback too — Claude should respect the active mode
                response = fallback_model.run(user_input, context=retrieved_context, mode=mode)
                fallback_used = True
                success = True
                log_event("fallback", "API fallback responded successfully")
                self._emit_status("Finishing up", "fallback")
            except Exception as fe:
                response = (
                    f"Both local model and API fallback failed.\n"
                    f"Local error: {local_error_msg}\n"
                    f"Fallback error: {fe!s}"
                )
                log_event("error", f"API fallback also failed: {fe}")
        elif not success:
            # Fallback disabled, or vision task (API can't see local image files)
            if task_type == "vision":
                response = "Error during vision inference. The API fallback is not available for image tasks — it cannot access local files."
            else:
                response = (
                    "Error during model execution: local model failed and API fallback is disabled."
                )

        # Log the interaction
        log_interaction(
            user_input=user_input,
            task_type=task_type,
            model_used=model.name if not fallback_used else self.models["fallback"].name,
            output=response,
            retrieved_context=retrieved_context,
            fallback_used=fallback_used,
            success=success,
            metadata={"placeholder_mode": model.placeholder_mode, "image_path": image_path},
        )

        return {
            "task_type": task_type,
            "model_used": model.name if not fallback_used else self.models["fallback"].name,
            "response": response,
            "success": success,
            "fallback_used": fallback_used,
        }

    # ─── Chain Execution ────────────────────────────────────────────────

    def run_chain(self, chain_name: str, user_input: str, mode: str = "auto") -> dict:
        """
        Execute a multi-model chain.

        Each step runs a model, and its output becomes {prev_output}
        for the next step. Returns a combined result.
        """
        chain = CHAINS.get(chain_name)
        if not chain:
            return {
                "task_type": "chain",
                "model_used": "none",
                "response": f"Unknown chain: {chain_name}. Available: {', '.join(CHAINS.keys())}",
                "success": False,
            }

        log_event("chain", f"Starting chain: {chain_name} ({chain['description']})")
        self._emit_status(f"Starting chain: {chain_name}", "brain")

        prev_output = ""
        all_responses = []
        models_used = []

        for i, step in enumerate(chain["steps"]):
            model_key = step["model"]
            template = step["prompt_template"]
            self._emit_status(f"Chain step {i+1}/{len(chain['steps'])}: {model_key}", model_key)

            # Fill in the template
            prompt = template.format(
                input=user_input,
                prev_output=prev_output,
            )

            log_event("chain", f"Step {i+1}/{len(chain['steps'])}: {model_key}")

            # Dispatch to this model — chains respect the active mode too
            result = self._dispatch_single(
                prompt, model_key, step.get("task_type", "general"), mode=mode
            )

            prev_output = result["response"]
            all_responses.append(
                {
                    "step": i + 1,
                    "model": model_key,
                    "model_name": result["model_used"],
                    "response": result["response"],
                    "success": result["success"],
                }
            )
            models_used.append(result["model_used"])

            # Record in shared context
            self.context.add(
                role="assistant",
                content=result["response"],
                model_key=model_key,
                model_name=result["model_used"],
                task_type=f"chain:{chain_name}:step{i+1}",
            )

            if not result["success"]:
                log_event("chain", f"Chain {chain_name} failed at step {i+1}")
                break

        # Build combined response
        combined = []
        for resp in all_responses:
            combined.append(f"── Step {resp['step']}: {resp['model_name']} ──")
            combined.append(resp["response"])
            combined.append("")

        return {
            "task_type": f"chain:{chain_name}",
            "model_used": " → ".join(models_used),
            "response": "\n".join(combined),
            "success": all(r["success"] for r in all_responses),
            "chain_steps": all_responses,
        }

    # ─── Main Process ───────────────────────────────────────────────────

    def process(self, user_input: str, mode: str = "auto") -> dict:
        """
        Process a user request end-to-end.

        mode: active agent mode (auto/ask/plan/build) from the TUI mode selector.
              Flows through dispatch into every model's system prompt.

        Flow:
        1. Check for follow-ups
        2. Classify with confidence scoring
        3. If ambiguous, use brain to decide
        4. Dispatch to the right model with shared context and mode
        5. Record in shared context
        """
        # Record user input in shared context
        self.context.add(role="user", content=user_input)
        self._emit_status("Classifying request", "brain")

        # ─── Follow-up detection ────────────────────────────────────────
        last_model = self.context.get_last_model_key()
        if is_followup(user_input) and last_model:
            task_type = "followup"
            model_key = last_model
            self._emit_status("Following up", model_key)
            log_event("route", f"Follow-up detected, routing to previous model: {model_key}")

            result = self._dispatch_single(user_input, model_key, task_type, mode=mode)
            self.context.add(
                role="assistant",
                content=result["response"],
                model_key=model_key,
                model_name=result["model_used"],
                task_type=task_type,
            )
            return result

        # ─── Smart classification ───────────────────────────────────────
        classification = classify_task(user_input)
        task_type = classification["task_type"]
        confidence = classification["confidence"]
        ambiguous = classification["ambiguous"]

        # If ambiguous and brain is available, let brain decide
        if ambiguous:
            self._emit_status("Routing — asking brain", "brain")
            log_event("route", "Ambiguous classification — asking brain to decide")
            task_type = self._brain_route(user_input)

        model_key = get_model_key_for_task(task_type)
        self._emit_status(f"Routing to {model_key}", model_key)

        # ─── Dispatch ───────────────────────────────────────────────────
        result = self._dispatch_single(user_input, model_key, task_type, mode=mode)

        # Add confidence info to result
        result["confidence"] = confidence
        result["ambiguous"] = ambiguous
        result["route_reason"] = classification.get("reason", "")

        # Record in shared context
        self.context.add(
            role="assistant",
            content=result["response"],
            model_key=model_key,
            model_name=result["model_used"],
            task_type=task_type,
        )

        return result

    # ─── Image Handling ─────────────────────────────────────────────────

    def set_image(self, image_path: str):
        """Set an image path for the next vision request."""
        self.context.set_pending_image(image_path)

    # ─── Status & Info ──────────────────────────────────────────────────

    def get_status(self) -> dict:
        """Return the current status of all models."""
        return {
            key: {
                "name": model.name,
                "role": model.role,
                "loaded": model.is_loaded,
                "placeholder": model.placeholder_mode,
                "load_error": getattr(model, "load_error", ""),
                "memory_gb": model.get_memory_estimate_gb(),
            }
            for key, model in self.models.items()
        }

    def get_memory_usage(self) -> float:
        """Estimate current memory usage of loaded models in GB."""
        total = 0.0
        for model in self.models.values():
            if model.is_loaded and not model.placeholder_mode:
                total += model.get_memory_estimate_gb()
        return total

    def get_available_chains(self) -> dict:
        """Return available chain definitions."""
        return {name: chain["description"] for name, chain in CHAINS.items()}

    def shutdown(self):
        """Unload all models and shut down."""
        for model in self.models.values():
            if model.is_loaded:
                model.unload()
        log_event("shutdown", f"{SYSTEM_NAME} shut down")
