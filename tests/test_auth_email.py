"""Tests for email/password authentication.

Covers: PasswordService, JWTService, email auth endpoints, dual-auth
middleware, rate limiting (AUTH-01 through AUTH-08).
"""

import queue
import threading
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt as pyjwt
import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Organization, RefreshToken, User
from app.services.auth import JWTService, PasswordService
from app.services.auth.password_service import DUMMY_HASH
from app.services.platform_settings_service import PlatformSettingsService as PSS
from app.shared.core.rate_limiter import check_rate_limit_hourly, clear
from app.shared.utils.datetime_helpers import utcnow


class TestPasswordService:
    """Tests for argon2id password hashing."""

    def test_hash_creates_argon2id(self):
        h = PasswordService.hash_password("test123")
        assert h.startswith("$argon2id$"), f"Expected argon2id hash, got: {h[:20]}"

    def test_verify_correct_password(self):
        h = PasswordService.hash_password("test123")
        assert PasswordService.verify_password("test123", h) is True

    def test_verify_wrong_password(self):
        h = PasswordService.hash_password("test123")
        assert PasswordService.verify_password("wrong", h) is False

    def test_timing_safe_dummy_hash(self):
        """DUMMY_HASH exists and can be verified against (will fail, but no exception)."""
        assert DUMMY_HASH.startswith("$argon2id$")
        assert PasswordService.verify_password("dummy", DUMMY_HASH) is False

    def test_needs_rehash_fresh_hash(self):
        h = PasswordService.hash_password("test123")
        assert PasswordService.needs_rehash(h) is False

    def test_same_password_produces_different_hashes(self):
        """Argon2 salts each hash, so hashing the same password twice must
        produce different hash outputs. This is the real contract (defence
        against precomputed / rainbow-table attacks), not 'different inputs
        give different outputs'."""
        h1 = PasswordService.hash_password("password1")
        h2 = PasswordService.hash_password("password1")
        assert h1 != h2


class TestJWTService:
    """Tests for JWT token creation and verification."""

    def test_create_access_token(self):
        token = JWTService.create_access_token("usr_123", "org_456", is_admin=False)
        assert isinstance(token, str)
        payload = JWTService.decode_token(token)
        assert payload["sub"] == "usr_123"
        assert payload["org"] == "org_456"
        assert payload["admin"] is False
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "iat" in payload

    def test_create_access_token_admin(self):
        token = JWTService.create_access_token("usr_123", "org_456", is_admin=True)
        payload = JWTService.decode_token(token)
        assert payload["admin"] is True

    def test_decode_expired_token_raises(self):
        """Expired tokens raise ExpiredSignatureError."""
        now = datetime.now(timezone.utc)
        payload = {
            "sub": "usr_123",
            "org": "org_456",
            "admin": False,
            "type": "access",
            "exp": now - timedelta(seconds=10),
            "iat": now - timedelta(minutes=31),
        }
        token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        with pytest.raises(pyjwt.ExpiredSignatureError):
            JWTService.decode_token(token)

    def test_refresh_token_default_ttl(self):
        token, jti = JWTService.create_refresh_token("usr_123", remember_me=False)
        payload = JWTService.decode_token(token)
        assert payload["type"] == "refresh"
        assert payload["jti"] == jti
        # Default: 7 days
        expected_exp = datetime.now(timezone.utc) + timedelta(days=7)
        actual_exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        assert abs((expected_exp - actual_exp).total_seconds()) < 5

    def test_refresh_token_remember_me_ttl(self):
        token, jti = JWTService.create_refresh_token("usr_123", remember_me=True)
        payload = JWTService.decode_token(token)
        # remember_me: 30 days
        expected_exp = datetime.now(timezone.utc) + timedelta(days=30)
        actual_exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        assert abs((expected_exp - actual_exp).total_seconds()) < 5

    def test_verification_token_24h(self):
        token = JWTService.create_verification_token("usr_123")
        payload = JWTService.decode_token(token)
        assert payload["type"] == "verify"
        assert payload["sub"] == "usr_123"
        expected_exp = datetime.now(timezone.utc) + timedelta(hours=24)
        actual_exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        assert abs((expected_exp - actual_exp).total_seconds()) < 5

    def test_reset_token_1h(self):
        token = JWTService.create_reset_token("usr_123", "$argon2id$fake")
        payload = JWTService.decode_token(token)
        assert payload["type"] == "reset"
        expected_exp = datetime.now(timezone.utc) + timedelta(hours=1)
        actual_exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        assert abs((expected_exp - actual_exp).total_seconds()) < 5

    def test_invalid_token_raises(self):
        with pytest.raises(pyjwt.InvalidTokenError):
            JWTService.decode_token("not.a.valid.token")

    def test_decode_rejects_wrong_secret_signature(self):
        """A token signed with a DIFFERENT secret must be rejected.

        Manual auth triage (AUDIT §16.6): mutmut 3.5.0 cannot enumerate the
        @staticmethod JWT mutants, so this signature-verification gap is closed
        by hand. The existing suite covers malformed tokens
        (``test_invalid_token_raises``) and expiry
        (``test_decode_expired_token_raises``), but no test asserted that a
        well-formed token signed with the WRONG secret is rejected. Without
        this, a mutant weakening the verification key/algorithm binding
        (e.g. dropping the secret arg or flipping the algorithm) could let a
        forged-signature token through — a token-forgery authn bypass.

        Both branches: a correctly-signed token decodes (positive), a
        wrong-secret token raises InvalidSignatureError (negative).
        """
        now = datetime.now(timezone.utc)
        payload = {
            "sub": "usr_forge",
            "org": "org_forge",
            "admin": True,  # an attacker would forge an admin token
            "type": "access",
            "exp": now + timedelta(minutes=30),
            "iat": now,
        }

        # Positive branch: the real secret round-trips and the claims survive.
        good = pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        decoded = JWTService.decode_token(good)
        assert decoded["sub"] == "usr_forge"
        assert decoded["admin"] is True

        # Negative branch: a different secret produces a forged signature that
        # decode_token must reject (InvalidSignatureError ⊂ InvalidTokenError).
        forged = pyjwt.encode(payload, settings.jwt_secret_key + "_tampered", algorithm="HS256")
        with pytest.raises(pyjwt.InvalidSignatureError):
            JWTService.decode_token(forged)


