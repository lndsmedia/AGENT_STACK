"""AgentStack brand assets.

Centralized brand constants and splash rendering. Import-safe: nothing here
touches the filesystem, network, or terminal at import time. Call
`get_splash()` when you actually want to render.

See `docs/brand.md` for the full brand guide. Anything that contradicts
this module should be reconciled there first.
"""

from __future__ import annotations

from rich.text import Text

# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

NAME: str = "AgentStack"
TAGLINE: str = "A local stack of AI specialists"
VERSION: str = "0.3.0"


# ---------------------------------------------------------------------------
# Palette
#
# Warm, cream-and-charcoal base inherited from the existing TUI. Accent
# colors are muted so they sit comfortably next to syntax highlighting.
# All values are 6-digit lowercase hex with a leading '#'.
# ---------------------------------------------------------------------------

PRIMARY: str = "#faf9f6"  # cream — page / background
ACCENT: str = "#c2410c"  # burnt orange — logo, focus, links
MUTED: str = "#6b6b6b"  # mid-gray — secondary text, captions
SUCCESS: str = "#4d7c0f"  # olive — healthy state
WARNING: str = "#b45309"  # amber — degraded state
ERROR: str = "#991b1b"  # brick — failure state

# Implicit foreground on cream. Not "decorative" but useful to reference.
FOREGROUND: str = "#1a1a1a"


PALETTE: dict[str, str] = {
    "PRIMARY": PRIMARY,
    "ACCENT": ACCENT,
    "MUTED": MUTED,
    "SUCCESS": SUCCESS,
    "WARNING": WARNING,
    "ERROR": ERROR,
}


# ---------------------------------------------------------------------------
# ASCII logo
#
# AGENT block sits on top of STACK block — the name embodies itself.
# Classic figlet "Standard" font, rendered in ACCENT on PRIMARY.
# Monospace-safe: each block is left-aligned at column 0.
# ---------------------------------------------------------------------------

ASCII_LOGO: str = r"""
   _    ____ _____ _   _ _____
  / \  / ___| ____| \ | |_   _|
 / _ \| |  _|  _| |  \| | | |
/ ___ \ |_| | |___| |\  | | |
/_/   \_\____|_____|_| \_| |_|
───────────────────────────────
 ____ _____  _    ____ _  __
/ ___|_   _|/ \  / ___| |/ /
\___ \ | | / _ \| |   | ' /
 ___) || |/ ___ \ |___| . \
|____/ |_/_/   \_\____|_|\_\
""".strip("\n")

# An alias kept for downstream code that prefers the LOGO_ASCII spelling.
LOGO_ASCII: str = ASCII_LOGO


# ---------------------------------------------------------------------------
# Splash
# ---------------------------------------------------------------------------


def get_splash() -> Text:
    """Return the startup splash banner as a Rich Text object.

    Layout:

         AGENT
        ───────
         STACK

        A local stack of AI specialists                v0.3.0

    The logo is rendered in ACCENT, the tagline in FOREGROUND, the version
    in MUTED. The caller is responsible for printing it (typically via a
    Rich console). Nothing is printed here.
    """
    banner = Text()

    # Logo block in ACCENT, line by line so we can control style cleanly.
    for line in ASCII_LOGO.splitlines():
        banner.append(line + "\n", style=f"bold {ACCENT}")

    banner.append("\n")

    # Tagline left, version right, on the same line, padded to 60 cols.
    tag = f"  {TAGLINE}"
    ver = f"v{VERSION}  "
    width = 60
    pad = max(1, width - len(tag) - len(ver))

    banner.append(tag, style=FOREGROUND)
    banner.append(" " * pad)
    banner.append(ver, style=MUTED)
    banner.append("\n")

    return banner


__all__ = [
    "ACCENT",
    "ASCII_LOGO",
    "ERROR",
    "FOREGROUND",
    "LOGO_ASCII",
    "MUTED",
    "NAME",
    "PALETTE",
    "PRIMARY",
    "SUCCESS",
    "TAGLINE",
    "VERSION",
    "WARNING",
    "get_splash",
]
