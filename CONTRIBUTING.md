# Contributing

- Open an issue describing the source, expected behaviour and reproduction steps.
- Work on a branch and submit a pull request; do not force-push main.
- Preserve original PSA source files. Document corrections and mappings separately.
- Do not impute missing observations or silently relax validation checks.
- For concordance changes, explain the original classifications and mapping rationale.
- Run `python -m pip install -e ".[build,test,api,mcp]"`, `python -m pytest -q`, `io-ph build`, and `python -m pytest -q`.
- Regenerate affected data documentation deliberately using `python tools/generate_docs.py` and review the diff.
- Run `python -m pip install -r requirements-docs.txt` and `python -m mkdocs build --strict`.
- All required CI checks must pass before merging. Do not bypass a failed or pending check.

See [development](docs/development.md) and [known limitations](docs/reports/04-integrity-review.md).