"""tasks know who does them: the owner, Claude or nobody yet

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Old tasks are not decided: nobody."""
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("assignee", sa.String(length=20), nullable=True))
        batch_op.create_check_constraint(
            batch_op.f("ck_tasks_assignee"), "assignee IN ('owner', 'claude')"
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f("ck_tasks_assignee"), type_="check")
        batch_op.drop_column("assignee")
