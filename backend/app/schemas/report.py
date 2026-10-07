from datetime import datetime
import uuid
from enum import Enum
from pydantic import BaseModel, Field, model_validator

class ReportType(str, Enum):
    FARM_OVERVIEW = "FARM_OVERVIEW"
    CULTIVATION_ACTIVITY = "CULTIVATION_ACTIVITY"

class ReportFormat(str, Enum):
    PDF = "PDF"
    CSV = "CSV"

class ReportRequest(BaseModel):
    farm_id: uuid.UUID
    report_type: ReportType
    from_date: datetime
    to_date: datetime
    format: ReportFormat

    @model_validator(mode='after')
    def check_dates(self):
        if self.from_date > self.to_date:
            raise ValueError("from_date must be before or equal to to_date")
        return self
