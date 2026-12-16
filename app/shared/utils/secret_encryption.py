"""Encryption of the credentials JAOT keeps in its own database.

One key for all of them: the platform's secrets (``platform_settings``) and the
Anthropic key an organization brings (``app/services/llm/byok.py``). It is derived
from the ``JWT_SECRET`` of the ENVIRONMENT, so a database dump does not carry what
opens it. Never from the ``JWT_SECRET`` an admin can type in the panel: that one is
stored in the same table.

The price is that a new ``JWT_SECRET`` leaves everything stored before unreadable.
What to do then is in ``deploy/DISASTER-RECOVERY.md``.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

#: Starts every sealed value, to tell it from one that is still in plain text.
SEALED_PREFIX = "enc:v1:"


def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.jwt_secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(plaintext: str) -> str:
    """Encrypt *plaintext* with the instance's key. Returns an opaque token."""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(token: str) -> str | None:
    """The plaintext of *token*, or None when this instance's key does not open it."""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def has_lasting_key() -> bool:
    """False when ``JWT_SECRET`` is unset and each process invents its own.

    Only a development instance runs that way. A value encrypted there is lost at
    the next restart, and no other process can read it before.
    """
    return bool(settings.JWT_SECRET)


def is_sealed(stored: str) -> bool:
    """True when *stored* was written by :func:`seal`."""
    return stored.startswith(SEALED_PREFIX)


def seal(plaintext: str) -> str:
    """Encrypt *plaintext* into a value that says it is encrypted."""
    return SEALED_PREFIX + encrypt(plaintext)


def unseal(stored: str) -> str | None:
    """The plaintext of a stored value, sealed or not. None when it cannot be read."""
    if not is_sealed(stored):
        return stored
    return decrypt(stored.removeprefix(SEALED_PREFIX))
