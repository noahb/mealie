"""add recipe ingredient measurements

Revision ID: 2ea51437024a
Revises: a136609cde0f
Create Date: 2026-12-23 22:49:59.065050

"""

import sqlalchemy as sa
from alembic import op

import mealie.db.migration_types

# revision identifiers, used by Alembic.
revision = "2ea51437024a"
down_revision: str | None = "a136609cde0f"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "recipes_ingredients_amounts",
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("group_index", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Double(), nullable=False),
        sa.Column("unit_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.Column("update_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.CheckConstraint("quantity > 0"),
        sa.ForeignKeyConstraint(["ingredient_id"], ["recipes_ingredients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["ingredient_units.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ingredient_id", "group_index", "position"),
    )
    op.create_index("ix_recipes_ingredients_amounts_created_at", "recipes_ingredients_amounts", ["created_at"])
    op.create_index("ix_recipes_ingredients_amounts_unit_id", "recipes_ingredients_amounts", ["unit_id"])


def downgrade() -> None:
    op.drop_table("recipes_ingredients_amounts")
