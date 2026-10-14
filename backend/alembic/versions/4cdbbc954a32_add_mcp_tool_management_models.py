"""Add MCP Tool Management models

Revision ID: 4cdbbc954a32
Revises: 1a5b619d7802
Create Date: 2026-10-08 13:59:06.789365

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4cdbbc954a32'
down_revision: Union[str, None] = '1a5b619d7802'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    try:
        op.create_table(
            'mcp_tools',
            sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('display_name', sa.String(length=255), nullable=True),
            sa.Column('description', sa.Text(), nullable=False),
            sa.Column('input_schema', sa.JSON(), nullable=False),
            sa.Column('output_schema', sa.JSON(), nullable=True),
            sa.Column('enabled', sa.Boolean(), nullable=False),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.Column('server_id', sa.String(length=255), nullable=True),
            sa.Column('transport', sa.String(length=50), nullable=True),
            sa.Column('endpoint', sa.String(length=500), nullable=True),
            sa.Column('timeout', sa.Integer(), nullable=True),
            sa.Column('metadata_config', sa.JSON(), nullable=True),
            sa.Column('category', sa.String(length=100), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_mcp_tools_name'), 'mcp_tools', ['name'], unique=True)
    except Exception as e:
        print(f"Skipped mcp_tools: {e}")

    try:
        op.create_table(
            'tool_executions',
            sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
            sa.Column('execution_id', sa.String(length=255), nullable=False),
            sa.Column('tool_id', sa.UUID(), nullable=True),
            sa.Column('tool_name', sa.String(length=255), nullable=False),
            sa.Column('status', sa.String(length=50), nullable=False),
            sa.Column('started_at', sa.Float(), nullable=False),
            sa.Column('completed_at', sa.Float(), nullable=True),
            sa.Column('duration_ms', sa.BigInteger(), nullable=True),
            sa.Column('input_data', sa.JSON(), nullable=True),
            sa.Column('output_data', sa.JSON(), nullable=True),
            sa.Column('error_code', sa.String(length=100), nullable=True),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('farm_id', sa.String(length=36), nullable=True),
            sa.Column('conversation_id', sa.String(length=255), nullable=True),
            sa.Column('agent_run_id', sa.String(length=255), nullable=True),
            sa.Column('trace_id', sa.String(length=255), nullable=True),
            sa.Column('correlation_id', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.ForeignKeyConstraint(['tool_id'], ['mcp_tools.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_tool_executions_execution_id'), 'tool_executions', ['execution_id'], unique=True)
        op.create_index(op.f('ix_tool_executions_status'), 'tool_executions', ['status'], unique=False)
        op.create_index(op.f('ix_tool_executions_tool_name'), 'tool_executions', ['tool_name'], unique=False)
        op.create_index(op.f('ix_tool_executions_started_at'), 'tool_executions', ['started_at'], unique=False)
        op.create_index(op.f('ix_tool_executions_user_id'), 'tool_executions', ['user_id'], unique=False)
        op.create_index(op.f('ix_tool_executions_farm_id'), 'tool_executions', ['farm_id'], unique=False)
        op.create_index(op.f('ix_tool_executions_conversation_id'), 'tool_executions', ['conversation_id'], unique=False)
    except Exception as e:
        print(f"Skipped tool_executions: {e}")


def downgrade() -> None:
    op.drop_index(op.f('ix_tool_executions_conversation_id'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_farm_id'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_user_id'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_started_at'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_tool_name'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_status'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_execution_id'), table_name='tool_executions')
    op.drop_table('tool_executions')
    op.drop_index(op.f('ix_mcp_tools_name'), table_name='mcp_tools')
    op.drop_table('mcp_tools')