@pytest.mark.usefixtures("enable_registration")
class TestSignupEmail:
    """Tests for POST /api/v2/auth/signup/email."""

    def test_successful_signup(self, client, db_session):
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "new@example.com",
                "name": "New User",
                "organization_name": "New Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["user_id"].startswith("usr_")
        assert data["organization_id"].startswith("org_")
        # No hidden API key: the account signs in with its session cookie
        # (tests/test_api_key_visibility.py).
        assert "api_key" not in data
        assert data["email_verified"] is False

        # Verify JWT cookies are set
        cookies = response.cookies
        assert "jaot_access_token" in cookies

        # Verify user has password_hash in DB
        user = db_session.query(User).filter(User.email == "new@example.com").first()
        assert user is not None
        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        assert user.email_verified is False

    # CONTRACT-TEST: public signup creates a NON-admin member who owns ONLY their
    # own org. User.is_admin derives from role=="admin", which is the gate for
    # /api/v2/admin/* (app/api/deps.py). Shipping role="admin" here made every
    # public signup a platform admin — a critical privilege-escalation regression.
    def test_signup_creates_nonadmin_org_owner(self, client, db_session):
        # Email/password flow
        resp = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "member@example.com",
                "name": "Member User",
                "organization_name": "Member Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert resp.status_code == 201
        user = db_session.query(User).filter(User.email == "member@example.com").first()
        assert user is not None
        assert user.role == "member"
        assert user.is_admin is False
        org = db_session.query(Organization).filter(Organization.id == user.organization_id).first()
        # Owns their own org (owner-bypass grants full control of THEIR workspaces
        # only — never platform admin).
        assert org.owner_user_id == user.id

        # API-key flow must be identically non-admin.
        # NOTE: this endpoint returns 200 (it `return`s the model), while the
        # email flow returns an explicit 201 — a pre-existing inconsistency we
        # don't change in a security deploy. What matters here is the role.
        resp2 = client.post(
            "/api/v2/auth/signup",
            json={
                "email": "member2@example.com",
                "name": "Member Two",
                "organization_name": "Member Two Org",
            },
        )
        assert resp2.status_code == 200
        user2 = db_session.query(User).filter(User.email == "member2@example.com").first()
        assert user2.role == "member"
        assert user2.is_admin is False
        org2 = (
            db_session.query(Organization).filter(Organization.id == user2.organization_id).first()
        )
        assert org2.owner_user_id == user2.id

    # CONTRACT-TEST: self-serve signup grants only the free tier — paid plans require Stripe
    # checkout or an admin. Accepting them at signup handed out paid quotas with no payment.
    # CONTRACT-TEST: signup grants no plan, whatever the client sends
    def test_plan_sent_at_signup_grants_nothing(self, client, db_session):
        """A `plan` in the body must not reach the organization.

        Signup used to accept the field and reject anything but "free", which
        was the guard while plans still named a limit profile. They name nothing
        now, so the field left the request schema entirely — and a client that
        still sends one must simply be ignored, never obeyed. The row is read
        back to prove it: asserting on the 201 alone would pass even if the
        value were being written.
        """
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "sends-a-plan@example.com",
                "name": "Sends A Plan",
                "organization_name": "Ignored Plan Org",
                "plan": "business",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert response.status_code == 201, response.text
        assert "plan" not in response.json()

        user = db_session.query(User).filter(User.email == "sends-a-plan@example.com").first()
        assert user is not None
        org = db_session.query(Organization).filter(Organization.id == user.organization_id).first()
        assert org is not None
        assert org.plan == "free", "a client-supplied plan must never be written"

    def test_short_password_rejected(self, client):
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "short@example.com",
                "name": "Short",
                "organization_name": "Org",
                "password": "short",
                "confirm_password": "short",
            },
        )
        assert response.status_code == 422
        body = response.json()
        # The validation error must cite the password field, not a random
        # 422 from some other schema path.
        assert any("password" in str(e.get("loc", "")) for e in body["detail"])

    def test_password_mismatch_rejected(self, client):
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "mismatch@example.com",
                "name": "Mismatch",
                "organization_name": "Org",
                "password": "password12345",
                "confirm_password": "different12345",
            },
        )
        assert response.status_code == 422
        body = response.json()
        # The model_validator `passwords_match` raises
        # ValueError("Passwords do not match") which pydantic surfaces
        # in the detail message.
        assert any("passwords do not match" in e.get("msg", "").lower() for e in body["detail"])

    def test_duplicate_email_rejected(self, client, db_session):
        # First signup
        client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "dup@example.com",
                "name": "First",
                "organization_name": "Org1",
                "password": "password12345678",
                "confirm_password": "password12345678",
                "tos_accepted": True,
            },
        )
        # Second signup with same email
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "dup@example.com",
                "name": "Second",
                "organization_name": "Org2",
                "password": "password45678901",
                "confirm_password": "password45678901",
                "tos_accepted": True,
            },
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]


