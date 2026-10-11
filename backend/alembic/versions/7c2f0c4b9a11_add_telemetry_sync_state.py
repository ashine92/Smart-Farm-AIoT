"""add ThingsBoard sync state to telemetry"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7c2f0c4b9a11"
down_revision: Union[str, None] = "ebc7193b2048"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "telemetry",
        sa.Column("is_synced_to_tb", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_telemetry_is_synced_to_tb", "telemetry", ["is_synced_to_tb"])


def downgrade() -> None:
    op.drop_index("ix_telemetry_is_synced_to_tb", table_name="telemetry")
    op.drop_column("telemetry", "is_synced_to_tb")