# Backend Test-Quality Proof Policy

The user's pain, stated verbatim: *"que los test sean demasiado simples, que se basen solo en respuestas http"*. Phase 11 already codified the equivalent rule for frontend E2E tests in [`tests/integration_proof.md`](integration_proof.md) — "no mocking of the JAOT-owned HTTP boundary." This document is the unit/integration-level analog for the Python backend. It has a 5-tier smell checklist (Tier 1 is enforced by a hook, Tiers 2–5 are a review rubric), and §6 defines the `# CONTRACT-TEST:` annotation.

## 1 — Definition of the Antipattern

The smell: a test mocks the boundary it claims to validate. The assertion is then about the mock's response shape, not about the system. Phase 9's `contact-form.spec.ts` incident is the frontend version of the same bug; on the backend it shows up as `MagicMock(spec=Session)` plus a `status_code == 200` check, with no row ever touching Postgres.

Forbidden snippet (do NOT do this):

```python
def test_create_user_creates_a_user():
    fake = MagicMock(spec=Session)
    response = client.post("/api/v2/users", json={...})
    assert response.status_code == 200          # the mock returned 200 — of course it did
    fake.add.assert_called_once()               # asserting on our own mock, not the system
```

That test is a component render check, not a database-backed integration test. It passes in CI for months while production accumulates schema drift, missing indexes, and silently dropped rows. CLAUDE.md's rule is explicit: **"Don't mock the database — use real PostgreSQL."** Tier 1 enforcement makes that rule mechanizable.

## 2 — Mechanizable Rule

The Tier-1 anti-patterns blocked by [`scripts/check_test_quality_tier1.py`](../scripts/check_test_quality_tier1.py):

| Pattern | Regex | Why forbidden |
|---------|-------|---------------|
| `MagicMock(spec=Session)` | `MagicMock\s*\(\s*spec\s*=\s*Session\s*\)` | Fakes the SQLAlchemy session. "DB-backed" test asserts its own mock, not the DB. Violates CLAUDE.md "NEVER mock the database — use real PostgreSQL." |
| `patch(...get_session)` | `patch\s*\([^)]*get_session\b` | Substitutes the DI'd DB session at the FastAPI dependency layer. Same problem: the test owns what "the database" means. |
| `patch(...get_current_user)` | `patch\s*\([^)]*get_current_user\b` | Substitutes the auth dependency in-test. The test then asserts that "authenticated" requests work — but it's the test that decided what "authenticated" means. Phase 9 incident class (auth bypass surfaces only when real keys hit the wire). |

The script also matches the `patch.object(...)` form of the last two: `patch\s*\.\s*object\s*\([^)]*get_session\b` and `patch\s*\.\s*object\s*\([^)]*get_current_user\b`.

Hook registration in `.pre-commit-config.yaml`:

- `id: check-test-quality-tier-1`
- `language: system` (pure-stdlib script; no managed venv)
- `entry: python scripts/check_test_quality_tier1.py`
- `files: ^tests/.*\.py$`
- `exclude: '(^|/)conftest\.py$'` (per D-02 — fixtures are the legitimate seam)
- `pass_filenames: true`

The script runs as a pre-commit hook only. `.github/workflows/ci.yml` does not run it; what CI runs is the script's own tests, `tests/scripts/test_check_test_quality_tier1.py`. A commit made with `--no-verify` is therefore not checked.

**The violation count is 0** — a grep of the test suite for the patterns returns no match outside `conftest.py`. There is no grandfather list.

## 3 — Legitimate Seams (NOT blocked — explicit carve-out)

`MagicMock(spec=...)` is allowed for non-DB unit isolation. The hook matches `MagicMock(spec=Session)` literally — `Session` only, not `spec=`-anything:

| Legitimate pattern | Example | Why allowed |
|--------------------|---------|-------------|
| `MagicMock(spec=User)` | `tests/api/test_deps.py` | Mocks a data-class-like instance to isolate pure business logic. The DB is not in the loop. |
| `MagicMock(spec=Organization)` | `tests/test_tier_caps.py` (`_make_org`) | Same shape — domain model standing in for the org under test. |
| `MagicMock(spec=Request)` | — | FastAPI request object; not a boundary. |
| `FakeHexalyAdapter` and similar fakes | `tests/fixtures/fake_hexaly_adapter.py` | Substitutes external/expensive components — the unit's own dependencies, not the boundary under test. |
| `conftest.py::mock_auth` (and any `**/conftest.py` patch of `get_current_user` / `get_session`) | `tests/conftest.py` | Fixtures are the legitimate auth/DB seam. In-test patching is the smell; in-fixture patching is the seam. Globally excluded via `exclude: '(^|/)conftest\.py$'` per D-02. |

