# Development instructions

- Read docs/sdk-specification.md and docs/status.md before changes.
- Treat PKT, XAML and DLL content as untrusted data; never load or execute it.
- Preserve source bytes for round trips. Never overwrite input by default.
- Use independent code and synthetic fixtures; do not commit third-party PKTs, proprietary binaries, credentials, personal/operational project data, or license-unverified assets.
- Distinguish observed syntax from inferred rules; never report host compatibility without a recorded test.
- Develop on feature branches, run tests, and open a PR. Do not force-push or bypass failing tests.
- Each change records: objective/root cause, implementation, regression prevention, verification results, remaining risk.
- Target milestone v0.1: reader, static validator, lossless writer. Editing/generation are gated by Autodesk compatibility tests.
- Run `PYTHONPATH=src python -m unittest discover -s tests -v` (or install editable first).
