"""
Standardized Sensor Tool.
Retrieves and validates IoT sensor telemetry.
Enforces physical plausibility, unit validation, and calibration metadata.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.guardrails.sensor_guardrail import SensorGuardrail
from app.mcp.core.tool_registry import tool_registry
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class SensorTool:
    """Standardized tool for accessing and validating farm sensors."""

    @staticmethod
    async def get_latest_telemetry(
        farm_id: Optional[str] = None,
        hours: int = 1,
    ) -> StandardizedToolResult:
        """
        Query latest sensor snapshot with SensorGuardrail validation.
        """
        try:
            # Query via underlying tool_registry to maintain security context and database pooling
            raw_res = await tool_registry.execute(
                "database.query_sensors",
                {"farm_id": farm_id, "hours": hours},
                context={"farm_id": farm_id},
            )

            if raw_res.isError:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.UNAVAILABLE,
                    error_message=f"Không thể truy vấn cảm biến từ ThingsBoard/Postgres: {raw_res.content[0]['text']}",
                    source="thingsboard_telemetry_api",
                )

            import json
            text = raw_res.content[0]["text"] if raw_res.content else "{}"
            try:
                data = json.loads(text)
            except Exception:
                data = []

            records = data if isinstance(data, list) else []
            if not records:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message=f"Không có dữ liệu cảm biến nào được ghi nhận trong {hours} giờ qua.",
                    source="thingsboard_telemetry_api",
                    partial_data={"records_found": 0},
                )

            latest = records[0]

            # Run through Sensor Guardrail
            validation = SensorGuardrail.validate_reading(latest)

            if not validation["is_valid"]:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.INVALID_INPUT,
                    error_message=f"Dữ liệu cảm biến không hợp lệ: {'; '.join(validation['errors'])}",
                    source="thingsboard_telemetry_api",
                    partial_data={
                        "latest_reading": latest,
                        "validation_flags": validation["flags"],
                        "errors": validation["errors"],
                    },
                    notes="Dữ liệu cảm biến vi phạm kiểm tra tính hợp lệ và không thể sử dụng.",
                )

            quality = DataQuality.VALIDATED if validation["data_quality"] == "validated" else DataQuality.UNVERIFIED
            if "SOIL_MOISTURE_UNIT_UNVERIFIED" in validation["flags"] or "STALE_DATA" in validation["flags"]:
                quality = DataQuality.UNVERIFIED

            return StandardizedToolResult.success(
                data={
                    "latest_reading": latest,
                    "cleaned_values": validation["cleaned_values"],
                    "validation_flags": validation["flags"],
                    "warnings": validation["warnings"],
                    "sensor_count": len(validation["cleaned_values"]),
                    "soil_moisture_status": "UNIT_UNVERIFIED" if "SOIL_MOISTURE_UNIT_UNVERIFIED" in validation["flags"] else "CALIBRATED",
                },
                source="thingsboard_telemetry_api",
                quality=quality,
                notes="Độ ẩm đất mang tính chất tham khảo do chưa có đường cong chuẩn hóa đất thực địa." if "SOIL_MOISTURE_UNIT_UNVERIFIED" in validation["flags"] else None,
            )
        except Exception as e:
            logger.error(f"Sensor query failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi truy vấn dữ liệu cảm biến: {str(e)}",
                source="thingsboard_telemetry_api",
            )
