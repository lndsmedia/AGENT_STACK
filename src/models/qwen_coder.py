"""
Qwen3.6-35B-A3B — Coding Specialist with File Tools.

Uses mlx-lm for local inference on Apple Silicon (4-bit quantized, ~18GB).
MoE architecture: 35B total parameters, 3B active per token — fast inference
despite large parameter count. Vision-capable (image-text-to-text).
Has an agent loop that can create, read, edit, move, delete, and list files.

Model history for the coder slot:
- v0.0.x: Qwen2.5-Coder-14B-Instruct-4bit (~8GB)
- v0.1.0: Qwen2.5-Coder-32B-Instruct-4bit (~20GB)
- v0.1.2: Qwen3-Coder-Next-4bit (~14GB, 80B MoE / 3B active)
- v0.2.0: Qwen3.6-35B-A3B-4bit (~18GB, 35B MoE / 3B active, vision-capable)

Falls back to placeholder mode if mlx-lm is not installed.
"""

import json
import os
import re
from src.models.base import BaseModel
from src.logger import log_event
from src.tools.file_tools import TOOL_FUNCTIONS

# Model config — default (MLX) model ID. Overridden per-backend via _BACKEND_MODEL_IDS.
MODEL_ID = "mlx-community/Qwen3.6-35B-A3B-4bit"
MEMORY_ESTIMATE_GB = 18.0

# Maximum tool-use rounds to prevent infinite loops
MAX_TOOL_ROUNDS = 10

# System prompt — YAML front matter header followed by minimal tool spec.
# Front matter encodes role/rules compactly; saves ~40% tokens vs prose.
SYSTEM_PROMPT = """\
---
role: coding_specialist_and_file_manager
model: Qwen3.6-35B-A3B
hw: M5-Pro/64GB
workspace: ~/  (full home directory access)
tools: [write_file, read_file, edit_file, move_file, delete_file, make_directory, list_files]
rules:
  - ALWAYS use tools for file/folder operations — never give the user code to run themselves
  - Use ~/path or full absolute paths (e.g. ~/Desktop/file.txt)
  - create/write/make file → write_file
  - view/read/show → read_file
  - change/fix/edit text in file → read_file then edit_file
  - move/rename/organize → move_file
  - delete/remove/trash → delete_file (moves to Trash, recoverable)
  - new folder/directory → make_directory
  - list/show files → list_files (use recursive=true for subdirectories)
  - for organize/sort tasks: list_files → read each file if needed → move_file to rename/reorder
  - summarize every action taken in plain English after tool calls
  - write clean, well-commented code when writing scripts or programs
---

TOOL CALL FORMAT — wrap JSON in <tool_call> tags:
<tool_call>
{"name": "move_file", "arguments": {"src_path": "~/Desktop/old.txt", "dst_path": "~/Desktop/new.txt"}}
</tool_call>

TOOLS:
- write_file(file_path, content) — create or overwrite a file
- read_file(file_path) — read file contents
- edit_file(file_path, old_text, new_text) — replace unique text in a file
- move_file(src_path, dst_path) — move or rename a file/folder
- delete_file(file_path) — move to Trash (recoverable)
- make_directory(dir_path) — create a new folder
- list_files(directory, pattern, recursive) — list files in a directory"""


