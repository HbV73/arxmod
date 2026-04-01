"""Create customer_metrics table (MySQL), aligned with desktop9.

Revision ID: 007_customer_metrics_mysql
Revises: 006_operational_tasks_mysql
Create Date: 2026-03-29

"""

from __future__ import annotations

from alembic import op

revision = "007_customer_metrics_mysql"
down_revision = "006_operational_tasks_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.customer_metrics.infrastructure.models import CustomerMetric

    CustomerMetric.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.customer_metrics.infrastructure.models import CustomerMetric

    CustomerMetric.__table__.drop(bind, checkfirst=True)
