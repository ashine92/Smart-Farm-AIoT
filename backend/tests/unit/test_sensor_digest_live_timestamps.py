"""Live ThingsBoard rows carry recorded_at as Vietnam local time "dd-mm-YYYY HH:MM:SS" (telemetry_service).

Before the fix, sensor_digest only parsed ISO strings, so a live read of more than 12 rows produced an empty
digest and an empty output_data: the agent answered "no sensor data" while the device was online.
"""
from datetime import datetime, timedelta, timezone

from app.agents.sensor_digest import _when, digest, representative_rows

VN = timezone(timedelta(hours=7))


def _live_rows(count=22, step_min=5):
    start = datetime(2026, 12, 20, 21, 50, tzinfo=VN)
    rows = []
    for i in range(count):
        t = start + timedelta(minutes=step_min * i)
        rows.append({'station_name': 'DATA', 'device_id': 'acf22440', 'temperature': 30.0 + i / 10,
                     'humidity': 75.2, 'recorded_at': t.strftime('%d-%m-%Y %H:%M:%S')})
    return list(reversed(rows))


def test_when_parses_live_local_format_as_vietnam_time():
    moment = _when('20-12-2026 23:39:34')
    assert moment == datetime(2026, 12, 20, 23, 39, 34, tzinfo=VN)
    assert moment.astimezone(timezone.utc).hour == 16


def test_when_still_parses_iso_and_rejects_garbage():
    assert _when('2026-12-15T07:55:00+07:00') == datetime(2026, 12, 15, 7, 55, tzinfo=VN)
    assert _when('2026-12-15T00:55:00Z').tzinfo is not None
    assert _when('not a time') is None
    assert _when(None) is None


def test_live_rows_keep_latest_row_in_representative_output():
    rows = _live_rows()
    summary = digest(rows)
    station = summary['stations']['DATA']
    assert station['samples'] == 22
    assert station['gaps'] == []
    kept = representative_rows(rows, summary)
    assert kept, 'live rows must not be compacted to an empty result'
    assert kept[0]['recorded_at'] == rows[0]['recorded_at']  # latest first
    assert len(kept) <= 12
