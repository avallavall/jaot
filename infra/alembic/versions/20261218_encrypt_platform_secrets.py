"""The way back from encrypted platform secrets (TECH_DEBT D-39).

From this revision on, the secrets in ``platform_settings`` are encrypted with a key
derived from the environment's ``JWT_SECRET``.

The upgrade changes nothing. The API encrypts what it finds when it starts
(``_protect_stored_secrets`` in ``app/main.py``), because the deploy migrates while
the previous containers still serve: those would have read the encrypted text and sent
it as the mail password. The API needs that step anyway, for a backup restored from
before this revision.

The downgrade decrypts, so that an older version can read them. Stop the API first:
one that restarts encrypts them again. The steps are in ``deploy/DISASTER-RECOVERY.md``.

Revision ID: 20261218_encrypt_secrets
Revises: 20261217_drop_user_columns
"""

import sqlalchemy as sa
from alembic import op

revision = "20261218_encrypt_secrets"
down_revision = "20261217_drop_user_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    from app.shared.utils.secret_encryption import SEALED_PREFIX, unseal

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM platform_settings WHERE starts_with(value, :prefix)"),
        {"prefix": SEALED_PREFIX},
    ).all()
    plain = {key: unseal(value) for key, value in rows}

    unreadable = sorted(key for key, value in plain.items() if value is None)
    if unreadable:
        raise RuntimeError(
            f"Cannot decrypt {', '.join(unreadable)} with this JWT_SECRET, and an older version "
            "would use the encrypted text as the value. Put back the JWT_SECRET they were saved "
            "with, or clear them in the admin panel, and downgrade again."
        )
    for key, value in plain.items():
        bind.execute(
            sa.text("UPDATE platform_settings SET value = :value WHERE key = :key"),
            {"key": key, "value": value},
        )
