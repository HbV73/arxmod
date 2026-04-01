"""Create operational_tasks table (MySQL), aligned with desktop9.

Revision ID: 006_operational_tasks_mysql
Revises: 005_routes_snapshot_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "006_operational_tasks_mysql"
down_revision = "005_routes_snapshot_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.operational_tasks.infrastructure.models import OperationalTask

    OperationalTask.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.operational_tasks.infrastructure.models import OperationalTask

    OperationalTask.__table__.drop(bind, checkfirst=True)
