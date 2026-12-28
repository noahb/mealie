"""reconcile measurement preview databases

Revision ID: 28ee9eae1180
Revises: 11f93e477c0e
Create Date: 2026-12-24 12:42:00
"""

import sqlalchemy as sa
from alembic import op

revision = "28ee9eae1180"
down_revision: str | None = "11f93e477c0e"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    # Databases upgraded on the measurements branch already have 2ea51437024a
    # or 11f93e477c0e. Alembic skips their newly inserted ancestors on upgrade.
    table = "recipes_ingredients"
    columns = {col["name"] for col in sa.inspect(op.get_bind()).get_columns(table)}
    if "optional" not in columns:
        op.add_column(table, sa.Column("optional", sa.Boolean(), server_default=sa.false(), nullable=False))
    if "quantity_max" not in columns:
        op.add_column(table, sa.Column("quantity_max", sa.Float(), nullable=True))


def downgrade() -> None:
    # Both columns belong to earlier revisions in the combined history.
    pass
