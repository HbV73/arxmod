"""Portable record store. Fresh databases only."""

import sqlalchemy as sa

from alembic import op

revision = "0001_storage"
down_revision = None


def upgrade():
    op.create_table(
        "arxmod_records",
        sa.Column("record_key", sa.String(160), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_bin",
    )


def downgrade():
    op.drop_table("arxmod_records")
