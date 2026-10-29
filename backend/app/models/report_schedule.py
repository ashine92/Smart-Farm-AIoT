"""
Report Schedule and Schedule Execution models for periodic report delivery.
Supports multi-channel automated dispatch (Email, In-App) on daily, weekly, monthly, quarterly schedules.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import String, Text, DateTime, Integer, ForeignKey, JSON, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class ReportSchedule(BaseModel):
    """Configuration for periodic automated report distribution."""

    __tablename__ = "report_schedules"

    report_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="e.g. TQ-01, SX-01, IO-02, TC-01",
    )
    report_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    data_period: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="PREVIOUS_WEEK",
        comment="YESTERDAY, PREVIOUS_WEEK, PREVIOUS_MONTH, PREVIOUS_QUARTER, CUSTOM",
    )
    frequency: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="WEEKLY",
        comment="DAILY, WEEKLY, MONTHLY, QUARTERLY",
    )
    channels: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
        comment="['IN_APP', 'EMAIL']",
    )
    recipient_ids: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
        comment="List of target user UUID strings",
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="ACTIVE",
        nullable=False,
        index=True,
        comment="ACTIVE, PAUSED, ERROR, DISABLED",
    )
    cron_expression: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Optional 5-field cron pattern if custom interval",
    )
    next_run_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    last_run_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    created_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm")
    created_by = relationship("User")
    executions: Mapped[List["ReportScheduleExecution"]] = relationship(
        "ReportScheduleExecution",
        back_populates="schedule",
        cascade="all, delete-orphan",
        order_by="desc(ReportScheduleExecution.executed_at)",
        lazy="selectin",
    )


class ReportScheduleExecution(BaseModel):
    """Historical execution run and delivery outcome log for report schedules."""

    __tablename__ = "report_schedule_executions"

    schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("report_schedules.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    data_period_start: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    data_period_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="SUCCESS",
        nullable=False,
        comment="SUCCESS, FAILED, PARTIAL",
    )
    recipient_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    channels_delivered: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    metrics_summary_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Snapshot of computed metrics for audit",
    )
    error_detail: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    schedule = relationship("ReportSchedule", back_populates="executions")
