# Changelog

All notable changes to AgentStack will be documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-05-14

### Added
- Public release under the **AgentStack** name (rebranded from the internal `AI_STACK` codename).
- Backend abstraction layer with pluggable adapters for **MLX** (default on Apple Silicon),
  **Ollama** (cross-platform local), and **OpenAI-compatible** HTTP endpoints (cloud or
  self-hosted: LM Studio, vLLM, llama.cpp server, etc.).
- Cross-platform file tools that work identically on Linux, macOS, and Windows, including
  safe deletion via the OS recycle bin (`send2trash`).
- Standardized Python packaging: `pyproject.toml` (PEP 621), pinned `requirements.txt`,
  `MANIFEST.in`, and the `agentstack` and `agentstack-cli` console entry points.
- Continuous integration workflows for linting, type-checking, and tests across the
  supported Python versions (3.10 / 3.11 / 3.12).
- Public documentation: rewritten README, contributing guide, brand guide, and a
  changelog (this file).

### Changed
- Project rebranded from `AI_STACK` to `agentstack` on PyPI; the GitHub repository remains
  at `github.com/lndsmedia/AI_STACK` for now.
- Default OpenAI-compatible base URL points at a local server
  (`http://localhost:11434/v1`) so a fresh install works offline out of the box.

### Security
- Hardening pass across file I/O, subprocess execution, and tool-call validation.
- Secrets and API keys are now loaded exclusively from `.env` / environment variables;
  no credentials are read from or written to the repository.

[Unreleased]: https://github.com/lndsmedia/AI_STACK/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/lndsmedia/AI_STACK/releases/tag/v0.3.0
