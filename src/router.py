"""
Smart Task Router for the Local Agentic AI System.

V2: Upgraded from pure keyword matching to weighted scoring with:
- Weighted keyword matching (primary keywords score higher)
- Pattern/phrase detection for multi-word intents
- Confidence scoring with thresholds
- Ambiguity detection (close scores → let brain decide)
- Image path detection for auto-routing to vision
- Follow-up detection built in

V3: Brain-as-router added in orchestrator for ambiguous queries.
"""

from __future__ import annotations

import os
import re
from typing import Any

from src.config import ROUTER_KEYWORDS
from src.logger import log_event

# ─── Confidence thresholds ──────────────────────────────────────────────────
# If the top score is below this, route to "general" (brain)
MIN_CONFIDENCE: float = 0.15

# If the gap between #1 and #2 is less than this ratio, it's ambiguous
AMBIGUITY_THRESHOLD: float = 0.3  # Top score must be 30% higher than runner-up

# ─── Weighted keywords ──────────────────────────────────────────────────────
# Strong signal keywords get 3x weight, medium get 2x, weak get 1x

STRONG_CODE: set[str] = {
    "python",
    "javascript",
    "typescript",
    "rust",
    "java",
    "golang",
    "swift",
    "function",
    "class",
    "def ",
    "import ",
    "async",
    "await",
    "npm",
    "pip",
    "git",
    "compile",
    "debug",
    "refactor",
    "unittest",
    "pytest",
}

STRONG_VISION: set[str] = {
    "screenshot",
    "image",
    "photo",
    "picture",
    "analyze image",
    "look at this",
    "what do you see",
    "describe this image",
    "ui review",
    "visual",
}

STRONG_RETRIEVAL: set[str] = {
    "remember",
    "recall",
    "from my notes",
    "what did i say",
    "search my",
    "find in my",
    "knowledge base",
}

# ─── Image file extensions ──────────────────────────────────────────────────
IMAGE_EXTENSIONS: set[str] = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}

# ─── Multi-word intent patterns ─────────────────────────────────────────────
INTENT_PATTERNS: dict[str, list[str]] = {
    "code": [
        r"write .{0,20}(?:function|class|script|program|module|file|code)",
        r"create .{0,20}(?:function|class|script|program|module|file|app|component)",
        r"fix .{0,15}(?:bug|error|code|function|issue)",
        r"how .{0,15}(?:code|program|build|implement|deploy)",
        r"can you .{0,10}(?:code|write|build|create|make)",
        r"(?:generate|implement|build) .{0,15}(?:api|endpoint|server|database|app)",
        r"(?:edit|modify|update|change) .{0,15}(?:code|file|script)",
        r"(?:python|javascript|typescript|rust|html|css|sql) .{0,30}(?:function|class|code|script|program)",
    ],
    "vision": [
        r"(?:analyze|describe|explain|look at) (?:this |the )?(?:image|screenshot|photo|picture|ui|design|diagram)",
        r"what(?:'s| is) (?:in |on )?(?:this |the )?(?:image|screenshot|photo|picture)",
        r"(?:review|check|inspect) (?:this |the |my )?(?:ui|design|layout|mockup|wireframe)",
    ],
    "retrieval": [
        r"(?:search|find|look up|retrieve) (?:in |from )?(?:my |the )?(?:notes|documents|knowledge|files)",
        r"what (?:did i|have i) (?:say|write|note|save|store)",
        r"do (?:you |i )?(?:remember|recall|have notes)",
    ],
}

# ─── Follow-up detection ────────────────────────────────────────────────────
FOLLOWUP_PHRASES: set[str] = {
    "do it",
    "yes",
    "ok",
    "okay",
    "go ahead",
    "sure",
    "yeah",
    "yep",
    "please",
    "go",
    "continue",
    "do that",
    "yes please",
    "proceed",
    "make it",
    "run it",
    "try it",
    "do it now",
    "sounds good",
    "perfect",
    "that works",
    "let's go",
    "yup",
    "right",
    "correct",
    "exactly",
    "keep going",
    "next",
    "more",
    "again",
    "another one",
    "one more",
}


def _has_image_path(text: str) -> bool:
    """Check if the input contains what looks like an image file path."""
    for word in text.split():
        ext = os.path.splitext(word.strip())[1].lower()
        if ext in IMAGE_EXTENSIONS:
            return True
    return False


