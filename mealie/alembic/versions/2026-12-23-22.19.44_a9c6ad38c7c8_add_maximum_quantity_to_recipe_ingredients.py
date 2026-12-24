"""add maximum quantity to recipe ingredients

Revision ID: a9c6ad38c7c8
Revises: 5809e04e5a0b
Create Date: 2026-12-23 22:19:44.005776

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a9c6ad38c7c8"
down_revision: str | None = "5809e04e5a0b"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    with op.batch_alter_table("recipes_ingredients", schema=None) as batch_op:
        batch_op.add_column(sa.Column("quantity_max", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("recipes_ingredients", schema=None) as batch_op:
        batch_op.drop_column("quantity_max")
