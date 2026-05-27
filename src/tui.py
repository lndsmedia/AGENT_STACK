"""
Terminal UI for AgentStack — local agentic AI orchestration.

Clean, full-width layout inspired by Claude Code. Themed via ``src.themes``
(three palettes ship by default: cream, dark, nord). The user's last-used
theme is persisted to ``~/.agentstack/theme``.

Layout:
  ┌─────────────────────────────────────────────┐
  │  status bar  (models + memory, one line)     │
  │  route bar   (mode · route · confidence)     │
  ├─────────────────────────────────────────────┤
  │                                             │
  │  scrollable chat area (full width)          │
  │                                             │
  ├─────────────────────────────────────────────┤
  │  thinking / streaming indicator              │
  ├─────────────────────────────────────────────┤
  │  [ Auto ]  > input                          │
  └─────────────────────────────────────────────┘

Mode selector: compact button on the left of the input bar.
  - Default: Auto
  - Click to cycle to the next mode (Auto → Ask → Plan → Build → Auto)
  - ctrl+m also cycles
  - Active mode shown in the route bar and on the button itself

Keybindings:
  - ctrl+q / ctrl+c : quit
  - ctrl+l          : clear chat
  - ctrl+s          : show status
  - ctrl+m          : cycle agent mode
  - ctrl+t          : cycle theme (cream → dark → nord → cream)
  - escape          : cancel active generation, keep partial response

Launch: python main.py
"""

# ruff: noqa: E402
# The import order below is deliberate: src.config must be imported and
# LOG_TO_CONSOLE flipped BEFORE the rest of the imports trigger any module
# initialisation that reads the logging config.

# Suppress console logging BEFORE any other src imports
import src.config as _cfg

_cfg.LOG_TO_CONSOLE = False

import os
import re
import threading
from typing import ClassVar

from rich.syntax import Syntax
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.timer import Timer
from textual.widgets import Button, Input, RichLog, Static

from src.config import SYSTEM_NAME as CONFIG_SYSTEM_NAME
from src.config import VERSION as CONFIG_VERSION
from src.modes import DEFAULT_MODE, MODE_ORDER, MODES
from src.orchestrator import Orchestrator
from src.themes import (
    apply_theme_to_css,
    available_themes,
    get_theme,
    load_persisted_theme,
    save_persisted_theme,
)

# ─── Brand import (graceful fallback if branding.py hasn't been written yet) ──
# Another agent owns src/branding.py. We import optimistically and fall back
# to config values so the TUI still launches if branding is missing or has
# a different surface than expected.
try:
    from src.branding import NAME, TAGLINE, VERSION, get_splash  # type: ignore

    try:
        # Preferred attribute name per the spec.
        from src.branding import LOGO_ASCII  # type: ignore
    except ImportError:
        # branding.py uses ASCII_LOGO in this project — alias it.
        try:
            from src.branding import ASCII_LOGO as LOGO_ASCII  # type: ignore
        except ImportError:
            LOGO_ASCII = ""
except ImportError:
    NAME = CONFIG_SYSTEM_NAME
    TAGLINE = "Stack your own local AI"
    VERSION = CONFIG_VERSION
    LOGO_ASCII = ""

    def get_splash():  # type: ignore[no-redef]
        """Minimal splash fallback when branding.py is unavailable."""
        t = Text()
        t.append(NAME, style="bold")
        t.append(f"  v{VERSION}\n")
        t.append(TAGLINE)
        return t


# ─── Shared model color/label maps (used in status bar and /status command) ──
# These map model keys to theme placeholder names. The active values are
# resolved against the current theme each frame so swapping themes at runtime
# recolors the status / route bars immediately.
MODEL_COLOR_KEYS = {
    "brain": "BRAIN",
    "coder": "CODER",
    "vision": "VISION",
    "retrieval": "RETRIEVAL",
    "fallback": "FALLBACK",
}
MODEL_LABELS = {
    "brain": "Brain",
    "coder": "Coder",
    "vision": "Vision",
    "retrieval": "RAG",
    "fallback": "API",
}

# Braille spinner + text glow cycle (theme-independent — pure greyscale).
SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
GLOW_STYLES = [
    "grey46",
    "grey50",
    "grey54",
    "grey58",
    "grey62",
    "grey66",
    "grey62",
    "grey58",
    "grey54",
    "grey50",
]


# CSS template — all colors are referenced via #FAF9F6 variables that
# get substituted by themes.apply_theme_to_css() at app construction. To add
# new theme-aware styling, just use a new placeholder name here and define
# it in every theme in src/themes.py.
APP_CSS_TEMPLATE = """
Screen {
    background: #FAF9F6;
    color: #1A1A1A;
    layout: vertical;
}

#status-bar {
    height: 1;
    background: #FAF9F6;
    color: #1A1A1A;
    padding: 0 2;
}

#route-bar {
    height: 1;
    background: #FAF9F6;
    color: #FAF9F6;
    padding: 0 3;
}

#chat-log {
    background: #FAF9F6;
    color: #1A1A1A;
    padding: 1 3;
    scrollbar-size: 1 1;
    scrollbar-color: #FAF9F6;
    scrollbar-color-hover: #EAE8E4;
}

#streaming-area {
    background: #FAF9F6;
    color: #1A1A1A;
    padding: 0 3 1 3;
    display: none;
}

#streaming-area.visible {
    display: block;
}

#thinking-bar {
    height: 1;
    background: #FAF9F6;
    color: #FAF9F6;
    padding: 0 3;
    display: none;
}

#thinking-bar.visible {
    display: block;
}

/* ── Input area ───────────────────────────────────── */

#input-area {
    height: 3;
    background: #FAF9F6;
    padding: 0 2;
}

#mode-button {
    width: 10;
    min-width: 10;
    max-width: 10;
    height: 3;
    background: #FAF9F6;
    color: #1A1A1A;
    border: tall #C8C3BA;
    margin: 0 1 0 0;
    text-style: none;
    text-align: center;
}

#mode-button:hover {
    background: #EAE8E4;
}

#mode-button:focus {
    border: tall #C8C3BA;
}

#user-input {
    background: #FAF9F6;
    color: #1A1A1A;
    border: tall #C8C3BA;
    padding: 0 1;
}

#user-input:focus {
    border: tall #C8C3BA;
}
"""


