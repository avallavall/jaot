"""Index the executions list filtered to one solver.

The executions list can now be filtered by solver ("the JAOS runs"). That query
is ``WHERE organization_id = ? AND solver_name = ? ORDER BY created_at DESC``.
With only the (organization_id, created_at) index, PostgreSQL walks every run of
the organization and drops the other solvers' runs, and the count reads them
all. This index answers the page and its count directly.

Additive and reversible: the downgrade drops the index. It is created
CONCURRENTLY inside an autocommit block, so it never takes a write lock on
``model_executions``.

Revision ID: 20261201_exec_solver_index
Revises: 20261129_drop_onboarding_emails
"""

from alembic import op

revision = "20261201_exec_solver_index"
down_revision = "20261129_drop_onboarding_emails"
branch_labels = None
depends_on = None

_INDEX = "ix_model_exec_org_solver_created"


def upgrade() -> None:
    # CONCURRENTLY cannot run inside a transaction block, hence autocommit.
    with op.get_context().autocommit_block():
        op.execute(
            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {_INDEX} "
            "ON model_executions (organization_id, solver_name, created_at)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {_INDEX}")
