"""Remember which email-change link is the latest one.

A signed-in user can ask to move the account to another address; a link goes to
the new address and the account switches when it is opened. Every link an
account asked for stayed good for its 24 hours: someone who mistyped the new
address and asked again left the first link working in a stranger's inbox, and
a change made and then undone brought an old link back to life.

``users.email_change_nonce`` holds a random value that the latest link carries.
Asking again writes a new one; using the link clears it.

Additive and reversible: one nullable column, no backfill. A link sent before
this migration carries no nonce and stops working; the feature had been live
for a day.

Revision ID: 20261202_email_change_nonce
Revises: 20261201_exec_solver_index
"""

import sqlalchemy as sa
from alembic import op

revision = "20261202_email_change_nonce"
down_revision = "20261201_exec_solver_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_change_nonce", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "email_change_nonce")
