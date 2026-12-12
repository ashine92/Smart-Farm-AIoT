"""Append-only audit and explicit traceability publication. No production backfill."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision='f9a0b1c2d3e4'
down_revision='e6f7a8b9c0d1'
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('governance_events',sa.Column('id',sa.UUID(),primary_key=True),
        sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('updated_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('entity_type',sa.String(40),nullable=False),sa.Column('entity_id',sa.String(100),nullable=False),
        sa.Column('action',sa.String(40),nullable=False),sa.Column('actor_id',sa.String(100),nullable=False),
        sa.Column('farm_id',sa.String(100)),sa.Column('payload',postgresql.JSONB(),nullable=False))
    for field in ('entity_type','entity_id','farm_id'):op.create_index('ix_governance_events_'+field,'governance_events',[field])
def downgrade():op.drop_table('governance_events')