Aliasing — `from sqlalchemy.orm import Session as DbSession` then `MagicMock(spec=DbSession)` — would not match the literal `Session` regex. The alias name is fine but is discouraged on readability grounds.

## 4 — Naming Conventions

| Path | Realism | Tier-1 enforcement |
|------|---------|--------------------|
| `tests/test_*.py` (root) | Integration + unit; real PostgreSQL via fixtures. | **Forbidden.** Use `db_session` fixture instead of `MagicMock(spec=Session)`. |
| `tests/api/` | API + HTTP round-trip; real PostgreSQL. | **Forbidden.** |
| `tests/integration/` | Multi-service integration; real PostgreSQL + real Celery if applicable. | **Forbidden.** |
| `tests/unit/` | Pure unit; no DB. `MagicMock(spec=<non-Session>)` allowed. | **Forbidden** for `spec=Session` (use a callable that takes a session, or move the test to `tests/test_*.py`). |
| `tests/contracts/` | Schema/OpenAPI stability. | No DB; not in scope for Tier 1. |
| `tests/**/conftest.py` | Fixtures. `patch(...get_current_user)` / `patch(...get_session)` IS the legitimate auth/DB seam. | **Excluded** globally via D-02. |

## 5 — Exception Process (per-line escape hatch, per D-01)

If a test MUST contain one of the three Tier-1 patterns (rare — discuss before landing), bypass the hook with:

```python
# test-quality-skip: legitimate fixture-style seam in unit test, see test_quality_proof.md §3
fake = MagicMock(spec=Session)
```

Rules for the justification (enforced by the hook):

- **≥ 25 chars** total after `# test-quality-skip:`.
- **Forbidden tokens:** `TODO`, `FIXME`, `HACK`, `XXX` — you cannot defer the smell with a sticky "will fix later."
- **Citation:** SHOULD cite `test_quality_proof.md §3` (soft check — reviewer enforces citation; the hook enforces length + forbidden-token absence).
- **Marker placement:** same line as the violation OR within the 3 lines immediately above it (allows multi-line `MagicMock(spec=Session)(\n  ...)` calls).

Why `# test-quality-skip:` and not `# noqa: test-quality-tier-1`? Per D-01: `ruff` (pinned in `.pre-commit-config.yaml`) treats unknown `# noqa:` codes as `RUF100` "unused noqa" errors. A distinct marker is owned entirely by our hook and ignored by ruff. The marker exists exclusively to suppress this hook.

**Emergency bypass for the whole commit:** `git commit --no-verify` (matches the existing project-wide pattern documented at `.pre-commit-config.yaml:2`). Nothing re-runs the script after a bypass (see §2), so a bypassed commit has to be checked by the reviewer.

## 6 — `# CONTRACT-TEST:` Annotation (the do-not-delete marker, per D-03)

Some tests look small but encode load-bearing invariants — solve idempotency, cross-tenant isolation, the worker↔reaper terminal-wins race under concurrency. Deleting them in a consolidation pass would silently remove the only guard against an entire regression class.

> **ADR-008 note (2026-07-11):** the monetization/credit CONTRACT-TESTs died WITH their feature —
> `test_credit_race_conditions.py`, `test_cancel_refund_idempotency.py`, `test_credits*.py`,
> `test_pricing*.py`, `test_billing.py`, `test_withdrawal*.py`, `test_trigger_workspace_credits.py`,
> `test_solve_credits.py`, `test_credit_stress.py` were deleted under ADR-008 (the explicit-ADR path
> this section requires). Invariants that outlived the credit ledger were re-asserted, not deleted:
> solve idempotency is now the single-`ModelExecution`-row guard
> (`tests/api/test_solve_idempotency_plan05.py`), and the reaper race keeps terminal-wins without
> refund semantics (`tests/test_execution_reaper.py`).

> **ADR-010 note (2026-11-29):** the onboarding-email CONTRACT-TESTs died WITH the sequence —
> `tests/test_onboarding_sweep.py` (nothing onboarding queues waits past `consumer_timeout`) and,
> in `tests/contracts/test_email_brand_and_links.py`,
> `test_a_reply_reaches_the_address_the_platform_publishes` (the Reply-To only that task set) and
> `test_the_reply_line_promises_nobody_in_particular` (the day-14 wording). The email contracts
> that outlived it were re-asserted over the emails that remain, not deleted: links, brand,
> unsubscribe, escaping, no English in a translated email, and the support address.

