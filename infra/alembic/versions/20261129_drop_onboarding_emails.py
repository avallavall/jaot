"""Remove what the onboarding email sequence left in the database (ADR-010).

The four emails a new user got over their first fourteen days are gone. Two
things stayed behind:

- ``users.onboarding_last_day``, the column the hourly sweep used to record the
  last email a user got. Nothing reads or writes it any more.
- The ``send-due-onboarding-emails`` row in ``celery_periodictask``. Beat keeps
  its schedule in the database, so removing the entry from ``beat_schedule``
  does not stop it: Beat would keep sending the task every hour and the worker
  would log "Received unregistered task" each time, as the billing entries did
  (20260924_drop_billing_beat).

**Irreversible for the data.** The column held which emails each user had had.
The downgrade puts the column back, set to 14 for every user, as
20260924_onboarding_last_day did: restored code must not send anyone the
sequence again. It does not put the Beat row back; the old ``beat_schedule``
recreates it when Beat starts.

Revision ID: 20261129_drop_onboarding_emails
Revises: 20261111_llm_models_v5_5
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op

revision = "20261129_drop_onboarding_emails"
down_revision = "20261111_llm_models_v5_5"
branch_labels = None
depends_on = None

#: The Beat task the sequence registered.
DEAD_TASKS = ("send_due_onboarding_emails",)


def delete_dead_beat_entries(conn: sa.engine.Connection) -> int:
    """Delete the Beat rows of the removed onboarding task. Returns how many went.

    The table belongs to sqlalchemy-celery-beat, which creates it when Beat
    first starts, so a fresh database may not have it yet.
    """
    if conn.execute(sa.text("SELECT to_regclass('public.celery_periodictask')")).scalar() is None:
        return 0
    deleted = conn.execute(
        sa.text("DELETE FROM public.celery_periodictask WHERE task IN :tasks").bindparams(
            sa.bindparam("tasks", expanding=True)
        ),
        {"tasks": list(DEAD_TASKS)},
    ).rowcount
    changed = conn.execute(
        sa.text("SELECT to_regclass('public.celery_periodictaskchanged')")
    ).scalar()
    if deleted and changed is not None:
        # A running Beat reloads its schedule when this timestamp moves.
        conn.execute(sa.text("UPDATE public.celery_periodictaskchanged SET last_update = now()"))
    return deleted


def upgrade() -> None:
    delete_dead_beat_entries(op.get_bind())
    op.drop_column("users", "onboarding_last_day")


def downgrade() -> None:
    op.add_column("users", sa.Column("onboarding_last_day", sa.Integer(), nullable=True))
    op.execute("UPDATE users SET onboarding_last_day = 14")
