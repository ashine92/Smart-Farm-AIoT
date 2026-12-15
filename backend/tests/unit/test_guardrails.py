"""
Unit Tests for Safety & Validation Guardrails:
- SensorGuardrail: physical limits, freshness, uncalibrated soil moisture
- IoTSafetyInterlock: agronomic lockout, rainfall lockout, two-step confirmation
- CitationGuardrail: grounded citations, hallucination detection, sanitization
"""

from datetime import datetime, timedelta, timezone
import pytest

from app.guardrails.citation_guardrail import CitationGuardrail
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.guardrails.sensor_guardrail import SensorGuardrail


class TestSensorGuardrail:
    """Tests for telemetry validation."""

    def test_valid_telemetry_passes(self):
        reading = {
            "temperature": 28.5,
            "humidity": 78.0,
            "soil_moisture": 25.0,
            "ph": 5.2,
            "ec": 1.2,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "calibration_metadata": {"calibrated": True},
        }
        res = SensorGuardrail.validate_reading(reading)
        assert res["is_valid"] is True
        assert res["data_quality"] == "validated"
        assert len(res["errors"]) == 0

    def test_out_of_bounds_temperature_rejected(self):
        reading = {
            "temperature": 85.0,  # > 60°C impossible
            "humidity": 50.0,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        res = SensorGuardrail.validate_reading(reading)
        assert res["is_valid"] is False
        assert any("TEMPERATURE_OUT_OF_BOUNDS" in f for f in res["flags"])

    def test_negative_soil_moisture_rejected(self):
        reading = {
            "soil_moisture": -5.0,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        res = SensorGuardrail.validate_reading(reading)
        assert res["is_valid"] is False
        assert any("SOIL_MOISTURE_OUT_OF_BOUNDS" in f for f in res["flags"])

    def test_uncalibrated_soil_moisture_flagged(self):
        reading = {
            "temperature": 28.0,
            "soil_moisture": 28.0,  # Valid number but no calibration metadata
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        res = SensorGuardrail.validate_reading(reading)
        assert res["is_valid"] is True
        assert "SOIL_MOISTURE_UNIT_UNVERIFIED" in res["flags"]
        assert res["data_quality"] == "unverified"
        assert len(res["warnings"]) > 0

    def test_stale_telemetry_flagged(self):
        old_time = (datetime.now(timezone.utc) - timedelta(hours=36)).isoformat()
        reading = {
            "temperature": 25.0,
            "recorded_at": old_time,
        }
        res = SensorGuardrail.validate_reading(reading)
        assert "STALE_DATA" in res["flags"]
        assert any("36" in w for w in res["warnings"])


class TestIoTSafetyInterlock:
    """Tests for actuator safety and FAO-56 water balance interlocks."""

    def test_fao56_excess_water_blocks_pump_and_raw_38pct_soil_does_not(self):
        """FAO-56 saturation (Dr <= 0 mm or SURPLUS) blocks pump turn-on; raw >=38% soil sensor does not."""
        # Raw soil moisture 62% (>38%) is allowed when FAO-56 shows Dr > 0 mm and low forecast rain
        allowed_res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            soil_moisture_pct=62.0,
            fao56_dr_mm=14.2,
            fao56_decision_status="NO_IRRIGATION_NEEDED",
            forecast_rain_mm=2.0,
            is_confirmed=True,
        )
        assert allowed_res["allowed"] is True
        assert allowed_res["status"] == "APPROVED"

        # FAO-56 excess water (Dr <= 0.0 mm) blocks pump turn-on
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            fao56_dr_mm=0.0,
            fao56_decision_status="POSSIBLE_EXCESS_WATER",
            forecast_rain_mm=0.0,
            is_confirmed=True,
        )
        assert res["allowed"] is False
        assert res["status"] == "BLOCKED_INTERLOCK"
        assert "FAO56_EXCESS_WATER_LOCKOUT" in res["interlocks_triggered"]
        assert "FAO-56" in res["reason"]

    def test_forecast_heavy_rain_blocks_pump(self):
        """If heavy rain (>=15mm) is forecasted, block pump turn-on."""
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            fao56_dr_mm=18.0,
            forecast_rain_mm=25.0,  # Heavy rain
            is_confirmed=True,
        )
        assert res["allowed"] is False
        assert res["status"] == "BLOCKED_INTERLOCK"
        assert "FORECAST_RAIN_LOCKOUT" in res["interlocks_triggered"]
        assert "mưa" in res["reason"]

    def test_unconfirmed_action_requires_confirmation(self):
        """State changes require explicit 2-step confirmation."""
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            fao56_dr_mm=15.0,
            forecast_rain_mm=0.0,
            is_confirmed=False,
        )
        assert res["allowed"] is False
        assert res["status"] == "PENDING_CONFIRMATION"
        assert "xác nhận" in res["reason"]

    def test_redundant_action_returns_noop(self):
        """Turning on an already on device is a no-op."""
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            current_state="on",
            is_confirmed=True,
        )
        assert res["allowed"] is False
        assert res["status"] == "NOOP"

    def test_safe_and_confirmed_action_approved(self):
        """Safe FAO-56 conditions with confirmation approved."""
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            current_state="off",
            fao56_dr_mm=20.0,
            forecast_rain_mm=0.0,
            is_confirmed=True,
        )
        assert res["allowed"] is True
        assert res["status"] == "APPROVED"


class TestCitationGuardrail:
    """Tests for RAG citation verification and anti-hallucination."""

    def test_grounded_citation_passes(self):
        retrieved_docs = [
            {"source": "ky_thuat_canh_tac_dua_md2.pdf", "content": "Nhu cầu nước dứa MD2 thấp do chu trình CAM."},
            {"source": "fao_56_paper.pdf", "content": "Hệ số Kc của dứa khoảng 0.3 - 0.5."},
        ]
        answer = "Theo tài liệu ky_thuat_canh_tac_dua_md2.pdf và fao_56_paper.pdf, dứa MD2 có nhu cầu nước thấp."
        res = CitationGuardrail.verify_citations(answer, retrieved_docs)
        assert res["is_grounded"] is True
        assert res["citation_validity_score"] == 1.0
        assert len(res["hallucinated_citations"]) == 0

    def test_hallucinated_citation_detected_and_sanitized(self):
        retrieved_docs = [
            {"source": "ky_thuat_canh_tac_dua_md2.pdf", "content": "Dứa MD2."},
        ]
        # LLM invents fake_manual_2026.pdf
        answer = "Theo fake_manual_2026.pdf, dứa cần tưới 100mm mỗi ngày."
        res = CitationGuardrail.verify_citations(answer, retrieved_docs)
        assert res["is_grounded"] is False
        assert "fake_manual_2026.pdf" in res["hallucinated_citations"]
        assert "chưa kiểm chứng" in res["sanitized_response"]
