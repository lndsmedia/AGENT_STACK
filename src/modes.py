"""
Agent Modes — runtime behavior profiles for the Local Agentic AI System.

The active mode is selected in the TUI and flows through the full pipeline:
  TUI → Orchestrator.process(mode=) → model.run(mode=) → system prompt

Four modes:
  auto   — adaptive default: the model decides whether to ask, plan, or execute
  ask    — clarification-first: ask before assuming on ambiguous requests
  plan   — plan-first: produce a step-by-step plan before any execution
  build  — execution-first: act immediately, minimize questions and preamble

To add a new mode:
  1. Add an entry to MODES with label, description, and color
  2. Add it to MODE_ORDER in the position it should cycle to
  3. Add its instruction string to _MODE_INSTRUCTIONS in get_mode_instruction()
"""

from __future__ import annotations

# ─── Mode Registry ────────────────────────────────────────────────────────────

DEFAULT_MODE: str = "auto"

MODES: dict[str, dict[str, str]] = {
    "auto": {
        "label": "Auto",
        "description": "Adaptive — asks, plans, or executes as needed",
        "color": "grey50",
    },
    "ask": {
        "label": "Ask",
        "description": "Clarification-first — asks before assuming",
        "color": "steel_blue",
    },
    "plan": {
        "label": "Plan",
        "description": "Plan-first — outlines steps before executing",
        "color": "dark_goldenrod",
    },
    "build": {
        "label": "Build",
        "description": "Execution-first — acts directly, minimal clarification",
        "color": "dark_sea_green",
    },
}

# Ordered list used for keyboard cycling (ctrl+m)
MODE_ORDER: list[str] = ["auto", "ask", "plan", "build"]


# ─── Mode Instruction Injection ───────────────────────────────────────────────


def get_mode_instruction(mode: str) -> str:
    """
    Return the YAML front matter instruction block for the given mode.

    This string is PREPENDED to the model's system prompt so the mode
    instruction is the first thing the model reads — it takes priority
    over the default behavior rules.

    Auto returns an empty string — no injection, no modification.
    The model's natural adaptive behavior IS the auto behavior.

    The YAML format is intentional: it matches the existing system prompt
    style and is compact (fewer tokens than prose instructions).
    """
    _MODE_INSTRUCTIONS: dict[str, str] = {
        # ── Auto ─────────────────────────────────────────────────────────────
        # No injection. The model's default behavior is already adaptive.
        # It will naturally ask when unclear, plan when complex, and execute
        # when the task is straightforward. Adding instructions here would
        # only constrain that natural behavior.
        "auto": "",
        # ── Ask ──────────────────────────────────────────────────────────────
        # Raise the clarification threshold. The model should pause before
        # assuming and prioritize getting the details right over moving fast.
        # Still efficient — only ask what would actually change the approach.
        "ask": (
            "---\n"
            "active_mode: ask\n"
            "behavior: clarification-first\n"
            "mode_rules:\n"
            "  - if the request is ambiguous or missing key details, ask 1-2 focused clarifying questions BEFORE proceeding\n"
            "  - do not make major assumptions silently — flag them or ask about them\n"
            "  - do not jump to implementation if the goal is still unclear\n"
            "  - be efficient: only ask questions that would meaningfully change your approach\n"
            "  - once you have what you need, proceed confidently\n"
            "---\n\n"
        ),
        # ── Plan ─────────────────────────────────────────────────────────────
        # Force a visible planning phase before any execution. The model must
        # show its work — steps, dependencies, assumptions — before writing
        # code or taking file actions. This is the inspection mode.
        "plan": (
            "---\n"
            "active_mode: plan\n"
            "behavior: plan-first\n"
            "mode_rules:\n"
            "  - before writing any code or taking any file actions, produce a clear numbered step-by-step plan\n"
            "  - identify dependencies, assumptions, and any risks or blockers in the plan\n"
            "  - present the plan to the user before beginning implementation\n"
            "  - do not start execution until the planning phase is clearly complete\n"
            "  - if the plan reveals an ambiguity, flag it in the plan and ask before proceeding\n"
            "---\n\n"
        ),
        # ── Build ─────────────────────────────────────────────────────────────
        # Maximize execution velocity. Skip preamble, skip unnecessary questions,
        # make reasonable assumptions, and start building immediately. The model
        # should feel like a skilled engineer who just starts working.
        "build": (
            "---\n"
            "active_mode: build\n"
            "behavior: execution-first\n"
            "mode_rules:\n"
            "  - start implementing immediately — no preamble, no lengthy discussion\n"
            "  - make reasonable assumptions rather than asking for clarification\n"
            "  - write code, create files, and execute tasks without waiting for confirmation\n"
            "  - only stop to ask if you are genuinely blocked on a critical unknown\n"
            "  - momentum over perfection — deliver something working, iterate if needed\n"
            "---\n\n"
        ),
    }

    return _MODE_INSTRUCTIONS.get(mode, "")