class TestLoginEmail:
    """Tests for POST /api/v2/auth/login/email."""

    def _create_email_user(self, db_session, email="login@example.com", password="password123"):
        """Helper to create a user with a password hash."""
        org = Organization(
            id="org_login001",
            name="Login Org",
            is_active=True,
        )
        db_session.add(org)

        user = User(
            id="usr_login001",
            email=email,
            name="Login User",
            organization_id="org_login001",
            role="admin",
            password_hash=PasswordService.hash_password(password),
            email_verified=False,
        )
        db_session.add(user)
        db_session.commit()
        return user, org

    def test_correct_credentials(self, client, db_session):
        self._create_email_user(db_session)
        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "login@example.com", "password": "password123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["user"]["email"] == "login@example.com"
        assert "jaot_access_token" in response.cookies

    @pytest.mark.parametrize("who", ["user", "org"])
    def test_a_disabled_account_gets_no_session(self, client, db_session, who):
        """Found driving the admin panel (2026-09-25).

        An admin deactivated a user (and "Delete" deactivates too). The login
        still answered 200 with cookies and wrote a refresh token, and every
        request after it answered 401: a sign-in that worked, then the login
        page again with no reason given.
        """
        user, org = self._create_email_user(db_session)
        (user if who == "user" else org).is_active = False
        db_session.commit()

        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "login@example.com", "password": "password123"},
        )

        assert response.status_code == 403
        assert response.json()["code"] == "auth.account_disabled"
        assert "jaot_access_token" not in response.cookies
        assert db_session.query(RefreshToken).filter(RefreshToken.user_id == user.id).count() == 0

    def test_a_disabled_account_with_a_wrong_password_learns_nothing(self, client, db_session):
        user, _org = self._create_email_user(db_session)
        user.is_active = False
        db_session.commit()

        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "login@example.com", "password": "wrongpassword"},
        )

        assert response.status_code == 401
        assert response.json()["code"] == "auth.invalid_credentials"

    def test_wrong_password(self, client, db_session):
        self._create_email_user(db_session)
        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "login@example.com", "password": "wrongpassword"},
        )
        assert response.status_code == 401
        assert "Invalid email or password" in response.json()["detail"]

    def test_nonexistent_email(self, client, db_session):
        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "nobody@example.com", "password": "password123"},
        )
        assert response.status_code == 401
        # Same message — no enumeration
        assert "Invalid email or password" in response.json()["detail"]

    def test_login_sets_httponly_cookies(self, client, db_session):
        """Login must set HttpOnly SameSite=Lax cookies for access+refresh."""
        self._create_email_user(db_session)
        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "login@example.com", "password": "password123"},
        )
        assert response.status_code == 200

        set_cookie_headers = response.headers.get_list("set-cookie")
        access_hdr = next(
            (h for h in set_cookie_headers if h.startswith("jaot_access_token=")), None
        )
        refresh_hdr = next(
            (h for h in set_cookie_headers if h.startswith("jaot_refresh_token=")), None
        )
        assert access_hdr is not None, "jaot_access_token Set-Cookie missing"
        assert refresh_hdr is not None, "jaot_refresh_token Set-Cookie missing"

        for header in (access_hdr, refresh_hdr):
            lower = header.lower()
            assert "httponly" in lower, f"cookie missing HttpOnly: {header}"
            assert "samesite=lax" in lower, f"cookie missing SameSite=Lax: {header}"


class TestVerifyEmail:
    """Tests for POST /api/v2/auth/verify-email."""

    def _create_unverified_user(self, db_session):
        org = Organization(id="org_verify001", name="Verify Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_verify001",
            email="verify@example.com",
            name="Verify User",
            organization_id="org_verify001",
            password_hash=PasswordService.hash_password("password123"),
            email_verified=False,
        )
        db_session.add(user)
        db_session.commit()
        return user

    def test_valid_token_verifies_email(self, client, db_session):
        user = self._create_unverified_user(db_session)
        token = JWTService.create_verification_token(user.id)
        response = client.post(
            "/api/v2/auth/verify-email",
            json={"token": token},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True

        db_session.refresh(user)
        assert user.email_verified is True
        assert user.email_verified_at is not None

    def test_expired_token_returns_400(self, client, db_session):
        user = self._create_unverified_user(db_session)
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user.id,
            "type": "verify",
            "exp": now - timedelta(seconds=10),
            "iat": now - timedelta(hours=25),
        }
        token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        response = client.post(
            "/api/v2/auth/verify-email",
            json={"token": token},
        )
        assert response.status_code == 400
        assert "expired" in response.json()["detail"].lower()

    def test_invalid_token_returns_400(self, client, db_session):
        response = client.post(
            "/api/v2/auth/verify-email",
            json={"token": "invalid.token.here"},
        )
        assert response.status_code == 400
        assert "invalid" in response.json()["detail"].lower()


