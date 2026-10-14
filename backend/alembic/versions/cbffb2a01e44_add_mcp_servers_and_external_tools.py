"""add_mcp_servers_and_external_tools

Revision ID: cbffb2a01e44
Revises: 4cdbbc954a32
Create Date: 2026-10-08 16:02:49.854728

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cbffb2a01e44'
down_revision: Union[str, None] = '4cdbbc954a32'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'mcp_servers',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('transport', sa.String(length=50), nullable=False), # e.g. 'stdio', 'sse', 'http'
        sa.Column('endpoint_url', sa.String(length=1000), nullable=True),
        sa.Column('command', sa.String(length=1000), nullable=True), # For stdio
        sa.Column('args', sa.JSON(), nullable=True), # For stdio
        sa.Column('env', sa.JSON(), nullable=True), # For stdio
        sa.Column('enabled', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('connection_status', sa.String(length=50), server_default='DISCONNECTED', nullable=False),
        sa.Column('last_connected_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_discovered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_mcp_servers_name'), 'mcp_servers', ['name'], unique=True)
    
    # Add source_type to mcp_tools
    op.add_column('mcp_tools', sa.Column('source_type', sa.String(length=50), server_default='INTERNAL', nullable=False))
    op.add_column('mcp_tools', sa.Column('remote_tool_name', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('mcp_tools', 'remote_tool_name')
    op.drop_column('mcp_tools', 'source_type')
    op.drop_index(op.f('ix_mcp_servers_name'), table_name='mcp_servers')
    op.drop_table('mcp_servers')
