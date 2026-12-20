"""
Unit Tests for Standardized Tools:
- StandardizedToolResult contracts
- FAO56Tool Penman-Monteith & Crop water balance
- SensorTool telemetry validation
- WeatherTool measured vs forecast
- RAGTool structured evidence
- IoTControlTool safety evaluation
"""

from datetime import date, timedelta
import pytest

from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus
from app.tools.fao56_tool import FAO56Tool
from app.tools.iot_control_tool import IoTControlTool
from app.tools.rag_tool import RAGTool
from app.tools.sensor_tool import SensorTool
from app.tools.weather_tool import WeatherTool


class TestToolBaseContract:
    """Test standardized contract format."""

    def test_success_contract_structure(self):
        res = StandardizedToolResult.success(
            data={"val": 42},
            source="test_source",
            quality=DataQuality.VALIDATED,
        )
        d = res.to_dict()
        assert d["status"] == "success"
        assert d["data"] == {"val": 42}
        assert d["error"] is None
        assert d["metadata"]["source"] == "test_source"
        assert d["metadata"]["quality"] == "validated"

    def test_error_contract_structure(self):
        res = StandardizedToolResult.error_result(
            status=ToolStatus.INVALID_INPUT,
            error_message="Invalid argument",
            source="test_source",
        )
        d = res.to_dict()
        assert d["status"] == "invalid_input"
        assert d["error"] == "Invalid argument"
        assert d["metadata"]["quality"] == "unverified"

    def test_mcp_result_conversion(self):
        res = StandardizedToolResult.success(
            data={"result": "ok"},
            source="mcp_test",
        )
        mcp_res = res.to_mcp_result()
        assert not mcp_res.isError
        assert len(mcp_res.content) == 1
        assert "result" in mcp_res.content[0]["text"]


class TestFAO56Tool:
    """Test standardized FAO-56 scientific computation."""

    def test_calculate_reference_eto_valid(self):
        res = FAO56Tool.calculate_reference_eto(
            latitude_deg=10.82,
            doy=100,
            t_max_c=34.0,
            t_min_c=24.0,
            rh_mean_pct=70.0,
            wind_speed_2m_ms=2.0,
        )
        assert res.status == ToolStatus.SUCCESS
        assert "eto_mm_day" in res.data
        eto = res.data["eto_mm_day"]
        assert 2.0 <= eto <= 8.0, f"Unrealistic ETo value: {eto}"
        assert res.metadata.source == "fao56_penman_monteith"
        assert res.data["is_estimated_rs"] is True

    def test_calculate_reference_eto_invalid_temps(self):
        res = FAO56Tool.calculate_reference_eto(
            latitude_deg=10.82,
            doy=100,
            t_max_c=20.0,
            t_min_c=25.0,  # t_min > t_max
        )
        assert res.status == ToolStatus.INVALID_INPUT
        assert "T_min" in res.error

    def test_crop_water_balance_empty_records_returns_missing_data(self):
        res = FAO56Tool.calculate_crop_water_balance(weather_records=[])
        assert res.status == ToolStatus.MISSING_DATA
        assert "Thiếu dữ liệu thời tiết" in res.error

    def test_crop_water_balance_with_valid_dataset(self):
        records = [{
            "date": date.today(),
            "temp_max_c": 33.0,
            "temp_min_c": 24.0,
            "temp_mean_c": 28.5,
            "humidity_mean_pct": 75.0,
            "wind_speed_2m_ms": 2.2,
            "rain_mm": 0.0,
            "data_source": "SIMULATED",
        }]
        res = FAO56Tool.calculate_crop_water_balance(
            weather_records=records,
            target_date=date.today(),
            soil_moisture_vwc_pct=22.0,
            forecast_rain_48h_mm=0.0,
        )
        assert res.status == ToolStatus.SUCCESS
        assert "decision_status" in res.data
        assert "root_zone_depletion_mm" in res.data
        assert "readily_available_water_mm" in res.data
        assert res.data["urgency"] in ("NONE", "LOW", "MEDIUM", "HIGH")


class TestIoTControlTool:
    """Test standardized IoT actuation tool."""

    @pytest.mark.asyncio
    async def test_actuation_blocked_by_saturated_soil(self):
        res = await IoTControlTool.request_device_control(
            device_id="pump_01",
            action="on",
            device_type="pump",
            soil_moisture_pct=45.0,  # informational only (D3, 2026-12-19)
            fao56_dr_mm=0.0,  # FAO-56 root zone at field capacity -> saturated
            is_confirmed=True,
        )
        assert res.status == ToolStatus.UNAUTHORIZED
        assert "FAO-56" in res.error

    @pytest.mark.asyncio
    async def test_actuation_requires_confirmation(self):
        res = await IoTControlTool.request_device_control(
            device_id="pump_01",
            action="on",
            device_type="pump",
            soil_moisture_pct=22.0,
            forecast_rain_mm=0.0,  # Explicit safe weather fixture before testing confirmation.
            is_confirmed=False,  # Not confirmed yet
        )
        assert res.status == ToolStatus.PARTIAL_SUCCESS
        assert res.data["status"] == "pending_confirmation"
        assert "action_id" in res.data
        assert "[ACTION_REQUIRED]" in res.data["action_required_tag"]
