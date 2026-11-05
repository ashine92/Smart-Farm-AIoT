"""
Notification Settings Database Model.
Stores user-level and farm-scoped multi-channel notification preferences across 6 core functional groups:
1. Alarm Notifications (levels, event triggers, cooldown, quiet hours)
2. Alarm Assignment (assignment lifecycle events, filters, RBAC)
3. General Notifications (in-app, email, sound theme, language, timezone, quiet hours, digest)
4. Usage Limit Notifications (AI tokens, request quota, cloud spending, storage thresholds)
5. Report Generated Notifications (generation lifecycle, download link)
6. Task Processing Failure Notifications (AI/RAG/Ingestion/Telemetry background tasks, retry vs final)
"""

import uuid
from typing import Any, Dict
from sqlalchemy import ForeignKey, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


def get_default_alarm_settings() -> Dict[str, Any]:
    return {
        "critical": {"in_app": True, "email": True, "web_push": True},
        "major": {"in_app": True, "email": True, "web_push": False},
        "minor": {"in_app": True, "email": False, "web_push": False},
        "warning": {"in_app": True, "email": False, "web_push": False},
        "events": {
            "created": True,
            "severity_changed": True,
            "acknowledged": True,
            "cleared": True,
        },
        "cooldown_minutes": 15,
        "quiet_hours_enabled": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "06:00",
    }


def get_default_alarm_assignment_settings() -> Dict[str, Any]:
    return {
        "events": {
            "assigned_to_me": True,
            "assigned_to_other": False,
            "reassigned": True,
            "unassigned": True,
            "acknowledged_by_assignee": True,
            "resolved": True,
            "overdue": True,
        },
        "channels": {
            "in_app": True,
            "email": True,
            "web_push": False,
        },
        "farm_filter": [],  # empty list = all accessible farms
        "device_type_filter": [],  # empty list = all device types
    }


def get_default_general_settings() -> Dict[str, Any]:
    return {
        "enabled": True,
        "in_app": True,
        "email": True,
        "sound_enabled": True,
        "sound_theme": "default",  # default, chime, subtle, none
        "language": "vi",  # vi, en
        "timezone": "Asia/Ho_Chi_Minh",
        "quiet_hours_enabled": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "06:00",
        "digest_frequency": "none",  # none, daily, weekly
    }


def get_default_usage_limit_settings() -> Dict[str, Any]:
    return {
        "ai_tokens": {"enabled": True, "thresholds": [70, 85, 95, 100]},
        "request_quota": {"enabled": True, "thresholds": [85, 100]},
        "cloud_spending": {"enabled": True, "thresholds": [80, 95, 100]},
        "telemetry_quota": {"enabled": True, "thresholds": [90, 100]},
        "channels": {
            "in_app": True,
            "email": True,
        },
        "reset_cycle": "monthly",
    }


def get_default_report_generated_settings() -> Dict[str, Any]:
    return {
        "events": {
            "queued": False,
            "processing": False,
            "generated_successfully": True,
            "failed": True,
            "ready_for_download": True,
        },
        "channels": {
            "in_app": True,
            "email": True,
        },
        "auto_download_link": True,
        "scope_to_requested_only": True,
    }


def get_default_task_failure_settings() -> Dict[str, Any]:
    return {
        "tasks": {
            "ai_inference": True,
            "rag_ingestion": True,
            "doc_parsing": True,
            "embeddings": True,
            "sync": True,
            "telemetry_background": True,
        },
        "alert_on_retry": False,
        "alert_on_final_failure": True,
        "channels": {
            "in_app": True,
            "email": True,
        },
        "sanitize_error_details": True,  # Disallow internal trace/credentials leak
    }


class UserNotificationSettings(BaseModel):
    """Stores user-specific multi-group notification preferences."""

    __tablename__ = "notification_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    # 1. Alarm Notifications (A1)
    alarm_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_alarm_settings,
        nullable=False,
    )

    # 2. Alarm Assignment (A2)
    alarm_assignment_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_alarm_assignment_settings,
        nullable=False,
    )

    # 3. General Notifications (A3)
    general_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_general_settings,
        nullable=False,
    )

    # 4. Usage Limit Notifications (A4)
    usage_limit_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_usage_limit_settings,
        nullable=False,
    )

    # 5. Report Generated Notifications (A5)
    report_generated_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_report_generated_settings,
        nullable=False,
    )

    # 6. Task Processing Failure Notifications (A6)
    task_failure_settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=get_default_task_failure_settings,
        nullable=False,
    )

    # ── Relationships ────────────────────────────────────────────────────
    user = relationship("User", backref="notification_settings", uselist=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": str(self.id),
            "user_id": str(self.user_id),
            "alarm": self.alarm_settings,
            "alarm_assignment": self.alarm_assignment_settings,
            "general": self.general_settings,
            "usage_limit": self.usage_limit_settings,
            "report_generated": self.report_generated_settings,
            "task_failure": self.task_failure_settings,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

