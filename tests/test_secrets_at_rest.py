"""The secrets of ``platform_settings`` are encrypted in the database (D-39).

They were stored as typed, so every backup held the Anthropic key and the mail
password in plain text. What can go wrong with encrypting them: a reader that gets
the encrypted text, a restored backup that brings plain text back, and a JWT_SECRET
that is no longer the one that encrypted them.
"""

import logging
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import settings
from app.main import _protect_stored_secrets
from app.services.email_service import EmailService
from app.services.platform_settings_service import PlatformSettingsService as PSS
from app.services.settings_registry import SETTINGS_REGISTRY

SECRET_KEYS = [d.key for d in SETTINGS_REGISTRY if d.is_secret]
PLAIN = "sk-typed-by-an-admin-1234"
VALUES_URL = "/api/v2/admin/settings/values"


def _row(db: Session, key: str) -> str | None:
    """What the table holds, read past the ORM."""
    return db.execute(
        text("SELECT value FROM platform_settings WHERE key = :key"), {"key": key}
    ).scalar()


def _write_row(db: Session, key: str, value: str, updated_at: str = "2026-09-01 10:00:00+00"):
    """Put a row in the table the way a restored backup does: without the service."""
    db.execute(
        text(
            "INSERT INTO platform_settings (key, value, updated_at, updated_by)"
            " VALUES (:key, :value, :at, 'admin@example.com')"
            " ON CONFLICT (key) DO UPDATE SET value = :value, updated_at = :at,"
            " updated_by = 'admin@example.com'"
        ),
        {"key": key, "value": value, "at": updated_at},
    )
    db.commit()


def _use_jwt_secret(monkeypatch, value: str) -> None:
    monkeypatch.setattr(settings, "JWT_SECRET", value)
    monkeypatch.setitem(settings.__dict__, "jwt_secret_key", value or "made-up-for-this-process")


@pytest.fixture(autouse=True)
def _no_secrets_in_the_environment(monkeypatch):
    for key in SECRET_KEYS:
        monkeypatch.delenv(key, raising=False)


class TestSaving:
    # CONTRACT-TEST: no secret reaches the database, and so no backup, as it was typed.
    @pytest.mark.parametrize("key", SECRET_KEYS)
    def test_a_secret_saved_in_the_panel_is_encrypted_in_its_row(
        self, admin_client, db_session, key
    ):
        typed = f"{PLAIN}-{key}"

        response = admin_client.put(VALUES_URL, json={"updates": {key: typed}})
        assert response.json()["updated"] == [key]

        stored = _row(db_session, key)
        assert stored.startswith("enc:v1:")
        assert typed not in stored
        assert PSS.get(db_session, key) == typed
        assert PSS.get_str(db_session, key) == typed
        assert PSS.get_many(db_session, [key]) == {key: typed}

    def test_the_whole_dump_holds_no_secret(self, admin_client, db_session):
        """The audit trail and every other table included, not only the row."""
        typed = {key: f"{PLAIN}-{key}" for key in SECRET_KEYS if key != "JWT_SECRET"}
        admin_client.put(VALUES_URL, json={"updates": typed})
        admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": f"{PLAIN}-second"}})

        tables = db_session.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars()
        leaked = [
            table
            for table in tables.all()
            if db_session.execute(
                text(f'SELECT count(*) FROM "{table}" t WHERE strpos(t::text, :plain) > 0'),
                {"plain": PLAIN},
            ).scalar()
        ]
        assert leaked == []

    def test_an_ordinary_setting_stays_readable_in_its_row(self, db_session):
        PSS.set(db_session, "SMTP_HOST", "smtp.example.com")
        assert _row(db_session, "SMTP_HOST") == "smtp.example.com"

    def test_an_empty_secret_stays_empty(self, admin_client, db_session):
        admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": PLAIN}})
        admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": ""}})

        assert _row(db_session, "SMTP_PASSWORD") == ""
        assert _panel(admin_client, "SMTP_PASSWORD")["source"] == "none"

    def test_saving_the_same_value_again_is_not_a_change(self, admin_client, db_session):
        admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": PLAIN}})
        before = _row(db_session, "SMTP_PASSWORD")

        again = admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": PLAIN}})

        assert again.json()["updated"] == []
        assert _row(db_session, "SMTP_PASSWORD") == before

    def test_the_mail_server_gets_the_password_that_was_typed(self, db_session):
        saved = EmailService._backend, EmailService._backend_loaded_at
        PSS.set(db_session, "EMAIL_BACKEND", "smtp")
        PSS.set(db_session, "SMTP_HOST", "smtp.example.com")
        PSS.set(db_session, "SMTP_PASSWORD", PLAIN)
        try:
            EmailService.configure_from_pss(db_session)
            assert EmailService._backend._password == PLAIN
        finally:
            EmailService._backend, EmailService._backend_loaded_at = saved

    def test_resetting_one_does_not_return_the_environments(
        self, admin_client, db_session, monkeypatch
    ):
        monkeypatch.setenv("ANTHROPIC_API_KEY", PLAIN)
        admin_client.put(VALUES_URL, json={"updates": {"ANTHROPIC_API_KEY": "typed"}})

        response = admin_client.post("/api/v2/admin/settings/reset/ANTHROPIC_API_KEY")

        assert response.json()["reset"] is True
        assert PLAIN not in response.text
        assert _panel(admin_client, "ANTHROPIC_API_KEY")["source"] == "env"

    def test_the_panels_jwt_secret_encrypts_nothing(self, db_session):
        """It sits in the same table: a dump would carry what opens the rest."""
        PSS.set(db_session, "SMTP_PASSWORD", PLAIN)
        PSS.set(db_session, "JWT_SECRET", "typed-in-the-panel")

        assert PSS.get(db_session, "SMTP_PASSWORD") == PLAIN
        PSS.set(db_session, "ANTHROPIC_API_KEY", PLAIN)
        PSS.set(db_session, "JWT_SECRET", "another-one-typed-in-the-panel")
        assert PSS.get(db_session, "ANTHROPIC_API_KEY") == PLAIN


