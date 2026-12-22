# Changelog

All notable changes to the VETTING Python framework will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.2] - 2026-12-21

### Fixed
- Batch resume separates new results from an unterminated line, even after a partial UTF-8 character.
  It preserves earlier bytes and retries failed jobs.
- A successful result now includes a `resume_key`. Reusing its id with changed input or settings
  stops the batch before model calls. Older results still resume with a warning and a profile-name check.
- Batch input and output cannot point to the same file, even with `--no-resume`.
- The version helper preserves the Ruff, mypy and pytest settings in pyproject.toml.

## [0.2.1] - 2026-12-17

Ways to run VETTING beyond a Python import: a server for any app, a Docker image, and batch
runs for research and clusters. The library API is unchanged.

### Added
- `vetting-cli serve`: an OpenAI-compatible server (`/v1/chat/completions` with streaming,
  `/v1/models`, `/healthz`). Each profile in a config file is a model; replies add
  `vetting_info` and `safety_signals` like the VIABLE API. API key required on non-local
  addresses; drafts and verifier reasons returned only with `--include-trace`; provider errors
  become generic 502s; optional JSONL audit log and CORS allow-list.
- `vetting-cli batch`: JSONL in, JSONL out, with concurrency, per-line errors and resume.
- Config files of named profiles (YAML or JSON) and `Vetting.from_config()`.
- Provider addresses and optional keys from `<NAME>_BASE_URL` / `<NAME>_API_KEY`
  (e.g. `OLLAMA_BASE_URL`, `VLLM_BASE_URL`, `VLLM_API_KEY`).
- Docker image `ghcr.io/hichipli/vetting-python` (non-root, health check, amd64 and arm64),
  Docker Compose with Ollama for a fully local server, a Slurm + Apptainer + vLLM batch script,
  and a deployment guide (`docs/deployment.md`).
- `server` extra (`pip install "vetting-python[server]"`) for YAML config files.

### Changed
- README: vector architecture figure (light/dark SVG, PNG on PyPI), restructured for
  readers new to the project, results table from the paper, deployment overview, security
  model and limitations.
- Repository: squash merges with conventional pull request titles; `AGENTS.md`, pull request
  and issue templates, `SECURITY.md`, Dependabot for GitHub Actions.
- CI: lint, tests on Python 3.9 to latest, package build and install checks, a Docker image
  check, a single `CI passed` check and a `PR conventions` check; actions pinned to commit SHAs.

## [0.2.0] - 2026-12-17

