# ADR-010 — Remove the onboarding email sequence

**Status:** Accepted (owner decision, 2026-11-29 — "revisa todo lo que tenga que ver con e-mail
marketing y newsletter porque lo vamos a eliminar"; implemented the same day)
**Context:** after v3.11.2, together with the removal of Plausible analytics.

## Context

The owner asked for everything to do with email marketing and newsletters to go. A review of
the code found:

- **No newsletter.** No subscriber list, no sign-up form, no mailing-list provider.
- **One marketing flow: the onboarding sequence.** Four emails sent to every new user without
  being asked for — day 0 (welcome and a first solve), day 1 (API key setup), day 3 (the model
  catalog) and day 14 (a request for feedback). Signup queued day 0; an hourly Beat sweep
  (`send_due_onboarding_emails`) sent the rest and recorded progress in
  `users.onboarding_last_day`.

## Decision

Remove the whole sequence, day 0 included — the verification email already greets a new
account:

- `app/services/onboarding_emails.py`; the tasks `send_onboarding_email`,
  `schedule_onboarding_sequence` and `send_due_onboarding_emails`; the two calls at signup; the
  `send-due-onboarding-emails` Beat entry; the `day0`/`day1`/`day3`/`day14` translations; and
  the `email_layout` helpers only those emails used (`callout`, `panel`, `code_block` and their
  colours and links).
- Migration `20261129_drop_onboarding_emails` drops `users.onboarding_last_day` and deletes the
  Beat row. Beat keeps its schedule in `celery_periodictask`, so removing the entry from
  `beat_schedule` alone would leave it firing an unregistered task every hour.

What stays, because it is not marketing:

- The transactional emails: verify your address, reset your password, workspace invites.
- The notification emails (a review, a model added to another team's studio). They are off by
  default and a reader turns them on in `/workspace/settings`, which every one of them links to.
- The contact form and the operator alerts.

## Consequences

- **The column drop is irreversible for its data.** It only recorded which emails each user had
  had. The deploy takes a database backup before it migrates (`deploy.yml`, "Pre-migrate
  database backup") and stops if the backup fails. The downgrade restores the column set to 14
  for every user, so restored code would not send anyone the sequence again.
- **The deploy builds before it migrates.** `deploy.yml` used to migrate and then build for
  ~3.5 minutes while the old containers, which map the column, kept serving: every query that
  loads a user would have failed for that long. A "Build images before touching the schema"
  step now runs first, so the window is the container recreate alone.
- **An image rollback needs the downgrade first.** `deploy.sh rollback` restores the previous
  images, not the schema, and the previous image maps `users.onboarding_last_day`: run
  `alembic -c infra/alembic.ini downgrade 20261111_llm_models_v5_5` before it, or every query
  that loads a user fails.
- **CONTRACT-TESTs that die with the feature** (the path `tests/test_quality_proof.md §6`
  requires):
  - `tests/test_onboarding_sweep.py` — "nothing onboarding queues waits in the broker past
    consumer_timeout". The sequence was the only long-delayed work; the rule itself stays
    documented in `docs/ARCHITECTURE/02-backend/06-celery-flow.md`.
  - `tests/contracts/test_email_brand_and_links.py::test_a_reply_reaches_the_address_the_platform_publishes`
    — the Reply-To was set by the onboarding task alone.
  - `tests/contracts/test_email_brand_and_links.py::test_the_reply_line_promises_nobody_in_particular`
    — about the day-14 wording.
- **Re-asserted, not deleted:** the link, brand, unsubscribe and escaping contracts now run over
  the emails that remain, including the notification emails; "no English leaks into a
  translated email" checks every remaining email against its own translations; "readers are
  pointed at the support address" checks every footer. The notification task's failure path,
  which only the onboarding task had a test for, is tested on `send_notification_email`.
- `requests` stays in `requirements.txt`: the app no longer imports it, but `fastapi-mcp`
  does, and the direct pin keeps a CVE floor.
