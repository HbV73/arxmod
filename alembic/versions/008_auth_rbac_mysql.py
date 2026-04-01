"""Create auth + RBAC tables for JWT-based security.

Revision ID: 008_auth_rbac_mysql
Revises: 007_customer_metrics_mysql
Create Date: 2026-03-30
"""

from __future__ import annotations

from alembic import op

revision = "008_auth_rbac_mysql"
down_revision = "007_customer_metrics_mysql"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from modules.auth.infrastructure.models import Permission, RefreshToken, Role, RolePermission, User, UserRole

    User.__table__.create(bind, checkfirst=True)
    Role.__table__.create(bind, checkfirst=True)
    Permission.__table__.create(bind, checkfirst=True)
    UserRole.__table__.create(bind, checkfirst=True)
    RolePermission.__table__.create(bind, checkfirst=True)
    RefreshToken.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from modules.auth.infrastructure.models import Permission, RefreshToken, Role, RolePermission, User, UserRole

    RefreshToken.__table__.drop(bind, checkfirst=True)
    RolePermission.__table__.drop(bind, checkfirst=True)
    UserRole.__table__.drop(bind, checkfirst=True)
    Permission.__table__.drop(bind, checkfirst=True)
    Role.__table__.drop(bind, checkfirst=True)
    User.__table__.drop(bind, checkfirst=True)