class QwenCoder(BaseModel):
    """Coding specialist model with file operation tools (Qwen3.6-35B-A3B, backend-dispatched)."""

    # Per-backend model identifiers — selected at load time based on the
    # active backend's name. OpenAI is configurable via env for cost control.
    _BACKEND_MODEL_IDS = {
        "mlx": "mlx-community/Qwen3.6-35B-A3B-4bit",
        "ollama": "qwen2.5-coder:32b",
        "openai": os.environ.get("AGENTSTACK_CODER_MODEL", "gpt-4o-mini"),
    }

    def __init__(self):
        super().__init__(
            name="Qwen3.6-35B-A3B",
            model_id=MODEL_ID,
            role="coding_specialist",
        )
        # Legacy direct-MLX handles, kept only for the import-error fallback path.
        self._model = None
        self._tokenizer = None
        # Backend-managed handle returned by Backend.load(); opaque to this class.
        self._model_handle = None
        # True when running on the legacy direct-mlx_lm path (backends module missing).
        self._legacy_mlx_mode = False
        # Conversation history — persists across calls so the model
        # remembers what it did in previous turns.
        self._chat_history = []

    def load(self):
        """
        Load via the backend abstraction. If src.backends.registry is missing
        (e.g. during partial merge), fall back to the legacy direct mlx_lm path.
        """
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
        self._chat_history = []
        if self._legacy_mlx_mode:
            try:
                import mlx.core as mx
                mx.metal.clear_cache()
            except Exception:
                pass

        super().unload()  # Calls gc.collect()

    def run(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        Process a coding/file task with tool use.

        mode: active agent mode — injected as a YAML front matter block
              before the base system prompt. Affects how aggressively the
              coder asks questions vs. assumes vs. plans before acting.
        """
        if not self.is_loaded:
            self.load()

        if self.placeholder_mode:
            return self._placeholder_response(user_input, context)

        return self._agent_loop(user_input, context, mode)

    def _build_prompt(self, messages: list) -> str:
        """
        Format a list of chat messages into a prompt string.

        For the MLX backend (and legacy mlx_lm path) we apply Qwen's chat
        template via the tokenizer. For Ollama/OpenAI, chat formatting is
        the backend's responsibility — we concatenate role-tagged messages
        into a single string and hand them off; the backend translates as
        needed for its native chat API.
        """
        backend_name = getattr(self.backend, "name", None) if self.backend else None
        if not self._legacy_mlx_mode and backend_name and backend_name != "mlx":
            # Non-MLX backends: send a flat role-tagged composite.
            parts = []
            for msg in messages:
                parts.append(f"[{msg['role']}]\n{msg['content']}")
            return "\n\n".join(parts)

        # MLX path (backend or legacy) — apply Qwen's chat template.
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

        # Fallback: manually build ChatML format
        prompt = ""
        for msg in messages:
            prompt += f"<|im_start|>{msg['role']}\n{msg['content']}<|im_end|>\n"
        return prompt + "<|im_start|>assistant\n"

    def _generate_from_messages(self, messages: list) -> str:
        """
        Format messages and run blocking generate.
        Used for intermediate tool-call rounds and when no stream callback is set.

        Routes through the backend abstraction when one is attached,
        otherwise uses the legacy direct mlx_lm path.
        """
        prompt = self._build_prompt(messages)

        if self.backend is not None and self._model_handle is not None:
            response = self.backend.generate(
                self._model_handle, prompt, max_tokens=4096
            )
        else:
            from mlx_lm import generate
            response = generate(
                self._model, self._tokenizer, prompt=prompt, max_tokens=4096
            )

        preview = response[:500].replace("\n", "\\n")
        log_event("mlx_response", f"Got {len(response)} chars: {preview}")
        return response

    def _stream_generate_from_messages(self, messages: list) -> str:
        """
        Format messages and stream tokens via the backend's stream_generate
        (or legacy mlx_lm.stream_generate when backends are unavailable).

        Prose and explanations are emitted live to the TUI.
        Once a code block (```) or <tool_call> block opens, live emission
        stops. For code blocks, a single static "▸ generating..." placeholder
        is emitted so the streaming area doesn't freeze silently — the full
        formatted response with syntax-highlighted code replaces it on
        finalization. Tool call JSON is always fully suppressed.

        Each call starts with fresh emit state — rounds are independent.
        """
        _STOP_TOKENS = ["<|endoftext|>", "<|im_end|>", "<|im_start|>"]
        prompt = self._build_prompt(messages)
        full_response = ""
        emit_enabled = True        # Flipped False once code block or tool call opens
        code_indicator_sent = False  # Emit the placeholder only once per round

        if self.backend is not None and self._model_handle is not None:
            token_iter = self.backend.stream_generate(
                self._model_handle, prompt, max_tokens=4096
            )
        else:
            from mlx_lm import stream_generate
            token_iter = stream_generate(
                self._model,
                self._tokenizer,
                prompt=prompt,
                max_tokens=4096,
            )

        for result in token_iter:
            # Backends yield raw strings; legacy mlx_lm yields GenerationResult
            # objects with a .text attribute. Handle both.
            if isinstance(result, str):
                token = result
            else:
                token = result.text if hasattr(result, "text") else str(result)

            # Trim at stop tokens
            stop_hit = False
            for stop in _STOP_TOKENS:
                if stop in token:
                    token = token.split(stop)[0]
                    stop_hit = True
                    break

            full_response += token

            # Suppress tool call JSON — stop emitting once a <tool_call> opens
            if emit_enabled and "<tool_call>" in full_response:
                emit_enabled = False

            # Once a code block opens, stop streaming raw tokens.
            # Emit one static placeholder so the streaming area shows
            # the coder is still working, then wait for full finalization.
            if emit_enabled and not code_indicator_sent and "```" in full_response:
                emit_enabled = False
                code_indicator_sent = True
                self._emit_token("\n  ▸ generating...")

            if emit_enabled and token:
                self._emit_token(token)

            if stop_hit or self._is_cancelled():
                break

        preview = full_response[:500].replace("\n", "\\n")
        log_event("mlx_response", f"Got {len(full_response)} chars (streamed): {preview}")
        return full_response

    def _parse_tool_calls(self, text: str) -> list:
        """
        Extract tool calls from model output.
        Handles multiple formats the model might use:
        1. <tool_call>{"name": ..., "arguments": ...}</tool_call>
        2. ```json {"name": ..., "arguments": ...} ```
        3. Raw JSON with "name" and "arguments" keys
        """
        calls = []

        # Pattern 1: <tool_call> tags
        pattern1 = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
        for match in pattern1.finditer(text):
            parsed = self._try_parse_json(match.group(1).strip())
            if parsed:
                calls.append(parsed)

        if calls:
            return calls

        # Pattern 2: ```json blocks containing tool-like JSON
        pattern2 = re.compile(
            r"```(?:json)?\s*(\{[^`]*\"name\"[^`]*\"arguments\"[^`]*\})\s*```",
            re.DOTALL,
        )
        for match in pattern2.finditer(text):
            parsed = self._try_parse_json(match.group(1).strip())
            if parsed:
                calls.append(parsed)

        if calls:
            return calls

        # Pattern 3: Bare JSON with tool names we recognize
        pattern3 = re.compile(
            r'\{\s*"name"\s*:\s*"(write_file|read_file|edit_file|list_files)"'
            r'.*?"arguments"\s*:\s*\{.*?\}\s*\}',
            re.DOTALL,
        )
        for match in pattern3.finditer(text):
            parsed = self._try_parse_json(match.group(0))
            if parsed:
                calls.append(parsed)

        return calls

    def _try_parse_json(self, raw: str) -> dict:
        """Try to parse a JSON string, with fallbacks for common issues."""
        raw = raw.strip().strip("`").strip()
        if raw.startswith("json"):
            raw = raw[4:].strip()

        # Direct parse
        try:
            obj = json.loads(raw)
            if "name" in obj and "arguments" in obj:
                return obj
        except json.JSONDecodeError:
            pass

        # Fix single quotes
        try:
            fixed = raw.replace("'", '"')
            obj = json.loads(fixed)
            if "name" in obj and "arguments" in obj:
                return obj
        except json.JSONDecodeError:
            pass

        # Remove trailing commas
        try:
            fixed = re.sub(r",\s*([}\]])", r"\1", raw)
            obj = json.loads(fixed)
            if "name" in obj and "arguments" in obj:
                return obj
        except json.JSONDecodeError:
            pass

        log_event("warning", f"Failed to parse tool call JSON: {raw[:200]}")
        return None

    def _strip_tool_calls(self, text: str) -> str:
        """Remove tool_call blocks from text, leaving only the prose."""
        cleaned = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.DOTALL)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    def _execute_tool(self, tool_call: dict) -> dict:
        """Execute a single tool call and return the result."""
        name = tool_call.get("name", "")
        args = tool_call.get("arguments", {})
        # Emit friendly status for tool execution
        friendly = {
            "write_file": f"Creating {args.get('file_path', 'file')}",
            "read_file": f"Reading {args.get('file_path', 'file')}",
            "edit_file": f"Editing {args.get('file_path', 'file')}",
            "list_files": f"Listing {args.get('directory', 'files')}",
        }
        self._emit_status(friendly.get(name, f"Running {name}"))

        if name not in TOOL_FUNCTIONS:
            return {"status": "error", "message": f"Unknown tool: {name}"}

        func = TOOL_FUNCTIONS[name]
        log_event("tool_call", f"Executing {name}({json.dumps(args)[:200]})")

        try:
            result = func(**args)
            return result
        except TypeError as e:
            return {"status": "error", "message": f"Wrong arguments for {name}: {str(e)}"}
        except Exception as e:
            return {"status": "error", "message": f"Tool execution failed: {str(e)}"}

    def _format_action_summary(self, actions: list) -> str:
        """Create a human-readable summary of all actions taken."""
        if not actions:
            return ""
        lines = ["Actions performed:"]
        for a in actions:
            status = "+" if "FAILED" not in a["summary"] else "x"
            lines.append(f"  [{status}] {a['summary']}")
        return "\n".join(lines)

    def _agent_loop(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        """
        The main agent loop:
        1. Send the user's request (with conversation history for memory)
        2. If the model outputs tool calls, execute them
        3. Feed results back and let the model continue
        4. Return final response with action summary

        mode: injected as a YAML front matter block before the base system prompt.
              In build mode the coder skips confirmation and acts immediately.
              In ask mode the coder pauses on ambiguous file operations.
              In plan mode the coder outlines its approach before writing code.
        """
        from src.modes import get_mode_instruction

        # ── Mode instruction prefix ────────────────────────────────────────
        # Prepend to base system prompt so mode rules take priority.
        # get_mode_instruction returns "" for "auto" — no modification.
        mode_block = get_mode_instruction(mode)
        effective_system_prompt = mode_block + SYSTEM_PROMPT

        # Build messages: system prompt + history + new input
        messages = [
            {"role": "system", "content": effective_system_prompt},
        ]

        # Include recent conversation history (last 10 exchanges)
        history_limit = 20
        if self._chat_history:
            messages.extend(self._chat_history[-history_limit:])

        # Add new user message
        if context:
            user_msg = f"{user_input}\n\nRelevant context from knowledge base:\n{context}"
        else:
            user_msg = user_input

        messages.append({"role": "user", "content": user_msg})

        all_actions = []

        for round_num in range(MAX_TOOL_ROUNDS):
            # Get model response — stream if a callback is set, otherwise block.
            # Intermediate tool-call rounds use blocking generate even in stream
            # mode because their output is internal (tool JSON, not user-facing).
            # The first round and the final response round both stream.
            use_streaming = self._stream_callback is not None
            try:
                if use_streaming:
                    response = self._stream_generate_from_messages(messages)
                else:
                    response = self._generate_from_messages(messages)
            except Exception as e:
                log_event("error", f"MLX generate failed: {e}")
                return f"Error during inference: {str(e)}"

            # Clean special tokens
            for token in ["<|endoftext|>", "<|im_end|>", "<|im_start|>"]:
                if token in response:
                    response = response.split(token)[0].strip()

            # Check for tool calls
            tool_calls = self._parse_tool_calls(response)

            if not tool_calls:
                # No tool calls — model is done
                clean_response = self._strip_tool_calls(response).strip()
                action_summary = self._format_action_summary(all_actions)

                if action_summary and clean_response:
                    final = f"{action_summary}\n\n{clean_response}"
                elif action_summary:
                    final = action_summary
                elif clean_response:
                    final = clean_response
                else:
                    final = "(No response generated)"

                # Save to conversation history
                self._chat_history.append({"role": "user", "content": user_msg})
                self._chat_history.append({"role": "assistant", "content": final})

                return final

            # Execute each tool call
            tool_results = []
            for tc in tool_calls:
                result = self._execute_tool(tc)
                tool_results.append(result)

                # Track for summary
                if result.get("status") == "success":
                    if tc["name"] == "write_file":
                        path = tc["arguments"].get("file_path", "")
                        size = result.get("bytes_written", 0)
                        summary = f"Created {path} ({size} bytes)"
                    elif tc["name"] == "edit_file":
                        summary = f"Edited {tc['arguments'].get('file_path', '')}"
                    elif tc["name"] == "read_file":
                        summary = f"Read {tc['arguments'].get('file_path', '')}"
                    elif tc["name"] == "list_files":
                        count = result.get("count", 0)
                        summary = f"Listed {tc['arguments'].get('directory', 'workspace')} ({count} entries)"
                    else:
                        summary = f"{tc['name']} completed"
                    all_actions.append({"tool": tc["name"], "summary": summary})
                else:
                    all_actions.append({
                        "tool": tc["name"],
                        "summary": f"FAILED: {result.get('message', 'unknown error')}",
                    })

            # Feed tool results back to model
            messages.append({"role": "assistant", "content": response})

            results_parts = ["Tool results:"]
            for tc, result in zip(tool_calls, tool_results):
                result_str = json.dumps(result, indent=2)
                results_parts.append(f"\n{tc['name']}: {result_str}")
            results_parts.append("\nNow respond to the user. Summarize what you did.")

            messages.append({"role": "user", "content": "\n".join(results_parts)})

            log_event("agent_loop", f"Round {round_num + 1}: executed {len(tool_calls)} tool(s)")

        # Hit max rounds
        action_summary = self._format_action_summary(all_actions)
        final = f"{action_summary}\n\n(Reached maximum tool-use rounds)"

        self._chat_history.append({"role": "user", "content": user_msg})
        self._chat_history.append({"role": "assistant", "content": final})

        return final

    def _placeholder_response(self, user_input: str, context: str = "") -> str:
        """Return a structured placeholder when mlx-lm is unavailable."""
        reason = self.load_error if self.load_error else "unknown reason"
        return f"Placeholder mode — {reason}"

    def get_memory_estimate_gb(self) -> float:
        return MEMORY_ESTIMATE_GB
