"""Drop ``users.display_name`` and ``users.can_build_plugins`` (TECH_DEBT D-37).

3.12.0 took both out of the code and left them in the table, because the deploy
migrates while the previous image serves and that image selected them on every
authenticated request. The image that serves now maps neither.

``display_name`` has been empty since ``20260925_one_user_name``. Nothing ever
read ``can_build_plugins``.

The down leg puts the columns back empty: it cannot restore who had the
permission. The deploy takes a backup before migrating.

Do not run this while 3.11 or older is serving.

Revision ID: 20261217_drop_user_columns
Revises: 20261216_retired_user_columns
"""

import sqlalchemy as sa
from alembic import op

revision = "20261217_drop_user_columns"
down_revision = "20261216_retired_user_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("users", "display_name")
    op.drop_column("users", "can_build_plugins")


def downgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "can_build_plugins", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.add_column("users", sa.Column("display_name", sa.String(100), nullable=True))
