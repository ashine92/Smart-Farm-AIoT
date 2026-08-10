"""add knowledge chunks and processing versions

Revision ID: 4f8b9e1c2d3a
Revises: 3307330a6751
Create Date: 2026-08-08 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '4f8b9e1c2d3a'
down_revision: Union[str, None] = '3307330a6751'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add processing version columns to knowledge_documents
    op.add_column('knowledge_documents', sa.Column('processing_version', sa.String(length=100), nullable=True))
    op.add_column('knowledge_documents', sa.Column('embedding_model', sa.String(length=100), nullable=True))
    op.add_column('knowledge_documents', sa.Column('chunker_version', sa.String(length=50), nullable=True))
    op.add_column('knowledge_documents', sa.Column('parser_version', sa.String(length=20), nullable=True))

    # 2. Create knowledge_chunks table
    op.create_table(
        'knowledge_chunks',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        sa.Column('chunk_type', sa.String(length=20), nullable=False),
        sa.Column('parent_chunk_id', sa.UUID(), nullable=True),
        sa.Column('qdrant_point_id', sa.String(length=64), nullable=False),
        sa.Column('heading', sa.String(length=255), nullable=True),
        sa.Column('section_path', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('text_preview', sa.String(length=300), nullable=False),
        sa.Column('content_hash', sa.String(length=64), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['knowledge_documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_chunk_id'], ['knowledge_chunks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_knowledge_chunks_document_id'), 'knowledge_chunks', ['document_id'], unique=False)
    op.create_index(op.f('ix_knowledge_chunks_parent_chunk_id'), 'knowledge_chunks', ['parent_chunk_id'], unique=False)
    op.create_index(op.f('ix_knowledge_chunks_qdrant_point_id'), 'knowledge_chunks', ['qdrant_point_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_knowledge_chunks_qdrant_point_id'), table_name='knowledge_chunks')
    op.drop_index(op.f('ix_knowledge_chunks_parent_chunk_id'), table_name='knowledge_chunks')
    op.drop_index(op.f('ix_knowledge_chunks_document_id'), table_name='knowledge_chunks')
    op.drop_table('knowledge_chunks')
    op.drop_column('knowledge_documents', 'parser_version')
    op.drop_column('knowledge_documents', 'chunker_version')
    op.drop_column('knowledge_documents', 'embedding_model')
    op.drop_column('knowledge_documents', 'processing_version')
