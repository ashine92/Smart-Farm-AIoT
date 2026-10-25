"""
Report schemas and request/response models.
Supports PDF, Excel (.xlsx), and CSV exports for R01, R02, and R03 standard templates.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
import uuid
from pydantic import BaseModel, Field, model_validator


class ReportType(str, Enum):
    # Standard WS-02 Templates
    ENVIRONMENTAL_ANALYTICS = "ENVIRONMENTAL_ANALYTICS"   # R01: Sensor stats, FAO-56 balance, alarms
    FARM_OPERATIONS = "FARM_OPERATIONS"                   # R02: Activities, labor, irrigation, events
    PRODUCT_TRACEABILITY = "PRODUCT_TRACEABILITY"         # R03: Plot, crop cycle, lot, packaging, QR
    
    # Backward compatibility mappings
    FARM_OVERVIEW = "FARM_OVERVIEW"                       # Aliased to Environmental / Farm Overview
    CULTIVATION_ACTIVITY = "CULTIVATION_ACTIVITY"         # Aliased to Farm Operations


class ReportFormat(str, Enum):
    PDF = "PDF"
    EXCEL = "EXCEL"
    XLSX = "XLSX"
    CSV = "CSV"


class ReportRequest(BaseModel):
    farm_id: uuid.UUID
    report_type: ReportType
    from_date: datetime
    to_date: datetime
    format: ReportFormat
    batch_id: Optional[uuid.UUID] = None
    zone_id: Optional[str] = None

    @model_validator(mode='after')
    def check_dates(self):
        if self.from_date > self.to_date:
            raise ValueError("from_date must be before or equal to to_date")
        return self