class TestPlainTextThatComesBack:
    """A backup from before the encryption, or a row written with SQL."""

    def test_it_is_read_before_anything_encrypts_it(self, db_session):
        _write_row(db_session, "SMTP_PASSWORD", PLAIN)

        assert PSS.get(db_session, "SMTP_PASSWORD") == PLAIN
        assert PSS.get_many(db_session, ["SMTP_PASSWORD"]) == {"SMTP_PASSWORD": PLAIN}

    def test_the_next_start_encrypts_it_and_changes_nothing_else(self, db_session, caplog):
        _write_row(db_session, "SMTP_PASSWORD", PLAIN)
        _write_row(db_session, "SMTP_HOST", "smtp.example.com")
        _write_row(db_session, "ANTHROPIC_API_KEY", "")
        about = text(
            "SELECT updated_at, updated_by FROM platform_settings WHERE key = 'SMTP_PASSWORD'"
        )
        before = db_session.execute(about).one()
        db_session.commit()

        with caplog.at_level(logging.INFO):
            _protect_stored_secrets()

        assert _row(db_session, "SMTP_PASSWORD").startswith("enc:v1:")
        assert PSS.get(db_session, "SMTP_PASSWORD") == PLAIN
        assert db_session.execute(about).one() == before, "the panel says when an admin changed it"
        assert _row(db_session, "SMTP_HOST") == "smtp.example.com"
        assert _row(db_session, "ANTHROPIC_API_KEY") == ""
        assert "plain text: SMTP_PASSWORD" in caplog.text
        assert PLAIN not in caplog.text

    def test_a_second_start_leaves_it_alone(self, db_session, caplog):
        _write_row(db_session, "SMTP_PASSWORD", PLAIN)
        _protect_stored_secrets()
        first = _row(db_session, "SMTP_PASSWORD")
        db_session.commit()
        caplog.clear()

        _protect_stored_secrets()

        assert _row(db_session, "SMTP_PASSWORD") == first
        assert "plain text" not in caplog.text

    def test_four_processes_starting_at_once_encrypt_each_secret_once(self, db_session, db_engine):
        for key in SECRET_KEYS:
            _write_row(db_session, key, f"{PLAIN}-{key}")
        together = threading.Barrier(4)
        encrypted: list[str] = []
        errors: list[Exception] = []

        def start() -> None:
            with Session(bind=db_engine) as db:
                try:
                    together.wait(timeout=10)
                    encrypted.extend(PSS.encrypt_plain_secrets(db))
                    db.commit()
                except Exception as exc:
                    errors.append(exc)

        processes = [threading.Thread(target=start) for _ in range(4)]
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=30)

        assert errors == []
        assert sorted(encrypted) == sorted(SECRET_KEYS)
        for key in SECRET_KEYS:
            assert PSS.get(db_session, key) == f"{PLAIN}-{key}"

    def test_a_value_an_admin_saves_meanwhile_is_not_overwritten(
        self, db_session, db_engine, monkeypatch
    ):
        import app.services.platform_settings_service as service

        _write_row(db_session, "SMTP_PASSWORD", PLAIN)
        seal = service.seal

        def seal_while_an_admin_saves(value: str) -> str:
            monkeypatch.setattr(service, "seal", seal)
            with Session(bind=db_engine) as admins:
                PSS.set(admins, "SMTP_PASSWORD", "typed-meanwhile")
                admins.commit()
            return seal(value)

        monkeypatch.setattr(service, "seal", seal_while_an_admin_saves)

        assert PSS.encrypt_plain_secrets(db_session) == []
        db_session.commit()
        assert PSS.get(db_session, "SMTP_PASSWORD") == "typed-meanwhile"

    def test_a_database_error_does_not_write_the_secret_to_the_log(
        self, db_session, monkeypatch, caplog
    ):
        """SQLAlchemy prints the parameters of the statement that failed."""
        _write_row(db_session, "SMTP_PASSWORD", PLAIN)

        def fail(db):
            raise OperationalError("UPDATE platform_settings", {"value_1": PLAIN}, Exception("x"))

        monkeypatch.setattr(PSS, "encrypt_plain_secrets", fail)
        with caplog.at_level(logging.DEBUG):
            _protect_stored_secrets()

        assert "Could not check the stored secrets: OperationalError" in caplog.text
        assert PLAIN not in caplog.text


