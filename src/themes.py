"""
Theme registry for the AgentStack TUI.

Themes are lightweight maps of CSS variable names to color values. The TUI's
APP_CSS template uses ``$BG``, ``$TEXT``, ``$ACCENT``, ``$DIM``, ``$BRAIN``,
``$CODER``, ``$VISION``, ``$RETRIEVAL``, and ``$FALLBACK`` placeholders, which
``apply_theme_to_css`` substitutes at app construction time.

Three themes ship out of the box:

* ``cream``   — warm cream/charcoal palette (matches the original AgentStack look)
* ``dark``    — high-contrast charcoal background, easy on the eyes at night
* ``nord``    — the popular cool-blue Nord palette

Add a new theme by adding an entry to ``THEMES``. Every theme must define the
full set of placeholder keys; ``get_theme`` falls back to ``cream`` on unknown
names.

The user's last-used theme is persisted to ``~/.agentstack/theme`` so it survives
restarts. Read/write helpers (``load_persisted_theme`` /
``save_persisted_theme``) are intentionally tolerant — any I/O error degrades
silently to the default theme rather than crashing the TUI.
"""

from __future__ import annotations

from pathlib import Path

# ─── Theme Registry ──────────────────────────────────────────────────────────

# Default theme name; used as the fallback throughout this module.
DEFAULT_THEME: str = "cream"

# Path on disk where the last-used theme name is persisted.
# Uses pathlib so it is cross-platform (Windows, macOS, Linux).
_PERSIST_PATH: Path = Path.home() / ".agentstack" / "theme"


THEMES: dict[str, dict[str, str]] = {
    # ── Cream — original AgentStack palette ─────────────────────────────────────
    # Warm off-white background with charcoal text. Accent colors are muted
    # so they sit comfortably next to syntax highlighting.
    "cream": {
        "BG": "#FAF9F6",
        "TEXT": "#1A1A1A",
        "ACCENT": "grey37",
        "DIM": "grey50",
        "BRAIN": "steel_blue",
        "CODER": "dark_sea_green",
        "VISION": "plum4",
        "RETRIEVAL": "dark_goldenrod",
        "FALLBACK": "dark_orange3",
        "SUCCESS": "dark_sea_green",
        "WARNING": "dark_goldenrod",
        "ERROR": "red",
        # CSS-specific background tints used by the input/status/route bars.
        "BG_STATUS": "#EDEAE4",
        "BG_ROUTE": "#F5F3EF",
        "BG_INPUT": "#F0EDE8",
        "BG_FIELD": "#FFFFFF",
        "BG_BUTTON": "#EDEAE4",
        "BG_HOVER": "#DDD8D0",
        "BORDER": "#C8C3BA",
        "BORDER_FOCUS": "#6B5B4E",
        "BUTTON_TEXT": "#3A3530",
        "SCROLL": "#DDD8D0",
        "SCROLL_HOVER": "#8C8680",
        # Code block syntax theme for rich.Syntax.
        "SYNTAX": "one-light",
    },
    # ── Dark — charcoal high-contrast ─────────────────────────────────────
    # Soft charcoal background paired with off-white text. Accents are
    # lifted from the same hue family as cream so model coloring stays
    # recognizable across themes.
    "dark": {
        "BG": "#1E1E1E",
        "TEXT": "#E8E6E1",
        "ACCENT": "grey70",
        "DIM": "grey50",
        "BRAIN": "light_steel_blue",
        "CODER": "pale_green3",
        "VISION": "plum2",
        "RETRIEVAL": "light_goldenrod3",
        "FALLBACK": "orange3",
        "SUCCESS": "pale_green3",
        "WARNING": "light_goldenrod3",
        "ERROR": "indian_red",
        "BG_STATUS": "#2A2A2A",
        "BG_ROUTE": "#252525",
        "BG_INPUT": "#2A2A2A",
        "BG_FIELD": "#161616",
        "BG_BUTTON": "#2A2A2A",
        "BG_HOVER": "#3A3A3A",
        "BORDER": "#3A3A3A",
        "BORDER_FOCUS": "#9A9A9A",
        "BUTTON_TEXT": "#D0CEC9",
        "SCROLL": "#3A3A3A",
        "SCROLL_HOVER": "#6A6A6A",
        "SYNTAX": "monokai",
    },
    # ── Nord — cool blue minimal ──────────────────────────────────────────
    # Inspired by https://www.nordtheme.com/. The accent palette is mapped
    # to model roles so vision/coder/etc. remain visually distinct.
    "nord": {
        "BG": "#2E3440",
        "TEXT": "#ECEFF4",
        "ACCENT": "#88C0D0",
        "DIM": "#4C566A",
        "BRAIN": "#81A1C1",
        "CODER": "#A3BE8C",
        "VISION": "#B48EAD",
        "RETRIEVAL": "#EBCB8B",
        "FALLBACK": "#D08770",
        "SUCCESS": "#A3BE8C",
        "WARNING": "#EBCB8B",
        "ERROR": "#BF616A",
        "BG_STATUS": "#3B4252",
        "BG_ROUTE": "#434C5E",
        "BG_INPUT": "#3B4252",
        "BG_FIELD": "#2E3440",
        "BG_BUTTON": "#3B4252",
        "BG_HOVER": "#434C5E",
        "BORDER": "#4C566A",
        "BORDER_FOCUS": "#88C0D0",
        "BUTTON_TEXT": "#ECEFF4",
        "SCROLL": "#434C5E",
        "SCROLL_HOVER": "#88C0D0",
        "SYNTAX": "nord",
    },
}


