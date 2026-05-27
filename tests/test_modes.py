"""
Tests for src/modes.py — agent mode definitions and instruction injection.

Four modes cycle in this order: auto → ask → plan → build → auto.
Each mode (other than auto) injects a YAML front matter block into the
model's system prompt to change its behavior.
"""

from __future__ import annotations

import pytest

from src.modes import (
    DEFAULT_MODE,
    MODE_ORDER,
    MODES,
    get_mode_instruction,
)


class TestGetModeInstruction:
    def test_auto_returns_empty_string(self):
        # Auto mode is the default — no injection so the model behaves naturally.
        assert get_mode_instruction("auto") == ""

    @pytest.mark.parametrize("mode", ["ask", "plan", "build"])
    def test_non_auto_modes_return_nonempty_yaml(self, mode):
        instruction = get_mode_instruction(mode)
        assert instruction != ""
        # Each instruction is a YAML front-matter block.
        assert instruction.startswith("---")
        # The mode name appears in the block.
        assert f"active_mode: {mode}" in instruction

    def test_unknown_mode_returns_empty_string(self):
        # Unknown mode names should be safe — no exception, no instruction.
        assert get_mode_instruction("rocket") == ""
        assert get_mode_instruction("") == ""
        assert get_mode_instruction("AUTO") == ""  # case-sensitive


class TestModeOrder:
    def test_mode_order_contains_all_modes(self):
        assert set(MODE_ORDER) == set(MODES.keys())

    def test_mode_order_starts_with_default(self):
        assert MODE_ORDER[0] == DEFAULT_MODE

    def test_mode_order_cycles(self):
        # Simulate ctrl+m cycling and confirm it loops back to start.
        cycle = []
        i = 0
        for _ in range(len(MODE_ORDER) + 1):
            cycle.append(MODE_ORDER[i])
            i = (i + 1) % len(MODE_ORDER)

        assert cycle[0] == cycle[-1]  # Wraps back to the start.
        assert cycle[: len(MODE_ORDER)] == MODE_ORDER


class TestModesRegistry:
    @pytest.mark.parametrize("mode", ["auto", "ask", "plan", "build"])
    def test_every_mode_has_required_metadata(self, mode):
        assert mode in MODES
        info = MODES[mode]
        assert "label" in info
        assert "description" in info
        assert "color" in info
