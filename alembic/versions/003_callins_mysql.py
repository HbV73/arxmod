"""Create callins and callin_orders (MySQL), ORM-aligned with desktop9.

Revision ID: 003_callins_mysql
Revises: 002_visits_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "003_callins_mysql"
down_revision = "002_visits_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.callins.infrastructure.models import CallIn, CallInOrder

    CallIn.__table__.create(bind, checkfirst=True)
    CallInOrder.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.callins.infrastructure.models import CallIn, CallInOrder

    CallInOrder.__table__.drop(bind, checkfirst=True)
    CallIn.__table__.drop(bind, checkfirst=True)
