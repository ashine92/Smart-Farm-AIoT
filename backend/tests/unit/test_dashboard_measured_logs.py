"""Dashboard logs must retain measured fields independently of chart interpolation."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.services import telemetry_service as telemetry


def test_log_snapshot_does_not_acquire_carried_forward_fields():
    points = {(100, 'a'): {'timestamp': 100, 'temperature': 0, 'devices_reported': {'A'}},
              (200, 'a'): {'timestamp': 200, 'humidity': 70, 'devices_reported': {'A'}}}
    logs = telemetry._measured_log_items(points, 100)
    points[(200, 'a')]['temperature'] = 0
    assert logs[0] == {'timestamp': 200, 'humidity': 70, 'devices_reported': ['A']}
    assert logs[1]['temperature'] == 0


@pytest.mark.asyncio
async def test_thingsboard_response_separates_raw_logs_and_chart_values(monkeypatch):
    now = datetime.now(timezone.utc)
    first = int((now - timedelta(minutes=5)).timestamp() * 1000)
    second = int(now.timestamp() * 1000)
    device = NS(id=uuid4(), farm_id=uuid4(), metadata_={'thingsboard_id': 'station-a'},
                name='A', is_active=True, device_type='sensor_node')
    query_result = MagicMock()
    query_result.scalars.return_value.all.return_value = [device]
    db = NS(execute=AsyncMock(return_value=query_result))
    series = {'sht_temp': [{'ts': first, 'value': '0'}],
              'sht_hum': [{'ts': second, 'value': '70'}],
              'salinity': [{'ts': first, 'value': '0.2'}]}
    response = MagicMock(status_code=200)
    response.json.return_value = series
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=NS(get=AsyncMock(return_value=response)))
    client.__aexit__ = AsyncMock(return_value=False)
    monkeypatch.setattr(telemetry.httpx, 'AsyncClient', lambda **kwargs: client)
    monkeypatch.setattr(telemetry, 'get_tb_token', AsyncMock(return_value='fixture'))
    sync = AsyncMock(return_value=0)
    monkeypatch.setattr(telemetry, '_sync_telemetry_to_postgres', sync)
    result = await telemetry.get_hardware_history(db, now - timedelta(hours=1), now, 100, device.farm_id)
    assert result['reporting_interval_seconds'] == telemetry.get_settings().telemetry_reporting_interval_seconds
    newest_log = result['log_items'][0]
    assert newest_log['humidity'] == 70
    assert 'temperature' not in newest_log
    assert result['items'][0]['temperature'] == 0
    assert result['log_items'][1]['salinity'] == 0.2
    raw_replica = sync.await_args.args[1][device.id]
    assert 'temperature' not in raw_replica[second]
