"""
Schemas for Farm Analytics endpoints.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, Field


class MetricStats(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    mean: Optional[float] = None
    std_dev: Optional[float] = None
    sample_count: int = 0
    missing_count: int = 0
    valid_count: int = 0
    unit: str = ""
    status: str = "INSUFFICIENT_DATA"  # OPTIMAL, WARNING, CRITICAL, INSUFFICIENT_DATA
    status_label: str = "Chưa đủ dữ liệu"


class CorrelationItem(BaseModel):
    metric_x: str
    label_x: str
    metric_y: str
    label_y: str
    pearson_r: Optional[float] = None
    sample_count: int = 0
    interpretation: str
    valid: bool = False


class IrrigationEventItem(BaseModel):
    id: str
    start_time: str
    end_time: str
    duration_minutes: float
    moisture_before: Optional[float] = None
    moisture_after: Optional[float] = None
    moisture_change: Optional[float] = None
    estimated_volume_liters: Optional[float] = None
    is_ongoing: bool = False


class AnomalyItem(BaseModel):
    id: str
    timestamp: str
    iso_timestamp: str
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    anomaly_type: str  # THRESHOLD_VIOLATION, SUDDEN_CHANGE, SENSOR_STALE, NON_PHYSICAL, PUMP_MOISTURE_MISMATCH, TELEMETRY_GAP
    type_label: str
    severity: str  # WARNING, CRITICAL, INFO
    metric: str
    observed_value: Optional[float] = None
    unit: str = ""
    threshold_description: str
    message: str
    acknowledged: bool = False


class AnalyticsOverviewResponse(BaseModel):
    farm_id: Optional[str] = None
    farm_name: Optional[str] = None
    time_range: Dict[str, str]
    total_data_points: int = 0
    metrics: Dict[str, MetricStats]
    pump_summary: Dict[str, Any]
    anomaly_count: int = 0
    fao56_summary: Optional[Dict[str, Any]] = None
    data_quality_pct: float = 0.0


class AnalyticsDetailResponse(BaseModel):
    farm_id: Optional[str] = None
    time_range: Dict[str, str]
    items: List[Dict[str, Any]]
    metrics_stats: Dict[str, MetricStats]
    correlations: List[CorrelationItem]
    irrigation_events: List[IrrigationEventItem]
    anomalies: List[AnomalyItem]
    summary_notes: List[str]


class AIInsightRequest(BaseModel):
    farm_id: Optional[UUID] = None
    from_: Optional[datetime] = Field(None, alias="from")
    to_: Optional[datetime] = Field(None, alias="to")
    notes: Optional[str] = None


class AIInsightResponse(BaseModel):
    farm_id: Optional[str] = None
    generated_at: str
    time_range: Dict[str, str]
    environment_summary: str
    notable_trends: List[str]
    anomalies_detected: List[str]
    irrigation_evaluation: str
    action_recommendations: List[str]
    evidence_and_data_sources: List[str]
    limitations_and_missing_data: List[str]
