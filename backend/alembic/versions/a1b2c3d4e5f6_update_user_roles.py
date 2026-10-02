"""update user roles to business roles

Revision ID: a1b2c3d4e5f6
Revises: 6b9c8d1d87f5
Create Date: 2026-10-01 23:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '6b9c8d1d87f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Widen the role column from VARCHAR(20) to VARCHAR(30) to
    #    accommodate AGRICULTURAL_EXPERT (21 chars).
    op.alter_column(
        'users', 'role',
        existing_type=sa.String(20),
        type_=sa.String(30),
        existing_nullable=False,
    )

    # 2. Migrate existing role values to new business roles.
    #    Mapping:
    #      admin    → ADMIN           (confirmed 1:1)
    #      manager  → FARM_MANAGER    (closest business role)
    #      operator → FARMER          (field workers → FARMER)
    #      viewer   → FARMER          (read-only users get base role)
    #    Any unknown/legacy value → FARMER (safe default)
    op.execute(
        sa.text("""
            UPDATE users SET role = CASE
                WHEN role = 'admin'    THEN 'ADMIN'
                WHEN role = 'manager'  THEN 'FARM_MANAGER'
                WHEN role = 'operator' THEN 'FARMER'
                WHEN role = 'viewer'   THEN 'FARMER'
                ELSE 'FARMER'
            END
            WHERE role NOT IN ('ADMIN', 'FARM_MANAGER', 'FARMER', 'AGRICULTURAL_EXPERT')
        """)
    )


def downgrade() -> None:
    # Reverse the role mapping
    op.execute(
        sa.text("""
            UPDATE users SET role = CASE
                WHEN role = 'ADMIN'                 THEN 'admin'
                WHEN role = 'FARM_MANAGER'          THEN 'manager'
                WHEN role = 'FARMER'                THEN 'operator'
                WHEN role = 'AGRICULTURAL_EXPERT'   THEN 'operator'
                ELSE 'operator'
            END
            WHERE role NOT IN ('admin', 'manager', 'operator', 'viewer')
        """)
    )

    op.alter_column(
        'users', 'role',
        existing_type=sa.String(30),
        type_=sa.String(20),
        existing_nullable=False,
    )
