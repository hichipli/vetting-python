# Security policy

## Reporting a vulnerability

Do not report suspected vulnerabilities in a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/hichipli/vetting-python/security/advisories/new)
form, or email hli3@ufl.edu.

In scope are problems in this package, for example:

- ways to get content past the verifier that the policy forbids (a reproducible bypass of
  policy isolation, the verdict check or the fail-closed fallback);
- API keys or other secrets exposed in URLs, logs, error messages, `repr()` output or files;
- anything that sends data to a destination the user did not configure;
- for `vetting-cli serve`: authentication bypass, or responses that reveal drafts, verifier
  reasons or the policy without `--include-trace`.

A verifier that is simply wrong about a borderline reply, with no way to trigger it on demand,
is a model-quality issue: open a normal issue with the model names and `reply.explain()` output.

Include a short impact description, steps or code to reproduce, the package version and the
models used. Remove keys, credentials and any learner data first.

We aim to acknowledge a complete report within five business days, keep you informed while
we investigate, and coordinate disclosure once a fix is released. Timelines may vary with
severity and the academic calendar.

## Supported versions

Security fixes go into the latest release on PyPI and `main`. Older releases are not patched.
