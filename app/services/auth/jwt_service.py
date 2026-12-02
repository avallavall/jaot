"""JWT token service for access/refresh/verification/reset tokens."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from sqlalchemy.orm import Session

from app.config import settings

logger = logging.getLogger(__name__)

#: How long an invitation link stays valid. The email says so in words, so the
#: two must change together (app/services/email_translations.py).
INVITE_TOKEN_DAYS = 7


class JWTService:
    """JWT access/refresh token creation and verification.

    All methods accept an optional ``db`` parameter.  When provided the
    runtime value stored in ``platform_settings`` is used (so admin changes
    take effect immediately).  When ``db`` is ``None`` the static config.py
    value is used -- this keeps backward compatibility for call sites that
    do not have a DB session (e.g. middleware token decode).
    """

    @staticmethod
    def _signing_params(db: Session | None = None) -> tuple[str, str]:
        """Return ``(secret, algorithm)`` for signing AND for verifying.

        Every token this service signs is later verified by the auth middleware,
        the WebSocket handshake and the maintenance check. All of them must
        resolve the key the same way. They did not: signing read ``JWT_SECRET``
        from ``platform_settings`` while the middleware verified with the
        environment value, so setting the secret in the admin panel made every
        cookie fail its signature check, including the one a fresh login
        returned.

        With *db*, the database values win when they are set (one query for
        both keys). Without *db*, the environment secret and ``HS256``.
        """
        secret, algorithm = settings.jwt_secret_key, "HS256"
        if db is not None:
            from app.services.platform_settings_service import PlatformSettingsService as PSS

            values = PSS.get_many(db, ["JWT_SECRET", "JWT_ALGORITHM"])
            secret = values.get("JWT_SECRET") or secret
            algorithm = values.get("JWT_ALGORITHM") or algorithm
        return secret, algorithm

    @staticmethod
    def _encode(payload: dict[str, Any], db: Session | None) -> str:
        secret, algorithm = JWTService._signing_params(db)
        return jwt.encode(payload, secret, algorithm=algorithm)

    @staticmethod
    def create_access_token(
        user_id: str,
        org_id: str,
        is_admin: bool = False,
        db: Session | None = None,
    ) -> str:
        """Create a short-lived access token.

        Args:
            user_id: User ID (``sub`` claim).
            org_id: Organization ID (``org`` claim).
            is_admin: Whether the user is an admin (``admin`` claim).
            db: Optional DB session for runtime settings.

        Returns:
            Encoded JWT string.
        """
        if db is not None:
            from app.services.platform_settings_service import (
                PlatformSettingsService as PSS,
            )

            expire_minutes = PSS.get_int(db, "JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
        else:
            expire_minutes = 30  # safe default when no db

        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "org": org_id,
            "admin": is_admin,
            "type": "access",
            "exp": now + timedelta(minutes=expire_minutes),
            "iat": now,
        }
        return JWTService._encode(payload, db)

    @staticmethod
    def create_refresh_token(
        user_id: str,
        remember_me: bool = False,
        db: Session | None = None,
    ) -> tuple[str, str]:
        """Create a long-lived refresh token.

        Args:
            user_id: User ID.
            remember_me: If True, token lives 30 days; otherwise 7 days.
            db: Optional DB session for runtime settings.

        Returns:
            Tuple of ``(token_string, jti)`` where ``jti`` is the unique
            token identifier stored in the database for revocation.
        """
        if db is not None:
            from app.services.platform_settings_service import (
                PlatformSettingsService as PSS,
            )

            remember_days = PSS.get_int(db, "JWT_REFRESH_TOKEN_REMEMBER_DAYS")
            expire_days = PSS.get_int(db, "JWT_REFRESH_TOKEN_EXPIRE_DAYS")
        else:
            remember_days = 30  # safe default when no db
            expire_days = 7

        now = datetime.now(timezone.utc)
        jti = secrets.token_hex(16)
        days = remember_days if remember_me else expire_days
        payload: dict[str, Any] = {
            "sub": user_id,
            "type": "refresh",
            "exp": now + timedelta(days=days),
            "iat": now,
            "jti": jti,
        }
        if remember_me:
            # Read back by /auth/refresh, so a rotated token keeps the lifetime
            # the user chose at sign-in.
            payload["remember"] = True
        return JWTService._encode(payload, db), jti

    @staticmethod
    def create_verification_token(
        user_id: str, db: Session | None = None, email: str | None = None
    ) -> str:
        """Create an email verification token (24 hours).

        Args:
            user_id: User ID.
            db: Optional DB session for runtime settings.
            email: The address the link is sent to. When given, the token
                carries its fingerprint and stops working once the account has
                another address.

        Returns:
            Encoded JWT string.
        """
        now = datetime.now(timezone.utc)
        payload: dict[str, Any] = {
            "sub": user_id,
            "type": "verify",
            "exp": now + timedelta(hours=24),
            "iat": now,
        }
        if email is not None:
            payload["ef"] = JWTService.email_fingerprint(email)
        return JWTService._encode(payload, db)

    @staticmethod
    def email_fingerprint(email: str | None) -> str:
        """A short, one-way marker of an email address.

        A token that carries it is good only while the account still has that
        address.
        """
        return hashlib.sha256((email or "").strip().lower().encode()).hexdigest()[:16]

    @staticmethod
    def create_email_change_token(
        user_id: str,
        new_email: str,
        current_email: str,
        password_hash: str | None,
        nonce: str,
        db: Session | None = None,
    ) -> str:
        """Create the token that confirms a new email address (24 hours).

        The link goes to the new address. The account switches to it only when
        someone opens the link. The token carries fingerprints of the current
        address and password, so it is spent once the switch happens, and it
        dies if the password changes first. It also carries the nonce stored on
        the account (``users.email_change_nonce``): a later request stores a new
        one, which ends this link.
        """
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "type": "email_change",
            "email": new_email,
            "ef": JWTService.email_fingerprint(current_email),
            "pwf": JWTService.password_fingerprint(password_hash),
            "n": nonce,
            "exp": now + timedelta(hours=24),
            "iat": now,
        }
        return JWTService._encode(payload, db)

    @staticmethod
    def create_invite_token(
        user_id: str, password_hash: str | None, email: str, db: Session | None = None
    ) -> str:
        """Create the set-password token of an invitation (7 days).

        An administrator creates the account, and this token lets its owner
        choose a password on the reset-password page. It is a reset token with
        a longer life: it carries the same password fingerprint, so it works
        once. It also carries the fingerprint of the address it was sent to, so
        it dies if an administrator corrects that address.
        """
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "type": "invite",
            "pwf": JWTService.password_fingerprint(password_hash),
            "ef": JWTService.email_fingerprint(email),
            "exp": now + timedelta(days=INVITE_TOKEN_DAYS),
            "iat": now,
        }
        return JWTService._encode(payload, db)

    @staticmethod
    def password_fingerprint(password_hash: str | None) -> str:
        """A short, one-way marker of the password a reset token was issued for.

        Not a secret and not reversible: it is a truncated SHA-256 of an argon2
        hash that is itself salted. Its only job is to change when the password
        changes.
        """
        return hashlib.sha256((password_hash or "").encode()).hexdigest()[:16]

    @staticmethod
    def create_reset_token(
        user_id: str, password_hash: str | None, db: Session | None = None
    ) -> str:
        """Create a password reset token (1 hour), tied to the current password.

        ``password_hash`` is required rather than optional so a new call site
        cannot quietly mint a token that never expires on use. The token carries
        a fingerprint of the password it was issued against; resetting changes
        the password, so the fingerprint stops matching and the link is spent.
        That is what makes it single-use, with no extra table to keep and no row
        to clean up.

        Args:
            user_id: User ID.
            password_hash: The user's password hash right now, or None if they
                have never set one.
            db: Optional DB session for runtime settings.

        Returns:
            Encoded JWT string.
        """
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "type": "reset",
            "pwf": JWTService.password_fingerprint(password_hash),
            "exp": now + timedelta(hours=1),
            "iat": now,
        }
        return JWTService._encode(payload, db)

    @staticmethod
    def decode_token(token: str, db: Session | None = None) -> dict[str, Any]:
        """Decode and verify a JWT token.

        Args:
            token: Encoded JWT string.
            db: Optional DB session for runtime settings.

        Returns:
            Decoded payload dictionary.

        Raises:
            jwt.ExpiredSignatureError: If the token has expired.
            jwt.InvalidTokenError: If the token is invalid.
        """
        secret, algorithm = JWTService._signing_params(db)
        return jwt.decode(token, secret, algorithms=[algorithm])
