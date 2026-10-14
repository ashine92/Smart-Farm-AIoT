"""add partitioned raw telemetry and long-lived aggregates"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "8d4e5f6a7b8c"
down_revision: Union[str, None] = "7c2f0c4b9a11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE telemetry_raw (
            id UUID NOT NULL,
            recorded_at TIMESTAMPTZ NOT NULL,
            device_id UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
            farm_id UUID NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
            temperature DOUBLE PRECISION,
            humidity DOUBLE PRECISION,
            soil_moisture DOUBLE PRECISION,
            ph DOUBLE PRECISION,
            ec DOUBLE PRECISION,
            npk_n DOUBLE PRECISION,
            npk_p DOUBLE PRECISION,
            npk_k DOUBLE PRECISION,
            light DOUBLE PRECISION,
            is_synced_to_tb BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, recorded_at)
        ) PARTITION BY RANGE (recorded_at)
        """
    )
    op.execute(
        """
        DO $$
        DECLARE
            partition_start date := date_trunc('month', current_date) - interval '12 months';
            partition_end date;
            partition_name text;
        BEGIN
            FOR month_offset IN 0..120 LOOP
                partition_end := (partition_start + interval '1 month')::date;
                partition_name := 'telemetry_raw_' || to_char(partition_start, 'YYYY_MM');
                EXECUTE format(
                    'CREATE TABLE IF NOT EXISTS %I PARTITION OF telemetry_raw FOR VALUES FROM (%L) TO (%L)',
                    partition_name, partition_start, partition_end
                );
                partition_start := partition_end;
            END LOOP;
        END $$;
        """
    )
    op.execute("CREATE TABLE telemetry_raw_default PARTITION OF telemetry_raw DEFAULT")
    op.create_index("ix_telemetry_raw_device_recorded", "telemetry_raw", ["device_id", "recorded_at"])
    op.create_index("ix_telemetry_raw_farm_recorded", "telemetry_raw", ["farm_id", "recorded_at"])
    op.create_table(
        "telemetry_agg",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("granularity", sa.String(length=10), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        *[
            sa.Column(f"{field}_{stat}", sa.Float(), nullable=True)
            for field in ("temperature", "humidity", "soil_moisture", "ph", "ec", "npk_n", "npk_p", "npk_k", "light")
            for stat in ("avg", "min", "max")
        ],
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_id", "granularity", "period_start", name="uq_telemetry_agg_period"),
    )
    op.create_index("ix_telemetry_agg_farm_period", "telemetry_agg", ["farm_id", "period_start"])


def downgrade() -> None:
    op.drop_index("ix_telemetry_agg_farm_period", table_name="telemetry_agg")
    op.drop_table("telemetry_agg")
    op.drop_index("ix_telemetry_raw_farm_recorded", table_name="telemetry_raw")
    op.drop_index("ix_telemetry_raw_device_recorded", table_name="telemetry_raw")
    op.execute("DROP TABLE telemetry_raw_default")
    op.execute("DROP TABLE telemetry_raw")