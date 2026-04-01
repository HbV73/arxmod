"""Create app_settings singleton table for legacy KV ``settings`` JSON.

Revision ID: 004_app_settings_mysql
Revises: 003_callins_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "004_app_settings_mysql"
down_revision = "003_callins_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.settings.infrastructure.models import AppSettings

    AppSettings.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.settings.infrastructure.models import AppSettings

    AppSettings.__table__.drop(bind, checkfirst=True)
