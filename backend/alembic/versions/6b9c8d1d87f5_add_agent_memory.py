"""add agent memory

Revision ID: 6b9c8d1d87f5
Revises: 4f8b9e1c2d3a
Create Date: 2026-09-18 10:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '6b9c8d1d87f5'
down_revision: Union[str, None] = 'ebc7193b2048'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create agent_memories table
    op.create_table(
        'agent_memories',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('farm_id', sa.UUID(), nullable=True),
        sa.Column('memory_type', sa.String(length=30), nullable=False),
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('source_session_id', sa.UUID(), nullable=True),
        sa.Column('source_message_id', sa.UUID(), nullable=True),
        sa.Column('source_excerpt', sa.String(length=200), nullable=True),
        sa.Column('supersedes_id', sa.UUID(), nullable=True),
        sa.Column('superseded_by_id', sa.UUID(), nullable=True),
        sa.Column('is_multi_value', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('search_vector', postgresql.TSVECTOR(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['farm_id'], ['farms.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['source_message_id'], ['chat_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['source_session_id'], ['chat_sessions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['superseded_by_id'], ['agent_memories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['supersedes_id'], ['agent_memories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_agent_memories_farm_id'), 'agent_memories', ['farm_id'], unique=False)
    op.create_index(op.f('ix_agent_memories_memory_type'), 'agent_memories', ['memory_type'], unique=False)
    op.create_index(op.f('ix_agent_memories_status'), 'agent_memories', ['status'], unique=False)
    op.create_index(op.f('ix_agent_memories_subject'), 'agent_memories', ['subject'], unique=False)
    op.create_index(op.f('ix_agent_memories_user_id'), 'agent_memories', ['user_id'], unique=False)
    op.execute('CREATE INDEX ix_agent_memories_search ON agent_memories USING GIN(search_vector)')

    # 2. Add TSVECTOR trigger for agent_memories
    op.execute("""
        CREATE OR REPLACE FUNCTION agent_memories_search_vector_update() RETURNS trigger AS $$
        BEGIN
            NEW.search_vector := 
                setweight(to_tsvector('simple', coalesce(NEW.subject, '')), 'A') ||
                setweight(to_tsvector('simple', coalesce(NEW.content, '')), 'B');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_agent_memories_search_vector
            BEFORE INSERT OR UPDATE OF subject, content
            ON agent_memories
            FOR EACH ROW
            EXECUTE FUNCTION agent_memories_search_vector_update();
    """)

    # 3. Create session_summaries table
    op.create_table(
        'session_summaries',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('session_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('summary_text', sa.Text(), nullable=False),
        sa.Column('message_count', sa.Integer(), nullable=False),
        sa.Column('last_message_id', sa.UUID(), nullable=True),
        sa.Column('key_topics', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['last_message_id'], ['chat_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_session_summaries_session_id'), 'session_summaries', ['session_id'], unique=False)
    op.create_index(op.f('ix_session_summaries_user_id'), 'session_summaries', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_session_summaries_user_id'), table_name='session_summaries')
    op.drop_index(op.f('ix_session_summaries_session_id'), table_name='session_summaries')
    op.drop_table('session_summaries')

    op.execute('DROP TRIGGER IF EXISTS trg_agent_memories_search_vector ON agent_memories')
    op.execute('DROP FUNCTION IF EXISTS agent_memories_search_vector_update')

    op.execute('DROP INDEX IF EXISTS ix_agent_memories_search')
    op.drop_index(op.f('ix_agent_memories_user_id'), table_name='agent_memories')
    op.drop_index(op.f('ix_agent_memories_subject'), table_name='agent_memories')
    op.drop_index(op.f('ix_agent_memories_status'), table_name='agent_memories')
    op.drop_index(op.f('ix_agent_memories_memory_type'), table_name='agent_memories')
    op.drop_index(op.f('ix_agent_memories_farm_id'), table_name='agent_memories')
    op.drop_table('agent_memories')
