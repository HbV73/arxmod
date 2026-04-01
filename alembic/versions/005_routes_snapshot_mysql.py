"""Create routes_snapshot singleton for legacy KV ``routes`` JSON.

Revision ID: 005_routes_snapshot_mysql
Revises: 004_app_settings_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "005_routes_snapshot_mysql"
down_revision = "004_app_settings_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.routing.infrastructure.models import RoutesSnapshot

    RoutesSnapshot.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.routing.infrastructure.models import RoutesSnapshot

    RoutesSnapshot.__table__.drop(bind, checkfirst=True)
