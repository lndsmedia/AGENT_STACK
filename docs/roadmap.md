# AgentStack Roadmap

This is the public roadmap for [AgentStack](https://github.com/lndsmedia/AI_STACK).
It lays out what shipped, what is queued for the next minor, and where we expect
to land at 1.0. Dates are deliberately omitted — the order is firm, the cadence is
best-effort. We move items between horizons rather than slipping dates.

For governance and how items get accepted, see [docs/governance.md](docs/governance.md).
For how a roadmap item becomes a release, see [docs/release-checklist.md](docs/release-checklist.md).

---

## Now — v0.3.x (shipped 2026-05-14)

Public 0.3.0 is the first release under the **AgentStack** name. The headline
items shipped in this train:

- **Backend abstraction** ([src/backends/](src/backends/)) — a `Backend` ABC with
  concrete adapters for MLX, Ollama, and OpenAI-compatible HTTP endpoints. See
  [ADR-0001](docs/adr/0001-backend-abstraction.md) for the design rationale.
- **Cross-platform file tools** — Linux, macOS, and Windows behave identically,
  including OS-native recycle-bin deletion.
- **Standardized packaging** — `pyproject.toml` (PEP 621), pinned
  `requirements.txt`, and the `agentstack` / `agentstack-cli` console entry
  points published to PyPI.
- **Continuous integration** — lint, type-check, and test matrices across
  Python 3.10 / 3.11 / 3.12 ([.github/workflows/ci.yml](.github/workflows/ci.yml)).
- **Public documentation set** — rebuilt [README.md](../README.md),
  [CONTRIBUTING.md](../.github/CONTRIBUTING.md), [brand.md](brand.md), and a
  full [docs/](.) tree.

Point releases on the 0.3 line are bug fixes and documentation only — no new
features, no breaking changes. See the [CHANGELOG](CHANGELOG.md) for the
complete list.

---

## Next — v0.4 (planned)

Twelve concrete deliverables sit in the 0.4 queue. Items in this list have an
owner, a sketch of the design, and at least a draft of the interface; they are
not aspirations.

1. **Reranker for retrieval.** Add a cross-encoder rerank stage on top of the
   existing BGE-M3 dense retrieval ([docs/retrieval.md](docs/retrieval.md)) so
   the top-k passages handed to the brain are actually relevant, not just
   semantically near.
2. **Document ingestion: PDF and DOCX.** Extend [src/ingest.py](src/ingest.py)
   beyond plain text and Markdown to cover PDFs (text extraction + table
   awareness) and Word documents. Tracked alongside
   [docs/retrieval.md](docs/retrieval.md).
3. **Plugin orchestrator wire-up.** The plugin system today does discovery only
   ([src/plugins/](src/plugins/), see [docs/plugins.md](docs/plugins.md)).
   Wire plugin-provided tools into the orchestrator's tool-call loop so
   third-party plugins can actually run.
4. **Vision via Ollama (llava).** Today the vision slot
   ([src/models/qwen_vision.py](src/models/qwen_vision.py)) only works on the
   MLX backend. Add a llava-family path for Ollama users.
5. **Config-driven slot model swap.** Move model IDs out of `_BACKEND_MODEL_IDS`
   class attributes and into `agentstack.config.yaml` so users can change
   models without editing source. See
   [docs/configuration.md](docs/configuration.md).
6. **Mode-aware streaming.** Stream chunks from the orchestrator with the
   active mode ([src/modes.py](src/modes.py)) attached so the TUI can render
   per-mode styling without inferring it from text.
7. **JSON-mode for structured outputs.** A first-class structured-output path
   on the `Backend` ABC, lowered to native JSON modes on backends that support
   them (Ollama `format: json`, OpenAI `response_format`) and a constrained
   sampler fallback on MLX.
8. **Async orchestrator API.** An `async`-native entry point alongside the
   blocking one in [src/orchestrator.py](src/orchestrator.py) — used first by
   the FastAPI server ([docs/api-server.md](docs/api-server.md)) and later by
   the TUI.
9. **MCP-style tool protocol exploration.** Prototype a Model-Context-Protocol
   compatible tool adapter so AgentStack can host tools defined elsewhere and
   expose its own tools to MCP clients. Tracked as a draft ADR.
10. **Retrieval evals.** A small held-out evaluation set in `tests/eval/` so
    reranker / ingestion changes can be measured rather than vibes-checked.
11. **TUI polish.** Mode switcher, persistent input history, and a tools panel
    that surfaces in-flight tool calls.
12. **Tighter logger schema.** Promote [src/logger.py](src/logger.py) events to
    a stable JSON schema so external dashboards can consume them.

Anything not on this list is, by default, **not** in 0.4. Open an issue or a
GitHub Discussion to propose additions.

---

## Later — v1.0

1.0 is the "we mean it" release. Stable public API, semantic versioning
enforced, breaking changes only on majors. The items below are what we believe
v1 needs; expect the list to shift as we learn from 0.4.

- **Fine-tuning pipeline driven by interaction logs.** Turn the logger output
  into a clean training corpus and ship a documented LoRA pipeline so users can
  specialize a slot on their own usage. Opt-in only.
- **Router trained on real usage data.** Replace heuristic routing in
  [src/router.py](src/router.py) with a small classifier trained on collected
  brain-as-router decisions. Improves cold-start latency on routine queries.
- **Multi-agent orchestration.** Move from one-brain-many-tools to true
  multi-agent: explicit agents with their own context, message-passing between
  them, and a supervisor that schedules them.
- **Telemetry, opt-in with privacy guarantees.** Anonymous, aggregated
  telemetry (model used, latency buckets, error counts — never prompt content)
  that is opt-in at install time and documented in
  [SECURITY.md](../.github/SECURITY.md).
- **Official Docker images.** Multi-arch images published to GHCR alongside
  PyPI on every release, building on the current
  [Dockerfile](Dockerfile) / [docker-compose.yml](docker-compose.yml).
- **Marketing site.** A small static site at agentstack.dev with the README,
  docs, and a getting-started flow. Same content as the repo — no marketing
  fluff, no SEO theatre.

---

## How decisions are made

AgentStack is maintainer-driven, with public proposals encouraged through
[GitHub Discussions](https://github.com/lndsmedia/AI_STACK/discussions).
Maintainers and their authority are documented in
[MAINTAINERS](../.github/MAINTAINERS.md) and [governance.md](governance.md).

- **Small changes** (bug fixes, doc edits, additive features that fit existing
  abstractions) land via PR with one maintainer review.
- **Significant changes** (new public surface, new dependency, changed
  behavior of existing public API) require an Architecture Decision Record in
  [docs/adr/](docs/adr/) — see the
  [ADR index](docs/adr/README.md).
- **Breaking changes** follow the lazy-consensus-with-objection rule from
  [docs/governance.md](docs/governance.md): any maintainer can veto within
  seven days.

Roadmap items themselves require explicit consensus among maintainers. If
you would like to argue for an item, open a Discussion — that is where
roadmap items are debated before they land in this file.

## How to influence the roadmap

1. **Open a Discussion.** "Now / Next / Later — proposal: X" is a fine title.
   Sketch the problem, the proposed shape of a solution, and what you would
   give up to get it. The opportunity cost matters as much as the upside.
2. **Prototype.** A working spike beats a long thread. Even a rough branch
   demonstrating feasibility moves an item up the queue.
3. **Volunteer to maintain it.** Items with a willing long-term owner land
   sooner than items the maintainers have to keep alive themselves.
4. **File an ADR draft.** For anything cross-cutting, an ADR PR is the
   highest-signal way to push an idea forward. See
   [docs/adr/README.md](docs/adr/README.md) for the template.

What we don't accept as roadmap input: "+1" comments, vendor pitches without
a working integration, and feature requests that would force a hard dependency
on a specific cloud provider.
