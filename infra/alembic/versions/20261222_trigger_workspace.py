"""A saved trigger takes the workspace of the model it fires.

A trigger carries a ``workspace_id`` of its own, and creating one stored whatever
the request said. A trigger for a model filed in a workspace could end up in
another one, or in none, where the whole organization could open it and read the
results. From this release a new trigger takes the workspace of its model.

This does the same for the ones already saved. Triggers of a model filed in no
workspace, and triggers of a builder document, keep what they have.

Not reversible: the workspace each trigger had before is overwritten, and the
down leg cannot tell which rows changed. The deploy takes a backup before
migrating, and the old values are only in that backup. Upgrading by hand, take
one first. Going back needs nothing else: the older version reads these rows, and
asks for a role in the workspace they now name.

Revision ID: 20261222_trigger_workspace
Revises: 20261218_encrypt_secrets
Create Date: 2026-12-22
"""

from alembic import op

revision = "20261222_trigger_workspace"
down_revision = "20261218_encrypt_secrets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE solve_triggers AS t SET workspace_id = p.workspace_id "
        "FROM model_projects AS p "
        "WHERE t.model_project_id = p.id "
        "AND p.workspace_id IS NOT NULL "
        "AND t.workspace_id IS DISTINCT FROM p.workspace_id"
    )


def downgrade() -> None:
    pass
