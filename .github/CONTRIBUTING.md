# Contributing to AgentStack

Thanks for your interest in contributing to AgentStack. This guide covers how to set up a development environment, the conventions the project follows, and how to get a change merged.

AgentStack is alpha software. Expect rough edges, and please open an issue or discussion before starting a large change so we can sanity-check direction.

## Code of conduct

Participation in this project is governed by [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). By contributing, you agree to uphold it.

## Development setup

Requirements:

- Python 3.11+
- Git
- macOS 14+ for the MLX backend, or any OS for the Ollama backend

Clone the repository and install in editable mode with the development extras:

```bash
git clone https://github.com/lndsmedia/AI_STACK.git agentstack
cd agentstack
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -e .[dev,all]
pre-commit install
```

The `dev` extra pulls in `pytest`, `ruff`, `black`, and `pre-commit`. The `all` extra installs every backend and feature extra so you can run the full test suite.

## Branch naming

Branch off `main`. Use a short, kebab-case prefix that matches the change type:

- `feat/<slug>` — new feature
- `fix/<slug>` — bug fix
- `docs/<slug>` — docs only
- `refactor/<slug>` — internal restructure, no behavior change
- `test/<slug>` — test-only changes
- `chore/<slug>` — tooling, CI, dependencies

Examples: `feat/ollama-streaming`, `fix/router-context-leak`, `docs/quickstart-rewrite`.

## Commit style

AgentStack follows [Conventional Commits](https://www.conventionalcommits.org/). Format:

```
<type>(<optional scope>): <short summary>

<optional body>

<optional footer>
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`, `build`, `ci`.

Examples:

```
feat(router): add intent-based vision fallthrough
fix(coder): clamp tool output to working dir
docs(readme): clarify memory budget on 64 GB Macs
```

Keep the summary under 72 characters, written in the imperative mood, with no trailing period.

## Running tests

AgentStack uses `pytest`. Tests live under `tests/` and mirror the source layout.

```bash
pytest                       # full suite
pytest tests/router          # one subtree
pytest -k "fallback"         # by keyword
pytest --cov=src             # with coverage
```

Add or update tests for any behavior change. Bug fixes should include a regression test that fails on `main` and passes on your branch. Model-dependent tests should be marked `@pytest.mark.slow` and are skipped by default in the lightweight tier.

## Code style

- **Formatter:** `black` (default settings).
- **Linter:** `ruff` (config in `pyproject.toml`).
- **Type hints:** required on new public functions and module-level APIs.
- **Docstrings:** required on public functions and classes. A single line is fine when the signature is self-explanatory.

Run the checks locally:

```bash
ruff check .
black .
```

`pre-commit` runs these automatically on staged files.

## Opening a pull request

1. Fork the repo and create a topic branch.
2. Make focused commits. Rebase or squash noise before opening the PR.
3. Run the full check locally:
   ```bash
   ruff check .
   black .
   pytest
   ```
4. Push and open a PR against `main`.
5. Fill in the PR template. Include:
   - A short description of the change and why.
   - Linked issue (`Closes #123`) where applicable.
   - Test plan — what you ran and what you saw.
   - Screenshots or asciinema for TUI changes.
6. A maintainer will review. Expect at least one round of feedback on non-trivial changes.

Keep PRs small. If a change touches more than a few hundred lines, consider splitting it into a stack.

## Where to ask questions

For usage questions, design discussion, and anything that is not a confirmed bug, see [`SUPPORT.md`](SUPPORT.md) for the right channel.

## License

By contributing, you agree that your contributions will be licensed under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), the same license that covers the project.
