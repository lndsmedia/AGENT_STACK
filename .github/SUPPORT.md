# Getting Help with AgentStack

A guide to where to ask for what. Pick the channel that matches your situation — using the right one means a faster answer and less noise for everyone.

## Read the docs first

Most setup, configuration, and "how do I" questions are answered in the project documentation:

- [`README.md`](README.md) — overview, quickstart, defaults.
- [`docs/installation.md`](docs/installation.md) — install on Mac, Linux, or Windows.
- [`docs/configuration.md`](docs/configuration.md) — every environment variable and config knob.
- [`docs/backends.md`](docs/backends.md) — MLX vs Ollama vs OpenAI-compatible.
- [`docs/architecture.md`](docs/architecture.md) — how the orchestrator, router, and slots fit together.
- [`docs/faq.md`](docs/faq.md) — common questions answered.

If something in the docs is unclear, that itself is a bug — please open an issue.

## Where to ask

- **GitHub Discussions** — for usage questions, design conversations, "is this the right way?", and ideas you want to think through publicly.
- **GitHub Issues** — for confirmed bugs (with reproduction steps) and concrete feature requests.
- **Pull Requests** — for actual code changes. See [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening one.

If you're not sure whether something is a bug or a usage question, start in Discussions. A maintainer can flip it to an issue if it turns out to be a real bug.

## Reporting a bug

Open an Issue with:

- What you tried (commands run, config used).
- What you expected.
- What happened instead — include any traceback verbatim.
- OS, Python version, backend (`AGENTSTACK_BACKEND`), and AgentStack version (`agentstack-cli version`).
- Minimal reproduction if you can manage one. Smaller is better.

## Reporting a security issue

Security vulnerabilities should not be filed as public issues. See [`SECURITY.md`](SECURITY.md) for the disclosure process. In short: open a GitHub Security Advisory on the repository, or email the address listed there.

## Response times

AgentStack is a community project with limited maintainer time. We aim to:

- Acknowledge security reports within 72 hours.
- Triage new issues weekly.
- Review PRs within a couple of weeks of opening (longer if they're large or touch the core).

We may not be able to fix everything. Patches are very welcome.

## Commercial support

There is no commercial support offering at this time. If your organization depends on AgentStack and would benefit from one, open a Discussion — that's useful signal.
