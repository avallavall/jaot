"""Let ``users`` rows be written without its two retired columns.

``display_name`` (TECH_DEBT D-37) and ``can_build_plugins`` leave the code in
this release, and the next one drops both columns. The drop waits because the
deploy migrates while the previous API image still serves, and that image
selects every mapped column on each authenticated request.

``display_name`` is nullable and needs nothing. ``can_build_plugins`` is NOT
NULL and only the ORM gave it a value, so once the code stops naming it every
INSERT would fail. A server default covers the time in between.

Additive and reversible: no row changes.

Revision ID: 20261216_retired_user_columns
Revises: 20261202_email_change_nonce
"""

import sqlalchemy as sa
from alembic import op

revision = "20261216_retired_user_columns"
down_revision = "20261202_email_change_nonce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("users", "can_build_plugins", server_default=sa.text("false"))


def downgrade() -> None:
    op.alter_column("users", "can_build_plugins", server_default=None)
