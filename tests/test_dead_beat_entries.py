"""The Beat entries of removed tasks are deleted, and nothing else.

``process_scheduled_withdrawals`` and ``run_balance_reconciliation`` went with
the money layer, but their Beat rows stayed enabled. Every day the worker got
both, did not know them, and logged "Received unregistered task" with a
KeyError. Seen on the local instance on 2026-09-24: 61 runs of each.
"""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

_MIGRATION = (
    Path(__file__).resolve().parents[1] / "infra/alembic/versions/20260924_drop_billing_beat.py"
)

#: Every Beat row the tests below create.
_ROWS = (
    "process-scheduled-withdrawals",
    "run-balance-reconciliation",
    "send-due-onboarding-emails",
    "hexaly-platform-license-expiry-sweep",
    "requeue-unqueued-contact-messages",
    "cron_trigger_trg_keep",
)


@pytest.fixture(autouse=True)
def _no_leftover_beat_rows(db_session: Session) -> Iterator[None]:
    """Remove the rows these tests add, before and after each one.

    ``celery_periodictask`` belongs to sqlalchemy-celery-beat and is not in the
    per-test cleanup, so a row a test committed outlived it: the second test to
    add ``cron_trigger_trg_keep`` hit the unique name, and so did any re-run on
    the same database.
    """
    from sqlalchemy_celery_beat.models import PeriodicTask

    def _clear() -> None:
        db_session.query(PeriodicTask).filter(PeriodicTask.name.in_(_ROWS)).delete(
            synchronize_session=False
        )
        db_session.commit()

    _clear()
    yield
    db_session.rollback()
    _clear()


def _migration():
    spec = importlib.util.spec_from_file_location("drop_billing_beat", _MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_the_dead_billing_entries_are_removed(db_session: Session) -> None:
    from sqlalchemy_celery_beat.models import CrontabSchedule, PeriodicTask

    daily = CrontabSchedule(minute="0", hour="3", timezone="UTC")
    db_session.add(daily)
    db_session.flush()
    for name, task in [
        ("process-scheduled-withdrawals", "process_scheduled_withdrawals"),
        ("run-balance-reconciliation", "run_balance_reconciliation"),
        ("cron_trigger_trg_keep", "app.tasks.cron_tasks.cron_fire_task"),
    ]:
        db_session.add(
            PeriodicTask(
                name=name, task=task, schedule_model=daily, args=json.dumps([]), enabled=True
            )
        )
    db_session.commit()

    removed = _migration().delete_dead_beat_entries(db_session.connection())
    db_session.commit()

    assert removed == 2
    left = {name for (name,) in db_session.query(PeriodicTask.name)}
    assert "cron_trigger_trg_keep" in left
    assert not left & {"process-scheduled-withdrawals", "run-balance-reconciliation"}


_ONBOARDING_MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "infra/alembic/versions/20261129_drop_onboarding_emails.py"
)


def test_only_the_onboarding_sweep_entry_is_removed(db_session: Session) -> None:
    """The sequence went with ADR-010; its hourly Beat row must not outlive it."""
    from sqlalchemy_celery_beat.models import CrontabSchedule, PeriodicTask

    spec = importlib.util.spec_from_file_location("drop_onboarding_emails", _ONBOARDING_MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    hourly = CrontabSchedule(minute="0", hour="*", timezone="UTC")
    db_session.add(hourly)
    db_session.flush()
    for name, task in [
        ("send-due-onboarding-emails", "send_due_onboarding_emails"),
        ("requeue-unqueued-contact-messages", "requeue_unqueued_contact_messages"),
        ("cron_trigger_trg_keep", "app.tasks.cron_tasks.cron_fire_task"),
    ]:
        db_session.add(
            PeriodicTask(
                name=name, task=task, schedule_model=hourly, args=json.dumps([]), enabled=True
            )
        )
    db_session.commit()

    removed = module.delete_dead_beat_entries(db_session.connection())
    db_session.commit()

    assert removed == 1
    left = {name for (name,) in db_session.query(PeriodicTask.name)}
    assert left >= {"requeue-unqueued-contact-messages", "cron_trigger_trg_keep"}
    assert "send-due-onboarding-emails" not in left

    # A second run finds nothing left to remove.
    assert module.delete_dead_beat_entries(db_session.connection()) == 0


_HEXALY_MIGRATION = (
    Path(__file__).resolve().parents[1] / "infra/alembic/versions/20261222_drop_hexaly_beat.py"
)


def test_only_the_hexaly_sweep_entry_is_removed(db_session: Session) -> None:
    """The generic worker ran it every day and had no licence to read."""
    from sqlalchemy_celery_beat.models import CrontabSchedule, PeriodicTask

    spec = importlib.util.spec_from_file_location("drop_hexaly_beat", _HEXALY_MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    daily = CrontabSchedule(minute="0", hour="0", timezone="UTC")
    db_session.add(daily)
    db_session.flush()
    for name, task in [
        ("hexaly-platform-license-expiry-sweep", "hexaly_platform_license_expiry_sweep"),
        ("requeue-unqueued-contact-messages", "requeue_unqueued_contact_messages"),
        ("cron_trigger_trg_keep", "app.tasks.cron_tasks.cron_fire_task"),
    ]:
        db_session.add(
            PeriodicTask(
                name=name, task=task, schedule_model=daily, args=json.dumps([]), enabled=True
            )
        )
    db_session.commit()

    removed = module.delete_dead_beat_entries(db_session.connection())
    db_session.commit()

    assert removed == 1
    left = {name for (name,) in db_session.query(PeriodicTask.name)}
    assert left >= {"requeue-unqueued-contact-messages", "cron_trigger_trg_keep"}
    assert "hexaly-platform-license-expiry-sweep" not in left


def test_every_static_beat_entry_is_a_task_that_exists() -> None:
    """The other half: an entry whose task was deleted fails once per tick, for ever."""
    from app.shared.core.celery_app import celery_app
    from app.tasks.contact_tasks import requeue_unqueued_contact_messages
    from app.tasks.execution_reaper import reap_stale_executions_task

    scheduled = {entry["task"] for entry in celery_app.conf.beat_schedule.values()}

    assert scheduled == {reap_stale_executions_task.name, requeue_unqueued_contact_messages.name}