# ─── Public API ──────────────────────────────────────────────────────────────


def get_theme(name: str) -> dict[str, str]:
    """Return the theme dict for ``name``.

    Falls back to the default theme if ``name`` is unknown. This is the only
    safe way to look up themes; callers should never index ``THEMES``
    directly because the persisted name may be stale (e.g. a theme removed
    in a later release).
    """
    return THEMES.get(name, THEMES[DEFAULT_THEME])


def available_themes() -> list[str]:
    """Return the list of theme names, sorted for stable CLI output."""
    return sorted(THEMES.keys())


def apply_theme_to_css(css: str, theme: dict[str, str]) -> str:
    """Substitute ``$KEY`` placeholders in a CSS template with theme values.

    Uses plain ``str.replace`` rather than ``string.Template`` so values may
    legally contain ``$`` characters and so unknown placeholders are left
    untouched (helpful when iterating on new themes).
    """
    for key, value in theme.items():
        css = css.replace(f"${key}", value)
    return css


# ─── Persistence ─────────────────────────────────────────────────────────────


def load_persisted_theme() -> str:
    """Read the last-used theme name from ``~/.agentstack/theme``.

    Returns the default theme on missing file, unreadable file, or unknown
    theme name. Never raises — TUI startup must not depend on disk state.
    """
    try:
        if not _PERSIST_PATH.exists():
            return DEFAULT_THEME
        name = _PERSIST_PATH.read_text(encoding="utf-8").strip()
        if name in THEMES:
            return name
    except OSError:
        pass
    return DEFAULT_THEME


def save_persisted_theme(name: str) -> None:
    """Persist ``name`` to ``~/.agentstack/theme`` for restoration on next launch.

    Silently no-ops if the theme name is unknown or if the file system
    refuses the write. The TUI continues to function in-memory either way.
    """
    if name not in THEMES:
        return
    try:
        _PERSIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        _PERSIST_PATH.write_text(name, encoding="utf-8")
    except OSError:
        pass


__all__ = [
    "DEFAULT_THEME",
    "THEMES",
    "apply_theme_to_css",
    "available_themes",
    "get_theme",
    "load_persisted_theme",
    "save_persisted_theme",
]
