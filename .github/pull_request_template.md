<!-- Title: type(scope): subject, e.g. fix(providers): retry gemini rate limits -->

## Summary

<!-- The problem and the resulting behavior. Group by area when the change spans several. -->

## Validation

<!-- What ran and the result; what was tried against a live model and which one; what was not checked. -->

- [ ] `ruff check .` and `pytest`
- [ ] `python scripts/live_smoke_test.py --model ...` (provider or verification-loop changes)
- [ ] `python -m build && twine check --strict dist/*` (packaging, metadata or README changes)

## Risk and rollout

<!-- Behavior changes for existing users, migration notes, or "Low risk". -->

- [ ] `CHANGELOG.md` has an entry under `[Unreleased]` for user-visible changes
- [ ] README, notebook and docstrings match the change
- [ ] No keys, credentials or learner data in the diff, tests or description