def _score_keywords(text: str, task_type: str) -> float:
    """
    Score text against keywords for a given task type.
    Returns a normalized confidence score 0.0 to 1.0.

    Uses a fixed normalization factor so even 2-3 keyword matches
    produce meaningful scores. One strong keyword = ~0.3, two = ~0.5.
    """
    keywords: list[str] = ROUTER_KEYWORDS.get(task_type, [])
    if not keywords:
        return 0.0

    # Determine strong keywords for this type
    strong_set: set[str] = {
        "code": STRONG_CODE,
        "vision": STRONG_VISION,
        "retrieval": STRONG_RETRIEVAL,
    }.get(task_type, set())

    score = 0.0
    for kw in keywords:
        if kw in text:
            if kw in strong_set:
                score += 3.0  # Strong signal
            else:
                score += 1.0  # Weak signal

    # Normalize: 10 points = certainty. One strong keyword (~3) = 0.3 confidence.
    return min(score / 10.0, 1.0)


def _score_patterns(text: str, task_type: str) -> float:
    """
    Score text against intent patterns for a given task type.
    Pattern matches are high-confidence signals.
    """
    patterns: list[str] = INTENT_PATTERNS.get(task_type, [])
    if not patterns:
        return 0.0

    matches: int = 0
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            matches += 1

    # Each pattern match is a strong signal
    return min(matches * 0.3, 1.0)


def is_followup(user_input: str) -> bool:
    """Detect if the input is a vague follow-up that should go to the last model."""
    short = user_input.strip().lower().rstrip("!?.")
    return short in FOLLOWUP_PHRASES or len(short) < 4


def classify_task(user_input: str) -> dict[str, Any]:
    """
    Classify user input into a task type with confidence scoring.

    Returns a dict with:
        task_type:   "general", "code", "vision", "retrieval"
        confidence:  0.0 to 1.0
        ambiguous:   True if scores are close (brain should decide)
        scores:      Raw scores for each type
        reason:      Why this classification was chosen
    """
    text = user_input.lower()

    # ─── Quick checks ──────────────────────────────────────────────────

    # If there's an image path in the input, it's almost certainly vision
    if _has_image_path(text):
        log_event("route", "Image path detected → vision", {"input_preview": text[:80]})
        return {
            "task_type": "vision",
            "confidence": 0.95,
            "ambiguous": False,
            "scores": {"vision": 0.95},
            "reason": "Image file path detected in input",
        }

    # ─── Score all categories ──────────────────────────────────────────

    scores: dict[str, float] = {}
    for task_type in ["code", "vision", "retrieval"]:
        kw_score = _score_keywords(text, task_type)
        pattern_score = _score_patterns(text, task_type)
        # Combine: keywords are the primary signal, patterns boost confidence
        combined = max(kw_score, pattern_score, (kw_score * 0.6) + (pattern_score * 0.4))
        scores[task_type] = combined

    # ─── Determine winner ──────────────────────────────────────────────

    sorted_types = sorted(scores, key=scores.get, reverse=True)
    best_type = sorted_types[0]
    best_score = scores[best_type]
    runner_up_score = scores[sorted_types[1]] if len(sorted_types) > 1 else 0.0

    # Check confidence threshold
    if best_score < MIN_CONFIDENCE:
        result_type = "general"
        confidence = 1.0 - best_score  # High confidence it's general
        ambiguous = False
        reason = f"No strong signal for any specialist (top score: {best_score:.2f})"
    else:
        # Check ambiguity — are the top two scores too close?
        if runner_up_score > 0 and best_score > 0:
            gap_ratio = (best_score - runner_up_score) / best_score
            ambiguous = gap_ratio < AMBIGUITY_THRESHOLD
        else:
            ambiguous = False

        result_type = best_type
        confidence = best_score
        reason = f"Top match: {best_type} ({best_score:.2f})"
        if ambiguous:
            reason += f" — AMBIGUOUS: runner-up {sorted_types[1]} ({runner_up_score:.2f})"

    log_event(
        "route",
        f"Classified as '{result_type}' (confidence: {confidence:.2f}, ambiguous: {ambiguous})",
        {
            "input_preview": text[:80],
            "scores": {k: round(v, 3) for k, v in scores.items()},
            "chosen": result_type,
        },
    )

    return {
        "task_type": result_type,
        "confidence": confidence,
        "ambiguous": ambiguous,
        "scores": scores,
        "reason": reason,
    }


def get_model_key_for_task(task_type: str) -> str:
    """
    Map a task type to the model key used in the orchestrator.

    Parameters:
        task_type: One of the TASK_TYPES

    Returns:
        Model key string (e.g., "brain", "coder", "vision", "retrieval")
    """
    mapping: dict[str, str] = {
        "general": "brain",
        "code": "coder",
        "vision": "vision",
        "retrieval": "retrieval",
    }
    return mapping.get(task_type, "brain")
