"""A signed-in user looks after their own account.

Covers the UX plan of 2026-09-25, items 1, 2, 11, 21 and 26:

- change the password while signed in (the other sessions end, this one stays);
- change the email address (it switches only after the new address confirms);
- ask for the verification email again;
- the ``jaot_session`` hint cookie that tells the page whether to ask /auth/me;
- the invitation an administrator's new user gets;
- the links a DEBUG instance without a mail server writes to its log.

Before this, the only way to a new password was "Forgot password" after
signing out, a lost verification email left the account unverified for good,
and an account an administrator created had no way to get a password at all.
"""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Organization, RefreshToken, User
from app.services.auth import JWTService, PasswordService
from app.services.email_service import (
    ConsoleBackend,
    EmailBackend,
    EmailService,
    send_link_email,
)
from app.services.platform_settings_service import PlatformSettingsService as PSS
from app.shared.utils.datetime_helpers import utcnow

PASSWORD = "Current-Password-2026"
NEW_PASSWORD = "Another-Password-2026"
EMAIL = "self@example.com"
NEW_EMAIL = "moved@example.com"

_LINK = re.compile(r'href="(http[^"]*?token=[^"]+)"')


class _Outbox(ConsoleBackend):
    """The console backend, keeping what it was asked to send."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    def send(self, to, subject, html, from_email=None, reply_to=None) -> bool:  # noqa: ANN001
        self.sent.append({"to": to, "subject": subject, "html": html})
        return True


class _MailServer(EmailBackend):
    """A configured mail server that accepts or refuses every email."""

    def __init__(self, accepts: bool) -> None:
        self.accepts = accepts
        self.sent: list[str] = []

    def send(self, to, subject, html, from_email=None, reply_to=None) -> bool:  # noqa: ANN001
        self.sent.append(to)
        return self.accepts


@pytest.fixture
def outbox(monkeypatch):
    box = _Outbox()
    monkeypatch.setattr(EmailService, "_backend", box)
    # None: a backend set by hand, which the settings refresh never replaces.
    monkeypatch.setattr(EmailService, "_backend_loaded_at", None)
    return box.sent


def _link_in(html: str) -> str:
    match = _LINK.search(html)
    assert match, "the email carries no link with a token"
    return match.group(1).replace("&amp;", "&")


def _token_of(link: str) -> str:
    return link.split("token=", 1)[1].split("&", 1)[0]


def _make_user(
    db_session,
    *,
    email: str = EMAIL,
    password: str | None = PASSWORD,
    verified: bool = True,
    uid: str = "usr_self001",
    org_id: str = "org_self001",
) -> User:
    if db_session.get(Organization, org_id) is None:
        db_session.add(Organization(id=org_id, name="Self Org", is_active=True))
        db_session.flush()
    user = User(
        id=uid,
        email=email,
        name="Self User",
        organization_id=org_id,
        role="member",
        password_hash=PasswordService.hash_password(password) if password else None,
        email_verified=verified,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _sign_in(client, email: str = EMAIL, password: str = PASSWORD):
    response = client.post("/api/v2/auth/login/email", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response


def _set_cookie(response, name: str) -> str | None:
    return next(
        (h for h in response.headers.get_list("set-cookie") if h.startswith(f"{name}=")),
        None,
    )


def _cleared(header: str | None) -> bool:
    assert header is not None
    lower = header.lower()
    return "max-age=0" in lower or "expires=thu, 01 jan 1970" in lower


def _other_device_session(db_session, user_id: str) -> RefreshToken:
    _token, jti = JWTService.create_refresh_token(user_id, db=db_session)
    row = RefreshToken(user_id=user_id, jti=jti, expires_at=utcnow() + timedelta(days=7))
    db_session.add(row)
    db_session.commit()
    return row


# ---------------------------------------------------------------------------
# Item 1: change the password while signed in
# ---------------------------------------------------------------------------


class TestChangePassword:
    # CONTRACT-TEST: a password change ends every other session and keeps this one
    def test_the_other_sessions_end_and_this_one_stays(self, client, db_session):
        user = _make_user(db_session)
        _sign_in(client)
        other = _other_device_session(db_session, user.id)

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 200, response.text
        db_session.refresh(other)
        assert other.revoked is True
        live = (
            db_session.query(RefreshToken)
            .filter(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))
            .all()
        )
        assert len(live) == 1, "the session that made the change keeps its refresh token"
        # This session still reads and still refreshes.
        assert client.get("/api/v2/auth/me").status_code == 200
        assert client.post("/api/v2/auth/refresh").status_code == 200

        db_session.refresh(user)
        assert PasswordService.verify_password(NEW_PASSWORD, user.password_hash)
        client.cookies.clear()
        refused = client.post(
            "/api/v2/auth/login/email", json={"email": EMAIL, "password": PASSWORD}
        )
        assert refused.status_code == 401
        _sign_in(client, password=NEW_PASSWORD)

    def test_a_wrong_current_password_changes_nothing(self, client, db_session):
        user = _make_user(db_session)
        _sign_in(client)
        other = _other_device_session(db_session, user.id)
        before = user.password_hash

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": "Not-The-Password-1", "new_password": NEW_PASSWORD},
        )

        # 403, not 401: the web client reads 401 as "your session ended".
        assert response.status_code == 403
        assert response.json()["code"] == "auth.wrong_current_password"
        db_session.refresh(user)
        db_session.refresh(other)
        assert user.password_hash == before
        assert other.revoked is False

    @pytest.mark.parametrize(
        "weak",
        ["Short-1", "onlylowercaseletters"],
        ids=["under-twelve-characters", "one-kind-of-character"],
    )
    def test_a_weak_new_password_is_refused(self, client, db_session, weak):
        user = _make_user(db_session)
        _sign_in(client)

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": weak},
        )

        assert response.status_code == 422
        assert any("new_password" in str(e.get("loc", "")) for e in response.json()["detail"])
        db_session.refresh(user)
        assert PasswordService.verify_password(PASSWORD, user.password_hash)

    def test_the_same_password_is_refused(self, client, db_session):
        _make_user(db_session)
        _sign_in(client)

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": PASSWORD},
        )

        assert response.status_code == 422
        assert response.json()["code"] == "auth.password_unchanged"

    def test_nobody_signed_in_gets_401(self, client, db_session):
        _make_user(db_session)

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 401

    def test_an_expired_session_gets_401(self, client, db_session):
        user = _make_user(db_session)
        expired = JWTService._encode(
            {
                "sub": user.id,
                "org": user.organization_id,
                "admin": False,
                "type": "access",
                "exp": utcnow() - timedelta(minutes=1),
                "iat": utcnow() - timedelta(minutes=31),
            },
            None,
        )
        client.cookies.set("jaot_access_token", expired)

        response = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 401

    def test_an_account_without_a_password_is_told_so(self, authenticated_client, test_user):
        """An account made with an API key has no password to check against."""
        response = authenticated_client.post(
            "/api/v2/auth/password",
            json={"current_password": "anything", "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 409
        assert response.json()["code"] == "auth.password_not_set"

    def test_attempts_are_rate_limited(self, client, db_session, real_rate_limiter):
        """Each attempt checks the password, so a stolen session cannot guess freely."""
        _make_user(db_session)
        _sign_in(client)
        PSS.set(db_session, "AUTH_ACCOUNT_CHANGE_RATE_LIMIT_PER_MINUTE", "2")
        db_session.commit()
        wrong = {"current_password": "Not-The-Password-1", "new_password": NEW_PASSWORD}
        for _ in range(2):
            assert client.post("/api/v2/auth/password", json=wrong).status_code == 403

        response = client.post("/api/v2/auth/password", json=wrong)

        assert response.status_code == 429
        assert response.json()["code"] == "auth.too_many_attempts"

    # CONTRACT-TEST: a session that is refreshing when the password changes still ends
    def test_a_refresh_in_flight_does_not_survive_the_change(self, db_session, db_engine):
        """A stolen session that keeps refreshing must still end.

        The change revoked every token in one UPDATE. A rotation in flight had
        revoked the old token and inserted a new one, not committed yet: the
        UPDATE waited on the old row, found it revoked, and never saw the new
        one, so the stolen session went on (security review, 2026-12-01).
        """
        from fastapi import HTTPException
        from starlette.requests import Request

        from app.api.v2.auth import change_password, refresh_token
        from app.schemas.auth import ChangePasswordRequest

        user = _make_user(db_session)
        own_token, own_jti = JWTService.create_refresh_token(user.id, db=db_session)
        stolen_token, _ = JWTService.create_refresh_token(user.id, db=db_session)
        for token in (own_token, stolen_token):
            jti = JWTService.decode_token(token, db=db_session)["jti"]
            db_session.add(
                RefreshToken(user_id=user.id, jti=jti, expires_at=utcnow() + timedelta(days=7))
            )
        db_session.commit()

        # The rotation stops after it wrote the new token's row, before it commits.
        in_flight, release = threading.Event(), threading.Event()
        real_create_access = JWTService.create_access_token

        def held_create_access(*args, **kwargs):
            in_flight.set()
            release.wait(timeout=10)
            return real_create_access(*args, **kwargs)

        Session = sessionmaker(bind=db_engine, expire_on_commit=False)
        outcomes: queue.Queue = queue.Queue()

        def run(name: str, call) -> None:  # noqa: ANN001
            session = Session()
            try:
                call(session)
                outcomes.put((name, 200))
            except HTTPException as exc:
                session.rollback()
                outcomes.put((name, exc.status_code))
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                outcomes.put((name, repr(exc)))
            finally:
                session.close()

        def request(cookie: str, **state) -> Request:  # noqa: ANN003
            return Request(
                {
                    "type": "http",
                    "method": "POST",
                    "path": "/api/v2/auth",
                    "headers": [(b"cookie", f"jaot_refresh_token={cookie}".encode())],
                    "state": state,
                }
            )

        def attacker(session) -> None:  # noqa: ANN001
            refresh_token(request(stolen_token), session)

        def owner(session) -> None:  # noqa: ANN001
            change_password(
                ChangePasswordRequest(current_password=PASSWORD, new_password=NEW_PASSWORD),
                request(own_token, user=SimpleNamespace(id=user.id)),
                session,
            )

        def waiting_on_a_lock() -> bool:
            with db_engine.connect() as conn:
                return bool(
                    conn.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                        )
                    ).scalar()
                )

        with patch.object(JWTService, "create_access_token", side_effect=held_create_access):
            refreshing = threading.Thread(target=run, args=("refresh", attacker))
            refreshing.start()
            assert in_flight.wait(timeout=10), "the refresh never reached its rotation"
            changing = threading.Thread(target=run, args=("change", owner))
            changing.start()
            deadline = time.monotonic() + 10
            while not waiting_on_a_lock() and time.monotonic() < deadline:
                time.sleep(0.05)
            release.set()
            refreshing.join(timeout=30)
            changing.join(timeout=30)

        assert dict(outcomes.get() for _ in range(2)) == {"refresh": 200, "change": 200}
        db_session.expire_all()
        live = (
            db_session.query(RefreshToken.jti)
            .filter(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))
            .all()
        )
        assert [row.jti for row in live] == [own_jti], "the refreshed stolen session survived"


# ---------------------------------------------------------------------------
# Item 1: change the email address while signed in
# ---------------------------------------------------------------------------


class TestChangeEmail:
    def _ask(self, client, new_email: str = NEW_EMAIL, password: str = PASSWORD):
        return client.post(
            "/api/v2/auth/email",
            json={"new_email": new_email, "current_password": password},
        )

    # CONTRACT-TEST: the login email never switches to an address nobody confirmed
    def test_the_address_changes_only_after_the_new_one_confirms(self, client, db_session, outbox):
        user = _make_user(db_session)
        _sign_in(client)

        response = self._ask(client)

        assert response.status_code == 200, response.text
        assert response.json()["sent"] is True
        db_session.refresh(user)
        assert user.email == EMAIL, "nothing may change before the new address confirms"
        recipients = sorted(mail["to"] for mail in outbox)
        assert recipients == sorted([EMAIL, NEW_EMAIL])
        notice = next(mail for mail in outbox if mail["to"] == EMAIL)
        assert NEW_EMAIL in notice["html"], "the current owner is told where it would go"
        confirm = next(mail for mail in outbox if mail["to"] == NEW_EMAIL)
        link = _link_in(confirm["html"])
        assert "/verify-email?token=" in link

        client.cookies.clear()  # the link works in any browser, signed in or not
        opened = client.post("/api/v2/auth/verify-email", json={"token": _token_of(link)})

        assert opened.status_code == 200, opened.text
        assert opened.json()["email_changed"] is True
        assert opened.json()["email"] == NEW_EMAIL
        db_session.refresh(user)
        assert user.email == NEW_EMAIL
        assert user.email_verified is True
        _sign_in(client, email=NEW_EMAIL)

    def test_the_link_works_once(self, client, db_session, outbox):
        _make_user(db_session)
        _sign_in(client)
        self._ask(client)
        token = _token_of(_link_in(next(m for m in outbox if m["to"] == NEW_EMAIL)["html"]))
        assert client.post("/api/v2/auth/verify-email", json={"token": token}).status_code == 200

        again = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert again.status_code == 400
        assert again.json()["code"] == "auth.verification_link_invalid"

    def _confirm_tokens(self, outbox, to: str) -> list[str]:
        # The notice to the current address goes to the same inbox and has no token.
        return [
            _token_of(_link_in(mail["html"]))
            for mail in outbox
            if mail["to"] == to and _LINK.search(mail["html"])
        ]

    # CONTRACT-TEST: asking again ends the email-change link sent before
    def test_asking_again_ends_the_earlier_link(self, client, db_session, outbox):
        """A mistyped address must not keep a working link in a stranger's inbox."""
        user = _make_user(db_session)
        _sign_in(client)
        assert self._ask(client, new_email="mvoed@example.com").status_code == 200
        assert self._ask(client).status_code == 200
        (mistyped,) = self._confirm_tokens(outbox, "mvoed@example.com")
        (intended,) = self._confirm_tokens(outbox, NEW_EMAIL)

        refused = client.post("/api/v2/auth/verify-email", json={"token": mistyped})

        assert refused.status_code == 400
        assert refused.json()["code"] == "auth.verification_link_invalid"
        db_session.refresh(user)
        assert user.email == EMAIL
        opened = client.post("/api/v2/auth/verify-email", json={"token": intended})
        assert opened.status_code == 200, opened.text
        db_session.refresh(user)
        assert user.email == NEW_EMAIL

    def test_a_change_made_and_undone_does_not_revive_the_first_link(
        self, client, db_session, outbox
    ):
        """Back on the old address, the first link matched the account again."""
        user = _make_user(db_session)
        _sign_in(client)
        self._ask(client)
        (first,) = self._confirm_tokens(outbox, NEW_EMAIL)
        assert client.post("/api/v2/auth/verify-email", json={"token": first}).status_code == 200
        assert self._ask(client, new_email=EMAIL).status_code == 200
        (back,) = self._confirm_tokens(outbox, EMAIL)
        assert client.post("/api/v2/auth/verify-email", json={"token": back}).status_code == 200

        again = client.post("/api/v2/auth/verify-email", json={"token": first})

        assert again.status_code == 400
        db_session.refresh(user)
        assert user.email == EMAIL
        assert user.email_change_nonce is None, "a used link leaves nothing pending"

    def test_a_link_that_names_no_request_is_refused(self, client, db_session):
        """A well-signed token with no nonce, as one sent before the nonce existed."""
        user = _make_user(db_session)
        token = JWTService._encode(
            {
                "sub": user.id,
                "type": "email_change",
                "email": NEW_EMAIL,
                "ef": JWTService.email_fingerprint(user.email),
                "pwf": JWTService.password_fingerprint(user.password_hash),
                "exp": utcnow() + timedelta(hours=1),
                "iat": utcnow(),
            },
            None,
        )

        response = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert response.status_code == 400
        db_session.refresh(user)
        assert user.email == EMAIL

    def test_a_password_change_ends_a_pending_link(self, client, db_session, outbox):
        user = _make_user(db_session)
        _sign_in(client)
        self._ask(client)
        token = _token_of(_link_in(next(m for m in outbox if m["to"] == NEW_EMAIL)["html"]))
        changed = client.post(
            "/api/v2/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert changed.status_code == 200

        response = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert response.status_code == 400
        db_session.refresh(user)
        assert user.email == EMAIL

    def test_a_wrong_password_sends_nothing(self, client, db_session, outbox):
        _make_user(db_session)
        _sign_in(client)

        response = self._ask(client, password="Not-The-Password-1")

        assert response.status_code == 403
        assert response.json()["code"] == "auth.wrong_current_password"
        assert outbox == []

    @pytest.mark.parametrize("same", [EMAIL, "  SELF@Example.COM "])
    def test_the_same_address_is_refused(self, client, db_session, outbox, same):
        _make_user(db_session)
        _sign_in(client)

        response = self._ask(client, new_email=same)

        assert response.status_code == 422
        assert response.json()["code"] == "auth.email_unchanged"
        assert outbox == []

    def test_an_address_another_account_has_is_refused(self, client, db_session, outbox):
        _make_user(db_session)
        _make_user(db_session, email=NEW_EMAIL, uid="usr_self002")
        _sign_in(client)

        response = self._ask(client)

        assert response.status_code == 409
        assert response.json()["code"] == "auth.email_taken"
        assert outbox == []

    def test_an_address_taken_before_the_link_is_opened(self, client, db_session, outbox):
        user = _make_user(db_session)
        _sign_in(client)
        self._ask(client)
        token = _token_of(_link_in(next(m for m in outbox if m["to"] == NEW_EMAIL)["html"]))
        _make_user(db_session, email=NEW_EMAIL, uid="usr_self002")

        response = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert response.status_code == 409
        assert response.json()["code"] == "auth.email_taken"
        db_session.refresh(user)
        assert user.email == EMAIL

    def test_an_invalid_address_is_refused(self, client, db_session, outbox):
        _make_user(db_session)
        _sign_in(client)

        response = self._ask(client, new_email="not an address")

        assert response.status_code == 422
        assert outbox == []

    def test_nobody_signed_in_gets_401(self, client, db_session, outbox):
        _make_user(db_session)

        response = self._ask(client)

        assert response.status_code == 401
        assert outbox == []

    def test_confirmation_emails_are_rate_limited(
        self, client, db_session, outbox, real_rate_limiter
    ):
        _make_user(db_session)
        _sign_in(client)
        PSS.set(db_session, "AUTH_ACCOUNT_EMAIL_RATE_LIMIT_PER_HOUR", "1")
        db_session.commit()
        assert self._ask(client).status_code == 200

        response = self._ask(client, new_email="elsewhere@example.com")

        assert response.status_code == 429
        body = response.json()
        assert body["code"] == "auth.too_many_emails"
        assert body["params"]["minutes"] >= 1

    def test_one_address_cannot_be_flooded_from_many_accounts(
        self, client, db_session, outbox, real_rate_limiter
    ):
        """Each account had its own budget, so throwaway accounts added up."""
        _make_user(db_session)
        _make_user(db_session, email="second@example.com", uid="usr_self002")
        PSS.set(db_session, "AUTH_ACCOUNT_EMAIL_RATE_LIMIT_PER_HOUR", "1")
        db_session.commit()
        _sign_in(client)
        assert self._ask(client).status_code == 200
        client.cookies.clear()
        _sign_in(client, email="second@example.com")

        response = self._ask(client)

        assert response.status_code == 429
        assert response.json()["code"] == "auth.too_many_emails"
        assert [mail["to"] for mail in outbox].count(NEW_EMAIL) == 1


# ---------------------------------------------------------------------------
# Item 2: send the verification email again
# ---------------------------------------------------------------------------


class TestResendVerification:
    def test_sends_a_link_that_verifies_the_address(self, client, db_session, outbox):
        user = _make_user(db_session, verified=False)
        _sign_in(client)

        response = client.post("/api/v2/auth/resend-verification")

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["sent"] is True
        assert body["already_verified"] is False
        assert [mail["to"] for mail in outbox] == [EMAIL]
        token = _token_of(_link_in(outbox[0]["html"]))
        assert client.post("/api/v2/auth/verify-email", json={"token": token}).status_code == 200
        db_session.refresh(user)
        assert user.email_verified is True

    def test_a_verified_address_is_told_so_and_gets_nothing(self, client, db_session, outbox):
        _make_user(db_session, verified=True)
        _sign_in(client)

        response = client.post("/api/v2/auth/resend-verification")

        assert response.status_code == 200
        assert response.json()["already_verified"] is True
        assert response.json()["sent"] is False
        assert outbox == []

    def test_nobody_signed_in_gets_401(self, client, db_session, outbox):
        """Signed-in only: it can never say whether an address has an account."""
        _make_user(db_session, verified=False)

        response = client.post("/api/v2/auth/resend-verification", json={"email": EMAIL})

        assert response.status_code == 401
        assert outbox == []

    def test_it_is_rate_limited(self, client, db_session, outbox, real_rate_limiter):
        _make_user(db_session, verified=False)
        _sign_in(client)
        PSS.set(db_session, "AUTH_ACCOUNT_EMAIL_RATE_LIMIT_PER_HOUR", "2")
        db_session.commit()
        for _ in range(2):
            assert client.post("/api/v2/auth/resend-verification").status_code == 200

        response = client.post("/api/v2/auth/resend-verification")

        assert response.status_code == 429
        assert response.json()["code"] == "auth.too_many_emails"
        assert len(outbox) == 2

    def test_a_link_sent_to_an_old_address_verifies_nothing(self, client, db_session):
        user = _make_user(db_session, verified=False)
        token = JWTService.create_verification_token(user.id, db=db_session, email=EMAIL)
        user.email = NEW_EMAIL
        db_session.commit()

        response = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert response.status_code == 400
        db_session.refresh(user)
        assert user.email_verified is False

    def test_a_link_from_before_the_fingerprint_still_works(self, client, db_session):
        """Links already in inboxes on deploy day carry no address fingerprint."""
        user = _make_user(db_session, verified=False)
        token = JWTService.create_verification_token(user.id, db=db_session)

        response = client.post("/api/v2/auth/verify-email", json={"token": token})

        assert response.status_code == 200
        db_session.refresh(user)
        assert user.email_verified is True


# ---------------------------------------------------------------------------
# Item 11: the session hint cookie
# ---------------------------------------------------------------------------


class TestSessionHint:
    # CONTRACT-TEST: the session hint is readable by scripts and carries no secret
    def test_signing_in_sets_it_readable_by_scripts(self, client, db_session):
        _make_user(db_session)

        response = _sign_in(client)

        hint = _set_cookie(response, "jaot_session")
        assert hint is not None
        assert hint.startswith("jaot_session=1;")
        assert "httponly" not in hint.lower()
        assert "path=/;" in hint.lower() or hint.lower().endswith("path=/")
        refresh = _set_cookie(response, "jaot_refresh_token")
        max_age = re.search(r"max-age=(\d+)", refresh.lower()).group(1)
        assert f"max-age={max_age}" in hint.lower(), "the hint ends with the session"

    def test_a_refresh_sets_it_again(self, client, db_session):
        _make_user(db_session)
        _sign_in(client)

        response = client.post("/api/v2/auth/refresh")

        assert response.status_code == 200
        assert _set_cookie(response, "jaot_session").startswith("jaot_session=1;")

    @pytest.mark.parametrize("cookie", [None, "garbage"], ids=["no-cookie", "bad-cookie"])
    def test_a_refused_refresh_clears_it(self, client, db_session, cookie):
        if cookie:
            client.cookies.set("jaot_refresh_token", cookie)

        response = client.post("/api/v2/auth/refresh")

        assert response.status_code == 401
        assert _cleared(_set_cookie(response, "jaot_session"))

    def test_signing_out_clears_it(self, client, db_session):
        _make_user(db_session)
        _sign_in(client)

        response = client.post("/api/v2/auth/logout")

        assert _cleared(_set_cookie(response, "jaot_session"))
        assert _cleared(_set_cookie(response, "jaot_access_token"))

    def test_deleting_the_account_clears_it(self, client, db_session):
        _make_user(db_session)
        _sign_in(client)

        response = client.request(
            "DELETE",
            "/api/v2/user/account",
            json={"password": PASSWORD, "confirmation": "DELETE"},
        )

        assert response.status_code == 200, response.text
        assert _cleared(_set_cookie(response, "jaot_session"))

    # CONTRACT-TEST: a session from before the hint existed is still found
    def test_a_session_without_the_hint_gets_it_from_me(self, client, db_session):
        """A browser signed in before this release has the session and no hint."""
        _make_user(db_session)
        _sign_in(client)
        client.cookies.delete("jaot_session")

        response = client.get("/api/v2/auth/me")

        assert response.status_code == 200
        hint = _set_cookie(response, "jaot_session")
        assert hint is not None and hint.startswith("jaot_session=1;")
        max_age = int(re.search(r"max-age=(\d+)", hint.lower()).group(1))
        days = PSS.get_int(db_session, "JWT_REFRESH_TOKEN_EXPIRE_DAYS")
        assert days * 86400 - 60 <= max_age <= days * 86400

    def test_me_leaves_an_existing_hint_alone(self, client, db_session):
        _make_user(db_session)
        _sign_in(client)

        response = client.get("/api/v2/auth/me")

        assert response.status_code == 200
        assert _set_cookie(response, "jaot_session") is None

    def test_an_api_key_gets_no_hint(self, authenticated_client):
        """An API key is not a browser session; the page knows it from its own storage."""
        response = authenticated_client.get("/api/v2/auth/me")

        assert response.status_code == 200
        assert _set_cookie(response, "jaot_session") is None


# ---------------------------------------------------------------------------
# Item 21: an administrator's new user gets an invitation
# ---------------------------------------------------------------------------


class TestAdminInvitation:
    def _create(self, admin_client, test_organization, **extra):
        body = {"organization_id": test_organization.id, "name": "Invited Person", **extra}
        return admin_client.post("/api/v2/admin/users", json=body)

    # CONTRACT-TEST: an account an administrator creates can reach a password
    def test_the_invitation_lets_the_person_choose_a_password(
        self, admin_client, client, db_session, test_organization, outbox
    ):
        response = self._create(admin_client, test_organization, email="invited@example.com")

        assert response.status_code == 201, response.text
        body = response.json()
        assert body["invitation_sent"] is True
        assert body["has_password"] is False
        assert [mail["to"] for mail in outbox] == ["invited@example.com"]
        link = _link_in(outbox[0]["html"])
        assert "/reset-password?token=" in link
        token = _token_of(link)
        assert JWTService.decode_token(token, db=db_session)["type"] == "invite"

        chosen = client.post(
            "/api/v2/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
        )

        assert chosen.status_code == 200, chosen.text
        user = db_session.query(User).filter(User.email == "invited@example.com").one()
        db_session.refresh(user)
        assert user.email_verified is True, "the invitation proved the address"
        _sign_in(client, email="invited@example.com", password=NEW_PASSWORD)

    def test_the_invitation_works_once(
        self, admin_client, client, db_session, test_organization, outbox
    ):
        self._create(admin_client, test_organization, email="invited@example.com")
        token = _token_of(_link_in(outbox[0]["html"]))
        first = client.post(
            "/api/v2/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
        )
        assert first.status_code == 200

        second = client.post(
            "/api/v2/auth/reset-password", json={"token": token, "password": PASSWORD}
        )

        assert second.status_code == 400
        assert second.json()["code"] == "auth.reset_link_invalid"

    def test_an_invitation_to_a_corrected_address_is_dead(
        self, admin_client, client, db_session, test_organization, outbox
    ):
        """A typo fixed by the administrator must not leave a working link behind."""
        user_id = self._create(admin_client, test_organization, email="bob@gmial.com").json()["id"]
        stale = _token_of(_link_in(outbox[0]["html"]))
        fixed = admin_client.patch(
            f"/api/v2/admin/users/{user_id}", json={"email": "bob@gmail.com"}
        )
        assert fixed.status_code == 200, fixed.text
        admin_client.post(f"/api/v2/admin/users/{user_id}/invitation")
        fresh = _token_of(_link_in(outbox[1]["html"]))

        refused = client.post(
            "/api/v2/auth/reset-password", json={"token": stale, "password": NEW_PASSWORD}
        )

        assert refused.status_code == 400
        assert refused.json()["code"] == "auth.reset_link_invalid"
        chosen = client.post(
            "/api/v2/auth/reset-password", json={"token": fresh, "password": NEW_PASSWORD}
        )
        assert chosen.status_code == 200, chosen.text

    def test_the_email_is_in_the_administrators_language(
        self, admin_client, db_session, test_organization, test_admin_user, outbox
    ):
        test_admin_user.locale = "es"
        db_session.commit()

        self._create(admin_client, test_organization, email="invited@example.com")

        assert outbox[0]["subject"] == "Tu cuenta de JAOT está lista"

    def test_an_account_needs_an_address(self, admin_client, test_organization, outbox):
        """The column is NOT NULL: an account without one answered 500."""
        response = self._create(admin_client, test_organization)

        assert response.status_code == 422
        assert outbox == []

    def test_an_address_cannot_be_cleared(self, admin_client, test_user):
        response = admin_client.patch(f"/api/v2/admin/users/{test_user.id}", json={"email": None})

        assert response.status_code == 422
        assert response.json()["code"] == "admin.email_required"

    def test_the_invitation_can_be_sent_again(
        self, admin_client, db_session, test_organization, outbox
    ):
        user_id = self._create(admin_client, test_organization, email="invited@example.com").json()[
            "id"
        ]

        response = admin_client.post(f"/api/v2/admin/users/{user_id}/invitation")

        assert response.status_code == 200, response.text
        assert response.json() == {"sent": True, "email": "invited@example.com"}
        assert len(outbox) == 2

    def test_not_again_once_the_person_has_a_password(
        self, admin_client, db_session, test_organization, outbox
    ):
        user = _make_user(db_session, org_id=test_organization.id)

        response = admin_client.post(f"/api/v2/admin/users/{user.id}/invitation")

        assert response.status_code == 409
        assert response.json()["code"] == "admin.user_has_password"
        assert outbox == []

    def test_not_to_a_deactivated_account(
        self, admin_client, db_session, test_organization, outbox
    ):
        user_id = self._create(admin_client, test_organization, email="gone@example.com").json()[
            "id"
        ]
        db_session.get(User, user_id).is_active = False
        db_session.commit()
        outbox.clear()

        response = admin_client.post(f"/api/v2/admin/users/{user_id}/invitation")

        assert response.status_code == 409
        assert response.json()["code"] == "admin.user_inactive"
        assert outbox == []

    def test_an_unknown_account_is_404(self, admin_client):
        response = admin_client.post("/api/v2/admin/users/usr_nobody/invitation")

        assert response.status_code == 404

    def test_a_member_cannot_send_it(self, authenticated_client, test_user):
        response = authenticated_client.post(f"/api/v2/admin/users/{test_user.id}/invitation")

        assert response.status_code == 403

    def test_nobody_signed_in_cannot_send_it(self, client, test_user):
        response = client.post(f"/api/v2/admin/users/{test_user.id}/invitation")

        assert response.status_code == 401


# ---------------------------------------------------------------------------
# Item 26: the links a DEBUG instance writes to its log
# ---------------------------------------------------------------------------


def _logged_links(caplog) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.services.email_service" and "token=" in record.getMessage()
    ]


