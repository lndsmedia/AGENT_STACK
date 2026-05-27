# Architecture Decision Records

This directory holds AgentStack's Architecture Decision Records (ADRs). An ADR
is a short, dated document capturing one significant decision — what we chose,
the context we chose it in, and what we expect to pay for the choice.

ADRs are the project's institutional memory. They exist so that six months
from now, a maintainer reviewing a PR can answer "why is it built this way?"
without spelunking through git history or interviewing the person who wrote
the original code.

Procedurally, ADRs are referenced from [../governance.md](../governance.md):
significant changes require an ADR, and breaking changes follow a
seven-day-objection rule on top of the ADR review process.

---

## What an ADR is — and what it is not

An ADR captures **one decision**. If you are tempted to write "ADR-0007:
backend abstraction *and* plugin system *and* config loader," that is three
ADRs, not one.

An ADR is **not**:

- A design doc. Design docs are exploratory; an ADR is the resolution.
- A tutorial. ADRs assume reader familiarity with the codebase.
- A changelog entry. The [CHANGELOG](../../CHANGELOG.md) records *what
  shipped*; the ADR records *why we decided to ship it that way*.
- A roadmap item. [the roadmap](../roadmap.md) records *intent*; an ADR
  records *commitment*.

We use ADRs for: changes to public surface (CLI, config, plugin contract,
backend ABC), choice of a load-bearing dependency, and architectural
restructurings that future contributors would otherwise need to reverse-
engineer.

---

## Format

Each ADR is a single Markdown file named `NNNN-short-title.md`, where `NNNN`
is a zero-padded sequence number assigned at PR time. Use this template:

```markdown
# ADR-NNNN: Short Title

- **Status:** proposed | accepted | superseded by ADR-XXXX | deprecated
- **Date:** YYYY-MM-DD
- **Deciders:** GitHub handles of the maintainers who reviewed
- **Related:** links to related ADRs, issues, or PRs

## Context

What problem are we solving? What constraints apply (technical, social,
licensing)? What did we try before this proposal? Keep it factual; leave
"obvious" assumptions explicit because they will not be obvious in 18 months.

## Decision

What we are doing. One paragraph, present tense, no hedging. If you need
diagrams or code excerpts, this is where they go.

## Consequences

What we expect to happen as a result, both good and bad. Three subsections:

### Positive
- ...

### Negative
- ...

### Neutral
- ...

Be honest about the negatives. The point of writing this down is so that the
next person doesn't relearn the same trade-off.
```

Status transitions:

- `proposed` — the ADR PR is open, the seven-day objection window may apply
  per [governance.md](../governance.md#decision-making).
- `accepted` — the PR merged, the decision is in force.
- `superseded by ADR-XXXX` — replaced by a later ADR; keep the file in place
  with the superseding link.
- `deprecated` — the decision no longer applies but nothing replaces it;
  rare.

---

## Current ADRs

- [ADR-0001 (draft)](0001-backend-abstraction.md): Adopt a backend
  abstraction layer.

As the list grows, keep it ordered by ADR number, with a one-line summary so
readers can skim.

---

## Proposing a new ADR

1. **Pick the next number.** Look at the highest-numbered file in this
   directory and add one. Zero-pad to four digits.
2. **Write the file.** Use the template above. Keep it short — most ADRs
   should be one to three pages.
3. **Open a PR.** Title it `adr: ADR-NNNN <short title>`. Label it
   `breaking-change` if it falls under
   [governance.md's breaking-change rule](../governance.md#decision-making).
4. **Discuss on the PR.** Reviewers leave comments on the file directly. If
   the discussion outgrows the PR, move it to a Discussion and link back.
5. **Land.** When approved (and the seven-day window has elapsed for
   breaking changes), flip the status from `proposed` to `accepted` in the
   same PR and merge.

ADRs do not have to be perfect at merge time — they have to be honest. A
short, opinionated ADR that lands is more valuable than a comprehensive one
that lives in a branch forever.
