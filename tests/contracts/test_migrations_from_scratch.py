"""The migration chain must run clean on an empty database.

# CONTRACT-TEST: a fresh install migrates to head without manual steps.

This replaces ``test_p15_backfill.py``, whose subject D-26 removed: that test
drove the P1.5 fusion backfill over ``model_catalog`` / ``organization_models``
rows, and those tables no longer exist. The backfill migration itself is still in
the chain — a new install runs it, finds nothing to move, and moves on — so what
needs guarding is no longer "does the backfill map every legacy row" but "does
the whole chain still apply to a database that starts empty".

That is the property a self-hosted operator depends on and the one most likely to
break silently: a migration that assumes a table an earlier migration dropped
fails only on a fresh install, never on the developer database that has been
upgraded step by step.
"""

from __future__ import annotations

import os
from contextlib import contextmanager

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text

from tests.conftest import terminate_backends

pytestmark = pytest.mark.contract

_SCRATCH_DB = "jaot_migration_scratch"

# Tables D-26 removed, and the billing tables ADR-008 left behind
# (20260924_drop_billing_tables). If one of these comes back, some migration is
# recreating schema that was deleted on purpose.
_RETIRED_TABLES = {
    "model_catalog",
    "organization_models",
    "credit_transactions",
    "exchange_rates",
    "featured_placements",
    "invoices",
    "seller_tos_acceptances",
    "usage_records",
    "withdrawal_schedules",
    "withdrawals",
    "workspace_credit_pools",
}

# A representative slice of what a usable install needs on disk.
_REQUIRED_TABLES = {
    "alembic_version",
    "organizations",
    "users",
    "api_keys",
    "model_projects",
    "model_project_listings",
    "model_executions",
    "model_reviews",
    "platform_settings",
}


@contextmanager
def _database_url(url: str):
    """Point alembic at ``url`` for the duration of the block.

    ``infra/alembic/env.py`` resolves the connection from ``DATABASE_URL`` in the
    environment and overwrites whatever ``sqlalchemy.url`` the config carries, so
    setting it on the Config object alone silently migrates the *test* database
    instead of the scratch one.
    """
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


