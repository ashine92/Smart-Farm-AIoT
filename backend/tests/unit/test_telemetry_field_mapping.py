import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.services.telemetry_service import SENSOR_ALIASES, SENSOR_FIELDS, _thingsboard_device_is_active


def test_soil_sensor_fields_match_7_metric_contract():
    assert "soil_temperature" in SENSOR_FIELDS
    assert "soil_temperature" in SENSOR_ALIASES
    assert "ec" in SENSOR_FIELDS
    assert "npk_n" in SENSOR_FIELDS
    assert "npk_p" in SENSOR_FIELDS
    assert "npk_k" in SENSOR_FIELDS
    assert "soil_temperature" in SENSOR_ALIASES["soil_temperature"]


def test_live_sensor_aliases_cover_sht30_and_pump_status():
    assert "sht_temp" in SENSOR_ALIASES["temperature"]
    assert "sht_hum" in SENSOR_ALIASES["humidity"]
    assert "pump_status" in SENSOR_ALIASES["pump"]


def test_active_flag_gate_requires_thingsboard_active_status():
    with patch("httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=SimpleNamespace(status_code=200, json=lambda: [{"key": "active", "value": True}])
        )
        assert asyncio.run(_thingsboard_device_is_active("device-1", "token")) is True

    with patch("httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=SimpleNamespace(status_code=200, json=lambda: [{"key": "active", "value": False}])
        )
        assert asyncio.run(_thingsboard_device_is_active("device-1", "token")) is False
