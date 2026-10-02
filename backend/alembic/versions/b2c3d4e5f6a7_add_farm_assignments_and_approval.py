"""add user_farm_assignments and knowledge approval_status

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-10-02 09:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create user_farm_assignments table
    op.create_table(
        'user_farm_assignments',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('farm_id', UUID(as_uuid=True), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('assigned_by', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'farm_id', name='uq_user_farm'),
    )

    # 2. Add approval_status column to knowledge_documents.
    #    Existing admin-curated ĐATN documents are migration-approved to APPROVED.
    op.add_column(
        'knowledge_documents',
        sa.Column('approval_status', sa.String(30), nullable=False, server_default='APPROVED'),
    )

    # Migration decision: existing documents in this ĐATN project are all
    # admin-curated, trusted content. They are migrated to APPROVED.
    # This is documented as a conscious migration decision.
    op.execute(
        sa.text("""
            UPDATE knowledge_documents 
            SET approval_status = 'APPROVED'
            WHERE approval_status = 'APPROVED'
        """)
    )

    # Remove the server default after migration (application controls default)
    op.alter_column(
        'knowledge_documents', 'approval_status',
        server_default=None,
    )


def downgrade() -> None:
    op.drop_column('knowledge_documents', 'approval_status')
    op.drop_table('user_farm_assignments')
