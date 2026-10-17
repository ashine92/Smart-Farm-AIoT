"""
Standardized Tool Contract for Farm AI Agent.
Follows Phase 4 specifications:
{
    "status": "success | partial_success | invalid_input | missing_data | unavailable | timeout | unauthorized | execution_error",
    "data": { ... },
    "error": null,
    "metadata": {
        "source": "sensor_api | openweathermap | fao56_model | qdrant_rag",
        "timestamp": "ISO-8601",
        "quality": "validated | unverified | estimated"
    }
}
"""

from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

from app.mcp.core.types import MCPToolResult


class ToolStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    INVALID_INPUT = "invalid_input"
    MISSING_DATA = "missing_data"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    UNAUTHORIZED = "unauthorized"
    EXECUTION_ERROR = "execution_error"


class DataQuality(str, Enum):
    VALIDATED = "validated"
    UNVERIFIED = "unverified"
    ESTIMATED = "estimated"
    RAW = "raw"


class ToolMetadata(BaseModel):
    source: str = Field(..., description="Source system or algorithm providing data")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO-8601 generation timestamp"
    )
    quality: DataQuality = Field(
        default=DataQuality.VALIDATED,
        description="Data validation status"
    )
    trace_id: Optional[str] = Field(default=None, description="Execution trace identifier")
    notes: Optional[str] = Field(default=None, description="Agronomic or technical caveat")


class StandardizedToolResult(BaseModel):
    """Universal contract for all agent tools."""
    status: ToolStatus
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    metadata: ToolMetadata

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata.model_dump(),
        }

    def to_mcp_result(self) -> MCPToolResult:
        """Convert to MCPToolResult for backward compatibility with Semantic Kernel/MCP."""
        is_error = self.status in (
            ToolStatus.INVALID_INPUT,
            ToolStatus.UNAVAILABLE,
            ToolStatus.TIMEOUT,
            ToolStatus.UNAUTHORIZED,
            ToolStatus.EXECUTION_ERROR,
        )
        payload = json.dumps(self.to_dict(), ensure_ascii=False, default=str)
        return MCPToolResult(
            content=[{"type": "text", "text": payload}],
            isError=is_error,
        )

    @classmethod
    def success(
        cls,
        data: Dict[str, Any],
        source: str,
        quality: DataQuality = DataQuality.VALIDATED,
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls(
            status=ToolStatus.SUCCESS,
            data=data,
            error=None,
            metadata=ToolMetadata(
                source=source,
                quality=quality,
                notes=notes,
                trace_id=trace_id,
            ),
        )

    @classmethod
    def error_result(
        cls,
        status: ToolStatus,
        error_message: str,
        source: str,
        partial_data: Optional[Dict[str, Any]] = None,
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls(
            status=status,
            data=partial_data or {},
            error=error_message,
            metadata=ToolMetadata(
                source=source,
                quality=DataQuality.UNVERIFIED,
                notes=notes,
                trace_id=trace_id,
            ),
        )

    @classmethod
    def missing_data(
        cls,
        message: str,
        source: str = "system",
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls.error_result(
            status=ToolStatus.MISSING_DATA,
            error_message=message,
            source=source,
            notes=notes,
            trace_id=trace_id,
        )

    @classmethod
    def timeout(
        cls,
        message: str,
        source: str = "system",
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls.error_result(
            status=ToolStatus.TIMEOUT,
            error_message=message,
            source=source,
            notes=notes,
            trace_id=trace_id,
        )

    @classmethod
    def unauthorized(
        cls,
        message: str,
        source: str = "system",
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls.error_result(
            status=ToolStatus.UNAUTHORIZED,
            error_message=message,
            source=source,
            notes=notes,
            trace_id=trace_id,
        )

    @classmethod
    def invalid_input(
        cls,
        message: str,
        source: str = "system",
        notes: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> "StandardizedToolResult":
        return cls.error_result(
            status=ToolStatus.INVALID_INPUT,
            error_message=message,
            source=source,
            notes=notes,
            trace_id=trace_id,
        )

