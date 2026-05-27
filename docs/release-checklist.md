# Release Checklist

Step-by-step procedure for cutting an AgentStack release. The goal is that any
maintainer (see [MAINTAINERS](../.github/MAINTAINERS.md)) can follow this list
top-to-bottom and ship a release without surprises.

Releases are tagged on `main`. Hotfixes branch from the previous tag — see
[Hotfix process](#hotfix-process) below. For the human-side rules about *what*
goes into a release, see [governance.md](governance.md) and
[the roadmap](roadmap.md).

> Convention: `X.Y.Z` below is the version being released, e.g. `0.4.0`.
> Every command block assumes you are in a fresh clone with `main` checked out
> and your release signing key configured.

---

## Pre-release

Run through this list before tagging. Stop at the first item that fails — fix
the underlying cause, do not work around it.

- [ ] **Branch is green on CI.** `main` has a green run from
  [.github/workflows/ci.yml](../.github/workflows/ci.yml) — lint, type-check,
  and tests on Python 3.10 / 3.11 / 3.12 — on the exact commit you intend to
  tag. A green run on a parent commit is not enough.
- [ ] **CHANGELOG updated.** [CHANGELOG.md](../CHANGELOG.md) has a new
  `## [X.Y.Z] - YYYY-MM-DD` section under `## [Unreleased]`, with the
  Added / Changed / Deprecated / Removed / Fixed / Security subsections that
  apply. Verify there are no lingering entries under `[Unreleased]` that
  should have moved.
- [ ] **Version bumped in source.** Update `VERSION = "X.Y.Z"` in
  [src/branding.py](../src/branding.py) and `version = "X.Y.Z"` in
  [pyproject.toml](../pyproject.toml). These two must match; the test suite
  asserts this.
- [ ] **README badges still accurate.** Check that the version, license, and
  Python-version badges in [README.md](../README.md) reflect reality. If the
  release adds or drops a supported Python, fix the matrix in
  [pyproject.toml](../pyproject.toml) classifiers and the CI workflow too.
- [ ] **Docs have no broken cross-links.** Walk [docs/](.) and the root-level
  markdown files looking for `[...](...)` links that no longer resolve. A
  cheap check: `python -m markdown-link-check` or equivalent against every
  `.md` in the tree.
- [ ] **Migration notes written.** If the release breaks anything — even
  something subtle, like a config default change — there is a "Migrating from
  X.(Y-1)" section in the CHANGELOG entry and a corresponding paragraph in
  [docs/configuration.md](configuration.md) or
  [docs/architecture.md](architecture.md), whichever applies.
- [ ] **ADRs filed for significant changes.** Anything that altered the shape
  of the codebase has a corresponding ADR landed in
  [docs/adr/](adr/README.md). See
  [governance.md](governance.md#decision-making) for what "significant" means.

When every box is checked, commit the version bump and CHANGELOG date as a
single PR titled `release: X.Y.Z`. Merge it via the normal review process —
the tag goes on the merge commit.

---

## Tagging

```sh
# From main, with the release commit at HEAD:
git pull --ff-only
git tag -s vX.Y.Z -m "Release X.Y.Z"
git push origin vX.Y.Z
```

- Tags are **signed** (`-s`). An unsigned tag will be rejected by the release
  workflow. If you do not have a signing key configured, set one up before
  attempting a release — do not push an unsigned tag.
- The tag name is `vX.Y.Z` with the leading `v`. The release workflow
  matches on this prefix; tags without it will not trigger publishing.

---

## Publish

Publishing is automated. Once the tag lands on the remote:

- [ ] **`release.yml` triggered.** Confirm
  [.github/workflows/release.yml](../.github/workflows/release.yml) started a
  run for `vX.Y.Z` within a minute or two of the push. If it didn't, the tag
  name is wrong or the workflow file has drifted.
- [ ] **PyPI publish succeeded.** The release workflow uses PyPI **trusted
  publishing** (OIDC); there is no token to manage. Watch the workflow
  through to its final "publish" step and confirm a green check. The new
  version should appear on [pypi.org/project/agentstack](https://pypi.org/project/agentstack/)
  within a minute of the workflow finishing.
- [ ] **Smoke test from a clean environment.** In a fresh virtualenv:
  `pip install agentstack==X.Y.Z` then `agentstack --version`. The version
  string should match what you tagged. This catches packaging mistakes that
  passed CI but break in the wild (missing files in `MANIFEST.in`, etc.).

---

## Post-release

- [ ] **GitHub Release notes drafted from CHANGELOG.** The release workflow
  creates a draft release; promote it to published after pasting the relevant
  CHANGELOG section into the body. Title format: `vX.Y.Z — short headline`.
- [ ] **Announce on Discussions.** Open a post in the *Announcements* category
  of [GitHub Discussions](https://github.com/lndsmedia/AI_STACK/discussions)
  with the highlights and a link to the release. Keep it short — the
  CHANGELOG is the source of truth.
- [ ] **Branch protection on `main` reaffirmed.** Confirm the rule on `main`
  still requires green CI, a signed commit, and one maintainer review. The
  release process must not relax this; if it did, restore it before walking
  away.
- [ ] **Roadmap updated.** Move shipped items in [the roadmap](roadmap.md)
  out of *Next* and into *Now*; promote items from *Later* into *Next* as
  capacity allows.

---

## Hotfix process

When a regression in a released version warrants an immediate fix:

1. **Branch from the tag, not from main:**
   ```sh
   git checkout -b hotfix/X.Y.(Z+1) vX.Y.Z
   ```
2. **Apply the minimal fix.** A hotfix branch carries the smallest possible
   change — the bug, its test, and the CHANGELOG entry. Do not pull in
   unrelated work from `main`.
3. **Bump the patch version** (`X.Y.(Z+1)`) in
   [src/branding.py](../src/branding.py) and
   [pyproject.toml](../pyproject.toml). Add a `## [X.Y.(Z+1)] - YYYY-MM-DD`
   entry to [CHANGELOG.md](../CHANGELOG.md).
4. **Open a PR against `main`.** It must still go through CI and review; the
   "hotfix" label exists only to mark urgency, not to skip checks.
5. **Tag and publish** following the [Tagging](#tagging) and
   [Publish](#publish) sections above.
6. **Forward-port if needed.** If `main` has diverged, cherry-pick the fix
   onto `main` in a follow-up PR. Never let a fix live only on a hotfix
   branch.

---

## Yanking a release

If a published release is dangerous (data loss, security exposure, or
unrecoverable breakage) and a hotfix is not enough, yank it. Yanking does not
delete the version — it just hides it from `pip install agentstack` without a
pin — so existing pins keep working but new installs default to a safe one.

1. **Yank on PyPI.**
   ```sh
   pip install --upgrade twine
   # twine does not yank; use the web UI or the pypi-cli:
   #   https://pypi.org/manage/project/agentstack/release/X.Y.Z/
   # Click "Options" → "Yank release" and provide a one-line reason.
   ```
2. **Un-publish the GitHub release.** Edit the release in the GitHub UI and
   flip it from *Latest release* to *Draft*. Leave the tag in place — others
   may have already cloned it, and rewriting history makes things worse.
3. **Annotate the CHANGELOG.** Edit the `## [X.Y.Z]` section in
   [CHANGELOG.md](../CHANGELOG.md) to prepend `**YANKED YYYY-MM-DD:** <reason>`.
   Commit this change to `main`.
4. **Publish a fixed release.** Either cut a hotfix (preferred) or roll the
   next planned release. Reference the yanked version in its CHANGELOG entry
   so users know why the gap exists.
5. **Post-mortem.** Open a Discussion summarizing what failed and what
   pre-release check would have caught it. Update this checklist if the
   answer is "nothing did, and nothing currently would."