Aligns the package with the published paper (Li, Zhang & Botelho, 2026,
https://doi.org/10.1016/j.caeai.2026.100646) and with VETTING on the VIABLE API.

### Added
- `Vetting`: one-object entry point. `Vetting("openai/gpt-6-luna", answer_key=..., policy=...)`,
  then `.ask()` (sync, works in Jupyter/Colab) or `.ask_async()`.
- Local and OpenAI-compatible platforms by name: `ollama`, `lmstudio`, `vllm`, `viable`,
  `openrouter`, `groq`, `deepseek`, `together`, `mistral`, `xai` (`create_provider()`).
- `on_fail="fallback" | "last_draft"`: when no draft passes, return the fallback message (default)
  or the last draft marked `verification_passed=False`, for products where the conversation must go on.
- `VettingResponse.explain()` (readable trace) and `VettingResponse.fallback_used`.
- `ProviderError` / `VettingError` exceptions.
- Plain-language `policy` mode (verifier criteria without an answer key), as in the classroom study.
- Rejected `temperature` / `max_tokens` parameters (reasoning models) are dropped or renamed and retried.
- Price tables for current OpenAI (`gpt-6-*`, `gpt-5.x`), Claude (`claude-*-5-5`, ...), Gemini
  (`gemini-4-*`, `gemini-3.x`) models and VIABLE aliases; local servers report cost 0.
- New Colab quickstart (`notebooks/vetting_quickstart.ipynb`), CLI rewrite (`--on-fail`), `CITATION.cff`.
- `scripts/live_smoke_test.py`: release check against a real model.
- GitHub Actions: tests on Python 3.9, 3.12 and latest for every PR; the publish workflow now runs
  the tests and checks that the release tag matches the package version.

### Changed
- **Fail closed:** when no draft passes, `content` is `fallback_message` instead of the last
  rejected draft. `on_fail="last_draft"` restores the old behavior.
- **Errors raise:** provider failures raise `ProviderError` instead of returning `"Error: ..."` as content.
- Drafts flagged `[REQUIRES_ATTENTION]` are verified too (the flag could be used to skip verification).
- Verifier feedback goes into the chat model's system prompt, so Claude and Gemini see it on retries
  (they previously dropped it and retried blind).
- The verdict format is always appended, so a custom policy without an answer key works.
- The verifier gets the draft inside `<response>` tags, marked as data. `**PASS**` / `PASS.` count as PASS.
- HTTP: 4xx errors (bad key, unknown model) fail at once instead of retrying with backoff.
- Gemini: API key sent in a header instead of the URL; `systemInstruction`; thinking tokens counted.
- Claude: real model IDs and prices (`claude-haiku-5-5`, `claude-sonnet-5-5`, ...); refusals flagged.
- `VettingConfig` accepts dicts for models and context items, and validates `mode` and `max_attempts`.
- `VettingSettings.to_dict()` / `save_to_file()` no longer write API keys.
- `CostTracker` no longer writes to `~/.vetting` unless `enable_persistence=True`.
- Unknown models cost 0.0 (with a warning) instead of being priced as `gpt-4o-mini`.
- Dependencies: only `aiohttp` (dropped unused `pydantic`, `dataclasses-json`, `typing-extensions`).
- Default model in `VettingConfigBuilder`, `VettingSettings` and the CLI is `gpt-6-luna`
  (OpenAI shuts down `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini` on 2027-01-14).
- Python 3.9+.

### Removed
- Provider `validate_api_key()` methods (they called retired models).
- Old example scripts, replaced by `vetting_python/examples/quickstart.py`.
- Root-level manual test scripts (`test_real_api.py`, ...) and the one-off 0.1.0 reports
  (`VERSION_INFO.md`, `PYPI_RELEASE_REPORT.md`, `TESTING_REPORT.md`); see this changelog instead.
- Aliases that pointed at retired or non-existent model IDs.

### Fixed
- `VettingConfig(chat_model={...})` (used in the README and CLI) crashed.
- The CLI `chat` command crashed; `cost-summary` (always empty) was removed.
- `datetime.utcnow()` deprecation warning.

## [0.1.0] - 2025-07-31

### Published
- ✅ **Released to PyPI**: https://pypi.org/project/vetting-python/0.1.0/
- ✅ **Installation**: `pip install vetting-python`

### Added
- **Core Framework**: Complete implementation of the dual-LLM VETTING architecture
- **Provider Support**: OpenAI, Anthropic Claude, and Google Gemini API integration
- **Educational Features**: Specialized support for tutoring and homework help scenarios
- **Configuration System**: Comprehensive configuration management with environment variables, JSON/YAML files, and programmatic setup
- **Cost Tracking**: Built-in cost monitoring and analysis across providers and models
- **Safety Features**: Safety prefix detection and content filtering
- **Validation System**: Comprehensive input validation and error handling
- **Examples**: Basic usage, advanced scenarios, and integration patterns
- **Documentation**: Complete README with API reference and best practices

### Features
- **VettingFramework**: Main orchestration class for dual-LLM processing
- **VettingConfig**: Flexible configuration object with builder pattern support
- **Multiple Providers**: OpenAI, Claude, and Gemini with automatic retry and error handling
- **Educational Vetting**: Context-aware verification for learning scenarios
- **Multi-turn Conversations**: Support for long conversations with context management
- **Batch Processing**: Efficient handling of multiple requests
- **Custom Providers**: Extensible provider interface for custom implementations
- **Production Ready**: Monitoring, logging, and error handling for production deployments

### Technical Details
- **Python**: Supports Python 3.8+
- **Async/Await**: Full asynchronous support for high-performance applications
- **Type Safety**: Comprehensive type hints and mypy compatibility
- **Testing**: Unit tests and integration test examples
- **Code Quality**: Black formatting, isort imports, and comprehensive linting

### Documentation
- Complete API reference with examples
- Detailed configuration guide
- Best practices for production deployment
- Educational use case examples
- Integration patterns for web applications

### Examples
- `basic_usage.py`: Getting started with chat and vetting modes
- `advanced_usage.py`: Complex educational scenarios and custom providers  
- `integration_patterns.py`: Web API and platform integration examples

### Architecture
- **Chat-Layer (LLM-A)**: User-facing conversational model
- **Verification-Layer (LLM-B)**: Policy enforcement model with confidential prompts
- **Feedback Loop**: Iterative refinement when verification fails
- **Architectural Isolation**: Complete separation of user interaction and policy enforcement

### Use Cases
- Educational tutoring and homework help
- Assessment integrity maintenance
- Content safety and moderation
- Corporate training with policy compliance
- Research applications requiring verifiable AI behavior

[Unreleased]: https://github.com/hichipli/vetting-python/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/hichipli/vetting-python/releases/tag/v0.1.0