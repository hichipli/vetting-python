# Release guide

How to publish a new version of `vetting-python` to PyPI.

## Checklist

1. **Version.** `make bump-patch` / `bump-minor` / `bump-major`, or
   `python3 scripts/update_version.py X.Y.Z`. This updates `pyproject.toml` and
   `vetting_python/__init__.py` (a unit test checks they match).
2. **Changelog.** Write the `## [X.Y.Z] - YYYY-MM-DD` entry in `CHANGELOG.md`:
   what changed for users, and anything that behaves differently.
3. **Tests.** `pytest` (no API calls), then the live check against at least one real model:

   ```bash
   python scripts/live_smoke_test.py --model openai/gpt-6-luna
   python scripts/live_smoke_test.py --model viable/viable-3
   ```

4. **Docs.** README examples, `notebooks/vetting_quickstart.ipynb` and model names still
   current. If the notebook changed, upload it to Colab again and update the Colab links
   in README.md.
5. **Merge** the release PR into `main` (the Tests workflow must pass).
6. **Release.** Create a GitHub release with tag `vX.Y.Z` on `main` and the changelog entry
   as its notes. The `Publish to PyPI` workflow runs the tests, checks that the tag matches
   the package version, builds and publishes, then pushes the server image to
   `ghcr.io/hichipli/vetting-python` (`X.Y.Z`, `X.Y`, `latest`; amd64 and arm64).
7. **Verify.** `pip install -U vetting-python==X.Y.Z` in a fresh environment and run the
   quickstart; `docker run --rm ghcr.io/hichipli/vetting-python:X.Y.Z version`. The PyPI page
   shows the README of the release, so README changes reach PyPI only with a new version.

## One-time setup for automatic publishing

- **PyPI trusted publisher** (pypi.org → vetting-python → Publishing): owner `hichipli`,
  repository `vetting-python`, workflow `publish.yml`, environment `pypi`.
- **GitHub environment `pypi`** (Settings → Environments): the deployment rule must allow
  the release tag, for example a custom rule allowing the tag pattern `v*`. A rule that
  only allows protected branches blocks tag-triggered releases.
- **Container package** (github.com/hichipli?tab=packages → vetting-python → Package settings):
  public, so `docker pull` and `apptainer pull` work without signing in.

## Manual fallback

```bash
python -m build
python -m twine check dist/*
python -m twine upload dist/*     # PyPI API token as the password, username __token__
```

A version number can be uploaded only once; fix mistakes with a new patch version.
