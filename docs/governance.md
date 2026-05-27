# Governance

AgentStack is an open-source project under the Apache 2.0 license. This document
describes who makes decisions, how those decisions are made, and how to escalate
when the normal process fails. It is the contract between the maintainers and
everyone else who contributes to or depends on the project.

For who is a maintainer right now, see [MAINTAINERS](../.github/MAINTAINERS.md). For
the procedural side of shipping a release, see
[release-checklist.md](release-checklist.md). For the long-term direction, see
[the roadmap](roadmap.md).

---

## Maintainers

A maintainer holds the commit bit on
[github.com/lndsmedia/AI_STACK](https://github.com/lndsmedia/AI_STACK) and the
trusted-publisher relationship with the `agentstack` PyPI project. Maintainers
are the only people who can:

- Merge pull requests into `main`.
- Tag and publish releases (see [release-checklist.md](release-checklist.md)).
- Approve or veto Architecture Decision Records
  (see [adr/README.md](adr/README.md)).
- Change roadmap items between horizons in [the roadmap](roadmap.md).

**Lead maintainer.** Among the maintainers, one is designated lead. The lead
breaks ties and is the final escalation point — see
[Conflict resolution](#conflict-resolution). The current lead is identified in
[MAINTAINERS](../.github/MAINTAINERS.md).

**Current maintainers.** See [MAINTAINERS](../.github/MAINTAINERS.md). That file is the canonical list and is updated as part of the same PR
that grants or revokes commit access.

---

## Adding maintainers

New maintainers are added by **consensus of existing maintainers**, recorded
on a PR that updates [MAINTAINERS](../.github/MAINTAINERS.md). The bar is not
"prolific contributor" — it is "I trust this person's judgment on what
*not* to merge."

Typical signals: months of high-quality reviews, ownership of a non-trivial
subsystem (a backend, the retrieval pipeline, the TUI), and demonstrated
willingness to say "no, this doesn't fit" on a PR they would otherwise like.

A maintainer may step down at any time by opening a PR removing themselves
from [MAINTAINERS](../.github/MAINTAINERS.md). A maintainer may be removed by
consensus of the other maintainers; in practice this happens for inactivity
(no review activity for six months) rather than misconduct.

---

## Decision-making

AgentStack uses three modes of decision-making, scaled to the stakes:

### Lazy consensus on PRs

Most pull requests merge on a single maintainer's approval. The author opens
the PR, CI runs, a maintainer reviews and approves, the PR lands. No
discussion threshold, no waiting period. This is the default for bug fixes,
doc edits, refactors that don't change public behavior, and additive features
that fit existing abstractions.

If a maintainer objects, they leave a request-changes review. The PR doesn't
merge until the objection is resolved by discussion on the PR.

### Explicit consensus on roadmap items

Adding, removing, or reordering items in [the roadmap](roadmap.md) requires
explicit agreement from at least a majority of maintainers, recorded in the
roadmap PR. The roadmap is the project's contract with users about what is
coming; changing it casually erodes trust faster than any other lever we have.

### Lazy-consensus-with-objection for breaking changes

Any change to public behavior — the CLI surface, the config schema, the
plugin contract ([src/plugins/](../src/plugins/)), the backend ABC
([src/backends/base.py](../src/backends/base.py)) — is a breaking change and
requires:

1. An Architecture Decision Record (see [adr/README.md](adr/README.md)) on a
   PR, labeled `breaking-change`.
2. A **seven-day** waiting period after the ADR is opened, during which any
   maintainer may veto by leaving a request-changes review on the ADR PR
   with their reasoning. A veto halts the change; it is not a delay.
3. After seven days with no veto, the ADR is accepted and the change can be
   implemented in a subsequent PR.

The seven-day window exists so a maintainer on vacation cannot be steamrolled.
It is not negotiable downward, even for "obvious" changes — the *appearance*
of fairness is part of the value.

---

## Conflict resolution

Most disagreements are resolved on the PR or the ADR thread where they
surface. When they cannot be:

1. **Move the discussion to a Discussion.** Long disagreements on a PR
   thread are hard to read and harder to summarize. The author or any
   maintainer can move the debate to
   [GitHub Discussions](https://github.com/lndsmedia/AI_STACK/discussions)
   with a link back to the PR.
2. **Maintainers attempt to reach consensus.** With the discussion in a
   dedicated thread, maintainers state their positions and try to converge.
   Most disagreements end here.
3. **Appeal to the lead maintainer.** If maintainers cannot converge, any
   maintainer can ask the lead (identified in
   [MAINTAINERS](../.github/MAINTAINERS.md)) to make a binding call. The lead's
   decision is final for that question; it does not bind future decisions on
   similar questions, and the lead is expected to explain the reasoning so
   the precedent is visible.

This process is deliberately heavy at the end, because most conflicts are
resolved earlier. If the lead is hearing more than a few appeals a year, the
earlier steps are broken and the maintainers should fix them.

---

## Trademark and brand

The **AgentStack** name, the AgentStack logo, and the visual identity
defined in [brand.md](brand.md) are managed by the maintainers. The code
is Apache 2.0; the brand is not.

Forks are welcome. A fork may keep the AgentStack name and logo **only if**
it remains substantially compatible with upstream — same public CLI surface,
same config schema, same plugin contract — so that "AgentStack" continues to
mean a specific thing in users' heads. A fork that diverges in
user-observable behavior must rename itself before redistributing.

If you are unsure whether your use of the name is allowed, open a Discussion
and ask. The default answer is "probably yes" for educational, documentary,
and personal use; "ask first" for anything commercial.

---

## End of life

If AgentStack is ever wound down, the maintainers commit to:

- **12-month deprecation warning.** A clear announcement in
  [GitHub Discussions](https://github.com/lndsmedia/AI_STACK/discussions),
  [README.md](../README.md), and the release notes, twelve months before
  ordinary releases stop.
- **6-month security-only window.** After the deprecation period, a further
  six months of security-only releases — no new features, no behavior
  changes, only fixes for CVEs and the like.
- **Hand-off or archive.** At the end of the security window, the
  maintainers either hand the project to a willing successor team (with a PR
  updating [MAINTAINERS](../.github/MAINTAINERS.md)) or archive the GitHub repo
  with a final release tag and a pointer to forks if any exist.

This commitment exists so users can depend on AgentStack without worrying
that it will disappear overnight. It binds the maintainers; it does not bind
external contributors.
