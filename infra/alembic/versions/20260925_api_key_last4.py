"""Keep the last four characters of each new API key.

The API keys page showed every key as "ok_live_…", so nobody could tell two
keys apart or match a key in a config file to its row. The key itself is
stored only as a hash, so the last four characters are kept beside it when the
key is created. Keys made before this stay NULL and show the prefix alone.

Additive and reversible: the downgrade drops the column.

Revision ID: 20260925_api_key_last4
Revises: 20260925_trigger_solver_name
"""

import sqlalchemy as sa
from alembic import op

revision = "20260925_api_key_last4"
down_revision = "20260925_trigger_solver_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("api_keys", sa.Column("key_last4", sa.String(4), nullable=True))


def downgrade() -> None:
    op.drop_column("api_keys", "key_last4")
