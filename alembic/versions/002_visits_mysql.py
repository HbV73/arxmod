"""Create visits table (MySQL), ORM-aligned with desktop9 VisitORM.

Revision ID: 002_visits_mysql
Revises: 001_customers_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "002_visits_mysql"
down_revision = "001_customers_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.visits.infrastructure.models import Visit

    Visit.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.visits.infrastructure.models import Visit

    Visit.__table__.drop(bind, checkfirst=True)
