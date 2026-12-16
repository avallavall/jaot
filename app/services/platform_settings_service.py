"""Platform settings service for runtime admin configuration.

Provides typed accessors for platform-wide settings stored in the
platform_settings table.

Fallback chain: DB row -> registry default_value -> MissingSettingError.

A secret is encrypted when it is written and decrypted when it is read, both here,
so nothing else in JAOT handles the encrypted text. Read ``PlatformSetting.value``
directly and a secret comes back as ``enc:v1:...``.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.platform_setting import PlatformSetting
from app.models.platform_setting_audit import PlatformSettingAudit
from app.services.settings_registry import (
    REGISTRY_BY_KEY,
    SettingType,
)
from app.shared.utils.secret_encryption import has_lasting_key, is_sealed, seal, unseal

logger = logging.getLogger(__name__)

_SENTINEL = object()


def _audit_value(definition: object, value: str | None) -> str | None:
    """What the audit trail keeps of a value: ``****`` for a secret, else the value.

    The trail is read back by ``GET /admin/settings/audit`` and printed on the
    Audit tab. It used to keep every rotated API key and password in plain text,
    next to a Values tab that masked the same keys.
    """
    if not value:
        return None
    return "****" if getattr(definition, "is_secret", False) else value


class MissingSettingError(RuntimeError):
    """A required platform setting is missing from the database."""

    def __init__(self, key: str) -> None:
        super().__init__(
            f"Platform setting '{key}' not found in database. "
            f"Run 'alembic upgrade head' to seed default values."
        )
        self.key = key


def _is_secret(key: str) -> bool:
    definition = REGISTRY_BY_KEY.get(key)
    return definition is not None and definition.is_secret


def _for_storage(key: str, value: str) -> str:
    """What the database row keeps of *value*: encrypted when it is a secret.

    An empty secret stays empty, which is how "not set" is told apart.
    """
    if value and _is_secret(key) and has_lasting_key():
        return seal(value)
    return value


def _is_unreadable(key: str, stored: str) -> bool:
    """True for a secret encrypted with a ``JWT_SECRET`` this instance does not have."""
    return _is_secret(key) and unseal(stored) is None


def _from_storage(key: str, stored: str) -> str:
    """The value a database row stands for. A secret that cannot be read is empty.

    A secret in plain text is read as it is: one that a restored backup brought
    back, before the next start encrypts it.
    """
    return (unseal(stored) or "") if _is_secret(key) else stored


def _secret_from_env(key: str) -> str:
    """The environment's value for a secret setting whose database row is empty.

    The Secrets tab shows "Configured (env)" for a key set in ``.env``, and the
    missing-key error tells the operator to put it there. Only ``JWT_SECRET``
    was ever read from it: an Anthropic key, an SMTP password or storage keys
    set in ``.env`` were reported configured and never used. A value in the
    database still wins.
    """
    return os.environ.get(key, "") if _is_secret(key) else ""


class PlatformSettingsService:
    """Service to read/write platform settings."""

    @classmethod
    def get(cls, db: Session, key: str) -> str:
        """Get a platform setting value.

        Fallback chain:
            1. DB row (normal case after seed migration)
            2. Registry ``default_value`` (safety net if seed is missing)
            3. Raise ``MissingSettingError``

        Args:
            db: Database session.
            key: Setting key.

        Returns:
            Setting value as string.

        Raises:
            MissingSettingError: If the key is not in the DB or registry.
        """
        setting = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
        if setting:
            return _from_storage(key, setting.value) or _secret_from_env(key)

        # Safety net: fall back to registry default_value
        definition = REGISTRY_BY_KEY.get(key)
        if definition is not None and definition.default_value is not None:
            logger.warning(
                "Setting '%s' not in DB — falling back to registry "
                "default. Run 'alembic upgrade head' to seed.",
                key,
            )
            return _secret_from_env(key) or definition.default_value

        raise MissingSettingError(key)

    @classmethod
    def get_many(cls, db: Session, keys: list[str]) -> dict[str, str]:
        """Batch-fetch multiple settings in a single DB query.

        Returns a dict of key -> value. Falls back to registry defaults
        for keys not found in the DB, same as get().
        """
        rows = db.query(PlatformSetting).filter(PlatformSetting.key.in_(keys)).all()
        result = {
            row.key: _from_storage(row.key, row.value) or _secret_from_env(row.key) for row in rows
        }

        # Fill missing keys from registry defaults
        for key in keys:
            if key not in result:
                definition = REGISTRY_BY_KEY.get(key)
                if definition is not None and definition.default_value is not None:
                    result[key] = _secret_from_env(key) or definition.default_value

        return result

    @classmethod
    def set(
        cls, db: Session, key: str, value: str, updated_by: str | None = None
    ) -> PlatformSetting:
        """Create or update a platform setting.

        Args:
            db: Database session.
            key: Setting key.
            value: Setting value.
            updated_by: User ID who made the change.

        Returns:
            The created or updated PlatformSetting. Its ``value`` is what the row
            keeps, so a secret is encrypted there.
        """
        setting = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
        stored = _for_storage(key, value)
        if setting:
            setting.value = stored
            setting.updated_by = updated_by
        else:
            setting = PlatformSetting(key=key, value=stored, updated_by=updated_by)
            db.add(setting)
        db.flush()
        return setting

    @classmethod
    def encrypt_plain_secrets(cls, db: Session) -> list[str]:
        """Encrypt the secrets whose row is still in plain text. Returns their keys.

        Runs at every start. It finds something on the first start of the version
        that encrypts, after a backup from before that version is restored, and
        after somebody writes a secret with SQL. The caller commits.

        Every API process runs it at once, and an admin can be saving a new value
        meanwhile, so a row is only rewritten while it still holds what was read.
        """
        if not has_lasting_key():
            return []
        encrypted = []
        for key, stored in cls._stored_secrets(db):
            if is_sealed(stored):
                continue
            rewritten = db.execute(
                update(PlatformSetting)
                .where(PlatformSetting.key == key, PlatformSetting.value == stored)
                # Not a change of the setting: the panel keeps saying when an admin
                # last touched it.
                .values(value=seal(stored), updated_at=PlatformSetting.updated_at)
                .returning(PlatformSetting.key)
                .execution_options(synchronize_session=False)
            ).all()
            if rewritten:
                encrypted.append(key)
        return encrypted

    @classmethod
    def unreadable_secrets(cls, db: Session) -> list[str]:
        """Keys of the secrets that were encrypted with another ``JWT_SECRET``.

        They count as empty until somebody types them again.
        """
        return [key for key, stored in cls._stored_secrets(db) if _is_unreadable(key, stored)]

    @staticmethod
    def _stored_secrets(db: Session) -> list[tuple[str, str]]:
        """``(key, row value)`` of every secret that is set, always in the same order.

        The order keeps two processes that rewrite them from locking each other.
        """
        secret_keys = [key for key in REGISTRY_BY_KEY if _is_secret(key)]
        rows = (
            db.query(PlatformSetting.key, PlatformSetting.value)
            .filter(PlatformSetting.key.in_(secret_keys), PlatformSetting.value != "")
            .order_by(PlatformSetting.key)
        )
        return [(key, value) for key, value in rows]

    @classmethod
    def get_int(
        cls,
        db: Session,
        key: str,
        default: object = _SENTINEL,
    ) -> int:
        """Get a platform setting as an integer.

        Args:
            db: Database session.
            key: Setting key.
            default: *Deprecated* — kept for backward compat during
                transition. Callers should stop passing this.

        Returns:
            Integer value.

        Raises:
            ValueError: If the stored value cannot be parsed as int.
        """
        val = cls.get(db, key)
        try:
            return int(val) if val else (default if default is not _SENTINEL else 0)
        except (ValueError, TypeError) as exc:
            if default is not _SENTINEL:
                return int(default)  # type: ignore[arg-type]
            raise ValueError(f"Setting '{key}' has non-integer value '{val}'") from exc

    @classmethod
    def get_float(
        cls,
        db: Session,
        key: str,
        default: object = _SENTINEL,
    ) -> float:
        """Get a platform setting as a float.

        Args:
            db: Database session.
            key: Setting key.
            default: *Deprecated* — kept for backward compat.

        Returns:
            Float value.

        Raises:
            ValueError: If the stored value cannot be parsed as float.
        """
        val = cls.get(db, key)
        try:
            return float(val) if val else (default if default is not _SENTINEL else 0.0)
        except (ValueError, TypeError) as exc:
            if default is not _SENTINEL:
                return float(default)  # type: ignore[arg-type]
            raise ValueError(f"Setting '{key}' has non-float value '{val}'") from exc

    @classmethod
    def get_bool(
        cls,
        db: Session,
        key: str,
        default: object = _SENTINEL,
    ) -> bool:
        """Get a platform setting as a boolean.

        Args:
            db: Database session.
            key: Setting key.
            default: *Deprecated* — kept for backward compat.

        Returns:
            Boolean value.
        """
        val = cls.get(db, key)
        if not val:
            return default if default is not _SENTINEL else False  # type: ignore[return-value]
        return val.lower() in ("true", "1", "yes")

    @classmethod
    def get_str(
        cls,
        db: Session,
        key: str,
        default: object = _SENTINEL,
    ) -> str:
        """Get a platform setting as a string.

        Args:
            db: Database session.
            key: Setting key.
            default: *Deprecated* — kept for backward compat.

        Returns:
            String value.
        """
        val = cls.get(db, key)
        return (
            val
            if val
            else (
                default if default is not _SENTINEL else ""  # type: ignore[return-value]
            )
        )

    #: Limit fields, without the ``instance_`` prefix the settings carry.
    INSTANCE_LIMIT_FIELDS = (
        "rate_limit_per_minute",
        "rate_limit_per_day",
        "max_solve_time_seconds",
        "max_variables",
        "max_daily_solves",
        "max_cron_schedules",
        "min_cron_interval_minutes",
        "allowed_features",
    )

    @classmethod
    def get_instance_limits(cls, db: Session) -> dict[str, Any]:
        """Get what this instance allows, as one profile for every organization.

        Replaces the per-plan lookup: the four tiers were a leftover of the paid
        plans ADR-008 removed, and a self-hosted instance has one set of limits.
        Since D-23 this is also where the two request limits come from — they were
        the last thing read from a per-organization column.

        Every numeric field is an int where **0 means unlimited**, and
        ``allowed_features`` is a decoded list. An unparseable value reads as 0
        (unlimited) rather than 0 (forbid everything) — callers guard for zero.

        Args:
            db: Database session.

        Returns:
            Dict keyed by :data:`INSTANCE_LIMIT_FIELDS`.
        """
        raw_values = cls.get_many(db, [f"instance_{field}" for field in cls.INSTANCE_LIMIT_FIELDS])

        result: dict[str, Any] = {}
        for field in cls.INSTANCE_LIMIT_FIELDS:
            raw = raw_values.get(f"instance_{field}", "")
            if field == "allowed_features":
                try:
                    result[field] = json.loads(raw) if raw else []
                except (ValueError, TypeError):
                    result[field] = []
            else:
                try:
                    result[field] = int(raw) if raw else 0
                except (ValueError, TypeError):
                    result[field] = 0
        return result

    @classmethod
    def validate_value(cls, key: str, value: str) -> tuple[bool, str | None]:
        """Validate a value against registry constraints.

        Args:
            key: Setting key.
            value: Value to validate.

        Returns:
            Tuple of (is_valid, error_message). error_message is None if valid.
        """
        definition = REGISTRY_BY_KEY.get(key)
        if definition is None:
            return False, f"Unknown setting key: {key}"

        if definition.is_readonly:
            return False, f"Setting '{key}' is read-only"

        stype = definition.setting_type

        if stype == SettingType.INT:
            try:
                num = int(value)
            except (ValueError, TypeError):
                return False, f"Expected integer for '{key}', got '{value}'"
            if definition.min_value is not None and num < definition.min_value:
                return False, (
                    f"Value {num} is below minimum {int(definition.min_value)} for '{key}'"
                )
            if definition.max_value is not None and num > definition.max_value:
                return False, (
                    f"Value {num} exceeds maximum {int(definition.max_value)} for '{key}'"
                )

        elif stype == SettingType.FLOAT:
            try:
                num = float(value)
            except (ValueError, TypeError):
                return False, f"Expected number for '{key}', got '{value}'"
            if definition.min_value is not None and num < definition.min_value:
                return False, (f"Value {num} is below minimum {definition.min_value} for '{key}'")
            if definition.max_value is not None and num > definition.max_value:
                return False, (f"Value {num} exceeds maximum {definition.max_value} for '{key}'")

        elif stype == SettingType.BOOL:
            if value.lower() not in ("true", "false", "1", "0"):
                return False, (f"Expected boolean for '{key}', got '{value}'")

        elif stype == SettingType.JSON:
            try:
                json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return False, f"Expected valid JSON for '{key}', got '{value}'"

        # STRING type: no validation needed beyond presence

        return True, None

    @classmethod
    def bulk_set(
        cls,
        db: Session,
        updates: dict[str, str],
        changed_by: str,
    ) -> list[PlatformSettingAudit]:
        """Update multiple settings with audit logging.

        Skips readonly keys and unchanged values. Flushes but does NOT commit
        (caller-commits pattern).

        Args:
            db: Database session.
            updates: Key-value pairs to update.
            changed_by: Admin user email/ID.

        Returns:
            List of audit records created.
        """
        audits: list[PlatformSettingAudit] = []
        unreadable = set(cls.unreadable_secrets(db))

        for key, new_value in updates.items():
            definition = REGISTRY_BY_KEY.get(key)
            if not definition or definition.is_readonly:
                continue

            old_value = cls.get(db, key)
            # One that cannot be read looks empty (or like the environment's value).
            # Skipping it would leave the broken row there after an admin fixed it.
            if str(old_value) == str(new_value) and key not in unreadable:
                continue  # No change

            cls.set(db, key, new_value, updated_by=changed_by)

            audit = PlatformSettingAudit(
                setting_key=key,
                old_value=_audit_value(definition, old_value),
                new_value=_audit_value(definition, new_value) or new_value,
                changed_by=changed_by,
                category=definition.category.value if definition.category else None,
            )
            db.add(audit)
            audits.append(audit)

        db.flush()
        return audits

    @classmethod
    def reset_to_default(
        cls,
        db: Session,
        key: str,
        changed_by: str,
    ) -> PlatformSettingAudit | None:
        """Reset a setting to its registry default value.

        Writes the registry ``default_value`` back to the DB row (never
        deletes it), so the row always exists for future reads.

        Args:
            db: Database session.
            key: Setting key to reset.
            changed_by: Admin user email/ID.

        Returns:
            Audit record, or None if key not found or is readonly.
        """
        definition = REGISTRY_BY_KEY.get(key)
        if not definition or definition.is_readonly:
            return None

        default = definition.default_value or ""
        old_value = cls.get(db, key)

        # Write registry default back to DB
        cls.set(db, key, default, updated_by=changed_by)

        audit = PlatformSettingAudit(
            setting_key=key,
            old_value=_audit_value(definition, old_value),
            new_value=_audit_value(definition, default) or default,
            changed_by=changed_by,
            category=(definition.category.value if definition.category else None),
        )
        db.add(audit)
        db.flush()
        return audit

    @classmethod
    def get_all_values(cls, db: Session) -> dict[str, dict]:
        """Return all setting values with metadata.

        For secret keys, the value is masked as ``"****"`` if non-empty, and
        ``source`` says where it comes from: ``db``, ``env``, ``none``, or
        ``unreadable`` when the stored one was encrypted with another
        ``JWT_SECRET`` and has to be typed again.

        Returns:
            Dict of key -> {value, default_value, is_modified,
            last_changed_by, last_changed_at, source}.
        """
        result: dict[str, dict] = {}

        # Preload all DB rows
        db_rows: dict[str, PlatformSetting] = {
            row.key: row for row in db.query(PlatformSetting).all()
        }

        for definition in REGISTRY_BY_KEY.values():
            key = definition.key
            db_row = db_rows.get(key)
            registry_default = definition.default_value or ""

            if db_row:
                raw_value = db_row.value
                is_modified = raw_value != registry_default
                last_changed_by = db_row.updated_by
                last_changed_at = db_row.updated_at.isoformat() if db_row.updated_at else None
            else:
                raw_value = registry_default
                is_modified = False
                last_changed_by = None
                last_changed_at = None

            # Mask secrets and detect env var source
            if definition.is_secret:
                if _is_unreadable(key, raw_value):
                    source = "unreadable"
                elif raw_value:
                    source = "db"
                else:
                    source = "env" if os.environ.get(key) else "none"
                display_value = "****" if source in ("db", "env") else ""
            else:
                display_value = raw_value
                source = "db" if db_row else "default"

            result[key] = {
                "value": display_value,
                "default_value": registry_default,
                "is_modified": is_modified,
                "last_changed_by": last_changed_by,
                "last_changed_at": last_changed_at,
                "source": source,
            }

        return result
