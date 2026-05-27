# AgentStack Brand Guide

> A local stack of AI specialists.

This document is the source of truth for how AgentStack presents itself: the
name, the voice, the colors, the typography. Read it before shipping anything
that carries the project's name.

---

## 1. Name

**AgentStack**

The name is descriptive: it is a *stack* of *agents*. Each agent is a specialist
model — a reasoner, a coder, a vision model, a retriever. The stack is the
orchestration around them that decides which one handles each request and
keeps them sharing context. Together, the stack does what no one of them
could do alone.

### Pronunciation

`/ˈeɪdʒənt stæk/` — two words said as one, equal stress. The wordmark is
always rendered in PascalCase: **AgentStack**. Acceptable casing variants are
limited to the wordmark form, lowercase (`agentstack` — used for the PyPI
package, the CLI command, and URLs), and the uppercase form `AGENTSTACK` used
sparingly for the ASCII logo. Avoid `Agent Stack` (two words with a space) in
prose and `AGENT_STACK` outside of environment variables.

### What AgentStack is not

- Not an acronym. Don't backronym it.
- Not "AgentStack AI", "AgentStack.ai", or "AgentStack Studio." Just AgentStack.
- Not a chatbot. It's an orchestration platform that happens to chat back.
- Not a single model. It's the *stack*; the models inside the slots are
  swappable.

---

## 2. Tagline

**A local stack of AI specialists.**

Six words, three ideas:

1. *Local* — it runs on your hardware, on your terms, with your data.
2. *Stack* — a coordinated set of layers, not one monolithic model.
3. *Specialists* — each slot is filled by a model that's actually good at
   that one thing.

Use the tagline once per surface. Don't repeat it on the same page. Don't
substitute "stack" with "build" or "set" — the metaphor is load-bearing.

### Approved variants

- **Long-form:** "AgentStack — a local stack of AI specialists, orchestrated
  in one place."
- **Short:** "AgentStack: local AI orchestration."
- **Headline:** "Stack your own local AI."
- **For developer audiences:** "Route, retrieve, and run — all on your own
  hardware."

Don't invent new variants without checking this list first.

---

## 3. Voice

Confident. Technical. Honest. Friendly.

We're writing for developers and AI builders who already know what an LLM is
and want a tool that respects their time. They don't need hand-holding;
they need accurate documentation and a system that does what it says.

### Do

- **Use plain language.** "AgentStack routes your prompt to the right
  specialist" beats "AgentStack intelligently dispatches your input through
  a sophisticated multi-modal pipeline."
- **Show, don't tell.** A working code block convinces; an adjective doesn't.
- **Admit limitations.** Vision support is MLX-only today. Say that, don't
  fudge it.
- **Use the present tense.** "The router classifies your input," not "The
  router will classify your input."

### Don't

- **Don't oversell.** No "revolutionary," "groundbreaking," "next-generation,"
  "AI-first." If a feature isn't shipped, mark it `(planned)` and move on.
- **Don't anthropomorphize the models.** AgentStack doesn't "think" or "feel."
  It routes, generates, and returns.
- **Don't use marketing emojis.** A 🚀 is not a feature.
- **Don't apologize for being technical.** The audience is technical.

### Examples

> **Do:** "AgentStack routes each request to the right specialist and keeps
> them sharing context. Brain for reasoning, coder for files, vision for
> images, retrieval for your own notes."

> **Don't:** "AgentStack is a revolutionary new way to think about AI! It
> seamlessly orchestrates a powerful suite of cutting-edge models to deliver
> truly intelligent responses ✨"

> **Do:** "Run `agentstack` to start the TUI. Edit `agentstack.toml` and run
> `agentstack-cli ask` for a one-shot prompt."

> **Don't:** "Simply launch our intuitive interface for an unparalleled
> AI experience."

---

## 4. Color palette

Warm, cream-and-charcoal base. The accent is a confident burnt orange that
sits comfortably next to syntax highlighting. All values are 6-digit lowercase
hex.

