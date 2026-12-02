# Pre-commit Hook Guide

JAOT uses `pre-commit` (Python tool) to enforce lint, import-boundary and
test-quality checks before every commit. CI runs the ruff, `lint-imports` and
ESLint gates again; the test-quality check runs here only.

## First-time setup

```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files   # one-time sweep
```

`pre-commit install` writes `.git/hooks/pre-commit`. From this point forward,
`git commit` invokes the hooks automatically.

## What runs

- **ruff --fix** — lint + autofix for `.py` files under `app/`, `infra/`, `scripts/`, `deploy/`, `tests/`
- **ruff-format** — formats the same files (CI runs `ruff format --check` on them)
- **lint-imports** — import-linter contracts from `pyproject.toml`
- **lint-e2e-no-mock-boundary** — ESLint rule `jaot/no-e2e-mock-jaot-boundary` on
  `frontend/e2e/*.ts(x)`; needs `npm ci` run in `frontend/`
  (see [`tests/integration_proof.md`](../../tests/integration_proof.md))
- **check-test-quality-tier-1** — `scripts/check_test_quality_tier1.py` on `tests/*.py`,
  except `conftest.py` (see [`tests/test_quality_proof.md`](../../tests/test_quality_proof.md))

Hooks are HARD-BLOCKING. A failing hook aborts the commit.

## Emergency bypass

For genuine emergencies (hotfix blocked, unrelated lint failure mid-merge):

```bash
git commit --no-verify -m "..."
```

Bypassing a hook is a red flag — open a follow-up task to fix the
underlying lint failure. CI will still run the ruff, `lint-imports` and ESLint
gates; a bypassed commit that fails CI is the worst of both worlds.

## Troubleshooting

- **lint-imports: command not found** — The `language: python` hook installs
  `import-linter` into its own venv on first run. If you see this error, run
  `pre-commit clean && pre-commit install --install-hooks` to rebuild the
  hook environments.
- **Version drift with CI** — The ruff version is pinned in two places,
  `rev:` in `.pre-commit-config.yaml` and `pip install "ruff==…"` in
  `.github/workflows/ci.yml`. Bump both together.
