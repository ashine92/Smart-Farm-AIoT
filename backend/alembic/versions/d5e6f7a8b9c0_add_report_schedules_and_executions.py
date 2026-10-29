"""add_report_schedules_and_executions

Revision ID: d5e6f7a8b9c0
Revises: cbffb2a01e44
Create Date: 2026-10-27 20:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5e6f7a8b9c0'
down_revision: Union[str, None] = 'cbffb2a01e44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create report_schedules table
    op.create_table(
        'report_schedules',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('report_code', sa.String(length=50), nullable=False),
        sa.Column('report_name', sa.String(length=255), nullable=False),
        sa.Column('farm_id', sa.UUID(), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('data_period', sa.String(length=50), server_default='PREVIOUS_WEEK', nullable=False),
        sa.Column('frequency', sa.String(length=50), server_default='WEEKLY', nullable=False),
        sa.Column('channels', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('recipient_ids', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('status', sa.String(length=50), server_default='ACTIVE', nullable=False),
        sa.Column('cron_expression', sa.String(length=100), nullable=True),
        sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_status', sa.String(length=50), nullable=True),
        sa.Column('created_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_report_schedules_report_code'), 'report_schedules', ['report_code'], unique=False)
    op.create_index(op.f('ix_report_schedules_farm_id'), 'report_schedules', ['farm_id'], unique=False)
    op.create_index(op.f('ix_report_schedules_status'), 'report_schedules', ['status'], unique=False)
    op.create_index(op.f('ix_report_schedules_next_run_at'), 'report_schedules', ['next_run_at'], unique=False)

    # 2. Create report_schedule_executions table
    op.create_table(
        'report_schedule_executions',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('schedule_id', sa.UUID(), sa.ForeignKey('report_schedules.id', ondelete='CASCADE'), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('data_period_start', sa.DateTime(timezone=True), nullable=True),
        sa.Column('data_period_end', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(length=50), server_default='SUCCESS', nullable=False),
        sa.Column('recipient_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('channels_delivered', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('metrics_summary_json', sa.JSON(), nullable=True),
        sa.Column('error_detail', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_report_schedule_executions_schedule_id'), 'report_schedule_executions', ['schedule_id'], unique=False)
    op.create_index(op.f('ix_report_schedule_executions_executed_at'), 'report_schedule_executions', ['executed_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_report_schedule_executions_executed_at'), table_name='report_schedule_executions')
    op.drop_index(op.f('ix_report_schedule_executions_schedule_id'), table_name='report_schedule_executions')
    op.drop_table('report_schedule_executions')

    op.drop_index(op.f('ix_report_schedules_next_run_at'), table_name='report_schedules')
    op.drop_index(op.f('ix_report_schedules_status'), table_name='report_schedules')
    op.drop_index(op.f('ix_report_schedules_farm_id'), table_name='report_schedules')
    op.drop_index(op.f('ix_report_schedules_report_code'), table_name='report_schedules')
    op.drop_table('report_schedules')