@pytest.fixture(scope="module")
def fresh_install(db_engine):
    """An empty database migrated to head, as an Inspector. Built once.

    Module-scoped deliberately: every test here reads schema and none of them
    writes, so running the full chain — 68 migrations — once instead of per test
    is the same assertion for a quarter of the work.
    """
    admin = create_engine(db_engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{_SCRATCH_DB}"'))
        conn.execute(text(f'CREATE DATABASE "{_SCRATCH_DB}"'))

    url = db_engine.url.set(database=_SCRATCH_DB)
    # render_as_string(hide_password=False), not str(): SQLAlchemy masks the
    # password as "***" in the plain string form, which reaches Postgres as a
    # literal wrong password.
    dsn = url.render_as_string(hide_password=False)

    engine = None
    try:
        with _database_url(dsn):
            cfg = AlembicConfig("infra/alembic.ini")
            cfg.set_main_option("sqlalchemy.url", dsn)
            command.upgrade(cfg, "head")

        engine = create_engine(url)
        yield inspect(engine)
    finally:
        if engine is not None:
            engine.dispose()
        terminate_backends(admin, _SCRATCH_DB)
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{_SCRATCH_DB}"'))
        admin.dispose()


def test_chain_applies_to_an_empty_database(fresh_install):
    """Every migration, in order, against a database that starts with nothing.

    The fixture raises if any migration in the chain fails, so reaching this
    body already proves the chain applies; what is asserted here is that it
    produced a usable schema rather than an empty one.
    """
    tables = set(fresh_install.get_table_names())

    missing = _REQUIRED_TABLES - tables
    assert not missing, f"a fresh install is missing tables: {sorted(missing)}"

    resurrected = _RETIRED_TABLES & tables
    assert not resurrected, (
        f"tables removed by the contract release came back: {sorted(resurrected)}"
    )


def test_fresh_install_schema_matches_the_orm(fresh_install):
    """The columns the ORM declares exist, for the models D-26 reshaped.

    A fresh install that migrates without error can still be wrong: a migration
    that drops a column the ORM still maps only fails at the first query.
    """
    from app.models.favorite import RecentModel, UserFavorite
    from app.models.optimization_model import ModelExecution, ModelReview

    for model in (RecentModel, UserFavorite, ModelReview, ModelExecution):
        actual = {c["name"] for c in fresh_install.get_columns(model.__tablename__)}
        declared = {c.name for c in model.__table__.columns}
        missing = declared - actual
        assert not missing, (
            f"{model.__name__} maps columns a fresh install does not have: {sorted(missing)}"
        )


# CONTRACT-TEST: a fresh install holds exactly what the models map, both ways.
#
# The billing layer lost its models in ADR-008 and kept 9 tables and 13 columns
# in every database for months. Nothing flagged them: every check looked only
# from the models to the database.
def test_a_fresh_install_holds_nothing_the_models_do_not_map(fresh_install):
    import app.models  # noqa: F401 -- registers every model on the metadata
    from app.shared.db.base import Base

    tables = set(fresh_install.get_table_names()) - {"alembic_version"}
    mapped = set(Base.metadata.tables)
    assert tables - mapped == set(), "tables no model maps"
    assert mapped - tables == set(), "models with no table"
    for name in sorted(tables & mapped):
        actual = {c["name"] for c in fresh_install.get_columns(name)}
        declared = set(Base.metadata.tables[name].columns.keys())
        assert actual - declared == set(), f"{name}: columns no model maps"
        assert declared - actual == set(), f"{name}: mapped columns missing"


# CONTRACT-TEST: the billing drop goes back and forth on a fresh install.
def test_the_billing_drop_can_be_undone_and_redone(fresh_install, db_engine):
    dsn = db_engine.url.set(database=_SCRATCH_DB).render_as_string(hide_password=False)
    with _database_url(dsn):
        cfg = AlembicConfig("infra/alembic.ini")
        cfg.set_main_option("sqlalchemy.url", dsn)
        command.downgrade(cfg, "20260924_drop_billing_beat")
        engine = create_engine(dsn)
        try:
            back = inspect(engine)
            assert _RETIRED_TABLES - {"model_catalog", "organization_models"} <= set(
                back.get_table_names()
            )
            org_columns = {c["name"] for c in back.get_columns("organizations")}
            assert {"stripe_customer_id", "is_frozen"} <= org_columns
        finally:
            engine.dispose()
        command.upgrade(cfg, "head")


@contextmanager
def _platform_secrets(dsn: str, **rows: str):
    """Put rows in ``platform_settings``, and yield a way to read them back."""
    engine = create_engine(dsn, isolation_level="AUTOCOMMIT")

    def read() -> dict[str, str]:
        with engine.connect() as conn:
            found = conn.execute(
                text("SELECT key, value FROM platform_settings WHERE key = ANY(:keys)"),
                {"keys": list(rows)},
            )
            return {key: value for key, value in found}

    try:
        with engine.connect() as conn:
            for key, value in rows.items():
                conn.execute(
                    text(
                        "INSERT INTO platform_settings (key, value, updated_at)"
                        " VALUES (:key, :value, now())"
                        " ON CONFLICT (key) DO UPDATE SET value = :value"
                    ),
                    {"key": key, "value": value},
                )
        yield read
        with engine.connect() as conn:
            conn.execute(
                text("UPDATE platform_settings SET value = '' WHERE key = ANY(:keys)"),
                {"keys": list(rows)},
            )
    finally:
        engine.dispose()


# CONTRACT-TEST: an older version can read the secrets after the downgrade (D-39).
def test_going_back_decrypts_the_platform_secrets(fresh_install, db_engine):
    from app.shared.utils.secret_encryption import seal

    dsn = db_engine.url.set(database=_SCRATCH_DB).render_as_string(hide_password=False)
    with (
        _database_url(dsn),
        _platform_secrets(
            dsn,
            SMTP_PASSWORD=seal("the mail password"),
            ANTHROPIC_API_KEY="still in plain text",
            STORAGE_ACCESS_KEY="",
        ) as read,
    ):
        cfg = AlembicConfig("infra/alembic.ini")
        command.downgrade(cfg, "20261217_drop_user_columns")
        assert read() == {
            "SMTP_PASSWORD": "the mail password",
            "ANTHROPIC_API_KEY": "still in plain text",
            "STORAGE_ACCESS_KEY": "",
        }
        command.upgrade(cfg, "head")


def test_going_back_stops_at_a_secret_it_cannot_decrypt(fresh_install, db_engine, monkeypatch):
    """The older version would send the encrypted text as the password."""
    from app.config import settings
    from app.shared.utils.secret_encryption import seal

    dsn = db_engine.url.set(database=_SCRATCH_DB).render_as_string(hide_password=False)
    with monkeypatch.context() as other:
        other.setitem(settings.__dict__, "jwt_secret_key", "the secret of another server")
        lost = seal("saved on another server")
    rows = {"SMTP_PASSWORD": seal("the mail password"), "STORAGE_SECRET_KEY": lost}

    with _database_url(dsn), _platform_secrets(dsn, **rows) as read:
        cfg = AlembicConfig("infra/alembic.ini")
        with pytest.raises(RuntimeError, match="Cannot decrypt STORAGE_SECRET_KEY with"):
            command.downgrade(cfg, "20261217_drop_user_columns")
        assert read() == rows, "nothing is changed when one of them fails"


# CONTRACT-TEST: no saved trigger is more open than the model it fires.
def test_the_saved_triggers_take_the_workspace_of_their_model(fresh_install, db_engine):
    """Four triggers as an older version could leave them, then the upgrade."""
    from sqlalchemy.orm import Session

    from app.models import Organization
    from app.models.model_project import ModelProject, ModelProjectVersion
    from app.models.trigger import SolveTrigger
    from app.models.workspace import Workspace

    def model(name: str, workspace_id: str | None) -> list:
        return [
            ModelProject(
                id=f"mp_{name}",
                organization_id="org_triggers",
                workspace_id=workspace_id,
                name=name,
                status="active",
            ),
            ModelProjectVersion(
                id=f"mpv_{name}",
                model_project_id=f"mp_{name}",
                organization_id="org_triggers",
                sequence=1,
                commit_summary="v1",
                content_hash=name,
                model_json={},
            ),
        ]

    def trigger(name: str, of: str, workspace_id: str | None) -> SolveTrigger:
        return SolveTrigger(
            id=f"trg_{name}",
            organization_id="org_triggers",
            name=name,
            model_project_id=f"mp_{of}",
            model_project_version_id=f"mpv_{of}",
            workspace_id=workspace_id,
            trigger_secret="hash",
            webhook_url="https://example.com/hook",
        )

    dsn = db_engine.url.set(database=_SCRATCH_DB).render_as_string(hide_password=False)
    engine = create_engine(dsn)
    try:
        # Written at head and then taken back, so the rows always fit the tables.
        with Session(engine) as db:
            db.add(Organization(id="org_triggers", name="Triggers", slug="triggers"))
            db.flush()
            for wid in ("wks_planning", "wks_purchasing"):
                db.add(Workspace(id=wid, organization_id="org_triggers", name=wid))
            db.flush()
            for row in [*model("filed", "wks_planning"), *model("open", None)]:
                db.add(row)
                db.flush()
            db.add_all(
                [
                    trigger("in_none", "filed", None),
                    trigger("in_another", "filed", "wks_purchasing"),
                    trigger("of_an_open_model", "open", "wks_purchasing"),
                    trigger("open_as_its_model", "open", None),
                ]
            )
            db.commit()

        with _database_url(dsn):
            cfg = AlembicConfig("infra/alembic.ini")
            command.downgrade(cfg, "20261218_encrypt_secrets")
            command.upgrade(cfg, "head")

        with Session(engine) as db:
            assert {t.name: t.workspace_id for t in db.query(SolveTrigger)} == {
                "in_none": "wks_planning",
                "in_another": "wks_planning",
                "of_an_open_model": "wks_purchasing",
                "open_as_its_model": None,
            }
    finally:
        with engine.begin() as conn:
            for table in ("solve_triggers", "model_project_versions", "model_projects"):
                conn.execute(text(f"DELETE FROM {table} WHERE organization_id = 'org_triggers'"))
            conn.execute(text("DELETE FROM workspaces WHERE organization_id = 'org_triggers'"))
            conn.execute(text("DELETE FROM organizations WHERE id = 'org_triggers'"))
        engine.dispose()


def test_access_count_is_an_integer_on_a_fresh_install(fresh_install):
    """D-26 turned a number-stored-as-text into a real integer."""
    column = next(
        c for c in fresh_install.get_columns("recent_models") if c["name"] == "access_count"
    )

    assert "INTEGER" in str(column["type"]).upper(), (
        f"access_count is {column['type']}, not an integer"
    )


def test_one_review_per_user_per_model_is_enforced_by_the_database(fresh_install):
    """The unique index the fusion had silently defused (D-26).

    The old index was UNIQUE on (user_id, catalog_id); every post-fusion review
    leaves catalog_id NULL, and Postgres does not treat NULLs as equal, so it
    admitted unlimited duplicates.
    """
    indexes = fresh_install.get_indexes("model_reviews")

    unique_on = {tuple(i["column_names"]) for i in indexes if i.get("unique") and i["column_names"]}
    assert ("user_id", "model_project_id") in unique_on, (
        f"no unique index on (user_id, model_project_id); found {sorted(unique_on)}"
    )
