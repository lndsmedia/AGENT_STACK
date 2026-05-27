<!--
Maintainers: the contact email below (security@agentstack.dev) is a placeholder.
Set up the inbox / alias before the next public release.
-->

# Security Policy

Thank you for helping keep **AgentStack** and its users safe. AgentStack is a local AI
orchestration platform that drives model inference and file operations on a
user's own machine, so security issues — particularly around the file tools
and the API fallback layer — are taken seriously.

## Supported Versions

Security fixes are issued for the latest minor release. Older minor versions
are supported for 90 days after a new minor ships.

| Version | Supported          |
| ------- | ------------------ |
| 0.3.x   | Yes                |
| 0.2.x   | Until 2026-08-14   |
| < 0.2   | No                 |

## Reporting a Vulnerability

Please **do not** open public GitHub issues for security problems.

Preferred channels, in order:

1. **GitHub Security Advisories** — open a private advisory on the AgentStack
   repository (`Security` tab → `Report a vulnerability`).
2. **Email** — `security@agentstack.dev` with the subject prefix `[agentstack-security]`.

Please include:
- A description of the issue and its impact.
- Steps to reproduce (a minimal proof-of-concept is ideal).
- The AgentStack version, OS, and Python version.
- Whether the vulnerability is already public.

We aim to acknowledge new reports within **72 hours** and to issue a fix or
mitigation within **90 days** of confirming the issue. We will coordinate
public disclosure with you once a patch is available.

## Scope

In scope for this policy:

- The orchestrator and routing layer (`src/orchestrator.py`, `src/router.py`).
- The file tools (`src/tools/file_tools.py`) — including path traversal,
  symlink escapes, credential-directory exposure, and trash handling.
- The API fallback layer (Anthropic / Claude calls) and how secrets such as
  `ANTHROPIC_API_KEY` are read and not logged.
- Ingestion and retrieval pipelines.
- The TUI surface and any data it persists.

Out of scope:

- Third-party model weights and the security properties of the underlying
  language models themselves.
- Operating-system-level vulnerabilities (kernel, drivers, the OS Trash /
  Recycle Bin implementation).
- Vulnerabilities in third-party Python packages — please report those
  upstream. We will, however, update pinned versions promptly once an
  advisory is available.
- Issues that require an attacker who already has full local user privileges.

## File-Tool Sandbox

By default the file tools operate inside a dedicated workspace
(`~/agentstack-workspace`) rather than the user's entire home directory. You can
widen or narrow this:

```bash
# Widen to the full home directory (NOT recommended for untrusted prompts)
export AGENTSTACK_WORKSPACE="$HOME"

# Narrow to a single project
export AGENTSTACK_WORKSPACE="$HOME/Desktop/my-project"
```

Even with a wide workspace, AgentStack always blocks:

- OS system directories (per-platform — e.g. `C:\Windows`, `/etc`, `/System`).
- Credential directories: `.ssh/`, `.gnupg/`, `.aws/`, `.config/gh/`,
  `.config/git/`, `.config/anthropic/`.
- Sensitive file types: `.env`, `.pem`, `.key`, `.gitconfig`, `.netrc`,
  `.npmrc`, `.pypirc`, shell history files, and others.
- Paths containing `..` segments, and paths whose parent components escape
  the workspace through a symlink.

## Safe Harbor

We support good-faith security research. As long as you make a reasonable
effort to avoid privacy violations, data destruction, and service disruption
during your testing, we will not pursue legal action against you for your
research.