| Role        | Token       | Hex       | Use                                       |
|-------------|-------------|-----------|-------------------------------------------|
| Primary     | `PRIMARY`   | `#faf9f6` | Page / TUI background                     |
| Foreground  | `FOREGROUND`| `#1a1a1a` | Body text on primary                      |
| Accent      | `ACCENT`    | `#c2410c` | Logo, links, focus rings, active mode     |
| Muted       | `MUTED`     | `#6b6b6b` | Secondary text, captions, dim labels      |
| Success     | `SUCCESS`   | `#4d7c0f` | Healthy / ok states                       |
| Warning     | `WARNING`   | `#b45309` | Degraded / fallback states                |
| Error       | `ERROR`     | `#991b1b` | Failure states                            |

Themes ship with `cream` (default), `dark`, and `nord`. The palette above is
the cream theme. See `src/themes.py` for the others.

### Don't

- Don't introduce a new accent color without updating this table.
- Don't use the error color for emphasis ("look at this important bit!"). It
  is reserved for failure states.

---

## 5. Typography

- **Monospace (primary):** JetBrains Mono. Falls back to system monospace.
  Used everywhere in the TUI and CLI.
- **Sans (docs site, optional):** Inter. Used only on the marketing/docs
  site, not in the CLI.
- **Display (logo, optional):** The ASCII block-letter form lives in
  `src/branding.py:ASCII_LOGO`. Render in `ACCENT` on `PRIMARY`.

Don't introduce a third typeface for a single piece of marketing material.
If you need emphasis, use color or weight from the existing two.

---

## 6. Logo

The ASCII logo stacks the word AGENT on top of the word STACK, separated by
a horizontal rule. The name embodies itself — the visual is the metaphor.

```
  █▀█  █▀▀  █▀▀  █▄ █  ▀█▀
  █▀█  █ █  █▀▀  █ ▀█   █
 ──────────────────────────
  █▀   ▀█▀  █▀█  █▀▀  █▄▀
  ▄█    █   █▀█  █▄▄  █ █
```

Rendered in `ACCENT` on `PRIMARY`. Keep the proportions; don't squish or
stretch. If you need a smaller representation, use the wordmark
**AgentStack** in PascalCase.

### Don't

- Don't add drop shadows, gradients, or 3D effects.
- Don't recolor the logo for "themed" releases (holiday variants, etc.).
- Don't put the logo on a non-cream / non-dark background without checking
  contrast.

---

## 7. Component naming

Names should match how the system is actually built — modular, slot-based,
local-first. Use vocabulary that reinforces the stack metaphor.

| Concept              | Preferred term | Notes                                  |
|----------------------|----------------|----------------------------------------|
| The whole project    | AgentStack     | Wordmark, PascalCase.                  |
| One model role       | specialist     | "The coder specialist," "vision slot." |
| A model role's seat  | slot           | Slots are swappable. Models are not.   |
| The act of routing   | routing        | "AgentStack routes your prompt to..."  |
| Choosing a model     | dispatch       | More technical synonym for routing.    |
| The orchestrator     | the stack      | "The stack handles model swaps."       |
| Config file          | `agentstack.toml` | Always lowercase.                   |
| CLI command          | `agentstack`   | Lowercase, no hyphen.                  |
| Headless CLI         | `agentstack-cli` | Hyphenated.                          |

Avoid:

- "Pipeline" (used elsewhere in the ML ecosystem for something specific).
- "Engine" (generic, doesn't fit the stack metaphor).
- "Loom," "weave," "fabric" (pre-rebrand vocabulary; do not reintroduce).

---

## 8. Quick reference

| Need                | Answer                                                     |
|---------------------|------------------------------------------------------------|
| Name                | AgentStack                                                 |
| Tagline             | A local stack of AI specialists                            |
| Pronunciation       | /ˈeɪdʒənt stæk/                                            |
| PyPI                | `agentstack`                                               |
| CLI                 | `agentstack` (TUI), `agentstack-cli` (headless)            |
| Env var prefix      | `AGENTSTACK_…`                                             |
| Config dir          | `~/.agentstack/`                                           |
| Default workspace   | `~/agentstack-workspace`                                   |
| Accent color        | `#c2410c`                                                  |
| License             | Apache-2.0                                                 |
| Repository          | github.com/lndsmedia/AI_STACK                              |

When in doubt: keep it plain, keep it accurate, keep it local.
