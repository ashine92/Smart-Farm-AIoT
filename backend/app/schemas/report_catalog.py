"""
Schemas for the 23-Report Catalog, Report Preview, and Periodic Report Scheduling.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from app.schemas.report import ReportFormat


class ReportDefinitionOut(BaseModel):
    code: str
    name: str
    category: str
    category_label: str
    description: str
    data_source: str
    filters: List[str]
    metrics: List[str]
    status: str  # AVAILABLE, DATA_PENDING
    dependency_note: Optional[str] = None
    required_role: str = "FARM_MANAGER"


class ReportGenerateIn(BaseModel):
    farm_id: uuid.UUID
    report_code: str
    from_date: Optional[datetime] = None
    to_date: Optional[datetime] = None
    zone_id: Optional[str] = None
    batch_id: Optional[uuid.UUID] = None


class ReportCatalogExportIn(ReportGenerateIn):
    format: ReportFormat


class ReportPreviewOut(BaseModel):
    report_code: str
    report_name: str
    category: str
    farm_id: uuid.UUID
    farm_name: str
    from_date: str
    to_date: str
    status: str  # AVAILABLE, DATA_PENDING
    dependency_note: Optional[str] = None
    summary_kpis: Dict[str, Any] = Field(default_factory=dict)
    chart_data: List[Dict[str, Any]] = Field(default_factory=list)
    table_headers: List[str] = Field(default_factory=list)
    table_rows: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: str


class ReportScheduleIn(BaseModel):
    report_code: str
    report_name: str
    farm_id: uuid.UUID
    data_period: str = Field(..., description="YESTERDAY, PREVIOUS_WEEK, PREVIOUS_MONTH, PREVIOUS_QUARTER")
    frequency: str = Field(..., description="DAILY, WEEKLY, MONTHLY, QUARTERLY")
    channels: List[str] = Field(..., description="['IN_APP', 'EMAIL']")
    recipient_ids: List[str] = Field(..., description="List of target user UUID strings")
    cron_expression: Optional[str] = None


class ReportScheduleUpdateIn(BaseModel):
    status: Optional[str] = None  # ACTIVE, PAUSED, DISABLED
    frequency: Optional[str] = None
    data_period: Optional[str] = None
    channels: Optional[List[str]] = None
    recipient_ids: Optional[List[str]] = None


class ReportScheduleExecutionOut(BaseModel):
    id: uuid.UUID
    schedule_id: uuid.UUID
    executed_at: datetime
    data_period_start: Optional[datetime] = None
    data_period_end: Optional[datetime] = None
    status: str
    recipient_count: int
    channels_delivered: List[str]
    metrics_summary_json: Optional[Dict[str, Any]] = None
    error_detail: Optional[str] = None

    class Config:
        from_attributes = True


class ReportScheduleOut(BaseModel):
    id: uuid.UUID
    report_code: str
    report_name: str
    farm_id: uuid.UUID
    data_period: str
    frequency: str
    channels: List[str]
    recipient_ids: List[str]
    status: str
    cron_expression: Optional[str] = None
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    created_at: datetime
    created_by_id: Optional[uuid.UUID] = None

    class Config:
        from_attributes = True
