# Development

How to hack on AgentStack locally, run the tests, and ship a release.

## Get set up

```bash
git clone https://github.com/<org>/agentstack.git
cd agentstack
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,all]"
pre-commit install
```

The `[dev]` extra brings in pytest, ruff, black, mypy, build, and
twine. The `[all]` extra brings in every backend so the test suite can
run against all of them.

## Run the tests

```bash
pytest                # full suite
pytest -k router      # only tests matching "router"
pytest --backend mlx  # constrain backend-specific tests
```

The suite is split into:

- `tests/unit/` - no I/O, no models. Fast. Runs in CI on every push.
- `tests/integration/` - exercises a real backend. Skipped by default
  unless `AGENTSTACK_RUN_INTEGRATION=1` is set.
- `tests/e2e/` - end-to-end through the TUI driver. Slow. Runs nightly.

Aim for unit tests on new code unless you are touching the backend
interface or the file tools.

## Lint and format

```bash
ruff check src tests       # static analysis
ruff check --fix src tests # auto-fixes the safe subset
black src tests            # formatting
mypy src                   # type checking
```

`pre-commit` runs all of the above on staged files. Don't skip it.

## Project layout

```
agentstack/
  src/
    config.py              # constants and config loader
    orchestrator.py        # turn loop, mode contract, retries
    router.py              # routing logic
    specialists/           # brain/coder/vision/retrieval implementations
    backends/              # MLXBackend, OllamaBackend, OpenAIBackend
    tools/                 # built-in tools
    chains/                # canned chains
    tui/                   # Textual UI
    cli/                   # agentstack-cli entrypoint
    server/                # optional HTTP server
  tests/
    unit/
    integration/
    e2e/
  docs/                    # this folder
  pyproject.toml
  README.md
```

If you are adding a feature, find the existing module that owns the
concept. New top-level modules need a brief discussion in the PR.

## Adding a specialist

The specialist interface is in `src/specialists/__init__.py`. To add a
new slot:

1. Add the slot to the `MODELS` config table.
2. Add a router weight or pattern so the new slot can be selected.
3. Decide whether the slot is "heavy" (subject to memory management) or
   resident.
4. Cover it with at least one unit test in `tests/unit/specialists/`.

## Writing a chain

Chains live in `src/chains/`. Each is a class with `name`, `args`
schema, and an async `run()` that issues `step.<specialist>(...)` calls.
Once defined, register it in `src/chains/__init__.py`. It then becomes
available to `agentstack-cli chain <name>`, the TUI's `/chain` menu, and the
HTTP `/v1/chain` endpoint.

## Build artifacts

```bash
python -m build           # wheel + sdist into dist/
twine check dist/*        # sanity-check the metadata
```

The wheel is `agentstack-<version>-py3-none-any.whl`. It is pure Python;
no compiled extensions. The MLX, Ollama, and OpenAI dependencies are all
optional extras.

## Conventional commits

Commit messages follow the Conventional Commits spec:

```
feat(router): brain-as-router uses JSON output for slot selection
fix(file-tools): refuse symlinks that escape the workspace
docs(quickstart): clarify /image example
chore(deps): bump mlx-lm to 0.16
```

Types we use: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`,
`perf`, `build`, `ci`.

This is what feeds the changelog. PRs that introduce a user-visible
change without a `feat` or `fix` commit get nudged back for a rewrite.

## Pre-commit hooks

`.pre-commit-config.yaml` runs:

- `ruff check --fix`
- `black`
- `mypy` on changed files
- `pytest tests/unit/` quick sanity check
- `commitlint` (Conventional Commits)

If a hook fails, fix the issue and make a new commit. Never use
`--no-verify`.

## Pull requests

- One change per PR. If you find an unrelated bug, file a separate PR.
- Tests required for new behaviour. Bug fixes need a regression test.
- Update the relevant docs in this folder.
- Squash on merge.

## Release process

Releases are tagged with `v<major>.<minor>.<patch>`. GitHub Actions
handles the build and publish.

1. Update `__version__` in `src/agentstack/__init__.py`.
2. Update `CHANGELOG.md` with the entries since the last tag.
3. Commit:

   ```bash
   git commit -m "chore(release): v0.3.1"
   ```

4. Tag and push:

   ```bash
   git tag -s v0.3.1 -m "v0.3.1"
   git push origin main --tags
   ```

5. CI runs `python -m build`, signs the artifacts, and publishes to
   PyPI as `agentstack`. The GitHub release notes are generated from the
   changelog entry.

If the publish step fails, fix the underlying issue and tag a new patch
version. **Never** delete and re-push an existing tag - it breaks
anyone who has already pulled.

## Backports

We support the previous minor release for security fixes for 6 months.
Backports are cherry-picked onto `release/<minor>` branches and tagged
the same way as a regular release.

## Issue triage

Issues are triaged weekly. Labels:

- `bug` - reproducible misbehaviour.
- `feat` - new capability.
- `docs` - documentation improvement.
- `question` - support; usually closes with a docs pointer.
- `good first issue` - small, well-scoped, no domain knowledge needed.

If you want to work on an issue, leave a comment and a maintainer will
assign it.

## Code of conduct

We follow the Contributor Covenant 2.1. See `.github/CODE_OF_CONDUCT.md`.
Be kind.
