"""Add is_active to knowledge_documents

Revision ID: 1a5b619d7802
Revises: b2c3d4e5f6a7
Create Date: 2026-10-03 13:19:29.455580

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1a5b619d7802'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('knowledge_documents', sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False))

def downgrade() -> None:
    op.drop_column('knowledge_documents', 'is_active')