def _panel(admin_client, key: str) -> dict:
    return admin_client.get(f"{VALUES_URL}?category=secrets").json()["settings"][key]


class TestAnotherJwtSecret:
    """JWT_SECRET changed, or a backup was restored on a server with a new one."""

    @pytest.fixture
    def unreadable(self, admin_client, db_session, monkeypatch):
        _use_jwt_secret(monkeypatch, "the-secret-of-the-old-server")
        PSS.set(db_session, "SMTP_PASSWORD", PLAIN)
        db_session.commit()
        _use_jwt_secret(monkeypatch, "the-secret-of-the-new-server")

    def test_it_counts_as_empty(self, unreadable, db_session):
        assert PSS.get(db_session, "SMTP_PASSWORD") == ""
        assert PSS.get_many(db_session, ["SMTP_PASSWORD"]) == {"SMTP_PASSWORD": ""}

    def test_the_environments_value_is_used_if_there_is_one(
        self, unreadable, db_session, monkeypatch
    ):
        monkeypatch.setenv("SMTP_PASSWORD", "from-the-env-file")
        assert PSS.get(db_session, "SMTP_PASSWORD") == "from-the-env-file"

    def test_the_panel_says_so(self, unreadable, admin_client):
        shown = _panel(admin_client, "SMTP_PASSWORD")
        assert shown["source"] == "unreadable"
        assert shown["value"] == ""

    def test_the_log_says_so_at_every_start(self, unreadable, db_session, caplog):
        before = _row(db_session, "SMTP_PASSWORD")
        db_session.commit()

        with caplog.at_level(logging.INFO):
            _protect_stored_secrets()

        (record,) = [r for r in caplog.records if "another JWT_SECRET" in r.getMessage()]
        assert record.levelno == logging.ERROR
        assert "SMTP_PASSWORD" in record.getMessage()
        assert _row(db_session, "SMTP_PASSWORD") == before, "the old JWT_SECRET can still come back"

    def test_the_doctor_calls_it_critical(self, unreadable, db_engine, monkeypatch, capsys):
        from scripts import doctor

        monkeypatch.setattr(doctor, "SessionLocal", lambda: Session(bind=db_engine))

        assert doctor.main() == 1
        assert "SMTP_PASSWORD was saved with another JWT_SECRET" in capsys.readouterr().out

    @pytest.mark.parametrize("typed", ["typed-again", ""])
    def test_an_admin_can_replace_it_or_clear_it(self, unreadable, admin_client, db_session, typed):
        response = admin_client.put(VALUES_URL, json={"updates": {"SMTP_PASSWORD": typed}})

        assert response.json()["updated"] == ["SMTP_PASSWORD"]
        assert PSS.get(db_session, "SMTP_PASSWORD") == typed
        assert _panel(admin_client, "SMTP_PASSWORD")["source"] == ("db" if typed else "none")

    def test_the_old_jwt_secret_makes_it_readable_again(self, unreadable, db_session, monkeypatch):
        _use_jwt_secret(monkeypatch, "the-secret-of-the-old-server")
        assert PSS.get(db_session, "SMTP_PASSWORD") == PLAIN


class TestNoJwtSecret:
    """A development instance without JWT_SECRET: each process makes one up.

    Encrypting with it would lose the value at the next restart.
    """

    def test_a_secret_is_kept_as_typed_until_there_is_one(self, db_session, monkeypatch):
        _use_jwt_secret(monkeypatch, "")
        PSS.set(db_session, "SMTP_PASSWORD", PLAIN)
        db_session.commit()
        _protect_stored_secrets()
        assert _row(db_session, "SMTP_PASSWORD") == PLAIN
        db_session.commit()

        _use_jwt_secret(monkeypatch, "set-in-the-env-file-at-last")
        _protect_stored_secrets()
        assert _row(db_session, "SMTP_PASSWORD").startswith("enc:v1:")
        assert PSS.get(db_session, "SMTP_PASSWORD") == PLAIN
