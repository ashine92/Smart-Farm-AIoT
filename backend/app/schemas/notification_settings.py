"""
Pydantic Schemas for Multi-Group Notification Settings (A1-A6).
"""

from typing import Dict, List, Optional, Any
from uuid import UUID
from pydantic import BaseModel, Field


class AlarmLevelChannels(BaseModel):
    in_app: bool = True
    email: bool = False
    web_push: bool = False


class AlarmEvents(BaseModel):
    created: bool = True
    severity_changed: bool = True
    acknowledged: bool = True
    cleared: bool = True


class AlarmSettingsSchema(BaseModel):
    critical: AlarmLevelChannels = Field(default_factory=lambda: AlarmLevelChannels(in_app=True, email=True, web_push=True))
    major: AlarmLevelChannels = Field(default_factory=lambda: AlarmLevelChannels(in_app=True, email=True, web_push=False))
    minor: AlarmLevelChannels = Field(default_factory=lambda: AlarmLevelChannels(in_app=True, email=False, web_push=False))
    warning: AlarmLevelChannels = Field(default_factory=lambda: AlarmLevelChannels(in_app=True, email=False, web_push=False))
    events: AlarmEvents = Field(default_factory=AlarmEvents)
    cooldown_minutes: int = Field(default=15, ge=1, le=1440)
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "06:00"


class AlarmAssignmentEvents(BaseModel):
    assigned_to_me: bool = True
    assigned_to_other: bool = False
    reassigned: bool = True
    unassigned: bool = True
    acknowledged_by_assignee: bool = True
    resolved: bool = True
    overdue: bool = True


class AlarmAssignmentChannels(BaseModel):
    in_app: bool = True
    email: bool = True
    web_push: bool = False


class AlarmAssignmentSettingsSchema(BaseModel):
    events: AlarmAssignmentEvents = Field(default_factory=AlarmAssignmentEvents)
    channels: AlarmAssignmentChannels = Field(default_factory=AlarmAssignmentChannels)
    farm_filter: List[str] = Field(default_factory=list)
    device_type_filter: List[str] = Field(default_factory=list)


class GeneralSettingsSchema(BaseModel):
    enabled: bool = True
    in_app: bool = True
    email: bool = True
    sound_enabled: bool = True
    sound_theme: str = "default"
    language: str = "vi"
    timezone: str = "Asia/Ho_Chi_Minh"
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "06:00"
    digest_frequency: str = "none"  # none, daily, weekly


class UsageResourceThreshold(BaseModel):
    enabled: bool = True
    thresholds: List[int] = Field(default_factory=lambda: [70, 85, 95, 100])


class UsageLimitChannels(BaseModel):
    in_app: bool = True
    email: bool = True


class UsageLimitSettingsSchema(BaseModel):
    ai_tokens: UsageResourceThreshold = Field(default_factory=lambda: UsageResourceThreshold(enabled=True, thresholds=[70, 85, 95, 100]))
    request_quota: UsageResourceThreshold = Field(default_factory=lambda: UsageResourceThreshold(enabled=True, thresholds=[85, 100]))
    cloud_spending: UsageResourceThreshold = Field(default_factory=lambda: UsageResourceThreshold(enabled=True, thresholds=[80, 95, 100]))
    telemetry_quota: UsageResourceThreshold = Field(default_factory=lambda: UsageResourceThreshold(enabled=True, thresholds=[90, 100]))
    channels: UsageLimitChannels = Field(default_factory=UsageLimitChannels)
    reset_cycle: str = "monthly"


class ReportGeneratedEvents(BaseModel):
    queued: bool = False
    processing: bool = False
    generated_successfully: bool = True
    failed: bool = True
    ready_for_download: bool = True


class ReportGeneratedChannels(BaseModel):
    in_app: bool = True
    email: bool = True


class ReportGeneratedSettingsSchema(BaseModel):
    events: ReportGeneratedEvents = Field(default_factory=ReportGeneratedEvents)
    channels: ReportGeneratedChannels = Field(default_factory=ReportGeneratedChannels)
    auto_download_link: bool = True
    scope_to_requested_only: bool = True


class TaskFailureTasks(BaseModel):
    ai_inference: bool = True
    rag_ingestion: bool = True
    doc_parsing: bool = True
    embeddings: bool = True
    sync: bool = True
    telemetry_background: bool = True


class TaskFailureChannels(BaseModel):
    in_app: bool = True
    email: bool = True


class TaskFailureSettingsSchema(BaseModel):
    tasks: TaskFailureTasks = Field(default_factory=TaskFailureTasks)
    alert_on_retry: bool = False
    alert_on_final_failure: bool = True
    channels: TaskFailureChannels = Field(default_factory=TaskFailureChannels)
    sanitize_error_details: bool = True


class NotificationSettingsResponse(BaseModel):
    id: Optional[str] = None
    user_id: str
    alarm: AlarmSettingsSchema
    alarm_assignment: AlarmAssignmentSettingsSchema
    general: GeneralSettingsSchema
    usage_limit: UsageLimitSettingsSchema
    report_generated: ReportGeneratedSettingsSchema
    task_failure: TaskFailureSettingsSchema
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class NotificationSettingsUpdate(BaseModel):
    alarm: Optional[AlarmSettingsSchema] = None
    alarm_assignment: Optional[AlarmAssignmentSettingsSchema] = None
    general: Optional[GeneralSettingsSchema] = None
    usage_limit: Optional[UsageLimitSettingsSchema] = None
    report_generated: Optional[ReportGeneratedSettingsSchema] = None
    task_failure: Optional[TaskFailureSettingsSchema] = None