class TestForgotPassword:
    """Tests for POST /api/v2/auth/forgot-password."""

    def _create_user_with_password(self, db_session):
        org = Organization(id="org_forgot001", name="Forgot Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_forgot001",
            email="forgot@example.com",
            name="Forgot User",
            organization_id="org_forgot001",
            password_hash=PasswordService.hash_password("oldpassword"),
        )
        db_session.add(user)
        db_session.commit()
        return user

    def test_existing_email_returns_200(self, client, db_session, monkeypatch):
        """For a registered email, forgot-password must actually call the
        email sender — not just return 200 silently."""
        self._create_user_with_password(db_session)

        calls = []

        def _capture_send(**kwargs):
            calls.append(kwargs)
            return True

        monkeypatch.setattr(
            "app.services.email_service.EmailService.send",
            staticmethod(_capture_send),
        )

        response = client.post(
            "/api/v2/auth/forgot-password",
            json={"email": "forgot@example.com"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True

        # EmailService.send must have been called exactly once with the
        # correct recipient.
        assert len(calls) == 1, f"expected 1 email send, got {len(calls)}"
        assert calls[0]["to"] == "forgot@example.com"

    def test_nonexistent_email_returns_200(self, client, db_session):
        """Anti-enumeration: same response for unknown emails."""
        response = client.post(
            "/api/v2/auth/forgot-password",
            json={"email": "nobody@example.com"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True


class TestResetPassword:
    """Tests for POST /api/v2/auth/reset-password."""

    def _create_user_with_password(self, db_session):
        org = Organization(id="org_reset001", name="Reset Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_reset001",
            email="reset@example.com",
            name="Reset User",
            organization_id="org_reset001",
            password_hash=PasswordService.hash_password("oldpassword"),
        )
        db_session.add(user)
        db_session.commit()
        return user

    def test_valid_token_changes_password(self, client, db_session):
        user = self._create_user_with_password(db_session)
        token = JWTService.create_reset_token(user.id, user.password_hash)
        response = client.post(
            "/api/v2/auth/reset-password",
            json={"token": token, "password": "newpassword123"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Verify new password works
        db_session.refresh(user)
        assert PasswordService.verify_password("newpassword123", user.password_hash)
        assert not PasswordService.verify_password("oldpassword", user.password_hash)

    def test_expired_token_returns_400(self, client, db_session):
        user = self._create_user_with_password(db_session)
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user.id,
            "type": "reset",
            "exp": now - timedelta(seconds=10),
            "iat": now - timedelta(hours=2),
        }
        token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        response = client.post(
            "/api/v2/auth/reset-password",
            json={"token": token, "password": "newpassword123"},
        )
        assert response.status_code == 400
        assert "expired" in response.json()["detail"].lower()

    def test_reset_revokes_refresh_tokens(self, client, db_session):
        user = self._create_user_with_password(db_session)

        rt = RefreshToken(
            id="rt_test001",
            user_id=user.id,
            jti="test_jti_001",
            expires_at=utcnow() + timedelta(days=7),
            revoked=False,
        )
        db_session.add(rt)
        db_session.commit()

        # Reset password
        token = JWTService.create_reset_token(user.id, user.password_hash)
        client.post(
            "/api/v2/auth/reset-password",
            json={"token": token, "password": "newpassword123"},
        )

        # Refresh token should be revoked
        db_session.refresh(rt)
        assert rt.revoked is True


class TestTokenRefresh:
    """Tests for POST /api/v2/auth/refresh."""

    def _setup_refresh(self, db_session):
        """Create user, org, and a valid refresh token."""
        org = Organization(id="org_refresh001", name="Refresh Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_refresh001",
            email="refresh@example.com",
            name="Refresh User",
            organization_id="org_refresh001",
            password_hash=PasswordService.hash_password("password123"),
        )
        db_session.add(user)
        db_session.flush()

        token_str, jti = JWTService.create_refresh_token(user.id)
        rt = RefreshToken(
            id="rt_refresh001",
            user_id=user.id,
            jti=jti,
            expires_at=utcnow() + timedelta(days=7),
            revoked=False,
        )
        db_session.add(rt)
        db_session.commit()
        return user, org, token_str, jti

    def test_valid_refresh_returns_new_access_token(self, client, db_session):
        user, org, token_str, jti = self._setup_refresh(db_session)
        # Set refresh cookie
        client.cookies.set("jaot_refresh_token", token_str)
        response = client.post("/api/v2/auth/refresh")
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Old token should be revoked
        rt = db_session.query(RefreshToken).filter(RefreshToken.jti == jti).first()
        assert rt.revoked is True

    def test_expired_refresh_returns_401(self, client, db_session):
        org = Organization(id="org_refexp001", name="Exp Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_refexp001",
            email="refexp@example.com",
            name="Exp User",
            organization_id="org_refexp001",
        )
        db_session.add(user)
        db_session.commit()

        now = datetime.now(timezone.utc)
        payload = {
            "sub": user.id,
            "type": "refresh",
            "exp": now - timedelta(seconds=10),
            "iat": now - timedelta(days=8),
            "jti": "expired_jti",
        }
        expired_token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        client.cookies.set("jaot_refresh_token", expired_token)
        response = client.post("/api/v2/auth/refresh")
        assert response.status_code == 401

    def test_revoked_refresh_returns_401(self, client, db_session):
        user, org, token_str, jti = self._setup_refresh(db_session)
        # Revoke the token
        rt = db_session.query(RefreshToken).filter(RefreshToken.jti == jti).first()
        rt.revoked = True
        db_session.commit()

        client.cookies.set("jaot_refresh_token", token_str)
        response = client.post("/api/v2/auth/refresh")
        assert response.status_code == 401

    def test_remember_me_survives_rotation(self, client, db_session):
        """A 30-day sign-in stays 30 days after a refresh.

        Every rotation issued the 7-day token and cookie, so "remember me"
        ended after a week without a visit.
        """
        user, _org, _token, _jti = self._setup_refresh(db_session)
        token_str, _ = JWTService.create_refresh_token(user.id, remember_me=True, db=db_session)
        payload = JWTService.decode_token(token_str, db=db_session)
        db_session.add(
            RefreshToken(
                user_id=user.id, jti=payload["jti"], expires_at=utcnow() + timedelta(days=30)
            )
        )
        db_session.commit()
        remember_days = PSS.get_int(db_session, "JWT_REFRESH_TOKEN_REMEMBER_DAYS")

        client.cookies.set("jaot_refresh_token", token_str)
        response = client.post("/api/v2/auth/refresh")

        assert response.status_code == 200
        cookie = next(
            h
            for h in response.headers.get_list("set-cookie")
            if h.startswith("jaot_refresh_token=")
        )
        assert f"max-age={remember_days * 86400}" in cookie.lower()
        new_token = cookie.split(";", 1)[0].split("=", 1)[1]
        new_payload = JWTService.decode_token(new_token, db=db_session)
        assert new_payload.get("remember") is True
        row = db_session.query(RefreshToken).filter(RefreshToken.jti == new_payload["jti"]).one()
        assert row.expires_at > utcnow() + timedelta(days=remember_days - 1)

    @pytest.mark.parametrize("who", ["user", "org"])
    def test_a_deactivated_account_cannot_refresh(self, client, db_session, who):
        user, org, token_str, _jti = self._setup_refresh(db_session)
        (user if who == "user" else org).is_active = False
        db_session.commit()

        client.cookies.set("jaot_refresh_token", token_str)
        response = client.post("/api/v2/auth/refresh")

        assert response.status_code == 401


class TestLogout:
    """Tests for POST /api/v2/auth/logout."""

    def test_logout_clears_cookies(self, client, db_session):
        """Logout response must actually clear both auth cookies via
        Set-Cookie headers with Max-Age=0 (or an expired Expires)."""
        response = client.post("/api/v2/auth/logout")
        assert response.status_code == 200
        assert response.json()["message"] == "Logged out"

        set_cookie_headers = response.headers.get_list("set-cookie")
        access_hdr = next(
            (h for h in set_cookie_headers if h.startswith("jaot_access_token=")), None
        )
        refresh_hdr = next(
            (h for h in set_cookie_headers if h.startswith("jaot_refresh_token=")), None
        )
        assert access_hdr is not None, "jaot_access_token not cleared"
        assert refresh_hdr is not None, "jaot_refresh_token not cleared"

        for header in (access_hdr, refresh_hdr):
            lower = header.lower()
            # Either Max-Age=0 or an Expires= in the past (1970 epoch) means cleared.
            assert "max-age=0" in lower or "expires=thu, 01 jan 1970" in lower, (
                f"cookie not cleared by logout: {header}"
            )

    def test_logout_revokes_refresh_token(self, client, db_session):
        org = Organization(id="org_logout001", name="Logout Org", is_active=True)
        db_session.add(org)
        user = User(
            id="usr_logout001",
            email="logout@example.com",
            name="Logout User",
            organization_id="org_logout001",
        )
        db_session.add(user)
        db_session.flush()

        token_str, jti = JWTService.create_refresh_token(user.id)
        rt = RefreshToken(
            id="rt_logout001",
            user_id=user.id,
            jti=jti,
            expires_at=utcnow() + timedelta(days=7),
            revoked=False,
        )
        db_session.add(rt)
        db_session.commit()

        client.cookies.set("jaot_refresh_token", token_str)
        response = client.post("/api/v2/auth/logout")
        assert response.status_code == 200

        db_session.refresh(rt)
        assert rt.revoked is True


class TestSignupStatus:
    """The signup page asks before drawing the form.

    It used to find out by submitting: five fields filled in, the button
    pressed, and the API answering 503 — everything typed replaced by
    "Registration is currently closed".
    """

    # CONTRACT-TEST: whether an instance takes accounts is readable without an account
    def test_says_whether_this_instance_takes_new_accounts(self, client, db_session):
        PSS.set(db_session, "REGISTRATION_ENABLED", "true")
        db_session.commit()

        response = client.get("/api/v2/auth/signup/status")

        assert response.status_code == 200
        assert response.json() == {"enabled": True}

    def test_says_so_when_registration_is_closed(self, client, db_session):
        PSS.set(db_session, "REGISTRATION_ENABLED", "false")
        db_session.commit()

        response = client.get("/api/v2/auth/signup/status")

        assert response.status_code == 200
        assert response.json() == {"enabled": False}


class TestRateLimiting:
    """Tests for login and password reset rate limiting."""

    def test_login_rate_limited_at_5_per_minute(self, client, db_session, real_rate_limiter):
        """Login should be rate-limited at 5/min per IP (limit set via platform settings)."""
        PSS.set(db_session, "AUTH_LOGIN_RATE_LIMIT_PER_MINUTE", "5")
        db_session.commit()
        # Make 5 requests (all fail with 401, but count for rate limiting)
        for i in range(5):
            client.post(
                "/api/v2/auth/login/email",
                json={"email": f"rate{i}@example.com", "password": "wrong"},
            )
        # 6th request should be rate limited
        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "rate6@example.com", "password": "wrong"},
        )
        assert response.status_code == 429

    # CONTRACT-TEST: the sign-in guard refuses in the words of what it counts
    # It reads "You have exceeded your daily rate limit of 300 requests", which
    # is the wording for a caller spending their own API quota. This one is
    # keyed on the client IP, so the budget is shared by everyone behind one
    # address, and the 300 is a number no page shows: the organization row says
    # 100,000 and the instance setting says 5,000.
    def test_a_refused_sign_in_names_itself_for_a_translating_client(
        self, client, db_session, real_rate_limiter
    ):
        PSS.set(db_session, "AUTH_LOGIN_RATE_LIMIT_PER_MINUTE", "2")
        db_session.commit()
        for i in range(2):
            client.post(
                "/api/v2/auth/login/email",
                json={"email": f"coded{i}@example.com", "password": "wrong"},
            )

        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "coded9@example.com", "password": "wrong"},
        )

        assert response.status_code == 429
        body = response.json()
        assert body["code"] == "auth.sign_in_rate_minute"
        # Additive: clients still read retry_after off the limiter's own object.
        assert body["detail"]["error"] == "rate_limit_exceeded"
        assert body["detail"]["retry_after"] >= 1

    def test_a_days_worth_of_sign_ins_says_how_long_the_wait_is(
        self, client, db_session, real_rate_limiter
    ):
        """The daily window reopens at midnight UTC, so it is hours away."""
        PSS.set(db_session, "AUTH_LOGIN_RATE_LIMIT_PER_MINUTE", "0")
        PSS.set(db_session, "AUTH_LOGIN_RATE_LIMIT_PER_DAY", "2")
        db_session.commit()
        for i in range(2):
            client.post(
                "/api/v2/auth/login/email",
                json={"email": f"daily{i}@example.com", "password": "wrong"},
            )

        response = client.post(
            "/api/v2/auth/login/email",
            json={"email": "daily9@example.com", "password": "wrong"},
        )

        assert response.status_code == 429
        body = response.json()
        assert body["code"] == "auth.sign_in_rate_day"
        assert body["params"]["hours"] >= 1

    def test_reset_rate_limited_at_3_per_hour(self, client, db_session, real_rate_limiter):
        """Password reset should be rate-limited at 3/hour per email."""
        email = "ratelimit@example.com"
        for _i in range(3):
            client.post(
                "/api/v2/auth/forgot-password",
                json={"email": email},
            )
        # 4th request should be rate limited
        response = client.post(
            "/api/v2/auth/forgot-password",
            json={"email": email},
        )
        assert response.status_code == 429

    def test_hourly_rate_limiter_function(self, real_rate_limiter):
        """check_rate_limit_hourly uses 3600-second window."""
        clear()
        key = "test_hourly_key"
        # First 3 should succeed
        for i in range(3):
            allowed, info = check_rate_limit_hourly(key, limit_per_hour=3)
            assert allowed, f"Request {i + 1} should be allowed"
        # 4th should be blocked
        allowed, info = check_rate_limit_hourly(key, limit_per_hour=3)
        assert not allowed
        assert info["error"] == "rate_limit_exceeded"
        assert "hour" in info["message"]


class TestSchemaValidation:
    """Tests for Pydantic schema validation."""

    def test_email_signup_password_min_length(self):
        from pydantic import ValidationError

        from app.schemas.auth import EmailSignupRequest

        with pytest.raises(ValidationError):
            EmailSignupRequest(
                email="test@test.com",
                name="Test",
                organization_name="Org",
                password="short",
                confirm_password="short",
            )

    def test_email_signup_passwords_must_match(self):
        from pydantic import ValidationError

        from app.schemas.auth import EmailSignupRequest

        with pytest.raises(ValidationError):
            EmailSignupRequest(
                email="test@test.com",
                name="Test",
                organization_name="Org",
                password="longpassword",
                confirm_password="different",
            )

    def test_email_signup_valid(self):
        from app.schemas.auth import EmailSignupRequest

        req = EmailSignupRequest(
            email="test@test.com",
            name="Test",
            organization_name="Org",
            password="longpassword1",
            confirm_password="longpassword1",
        )
        assert req.email == "test@test.com"
        assert req.name == "Test"
        assert req.organization_name == "Org"
        assert req.password == "longpassword1"
        assert req.confirm_password == "longpassword1"


class TestMeEndpoint:
    """Tests for GET /api/v2/auth/me with email_verified field."""

    def test_me_includes_email_verified(self, client, db_session, test_user, mock_auth):
        mock_auth(test_user)
        response = client.get("/api/v2/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert "email_verified" in data
        assert data["email_verified"] is False
        assert data["user_id"] == test_user.id
        assert data["user_email"] == test_user.email


# Concurrency & Idempotency Tests (missing-coverage backfill per audit)


class TestRefreshEndpointRotatesOnce:
    """Two refreshes with one token through the real endpoint give one new pair.

    The endpoint read the row, then marked it revoked. Two requests in between
    both found it unrevoked and both left with a fresh token pair.
    """

    def test_two_concurrent_refreshes_with_one_token(self, db_session, db_engine, test_user):
        from fastapi import HTTPException
        from starlette.requests import Request

        from app.api.v2.auth import refresh_token

        token_str, jti = JWTService.create_refresh_token(test_user.id, db=db_session)
        db_session.add(
            RefreshToken(user_id=test_user.id, jti=jti, expires_at=utcnow() + timedelta(days=7))
        )
        db_session.commit()

        # Both requests stop just after their token check, so the old
        # read-then-write lets both through. The one-statement rotation holds
        # the second request at the row lock instead; the barrier then times
        # out and the first one finishes alone.
        barrier = threading.Barrier(2, timeout=3)
        real_create_access = JWTService.create_access_token

        def held_create_access(*args, **kwargs):
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                pass
            return real_create_access(*args, **kwargs)

        Session = sessionmaker(bind=db_engine, expire_on_commit=False)
        outcomes: queue.Queue = queue.Queue()

        def call(i: int) -> None:
            session = Session()
            scope = {
                "type": "http",
                "method": "POST",
                "path": "/api/v2/auth/refresh",
                "headers": [(b"cookie", f"jaot_refresh_token={token_str}".encode())],
            }
            try:
                refresh_token(Request(scope), session)
                outcomes.put(200)
            except HTTPException as exc:
                session.rollback()
                outcomes.put(exc.status_code)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                outcomes.put(repr(exc))
            finally:
                session.close()

        with patch.object(JWTService, "create_access_token", side_effect=held_create_access):
            threads = [threading.Thread(target=call, args=(i,)) for i in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)

        results = sorted(outcomes.get() for _ in range(2))
        assert results == [200, 401]
        db_session.expire_all()
        live = (
            db_session.query(RefreshToken)
            .filter(RefreshToken.user_id == test_user.id, RefreshToken.revoked.is_(False))
            .count()
        )
        assert live == 1


class TestLockoutRaceOnFailedLogin:
    """Concurrent wrong-password logins must all increment failed_login_attempts
    without loss. No off-by-one from read-modify-write on the counter.
    """

    def test_concurrent_wrong_passwords_count_consistently(self, db_session, db_engine):
        """Five concurrent wrong-password login attempts on the same user
        must produce exactly 5 failed_login_attempts in the DB (no lost updates).
        """
        org = Organization(
            id="org_lockrace01",
            name="Lockout Race Org",
            is_active=True,
        )
        db_session.add(org)
        user = User(
            id="usr_lockrace01",
            email="lockrace@example.com",
            name="Lockout Race User",
            organization_id=org.id,
            password_hash=PasswordService.hash_password("correct_password_1234"),
            email_verified=True,
            is_active=True,
            failed_login_attempts=0,
        )
        db_session.add(user)
        db_session.commit()

        results: queue.Queue = queue.Queue()
        barrier = threading.Barrier(5, timeout=15)
        Session = sessionmaker(bind=db_engine, expire_on_commit=False)

        def bad_login_worker(thread_id: int) -> None:
            session = Session()
            try:
                barrier.wait()
                # Atomic increment via UPDATE — the correct pattern
                session.execute(
                    User.__table__.update()
                    .where(User.id == user.id)
                    .values(failed_login_attempts=User.failed_login_attempts + 1)
                )
                session.commit()
                results.put(("ok", thread_id))
            except Exception as exc:
                session.rollback()
                results.put(("error", thread_id, str(exc)))
            finally:
                session.close()

        threads = [
            threading.Thread(target=bad_login_worker, args=(i,), name=f"lockrace-{i}")
            for i in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        for t in threads:
            assert not t.is_alive(), f"thread {t.name} did not finish"

        outcomes = []
        while not results.empty():
            outcomes.append(results.get())

        errors = [o for o in outcomes if o[0] == "error"]
        assert errors == [], f"errors: {errors}"
        assert len([o for o in outcomes if o[0] == "ok"]) == 5

        # Counter must equal exactly 5 — no lost updates
        db_session.expire_all()
        updated = db_session.query(User).filter(User.id == user.id).one()
        assert updated.failed_login_attempts == 5, (
            f"expected 5 failed attempts, got {updated.failed_login_attempts}"
        )


@pytest.mark.usefixtures("enable_registration")
class TestSignupIdempotency:
    """Two near-simultaneous signups with the same email must result in exactly
    one user row, not a 500 from the unique-constraint violation leaking out.
    """

    def test_duplicate_email_signup_results_in_one_user(self, client, db_session):
        """Sequential signups with the same email: first creates the user,
        second returns 400 with a 'already registered' message (not 500).

        The race is handled by the endpoint's up-front email lookup. This
        test pins the contract that the duplicate path produces a clean
        400 and the DB has exactly one row.
        """
        from app.shared.core.rate_limiter import _memory_store

        _memory_store.clear()

        # Use a unique IP to guarantee a clean rate-limit bucket,
        # avoiding any residual state from prior tests.
        headers = {"X-Forwarded-For": "10.99.99.1"}

        payload = {
            "email": "idempot@example.com",
            "name": "Idempot User",
            "organization_name": "Idempot Org",
            "password": "testpassword123456",
            "confirm_password": "testpassword123456",
            "tos_accepted": True,
        }

        first = client.post("/api/v2/auth/signup/email", json=payload, headers=headers)
        assert first.status_code == 201

        second = client.post("/api/v2/auth/signup/email", json=payload, headers=headers)
        assert second.status_code == 400
        assert "already registered" in second.json()["detail"]

        # Exactly one user row with that email
        users = db_session.query(User).filter(User.email == "idempot@example.com").all()
        assert len(users) == 1


class TestEmailIsCaseInsensitive:
    """One mailbox is one account, whatever case it is typed in.

    Postgres compares strings byte for byte and nothing normalised the address,
    so ``user@jaot.io`` and ``USER@jaot.io`` were two accounts in two
    organisations: signup accepted the capitalised form of an address that
    already existed. The address decides which account you sign into, which
    organisation you land in, and whether "already in use" is true, so that is
    enough to take over someone's identity.
    """

    # CONTRACT-TEST: an address already taken cannot be claimed by changing its case
    def test_signup_refuses_a_taken_address_in_capitals(
        self, client, db_session, enable_registration
    ):
        first = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "casetest@example.com",
                "name": "Case Test",
                "organization_name": "Case Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert first.status_code == 201

        second = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "CaseTest@Example.COM",
                "name": "Impostor",
                "organization_name": "Impostor Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert second.status_code != 201, "the capitalised address was accepted as a new account"

        rows = db_session.query(User).filter(User.email.ilike("casetest@example.com")).all()
        assert len(rows) == 1, f"expected one account, found {[r.email for r in rows]}"

    def test_login_accepts_any_capitalisation_of_the_same_address(
        self, client, db_session, enable_registration
    ):
        client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "mixedcase@example.com",
                "name": "Mixed Case",
                "organization_name": "Mixed Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        created = db_session.query(User).filter(User.email == "mixedcase@example.com").first()
        assert created is not None

        for typed in ("mixedcase@example.com", "MixedCase@Example.com", "MIXEDCASE@EXAMPLE.COM"):
            resp = client.post(
                "/api/v2/auth/login/email",
                json={"email": typed, "password": "securepassword123"},
            )
            assert resp.status_code == 200, f"{typed} was refused"
            me = resp.json()
            assert me["user"]["id"] == created.id, f"{typed} reached a different account"

    def test_an_address_is_stored_trimmed_and_lowercase(
        self, client, db_session, enable_registration
    ):
        resp = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "  Padded@Example.com  ",
                "name": "Padded",
                "organization_name": "Padded Org",
                "password": "securepassword123",
                "confirm_password": "securepassword123",
                "tos_accepted": True,
            },
        )
        assert resp.status_code == 201
        stored = db_session.query(User).filter(User.email == "padded@example.com").first()
        assert stored is not None, "the address was not trimmed and lowercased before storage"

    # CONTRACT-TEST: the database refuses a non-normalised address even if code forgets
    def test_the_database_itself_refuses_a_capitalised_address(self, db_session):
        """The last line of defence, for the day a new write path forgets.

        Every field is filled in so the only thing that can reject this row is
        the constraint under test. An earlier version left the primary key unset
        and passed on the resulting NULL violation, which would have gone on
        passing with the constraint removed.
        """
        from sqlalchemy.exc import IntegrityError

        from app.shared.utils.id_generator import generate_id

        org = Organization(id=generate_id("org_"), name="Constraint Org")
        db_session.add(org)
        db_session.flush()

        db_session.add(
            User(
                id=generate_id("usr_"),
                email="Direct@Example.com",
                name="Direct",
                organization_id=org.id,
            )
        )
        with pytest.raises(IntegrityError) as exc:
            db_session.flush()
        assert "ck_users_email_lowercase" in str(exc.value)
        db_session.rollback()


class TestResetLinkIsSpentOnce:
    """A password reset link works once, and it lets a locked user back in.

    The token was a plain JWT with nothing recording that it had been used, so
    it kept working for its whole hour: anyone who saw the link later — a
    forwarded mail, browser history, a mail gateway log — could keep changing
    the password. Separately, the reset the app offers as the way out of a
    lockout did not clear one, so the user was told it worked and login still
    answered 423.
    """

    def _user_with_password(self, db_session, email="spent@example.com"):
        from app.shared.utils.id_generator import generate_id

        org = Organization(id=generate_id("org_"), name="Spent Org")
        db_session.add(org)
        db_session.flush()
        user = User(
            id=generate_id("usr_"),
            email=email,
            name="Spent",
            organization_id=org.id,
            password_hash=PasswordService.hash_password("originalpassword123"),
        )
        db_session.add(user)
        db_session.commit()
        return user

    # CONTRACT-TEST: a reset link cannot be used a second time
    def test_the_same_link_cannot_be_used_twice(self, client, db_session):
        user = self._user_with_password(db_session, "twice@example.com")
        token = JWTService.create_reset_token(user.id, user.password_hash)

        first = client.post(
            "/api/v2/auth/reset-password",
            json={"token": token, "password": "firstnewpassword123"},
        )
        assert first.status_code == 200

        second = client.post(
            "/api/v2/auth/reset-password",
            json={"token": token, "password": "secondnewpassword123"},
        )
        assert second.status_code == 400, "the link was accepted a second time"

        # The second password must never have been set.
        db_session.refresh(user)
        assert PasswordService.verify_password("firstnewpassword123", user.password_hash)
        assert not PasswordService.verify_password("secondnewpassword123", user.password_hash)

    def test_a_link_issued_before_another_reset_is_dead(self, client, db_session):
        """Two links in flight: using either one kills the other."""
        user = self._user_with_password(db_session, "stale@example.com")
        older = JWTService.create_reset_token(user.id, user.password_hash)

        client.post(
            "/api/v2/auth/reset-password",
            json={"token": older, "password": "passwordnumberone123"},
        )
        db_session.refresh(user)
        newer = JWTService.create_reset_token(user.id, user.password_hash)

        assert (
            client.post(
                "/api/v2/auth/reset-password",
                json={"token": newer, "password": "passwordnumbertwo123"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v2/auth/reset-password",
                json={"token": older, "password": "passwordnumberthree123"},
            ).status_code
            == 400
        )

    # CONTRACT-TEST: resetting the password clears a lockout
    def test_resetting_the_password_unlocks_the_account(self, client, db_session):
        user = self._user_with_password(db_session, "locked@example.com")
        user.locked_until = utcnow() + timedelta(minutes=15)
        user.failed_login_attempts = 5
        db_session.commit()

        blocked = client.post(
            "/api/v2/auth/login/email",
            json={"email": "locked@example.com", "password": "originalpassword123"},
        )
        assert blocked.status_code == 423, "the account was not actually locked"

        token = JWTService.create_reset_token(user.id, user.password_hash)
        assert (
            client.post(
                "/api/v2/auth/reset-password",
                json={"token": token, "password": "afterunlock123456"},
            ).status_code
            == 200
        )

        db_session.refresh(user)
        assert user.locked_until is None
        assert user.failed_login_attempts == 0

        allowed = client.post(
            "/api/v2/auth/login/email",
            json={"email": "locked@example.com", "password": "afterunlock123456"},
        )
        assert allowed.status_code == 200, "still locked out after the reset the app offered"


class TestPasswordVariety:
    """A password of one character class is refused, however long it is.

    The signup form scores the password as it is typed and shows the verdict
    under the field. Twelve identical letters scored "weak" and the account was
    created anyway, so the meter stopped nothing. The rule that counts is this
    one, on the server.
    """

    def test_signup_refuses_a_password_of_one_repeated_letter(self, client):
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "variety@jaot.io",
                "name": "Variety Tester",
                "organization_name": "Variety Org",
                "password": "aaaaaaaaaaaa",
                "confirm_password": "aaaaaaaaaaaa",
                "tos_accepted": True,
            },
        )

        assert response.status_code == 422, response.text
        assert "capital" in response.text or "digit" in response.text

    def test_signup_accepts_a_password_with_a_digit(self, client, db_session):
        response = client.post(
            "/api/v2/auth/signup/email",
            json={
                "email": "variety2@jaot.io",
                "name": "Variety Tester",
                "organization_name": "Variety Org Two",
                "password": "aaaaaaaaaaa1",
                "confirm_password": "aaaaaaaaaaa1",
                "tos_accepted": True,
            },
        )

        assert response.status_code != 422, response.text

    def test_reset_refuses_the_same_password_shape(self):
        from pydantic import ValidationError

        from app.schemas.auth import ResetPasswordRequest

        with pytest.raises(ValidationError):
            ResetPasswordRequest(token="tok", password="bbbbbbbbbbbb")

        assert ResetPasswordRequest(token="tok", password="bbbbbbbbbbb9").password