class TestLinksInTheLog:
    @pytest.fixture(autouse=True)
    def _capture(self, caplog):
        caplog.set_level(logging.INFO, logger="app.services.email_service")

    def _use(self, monkeypatch, backend: EmailBackend) -> None:
        monkeypatch.setattr(EmailService, "_backend", backend)
        monkeypatch.setattr(EmailService, "_backend_loaded_at", None)

    def _send(self) -> bool:
        return send_link_email(
            to="someone@example.com",
            subject="s",
            html="<p>h</p>",
            link="http://localhost:3000/reset-password?token=abc.def.ghi",
            purpose="password reset",
        )

    def test_debug_without_a_mail_server_logs_the_link(self, monkeypatch, caplog):
        monkeypatch.setattr(settings, "DEBUG", True)
        self._use(monkeypatch, ConsoleBackend())

        assert self._send() is True

        [message] = _logged_links(caplog)
        assert "http://localhost:3000/reset-password?token=abc.def.ghi" in message
        assert "someone@example.com" in message

    def test_debug_with_a_failing_mail_server_logs_the_link(self, monkeypatch, caplog):
        monkeypatch.setattr(settings, "DEBUG", True)
        self._use(monkeypatch, _MailServer(accepts=False))

        assert self._send() is False

        assert len(_logged_links(caplog)) == 1

    def test_debug_with_a_working_mail_server_keeps_it_out(self, monkeypatch, caplog):
        monkeypatch.setattr(settings, "DEBUG", True)
        self._use(monkeypatch, _MailServer(accepts=True))

        assert self._send() is True

        assert _logged_links(caplog) == []

    # CONTRACT-TEST: with DEBUG off a link in an email never reaches the log
    @pytest.mark.parametrize("backend", ["console", "failing"])
    def test_without_debug_the_link_is_never_logged(self, monkeypatch, caplog, backend):
        monkeypatch.setattr(settings, "DEBUG", False)
        self._use(
            monkeypatch, ConsoleBackend() if backend == "console" else _MailServer(accepts=False)
        )

        self._send()

        assert _logged_links(caplog) == []
        assert all("abc.def.ghi" not in r.getMessage() for r in caplog.records)

    def test_a_crashing_mail_server_counts_as_a_failure(self, monkeypatch, caplog):
        class _Crashes(EmailBackend):
            def send(self, *args, **kwargs) -> bool:  # noqa: ANN002, ANN003
                raise RuntimeError("boom")

        monkeypatch.setattr(settings, "DEBUG", True)
        self._use(monkeypatch, _Crashes())

        assert self._send() is False
        assert len(_logged_links(caplog)) == 1

    @pytest.mark.parametrize("debug", [True, False], ids=["debug-on", "debug-off"])
    def test_every_link_email_goes_through_it(
        self, client, admin_client, db_session, test_organization, monkeypatch, caplog, debug
    ):
        """Reset, verification and account invitation, end to end."""
        monkeypatch.setattr(settings, "DEBUG", debug)
        self._use(monkeypatch, ConsoleBackend())
        _make_user(db_session, verified=False)

        client.post("/api/v2/auth/forgot-password", json={"email": EMAIL})
        _sign_in(client)
        client.post("/api/v2/auth/resend-verification")
        # The cookie session would win over the administrator's API key.
        client.cookies.clear()
        admin_client.post(
            "/api/v2/admin/users",
            json={
                "organization_id": test_organization.id,
                "name": "Invited",
                "email": "invited@example.com",
            },
        )

        logged = _logged_links(caplog)
        if debug:
            assert any("/reset-password?token=" in m and EMAIL in m for m in logged)
            assert any("/verify-email?token=" in m for m in logged)
            assert any("invited@example.com" in m for m in logged)
        else:
            assert logged == []
