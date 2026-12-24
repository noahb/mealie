"""track shopping recipe contributions

Revision ID: 11f93e477c0e
Revises: 2ea51437024a
Create Date: 2026-12-24 12:37:00
"""

import sqlalchemy as sa
from alembic import op

revision = "11f93e477c0e"
down_revision: str | None = "2ea51437024a"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.add_column("shopping_list_item_recipe_reference", sa.Column("recipe_scale_start", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("shopping_list_item_recipe_reference", "recipe_scale_start")
