"""Create customers table (MySQL), ORM-aligned with desktop9 CustomerORM.

Revision ID: 001_customers_mysql
Revises:
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "001_customers_mysql"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.customers.infrastructure.models import Customer

    Customer.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.customers.infrastructure.models import Customer

    Customer.__table__.drop(bind, checkfirst=True)