def _backend_name() -> str:
    """Resolve the active backend label for the subtitle / version output.

    Reads ``AGENTSTACK_BACKEND`` (set by the backend wiring owned by another agent)
    and falls back to ``mlx``. Kept as a function so the value is re-evaluated
    each time the welcome screen is rendered.
    """
    return os.environ.get("AGENTSTACK_BACKEND", "mlx")


# ─── Main App ────────────────────────────────────────────────────────────────


class AIMasterApp(App):
    """Clean, full-width TUI for AgentStack."""

    # CSS is overridden in __init__ after theme substitution. Keeping a class
    # attribute is required by Textual; the value here is a no-op placeholder
    # that will be replaced before the app mounts.
    CSS = ""
    TITLE = ""
    SUB_TITLE = ""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("ctrl+q", "quit_app", "Quit", show=False, priority=True),
        Binding("ctrl+l", "clear_chat", "Clear", show=False),
        Binding("ctrl+s", "show_status", "Status", show=False),
        Binding("ctrl+c", "quit_app", "Quit", show=False, priority=True),
        Binding("ctrl+m", "cycle_mode", "Mode", show=False),
        Binding("ctrl+t", "cycle_theme", "Theme", show=False),
        # ESC — interrupt active generation, keep partial response
        Binding("escape", "cancel_generation", "Cancel", show=False),
    ]

    def __init__(self, orchestrator: Orchestrator = None):
        # ── Theme bootstrap ───────────────────────────────────────────────
        # Resolve the persisted theme first, then bake CSS variables before
        # super().__init__() runs so Textual sees the final CSS string.
        self._theme_name: str = load_persisted_theme()
        self._theme: dict[str, str] = get_theme(self._theme_name)
        type(self).CSS = apply_theme_to_css(APP_CSS_TEMPLATE, self._theme)

        super().__init__()
        self.orchestrator = orchestrator or Orchestrator()
        self._active_model_key = ""
        self._thinking_frame = 0
        self._thinking_label = ""
        self._thinking_timer: Timer | None = None
        # Streaming state
        self._stream_buffer: str = ""
        self._stream_color: str = self._theme[
            "ACCENT"
        ]  # Updated via _update_stream_model before first token
        self._stream_label: str = ""  # Updated via _update_stream_model before first token
        self._streaming_active: bool = False
        # Cancellation — ESC sets this event; streaming loops check it per token
        self._cancel_event: threading.Event = threading.Event()
        # ── Mode state ────────────────────────────────────────────────────
        # _agent_mode is the source of truth for the active agent mode.
        # Every message submission reads this and passes it to orchestrator.process().
        # Clicking the mode button cycles to the next mode in MODE_ORDER.
        # NOTE: Do NOT name this _current_mode — that's a Textual App internal
        # attribute used for screen stack management; overwriting it causes
        # UnknownModeError when Textual tries to look up screen names.
        self._agent_mode: str = DEFAULT_MODE

    # ─── Theme color shortcuts ──────────────────────────────────────────
    # Tiny accessors so the rest of the file can stay terse. Resolving on
    # every read means swapping themes at runtime takes effect immediately.

    @property
    def _c_text(self) -> str:
        return self._theme["TEXT"]

    @property
    def _c_dim(self) -> str:
        return self._theme["DIM"]

    @property
    def _c_accent(self) -> str:
        return self._theme["ACCENT"]

    @property
    def _c_brain(self) -> str:
        return self._theme["BRAIN"]

    @property
    def _c_coder(self) -> str:
        return self._theme["CODER"]

    @property
    def _c_vision(self) -> str:
        return self._theme["VISION"]

    @property
    def _c_retrieval(self) -> str:
        return self._theme["RETRIEVAL"]

    @property
    def _c_fallback(self) -> str:
        return self._theme["FALLBACK"]

    def _model_colors(self) -> dict[str, str]:
        """Return the active model-key → color map (re-resolved per call)."""
        return {key: self._theme[var] for key, var in MODEL_COLOR_KEYS.items()}

    def compose(self) -> ComposeResult:
        yield Static(id="status-bar")
        yield Static(id="route-bar")
        yield RichLog(highlight=True, markup=True, wrap=True, id="chat-log")
        yield Static(id="streaming-area")
        yield Static(id="thinking-bar")

        # ── Input area with mode button ───────────────────────────────────
        # Mode button cycles through modes on each click (Auto→Ask→Plan→Build→Auto).
        # ctrl+m does the same from the keyboard.
        with Horizontal(id="input-area"):
            yield Button(
                MODES[DEFAULT_MODE]["label"],
                id="mode-button",
            )
            yield Input(
                placeholder="  Message…    (/help · ctrl+m mode · ctrl+t theme · ctrl+q quit)",
                id="user-input",
            )

    # ─── Lifecycle ──────────────────────────────────────────────────────

    def on_mount(self) -> None:
        self._refresh_status_bar()
        self._refresh_route_bar("ready", "", 0)
        self._write_welcome()
        self.query_one("#user-input", Input).focus()

    def _write_welcome(self) -> None:
        """Render the splash banner, command index, and keyboard hints.

        The banner is sourced from src.branding so the brand surface stays
        consistent across the CLI/TUI. If branding is unavailable we degrade
        to a minimal header derived from config (see import block above).
        """
        chat = self.query_one("#chat-log", RichLog)

        # ── Splash: ASCII logo + tagline + version ────────────────────────
        # Prefer the ready-made Rich Text from get_splash() — RichLog
        # natively renders Text objects with embedded styles, so we hand it
        # straight through. Fall back to a manual layout if branding.py is
        # missing or get_splash() raised.
        splash = None
        try:
            splash = get_splash()
        except Exception:
            splash = None

        if splash is not None:
            chat.write(splash)
        else:
            # Manual fallback layout when get_splash() is missing.
            if LOGO_ASCII:
                for line in LOGO_ASCII.splitlines():
                    chat.write(Text(f"  {line}", style=f"bold {self._c_accent}"))
                chat.write(Text(""))

            title = Text()
            title.append("  ")
            title.append(NAME, style=f"bold {self._c_text}")
            title.append(f"  v{VERSION}", style=self._c_dim)
            chat.write(title)

            tag = Text()
            tag.append(f"  {TAGLINE}", style=self._c_dim)
            chat.write(tag)

        # ── Runtime subtitle: backend + specialist count + privacy stance ──
        # Replaces the hardcoded "MacBook M5 Pro · 64 GB · All local" line.
        specialist_count = sum(
            1 for k in ("brain", "coder", "vision", "retrieval") if k in self.orchestrator.models
        )
        subtitle = Text()
        subtitle.append(
            f"  backend: {_backend_name()} · "
            f"{specialist_count} specialists · "
            f"local-first  ·  theme: {self._theme_name}",
            style=self._c_dim,
        )
        chat.write(subtitle)
        chat.write(Text(""))

        header = Text()
        header.append("  Commands", style=f"bold {self._c_accent}")
        chat.write(header)

        cmds = [
            ("/status", "model status & memory"),
            ("/memory", "show session context (what models can see)"),
            ("/knowledge", "list knowledge base sources"),
            ("/knowledge Q", "search knowledge base for Q"),
            ("/image PATH Q", "analyze an image"),
            ("/chain NAME Q", "multi-model pipeline"),
            ("/ingest PATH", "load file/folder into knowledge base"),
            ("/add TEXT", "store a snippet in knowledge base"),
            ("/theme NAME", f"switch theme ({', '.join(available_themes())})"),
            ("/version", "show version + backend info"),
            ("/clear", "clear chat"),
            ("/help", "show this message"),
        ]
        for cmd, desc in cmds:
            line = Text()
            line.append(f"  {cmd:<18}", style=self._c_accent)
            line.append(desc, style=self._c_dim)
            chat.write(line)

        chat.write(Text(""))
        keys = Text()
        keys.append("  ctrl+q ", style=self._c_accent)
        keys.append("quit", style=self._c_dim)
        keys.append("  ·  ctrl+l ", style=self._c_accent)
        keys.append("clear", style=self._c_dim)
        keys.append("  ·  ctrl+s ", style=self._c_accent)
        keys.append("status", style=self._c_dim)
        keys.append("  ·  ctrl+m ", style=self._c_accent)
        keys.append("cycle mode", style=self._c_dim)
        keys.append("  ·  ctrl+t ", style=self._c_accent)
        keys.append("cycle theme", style=self._c_dim)
        chat.write(keys)
        chat.write(Text(""))

    # ─── Thinking Indicator ─────────────────────────────────────────────

    def _start_thinking(self, model_label: str = "") -> None:
        """Show animated thinking indicator with spinner and glow."""
        self._thinking_frame = 0
        self._thinking_label = model_label
        thinking = self.query_one("#thinking-bar", Static)
        thinking.add_class("visible")
        self._update_thinking_frame()
        self._thinking_timer = self.set_interval(0.1, self._update_thinking_frame)

    def _update_thinking_frame(self) -> None:
        """Animate the braille spinner with glowing text."""
        thinking = self.query_one("#thinking-bar", Static)
        idx = self._thinking_frame % len(SPINNER)
        glow = GLOW_STYLES[self._thinking_frame % len(GLOW_STYLES)]
        spin = SPINNER[idx]
        self._thinking_frame += 1

        t = Text()
        t.append(f"  {spin} ", style=f"bold {glow}")
        if self._thinking_label:
            t.append(f"{self._thinking_label} ", style=f"italic {glow}")
        t.append("thinking", style=f"italic {glow}")
        t.append("  · · ·", style=glow)
        thinking.update(t)

    def _stop_thinking(self) -> None:
        """Hide the thinking indicator."""
        if self._thinking_timer:
            self._thinking_timer.stop()
            self._thinking_timer = None
        thinking = self.query_one("#thinking-bar", Static)
        thinking.remove_class("visible")

    # ─── Status Bar ─────────────────────────────────────────────────────

    def _refresh_status_bar(self) -> None:
        status = self.orchestrator.get_status()
        mem = self.orchestrator.get_memory_usage()

        bar_keys = ["brain", "coder", "vision", "retrieval"]
        colors = self._model_colors()

        bar = Text()
        for key in bar_keys:
            info = status.get(key, {})
            if not info:
                continue
            color = colors[key]
            label = MODEL_LABELS[key]

            if info["loaded"]:
                if key == self._active_model_key:
                    bar.append("● ", style=f"bold {color}")
                    bar.append(label, style=f"bold {color}")
                elif info.get("placeholder"):
                    bar.append("● ", style=self._c_dim)
                    bar.append(f"{label}*", style=self._c_dim)
                else:
                    bar.append("● ", style=color)
                    bar.append(label, style=color)
            else:
                bar.append("○ ", style=self._c_dim)
                bar.append(label, style=self._c_dim)
            bar.append("   ")

        if self._active_model_key == "fallback":
            bar.append("● ", style=f"bold {self._c_fallback}")
            bar.append("API fallback", style=f"bold {self._c_fallback}")
            bar.append("   ")

        mem_pct = (mem / 48.0) * 100
        bar.append(f"     {mem:.1f}/48 GB ({mem_pct:.0f}%)", style=self._c_dim)

        self.query_one("#status-bar", Static).update(bar)

    def _refresh_route_bar(self, task_type: str, model_name: str, confidence: float) -> None:
        """
        Update the route bar.

        Shows: [mode indicator] · [route info]
        Mode is shown in its color when non-auto, dim when auto.
        """
        bar_widget = self.query_one("#route-bar", Static)
        t = Text()

        # ── Mode indicator ────────────────────────────────────────────────
        # Always visible — shows the currently selected mode.
        # Color matches the mode's defined color; auto uses dim grey.
        mode_info = MODES.get(self._agent_mode, MODES[DEFAULT_MODE])
        mode_color = mode_info["color"] if self._agent_mode != "auto" else self._c_dim
        t.append(
            f"  {mode_info['label']}",
            style=f"bold {mode_color}" if self._agent_mode != "auto" else self._c_dim,
        )
        t.append("  ·  ", style=self._c_dim)

        # ── Route info ────────────────────────────────────────────────────
        if task_type == "ready":
            t.append("ready", style=self._c_dim)
        else:
            t.append("route: ", style=self._c_dim)
            t.append(task_type, style=f"bold {self._c_accent}")
            t.append(" → ", style=self._c_dim)
            t.append(model_name, style=f"bold {self._c_text}")
            if confidence:
                t.append(f"    {confidence:.0%}", style=self._c_dim)

        bar_widget.update(t)

    # ─── Mode Selector ──────────────────────────────────────────────────

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Mode button click — cycle to the next mode."""
        if event.button.id == "mode-button":
            self.action_cycle_mode()
            event.stop()
            # Return focus to the text input so the user can keep typing
            self.query_one("#user-input", Input).focus()

    def _select_mode(self, mode_key: str) -> None:
        """
        Set the active mode.

        Updates _agent_mode (read on every message submission),
        updates the button label, and refreshes the route bar.
        This is the single place where mode state changes.
        """
        if mode_key not in MODES:
            return

        self._agent_mode = mode_key
        # Update button label to the new mode name
        self.query_one("#mode-button", Button).label = MODES[mode_key]["label"]
        # Reflect new mode in the route bar immediately
        self._refresh_route_bar("ready", "", 0)

    def action_cycle_mode(self) -> None:
        """
        Cycle to the next mode in order: Auto → Ask → Plan → Build → Auto.
        Triggered by the mode button click and by ctrl+m.
        """
        current_idx = MODE_ORDER.index(self._agent_mode)
        next_idx = (current_idx + 1) % len(MODE_ORDER)
        self._select_mode(MODE_ORDER[next_idx])

    def action_cancel_generation(self) -> None:
        """
        ESC — interrupt the active generation and keep the partial response.

        Sets the cancel event, which streaming loops in the brain and coder
        check on every token. The loop breaks, returns whatever was generated
        so far, and the response finalizes normally in the chat log.

        Does nothing if no generation is in progress.
        """
        if self._streaming_active or self._thinking_timer is not None:
            self._cancel_event.set()

    # ─── Theme cycling ──────────────────────────────────────────────────

    def _apply_theme(self, name: str, *, announce: bool = True) -> None:
        """Switch to ``name`` at runtime, refreshing CSS and persisting the choice.

        Textual supports replacing ``self.stylesheet`` after mount, but the
        public-API approach is to assign new CSS via ``self.stylesheet.parse``
        through the protected stylesheet API. To stay forward-compatible we
        just re-set ``self.CSS``, re-parse, and refresh — which works on
        current Textual versions and degrades gracefully on older ones.
        """
        if name not in available_themes():
            if announce:
                chat = self.query_one("#chat-log", RichLog)
                chat.write(
                    Text(
                        f"  Unknown theme '{name}'. Available: " f"{', '.join(available_themes())}",
                        style=self._c_dim,
                    )
                )
            return

        self._theme_name = name
        self._theme = get_theme(name)
        new_css = apply_theme_to_css(APP_CSS_TEMPLATE, self._theme)
        type(self).CSS = new_css

        # Tell Textual to re-parse + re-apply styles. Newer Textual exposes
        # this through `stylesheet`; we guard everything so a refactor on
        # Textual's side can't crash the TUI.
        try:
            self.stylesheet.parse(new_css)
            for node in self.query("*"):
                node.refresh(layout=True)
            self.refresh(layout=True)
        except Exception:
            # If hot-reload of CSS fails for any reason, the next on_mount
            # cycle (or restart) will pick the theme up — persist anyway.
            pass

        save_persisted_theme(name)

        # Refresh the parts of the UI whose Rich Text already references the
        # old theme's colors. Status/route bars are recomputed each tick.
        self._refresh_status_bar()
        self._refresh_route_bar("ready", "", 0)

        if announce:
            chat = self.query_one("#chat-log", RichLog)
            row = Text()
            row.append("  Theme  ", style=self._c_dim)
            row.append(name, style=f"bold {self._c_accent}")
            row.append("  applied.", style=self._c_dim)
            chat.write(row)

    def action_cycle_theme(self) -> None:
        """Cycle to the next theme in the registry (ctrl+t)."""
        names = available_themes()
        if not names:
            return
        try:
            idx = names.index(self._theme_name)
        except ValueError:
            idx = -1
        self._apply_theme(names[(idx + 1) % len(names)])

    # ─── Streaming ──────────────────────────────────────────────────────

    def _on_stream_token(self, token: str) -> None:
        """Called from the worker thread on each token. Schedules main-thread update."""
        self.call_from_thread(self._append_stream_token, token)

    def _append_stream_token(self, token: str) -> None:
        """Main thread: append a token to the live streaming area."""
        stream_area = self.query_one("#streaming-area", Static)

        if not self._streaming_active:
            self._streaming_active = True
            self._stop_thinking()
            stream_area.add_class("visible")
            chat = self.query_one("#chat-log", RichLog)
            chat.write(Text(""))
            label = Text()
            label.append(f"  {self._stream_label}", style=f"bold {self._stream_color}")
            chat.write(label)

        self._stream_buffer += token
        display = self._stream_buffer[-3000:]
        stream_area.update(Text(f"  {display}", style=self._c_text))

    def _finalize_stream(self, result: dict) -> None:
        """Clear streaming area and write the formatted final response to chat log."""
        self._stream_buffer = ""
        self._streaming_active = False
        stream_area = self.query_one("#streaming-area", Static)
        stream_area.remove_class("visible")
        stream_area.update("")

        chat = self.query_one("#chat-log", RichLog)
        self._write_response(chat, result["response"])

        self._refresh_route_bar(
            result["task_type"],
            result["model_used"],
            result.get("confidence", 0),
        )
        self._refresh_status_bar()

    # ─── Input ──────────────────────────────────────────────────────────

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        user_input = event.value.strip()
        if not user_input:
            return

        self.query_one("#user-input", Input).value = ""
        chat = self.query_one("#chat-log", RichLog)

        # User message
        chat.write(Text(""))
        you = Text()
        you.append("  You", style=f"bold {self._c_accent}")
        chat.write(you)
        for line in user_input.split("\n"):
            chat.write(Text(f"  {line}", style=self._c_text))

        if user_input.startswith("/"):
            await self._handle_command(user_input)
            return

        # Start thinking indicator
        self._start_thinking()
        # Pass the current mode to the processing pipeline
        self._process_input(user_input, self._agent_mode)

    def _update_stream_model(self, model_name: str, model_key: str) -> None:
        """
        Called by the orchestrator right before a model begins generating.
        Updates the stream label and color so the correct model name appears
        in the chat log when the first token arrives.
        """
        self._stream_label = model_name
        self._stream_color = self._model_colors().get(model_key, self._c_accent)

    @work(thread=True)
    def _process_input(self, user_input: str, mode: str) -> None:
        """
        Worker thread: run orchestrator.process() with the active mode.

        mode flows: TUI._agent_mode → here → orchestrator.process(mode=)
                    → _dispatch_single(mode=) → model.run(mode=)
                    → system prompt modification

        Stream label is set dynamically via set_stream_model_callback —
        the orchestrator signals which model is about to run before inference
        starts, so the label is correct regardless of how routing resolves.
        """
        self._stream_buffer = ""
        self._streaming_active = False
        self._cancel_event.clear()  # Reset from any previous ESC press

        self.orchestrator.set_stream_callback(self._on_stream_token)
        self.orchestrator.set_stream_model_callback(self._update_stream_model)
        self.orchestrator.set_cancel_event(self._cancel_event)

        result = self.orchestrator.process(user_input, mode=mode)

        self.orchestrator.set_stream_callback(None)
        self.orchestrator.set_stream_model_callback(None)
        self.orchestrator.set_cancel_event(None)  # Clear so idle models don't hold the reference

        if self._streaming_active:
            self.call_from_thread(self._finalize_stream, result)
        else:
            self.call_from_thread(self._stop_thinking)
            self.call_from_thread(self._display_result, result)

    # ─── Display Response ───────────────────────────────────────────────

    def _resolve_model_color(self, result: dict) -> tuple[str, str]:
        """Return (color, model_key) for a given result dict.

        Public-ish helper: downstream code (chains, custom dispatchers) calls
        this directly to determine the label color for a synthesized result,
        so the signature must stay backwards-compatible (``dict → (str, str)``).
        """
        color_map = self._model_colors()
        if result.get("fallback_used"):
            return color_map["fallback"], "fallback"
        task_type = result.get("task_type", "")
        model_name = result.get("model_used", "")
        for key, c in color_map.items():
            if key in task_type.lower() or key in model_name.lower():
                return c, key
        return self._c_accent, ""

    def _display_result(self, result: dict) -> None:
        """Write a full model response (label + formatted text) to the chat log."""
        chat = self.query_one("#chat-log", RichLog)

        task_type = result["task_type"]
        model_name = result["model_used"]
        response = result["response"]
        confidence = result.get("confidence", 0)

        color, model_key = self._resolve_model_color(result)
        self._active_model_key = model_key
        self._refresh_route_bar(task_type, model_name, confidence)
        self._refresh_status_bar()

        chat.write(Text(""))
        label = Text()
        label.append(f"  {model_name}", style=f"bold {color}")
        chat.write(label)

        self._write_response(chat, response)

    def _write_response(self, chat: RichLog, response: str) -> None:
        code_pattern = re.compile(r"```(\w*)\n(.*?)```", re.DOTALL)
        last_end = 0
        syntax_theme = self._theme.get("SYNTAX", "one-light")

        for match in code_pattern.finditer(response):
            before = response[last_end : match.start()].strip()
            if before:
                for line in before.split("\n"):
                    chat.write(Text(f"  {line}", style=self._c_text))

            lang = match.group(1) or "python"
            code = match.group(2).strip()
            chat.write(Text(""))
            chat.write(Syntax(code, lang, theme=syntax_theme, line_numbers=False, padding=(1, 2)))
            chat.write(Text(""))
            last_end = match.end()

        remaining = response[last_end:].strip()
        if remaining:
            for line in remaining.split("\n"):
                chat.write(Text(f"  {line}", style=self._c_text))

    # ─── Commands ───────────────────────────────────────────────────────

    async def _handle_command(self, command: str) -> None:
        chat = self.query_one("#chat-log", RichLog)
        cmd = command.lower().strip()

        if cmd == "/help":
            self._write_welcome()

        elif cmd in ("/status", "/s"):
            self._show_status(chat)

        elif cmd in ("/clear", "/c"):
            chat.clear()

        elif cmd.startswith("/image"):
            await self._handle_image(command, chat)

        elif cmd.startswith("/chain"):
            await self._handle_chain(command, chat)

        elif cmd == "/memory":
            self._show_memory(chat)

        elif cmd.startswith("/knowledge"):
            await self._handle_knowledge(command, chat)

        elif cmd.startswith("/ingest"):
            await self._handle_ingest(command, chat)

        elif cmd.startswith("/add"):
            self._handle_add(command, chat)

        elif cmd.startswith("/theme"):
            self._handle_theme(command, chat)

        elif cmd == "/version" or cmd == "/v":
            self._show_version(chat)

        elif cmd in ("/quit", "/q"):
            self.orchestrator.shutdown()
            self.exit()

        else:
            chat.write(Text("  Unknown command. Type /help for options.", style=self._c_dim))

    def _handle_theme(self, command: str, chat: RichLog) -> None:
        """``/theme`` lists; ``/theme NAME`` switches and persists."""
        # Slice off the literal "/theme" — preserves original case for the name.
        arg = command[len("/theme") :].strip()
        if not arg:
            chat.write(Text(""))
            h = Text()
            h.append("  Themes", style=f"bold {self._c_accent}")
            chat.write(h)
            for name in available_themes():
                row = Text()
                marker = "●" if name == self._theme_name else "○"
                style = f"bold {self._c_accent}" if name == self._theme_name else self._c_dim
                row.append(f"  {marker} {name}", style=style)
                chat.write(row)
            chat.write(Text(""))
            tip = Text()
            tip.append("  Usage: ", style=self._c_dim)
            tip.append("/theme <name>", style=self._c_accent)
            tip.append("   or press ", style=self._c_dim)
            tip.append("ctrl+t", style=self._c_accent)
            tip.append(" to cycle.", style=self._c_dim)
            chat.write(tip)
            return

        self._apply_theme(arg.lower())

    def _show_version(self, chat: RichLog) -> None:
        """``/version`` — print brand name, version, and backend snapshot."""
        chat.write(Text(""))
        h = Text()
        h.append(f"  {NAME}", style=f"bold {self._c_text}")
        h.append(f"  v{VERSION}", style=self._c_dim)
        chat.write(h)

        tag = Text()
        tag.append(f"  {TAGLINE}", style=self._c_dim)
        chat.write(tag)

        info = Text()
        info.append("  backend: ", style=self._c_dim)
        info.append(_backend_name(), style=f"bold {self._c_accent}")
        info.append("   ·   theme: ", style=self._c_dim)
        info.append(self._theme_name, style=f"bold {self._c_accent}")
        chat.write(info)

        # Per-specialist quick summary (count + loaded state).
        status = self.orchestrator.get_status()
        loaded = sum(1 for v in status.values() if v.get("loaded"))
        total = len(status)
        spec = Text()
        spec.append(f"  specialists: {loaded}/{total} loaded", style=self._c_dim)
        chat.write(spec)
        chat.write(Text(""))

    def _show_status(self, chat: RichLog) -> None:
        status = self.orchestrator.get_status()
        mem = self.orchestrator.get_memory_usage()
        colors = self._model_colors()

        chat.write(Text(""))
        h = Text()
        h.append("  Models", style=f"bold {self._c_accent}")
        chat.write(h)

        for key, info in status.items():
            c = colors.get(key, self._c_dim)
            name = info["name"]
            mem_gb = info["memory_gb"]

            if info["loaded"]:
                if key == self._active_model_key:
                    state = "active"
                    style = f"bold {c}"
                elif info.get("placeholder"):
                    state = "placeholder"
                    style = self._c_dim
                else:
                    state = "loaded"
                    style = c
            else:
                state = "idle"
                style = self._c_dim

            row = Text()
            row.append(f"  ● {name:<36} {state:<14} ~{mem_gb} GB", style=style)
            chat.write(row)

            load_err = info.get("load_error", "")
            if info.get("placeholder") and load_err:
                err_row = Text()
                err_row.append(f"    ↳ {load_err}", style="red")
                chat.write(err_row)

        chat.write(Text(""))
        mem_pct = (mem / 48.0) * 100
        m = Text()
        m.append(f"  Memory: {mem:.1f} / 48 GB ({mem_pct:.0f}%)", style=self._c_dim)
        chat.write(m)

        # Show current mode in status
        chat.write(Text(""))
        mode_info = MODES[self._agent_mode]
        mode_row = Text()
        mode_row.append("  Mode: ", style=self._c_dim)
        mode_color = mode_info["color"] if self._agent_mode != "auto" else self._c_dim
        mode_row.append(f"{mode_info['label']}", style=f"bold {mode_color}")
        mode_row.append(f"  — {mode_info['description']}", style=self._c_dim)
        chat.write(mode_row)

        chains = self.orchestrator.get_available_chains()
        if chains:
            chat.write(Text(""))
            ch = Text()
            ch.append("  Chains", style=f"bold {self._c_accent}")
            chat.write(ch)
            for name, desc in chains.items():
                row = Text()
                row.append(f"  /chain {name:<20}", style=self._c_accent)
                row.append(desc, style=self._c_dim)
                chat.write(row)

        chat.write(Text(""))
        self._refresh_status_bar()

    async def _handle_image(self, command: str, chat: RichLog) -> None:
        parts = command[6:].strip()
        if not parts:
            chat.write(Text("  Usage: /image <path> [question]", style=self._c_dim))
            chat.write(
                Text("  Example: /image ~/Desktop/shot.png What is this?", style=self._c_dim)
            )
            return

        tokens = parts.split(maxsplit=1)
        image_path = tokens[0]
        question = (
            tokens[1] if len(tokens) > 1 else "Describe what you see in this image in detail."
        )

        expanded = os.path.expanduser(image_path)
        chat.write(Text(""))
        chat.write(Text(f"  Image: {expanded}", style=self._c_vision))
        chat.write(Text(f"  {question}", style=self._c_dim))

        self.orchestrator.set_image(image_path)
        self._start_thinking("Vision")
        self._process_input(question, self._agent_mode)

    async def _handle_chain(self, command: str, chat: RichLog) -> None:
        parts = command[6:].strip()
        if not parts:
            chains = self.orchestrator.get_available_chains()
            chat.write(Text(""))
            h = Text()
            h.append("  Available chains", style=f"bold {self._c_accent}")
            chat.write(h)
            for name, desc in chains.items():
                row = Text()
                row.append(f"  /chain {name} <request>", style=self._c_accent)
                row.append(f"  —  {desc}", style=self._c_dim)
                chat.write(row)
            chat.write(Text(""))
            return

        tokens = parts.split(maxsplit=1)
        chain_name = tokens[0]
        chain_input = tokens[1] if len(tokens) > 1 else ""

        if not chain_input:
            chat.write(Text(f"  Usage: /chain {chain_name} <your request>", style=self._c_dim))
            return

        chat.write(Text(""))
        chat.write(Text(f"  Chain: {chain_name}", style=f"bold {self._c_accent}"))
        chat.write(Text(f"  {chain_input}", style=self._c_dim))
        self._start_thinking("Chain")
        self._run_chain(chain_name, chain_input, self._agent_mode)

    @work(thread=True)
    def _run_chain(self, chain_name: str, chain_input: str, mode: str) -> None:
        self._stream_buffer = ""
        self._streaming_active = False
        self._cancel_event.clear()
        self.orchestrator.set_cancel_event(self._cancel_event)

        result = self.orchestrator.run_chain(chain_name, chain_input, mode=mode)

        self.orchestrator.set_cancel_event(None)
        self.call_from_thread(self._stop_thinking)
        self.call_from_thread(self._display_result, result)

    def _handle_add(self, command: str, chat: RichLog) -> None:
        text = command[4:].strip()
        if not text:
            chat.write(Text("  Usage: /add <text to store>", style=self._c_dim))
            return

        retrieval = self.orchestrator.models["retrieval"]
        if not retrieval.is_loaded:
            retrieval.load()
        retrieval.add_document(text, source="user")
        count = retrieval.get_store_count()
        chat.write(Text(f"  Stored. ({count} documents)", style=self._c_retrieval))

    def _show_memory(self, chat: RichLog) -> None:
        """
        /memory — display the live SharedContext entries for this session.

        SharedContext is the memory that ALL models read before responding.
        It contains the recent conversation history with timestamps, which
        model handled each turn, and any tool actions taken.
        """
        entries = self.orchestrator.context.entries
        colors = self._model_colors()

        chat.write(Text(""))
        h = Text()
        h.append("  Session Memory", style=f"bold {self._c_accent}")
        h.append(
            f"  ({len(entries)} / {self.orchestrator.context.max_entries} entries)",
            style=self._c_dim,
        )
        chat.write(h)

        if not entries:
            chat.write(
                Text("  No entries yet — start chatting to build context.", style=self._c_dim)
            )
            return

        chat.write(Text(""))
        for entry in entries:
            # ── Role label ────────────────────────────────────────────────
            label_color = self._c_dim
            if entry.role == "user":
                label_color = self._c_accent
            elif entry.model_key in colors:
                label_color = colors[entry.model_key]

            row = Text()
            row.append(f"  {entry.timestamp} ", style=self._c_dim)
            display_name = entry.model_name if entry.role != "user" else "You"
            row.append(f"{display_name:<18}", style=f"bold {label_color}")

            if entry.task_type:
                row.append(f"  [{entry.task_type}]", style=self._c_dim)
            chat.write(row)

            # ── Content preview (first 200 chars, single line) ────────────
            preview = entry.content.replace("\n", " ").strip()
            if len(preview) > 200:
                preview = preview[:197] + "…"
            chat.write(Text(f"    {preview}", style=self._c_dim))

            # ── Tool actions if present ───────────────────────────────────
            for action in entry.actions[:3]:
                chat.write(Text(f"    → {action}", style=self._c_dim))
            if len(entry.actions) > 3:
                chat.write(
                    Text(f"    → … ({len(entry.actions) - 3} more actions)", style=self._c_dim)
                )

        chat.write(Text(""))
        note = Text()
        note.append("  Models receive the last ", style=self._c_dim)
        note.append("5", style=self._c_accent)
        note.append(" entries as context. Oldest entries are trimmed at ", style=self._c_dim)
        note.append(str(self.orchestrator.context.max_entries), style=self._c_accent)
        note.append(".", style=self._c_dim)
        chat.write(note)

    async def _handle_knowledge(self, command: str, chat: RichLog) -> None:
        """
        /knowledge          — list all sources in the knowledge base with chunk counts
        /knowledge <query>  — run a similarity search and show the top results
        """
        query = command[10:].strip()  # Everything after "/knowledge"

        retrieval = self.orchestrator.models["retrieval"]
        if not retrieval.is_loaded:
            chat.write(Text("  Loading retrieval model...", style=self._c_dim))
            retrieval.load()

        if retrieval.placeholder_mode:
            chat.write(
                Text(
                    "  Retrieval unavailable — install sentence-transformers + chromadb",
                    style="red",
                )
            )
            return

        if not query:
            # ── Index view: sources + chunk counts ────────────────────────
            sources = retrieval.get_sources()
            total = retrieval.get_store_count()

            chat.write(Text(""))
            h = Text()
            h.append("  Knowledge Base", style=f"bold {self._c_retrieval}")
            h.append(f"  ({total} total chunks", style=self._c_dim)
            h.append(f"  ·  {len(sources)} source(s))", style=self._c_dim)
            chat.write(h)

            if not sources:
                chat.write(
                    Text("  Empty — use /ingest or /add to load content.", style=self._c_dim)
                )
                return

            chat.write(Text(""))
            for source, count in sources.items():
                row = Text()
                row.append(f"  ● {source:<55}", style=self._c_retrieval)
                row.append(f"{count:>4} chunk(s)", style=self._c_dim)
                chat.write(row)

            chat.write(Text(""))
            tip = Text()
            tip.append("  Tip: ", style=self._c_dim)
            tip.append("/knowledge <query>", style=self._c_accent)
            tip.append("  to search by content", style=self._c_dim)
            chat.write(tip)

        else:
            # ── Search view: similarity search via BGE-M3 ─────────────────
            chat.write(Text(""))
            h = Text()
            h.append("  Searching  ", style=f"bold {self._c_retrieval}")
            h.append(f'"{query}"', style=self._c_dim)
            chat.write(h)
            chat.write(Text("  Working...", style=self._c_dim))
            self._knowledge_search_worker(query, chat)

    @work(thread=True)
    def _knowledge_search_worker(self, query: str, chat: RichLog) -> None:
        """Worker thread: run knowledge base search and display results."""
        retrieval = self.orchestrator.models["retrieval"]
        result_text = retrieval.run(query)
        self.call_from_thread(self._show_knowledge_results, result_text, chat)

    def _show_knowledge_results(self, result_text: str, chat: RichLog) -> None:
        """Display knowledge search results on the main thread."""
        chat.write(Text(""))
        for line in result_text.split("\n"):
            stripped = line.rstrip()
            if not stripped:
                chat.write(Text(""))
                continue
            # Source/score lines get accent color; content gets dim
            if stripped.strip().startswith("[") and ("score:" in stripped or "source:" in stripped):
                chat.write(Text(f"  {stripped.lstrip()}", style=f"bold {self._c_retrieval}"))
            elif stripped.strip().startswith("Retrieved"):
                t = Text()
                t.append(f"  {stripped.strip()}", style=self._c_dim)
                chat.write(t)
            else:
                chat.write(Text(f"  {stripped.lstrip()}", style=self._c_text))

    async def _handle_ingest(self, command: str, chat: RichLog) -> None:
        """
        /ingest <path> [recursive]

        Reads a file or directory, chunks the content, and stores it in
        the BGE-M3 / ChromaDB knowledge base. Content is then automatically
        searched and injected into model prompts on relevant queries.

        Examples:
            /ingest ~/Documents/notes.md
            /ingest ~/Documents/notes/
            /ingest ~/Documents/notes/ recursive
        """
        parts = command[7:].strip().split()
        if not parts:
            chat.write(Text(""))
            chat.write(Text("  Usage:", style=f"bold {self._c_accent}"))
            chat.write(Text("    /ingest ~/path/to/file.txt", style=self._c_dim))
            chat.write(Text("    /ingest ~/path/to/directory/", style=self._c_dim))
            chat.write(Text("    /ingest ~/path/to/directory/ recursive", style=self._c_dim))
            return

        raw_path = parts[0]
        recursive = len(parts) > 1 and parts[1].lower() in ("recursive", "r", "-r")
        expanded = os.path.expanduser(raw_path)

        if not os.path.exists(expanded):
            chat.write(Text(f"  Path not found: {raw_path}", style="red"))
            return

        # Ensure retrieval model is ready
        retrieval = self.orchestrator.models["retrieval"]
        if not retrieval.is_loaded:
            chat.write(Text("  Loading retrieval model...", style=self._c_dim))
            retrieval.load()

        if retrieval.placeholder_mode:
            chat.write(
                Text(
                    "  Retrieval unavailable — install sentence-transformers + chromadb",
                    style="red",
                )
            )
            return

        chat.write(Text(""))
        if os.path.isfile(expanded):
            header = Text()
            header.append("  Ingesting  ", style=self._c_retrieval)
            header.append(raw_path, style=f"bold {self._c_retrieval}")
            chat.write(header)
        else:
            mode_tag = "  (recursive)" if recursive else ""
            header = Text()
            header.append(f"  Ingesting directory{mode_tag}  ", style=self._c_retrieval)
            header.append(raw_path, style=f"bold {self._c_retrieval}")
            chat.write(header)

        chat.write(Text("  Working...", style=self._c_dim))
        self._ingest_worker(raw_path, recursive, chat)

    @work(thread=True)
    def _ingest_worker(self, raw_path: str, recursive: bool, chat: RichLog) -> None:
        """Worker thread: run ingestion and report results on the main thread."""
        from src.ingest import ingest_directory, ingest_file

        expanded = os.path.expanduser(raw_path)
        retrieval = self.orchestrator.models["retrieval"]

        if os.path.isfile(expanded):
            result = ingest_file(expanded, retrieval)
            self.call_from_thread(self._show_ingest_file_result, result, chat)
        else:
            summary = ingest_directory(expanded, retrieval, recursive=recursive)
            self.call_from_thread(self._show_ingest_dir_result, summary, chat)

    def _show_ingest_file_result(self, result: dict, chat: RichLog) -> None:
        """Display the result of a single-file ingest on the main thread."""
        if result["skipped"]:
            t = Text()
            t.append("  Skipped  ", style=self._c_dim)
            t.append(result["path"], style=self._c_dim)
            if result["error"]:
                t.append(f"  — {result['error']}", style=self._c_dim)
            chat.write(t)
        else:
            t = Text()
            t.append("  ✓ ", style=f"bold {self._c_retrieval}")
            t.append(result["path"], style=self._c_retrieval)
            t.append(f"  ({result['chunks']} chunks added)", style=self._c_dim)
            chat.write(t)

        count = self.orchestrator.models["retrieval"].get_store_count()
        chat.write(Text(f"  Knowledge base: {count} total documents", style=self._c_dim))

    def _show_ingest_dir_result(self, summary: dict, chat: RichLog) -> None:
        """Display the result of a directory ingest on the main thread."""
        if summary.get("error"):
            chat.write(Text(f"  Error: {summary['error']}", style="red"))
            return

        if summary["total_files"] == 0:
            chat.write(Text("  No supported files found in that directory.", style=self._c_dim))
            return

        t = Text()
        t.append(f"  ✓ {summary['ingested']} file(s) ingested", style=f"bold {self._c_retrieval}")
        t.append(f"  ·  {summary['total_chunks']} chunks added", style=self._c_dim)
        if summary["skipped"]:
            t.append(f"  ·  {summary['skipped']} skipped", style=self._c_dim)
        chat.write(t)

        # Show any per-file errors
        for r in summary["results"]:
            if r["skipped"] and r["error"]:
                row = Text()
                row.append(f"    ✗ {r['path']}", style=self._c_dim)
                row.append(f"  — {r['error']}", style=self._c_dim)
                chat.write(row)

        count = self.orchestrator.models["retrieval"].get_store_count()
        chat.write(Text(f"  Knowledge base: {count} total documents", style=self._c_dim))

    # ─── Actions ────────────────────────────────────────────────────────

    def action_clear_chat(self) -> None:
        self.query_one("#chat-log", RichLog).clear()

    def action_show_status(self) -> None:
        self._show_status(self.query_one("#chat-log", RichLog))

    def action_quit_app(self) -> None:
        self.orchestrator.shutdown()
        self.exit()