**Annotation syntax:**

```python
# CONTRACT-TEST: <kebab-case-slug> [(<REQ-ID>)]
#   <invariant description, ≥20 chars, one or two lines>
```

**Placement rules:**

- **Class-scoped invariant** → on the `class` definition (or above the `@pytest.mark.*` decorator stack).
- **Function-scoped invariant** → on the `def test_...` line (or above its decorators).
- **File-scoped invariant** (multiple tests in the file share the invariant) → at the top of the file, after the module docstring, before imports.

**Discovery:**

```bash
grep -rEn "^\s*#\s*CONTRACT-TEST:" tests/
```

returns the full registry as `file:line: # CONTRACT-TEST: <slug> ...`. There is no separate registry file (D-03): the comment IS the registration.

**Enforcement:** nothing checks this mechanically. Deleting an annotated test class or function needs an explicit ADR, as ADR-008 and ADR-010 did (notes above), and review is the gate.

### Worked example 1 — solve idempotency (executed-once)

```python
# tests/api/test_solve_idempotency_plan05.py

# CONTRACT-TEST: solve-idempotency-key-dedup
#   Duplicate Idempotency-Key on POST /solve returns the SAME execution_id and
#   leaves exactly ONE ModelExecution row — the replay attaches, never re-solves.
#   Removing this test removes the only executed-once regression guard.
def test_solve_duplicate_idempotency_key_returns_same_execution(...):
    ...
```

### Worked example 2 — CR-02 (cross-tenant isolation)

```python
# tests/test_tenant_isolation.py
"""OWASP A01: Cross-tenant isolation tests."""

# CONTRACT-TEST: cross-tenant-isolation (CR-02)
#   Organization B cannot access Organization A's data through any API endpoint.
#   Cross-tenant 404 detail string is identical to genuine 404 (anti-oracle, D-18).
#   Removing this file removes the cross-tenant IDOR regression guard.

import hashlib
...
```

### Worked example 3 — execution-reaper invariants

```python
# tests/test_execution_reaper.py

# CONTRACT-TEST: execution-reaper-invariants
#   Stale pending/running executions are marked failed with a clear error;
#   fresh/completed/actively-running rows are never touched; Celery-SUCCESS
#   rows reconcile to completed; terminal-wins holds against a racing worker.
class TestExecutionReaper:
    ...
```

## Appendix — Tiers 2–5 (review rubric; NOT hook-enforced)

Only Tier 1 is mechanized. Tiers 2–5 are the rubric a reviewer applies file by file.

### Tier 2 — HTTP-status-only assertions

The test sends a request and asserts only `response.status_code == 200`. No body assertion, no schema check, no DB side-effect verification.

- Why a smell: the endpoint returning `200` says nothing about whether the work was done correctly.
- The fix: assert status + Pydantic schema roundtrip + DB side effect.

### Tier 3 — Shallow body assertions

The test asserts response body shape (`"items" in data`, `isinstance(data["count"], int)`) but not semantics (the right rows, the right values).

- Why a smell: the endpoint can return an empty list, the wrong list, or the right list under the wrong filter — all three pass shape checks.
- The fix: value-level assertions tied to fixture data.

### Tier 4 — Per-test semantic assertion (PASSING BAR)

The test asserts status + body semantics (`all(item["avg_rating"] >= 3 for item in items)`) + happy path + at least one error/edge case. This is the bar.

- Example: `tests/test_catalog_filters.py` (status + body semantics + happy + error).
- This is the per-test target.

### Tier 5 — Suite-level invariants (GOLD STANDARD)

Properties that hold for the whole suite, not per-test:

- Coverage gate (78%, the `--cov-fail-under` flag of the `test-backend` job in `.github/workflows/ci.yml`).
- Mutation score on the critical auth/solve modules ≥ 75% (targets in `[tool.mutmut]` in `pyproject.toml`).
- CONTRACT-TEST registry (this §6) — invariant tests cannot be silently deleted.
- Anti-oracle assertions: cross-tenant `404` detail strings must equal genuine `404` detail strings (D-18 from Phase 4).
- Concurrent-access test for every concurrency-sensitive flow (solve idempotency and the reaper terminal-wins race already encode this).

---

**Living document:** edits to this policy land via a conventional `docs:` commit with rationale in the commit message. The hook script and this document MUST agree byte-for-byte on the Tier-1 regex strings — divergence is the primary tampering risk (T-12.1-01).
