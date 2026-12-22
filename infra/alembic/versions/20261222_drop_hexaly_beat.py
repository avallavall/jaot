"""Remove the Beat entry of the daily Hexaly licence sweep.

``hexaly_platform_license_expiry_sweep`` ran once a day on the generic worker, which
does not mount the licence, so it never had anything to read. The Hexaly worker
reports the days left itself, at each Prometheus scrape.

Beat keeps its schedule in ``celery_periodictask``. Without this the row stays
enabled, and the worker logs "Received unregistered task" every day.

The downgrade does not put the row back: the older ``beat_schedule`` recreates it
when Beat starts.

Revision ID: 20261222_drop_hexaly_beat
Revises: 20261222_trigger_workspace
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "20261222_drop_hexaly_beat"
down_revision = "20261222_trigger_workspace"
branch_labels = None
depends_on = None

#: The Beat task that no worker knows any more.
DEAD_TASKS = ("hexaly_platform_license_expiry_sweep",)


def delete_dead_beat_entries(conn: sa.engine.Connection) -> int:
    """Delete the Beat row of the removed sweep. Returns how many went.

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


def downgrade() -> None:
    pass
