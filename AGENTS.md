# Working on vetting-python

Short working notes for this repository. [CONTRIBUTING.md](CONTRIBUTING.md) and
[RELEASE_GUIDE.md](RELEASE_GUIDE.md) have the full process.

## Language and collaboration

- Write code, identifiers, comments, committed documentation, branch names, commit messages
  and pull requests in English.
- Prefer the smallest complete change. Reuse what the package already has; `aiohttp` is the
  only runtime dependency, and a new one needs a strong reason.
- Commits use the configured Git author. Do not add co-author trailers or generated-by footers.
- Do not push, merge, release or run paid model tests without the maintainers' go-ahead.
- Report what changed, how it was verified, and what was not checked. Local tests are not
  evidence that a provider's live API behaves the same way.

## Branches

Name a branch `<type>/<short-kebab-case-description>` from the latest `main`, with one of
`feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `style`, `chore`, `ci`, `build`, `revert`.
Example: `fix/gemini-empty-reply`. Use an explicit branch name when one is given.

## Commit subjects and pull request titles

Both use `type(scope): subject` with the same types and a lowercase kebab-case scope, for
example `fix(providers): retry gemini rate limits`. Common scopes: `core`, `client`,
`providers`, `cli`, `config`, `notebook`, `readme`, `ci`, `deps`, `release`.
The `PR conventions` check validates the title, the branch name and every commit subject.
To check before pushing (prints nothing when all pass):

```bash
pattern='^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)\([a-z0-9][a-z0-9-]*\): .+'
git log --format=%s origin/main..HEAD | grep -Ev "$pattern"
```

Pull requests are squash-merged: the title becomes the commit subject on `main` with
`(#NN)` added, and the description becomes the commit message. Keep each pull request to
one purpose so one subject describes it.

## Pull request descriptions

Follow the [template](.github/pull_request_template.md): Summary, Validation, Risk and
rollout. Write for a reviewer who has not seen the discussion: lead with the problem and
the resulting behavior, describe the final change rather than a work log, and say what ran,
what was tried live and what was not checked. Update the description when review changes
the code.

## Before opening a pull request

The required `CI passed` check runs all of this; run what the change touches first:

```bash
pip install -e ".[dev]"
ruff check .
pytest                                   # no network: scripted providers and a local HTTP server
python -m build && twine check --strict dist/*   # packaging, metadata or README changes
python docs/assets/make_architecture.py          # after editing the figure; commit the SVGs
docker build -t vetting:dev .                    # Dockerfile or server changes
```

When a provider or the verification loop changes, also run the live check against a real
model, with a key the maintainers approved for testing (it costs a few cents):

```bash
python scripts/live_smoke_test.py --model openai/gpt-6-luna
```

## Layout

- `vetting_python/client.py`: `Vetting`, the high-level entry point.
- `vetting_python/profiles.py`: YAML/JSON config files of named profiles.
- `vetting_python/server.py`: the OpenAI-compatible server (`vetting-cli serve`);
  `vetting_python/batch.py`: JSONL batch runs (`vetting-cli batch`).
- `vetting_python/core/`: data models (`models.py`) and the draft-verify-rewrite loop
  (`framework.py`), including every prompt.
- `vetting_python/providers/`: OpenAI-compatible, Claude and Gemini providers; platform
  presets and `create_provider()` in `__init__.py`; shared HTTP, retry and cost code in
  `_common.py`.
- `vetting_python/config/`, `utils/`: the older builder, settings, cost tracking and validation
  APIs, kept for compatibility.
- `vetting_python/cli.py`, `vetting_python/examples/quickstart.py`, `notebooks/`,
  `docs/assets/` (figure and its generator), `scripts/live_smoke_test.py`, `tests/`.
- `Dockerfile`, `deploy/` (example config, Docker Compose with Ollama, Slurm script) and
  `docs/deployment.md`; keep them consistent with each other and with the CLI flags.

## Behavior that must not regress

Tests cover each of these; keep them passing and extend them with the change.

- **Policy isolation.** Answers, key concepts and policy text appear only in the verifier's
  prompt. The chat model sees question text, never answers.
- **The verifier sees only the draft**, inside `<response>` tags marked as data, and only a
  bare `PASS` approves. Its rejection reason must not quote the policy.
- **Fail closed by default.** With no passing draft the reply is the fallback message;
  `on_fail="last_draft"` is opt-in and marks the reply unverified. Rejected drafts stay in
  `attempts`.
- **A `[REQUIRES_ATTENTION]` draft is still verified.**
- **Errors raise `ProviderError`**, never appear as reply text, and 4xx responses are not
  retried.
- **Keys** go in headers only: never in URLs, `repr()`, log lines, error messages or files
  the package writes.
- **The server keeps the policy on the server**: drafts and verifier reasons are returned only
  with `--include-trace`, provider errors reach clients as a generic 502, and a non-local
  address requires `VETTING_SERVER_API_KEY`.
- Python 3.9 stays supported.

## Models and prices

Model IDs and prices change often. When updating `MODEL_PRICING`, take prices from the
provider's pricing page and note the month in the comment. Keep retired models out of
examples, the notebook and defaults (currently `gpt-6-luna`). Unknown models report cost 0.

## Documentation

- `README.md` is also the PyPI page: images need absolute URLs, and the figure has a PNG for
  PyPI next to the light and dark SVGs.
- Record user-visible changes under `## [Unreleased]` in `CHANGELOG.md`.
- The Colab demo is a copy of `notebooks/vetting_quickstart.ipynb`; after changing the
  notebook, upload it again and keep the README link current.
- Keep `CITATION.cff` and the BibTeX in the README in step.

## Releases and security

Releases follow [RELEASE_GUIDE.md](RELEASE_GUIDE.md): publishing a GitHub release `vX.Y.Z`
runs the tests and uploads to PyPI. Report vulnerabilities, including ways to get content
past the verifier, as described in [SECURITY.md](SECURITY.md). Keep credentials and any
learner data out of code, tests, fixtures, issues and pull requests.
