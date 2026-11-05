"""
Automated unit tests for Pump Runtime Ratio calculation and Step Timeline (Module B3).
Verifies:
1. Pure interval-based duration integration (never sample counting).
2. Continuous ON (100%), Continuous OFF (0%), Alternating states.
3. Stale state handling when last observation exceeds 15 minutes.
4. Step timeline representation.
"""

from datetime import datetime, timedelta, timezone
import pytest

from app.services.telemetry_service import compute_pump_runtime_analytics


def test_pump_runtime_all_off():
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=1)
    end = now

    # 4 samples, all OFF
    items = [
        {"timestamp": int((start + timedelta(minutes=10)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((start + timedelta(minutes=25)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((start + timedelta(minutes=40)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((now - timedelta(minutes=2)).timestamp() * 1000), "pump": 0.0},
    ]

    res = compute_pump_runtime_analytics(items, start, end)
    assert res["runtime_ratio_pct"] == 0.0
    assert res["on_duration_seconds"] == 0.0
    assert res["current_status"] == "OFF"
    assert len(res["timeline"]) > 0


def test_pump_runtime_all_on():
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=1)
    end = now

    # All samples are ON, with the last sample recent (within 2 min)
    items = [
        {"timestamp": int((start + timedelta(minutes=5)).timestamp() * 1000), "pump": 1.0},
        {"timestamp": int((start + timedelta(minutes=30)).timestamp() * 1000), "pump": 1.0},
        {"timestamp": int((now - timedelta(minutes=1)).timestamp() * 1000), "pump": 1.0},
    ]

    res = compute_pump_runtime_analytics(items, start, end)
    # The ON duration covers the observation window from first clamped point to end
    assert res["runtime_ratio_pct"] > 90.0
    assert res["current_status"] == "ON"


def test_pump_runtime_interval_math_not_sample_counting():
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=1)  # 3600 seconds
    end = now

    # Suppose pump turns ON at T=10m and turns OFF at T=25m (duration = 15m = 900s)
    # Even if there are 20 samples during OFF and only 2 samples during ON,
    # duration must be mathematically 900s / 3600s = 25.0%, NOT 2/22 samples!
    t10 = start + timedelta(minutes=10)
    t25 = start + timedelta(minutes=25)
    t58 = start + timedelta(minutes=58)

    items = [
        {"timestamp": int((start + timedelta(minutes=2)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((start + timedelta(minutes=5)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int(t10.timestamp() * 1000), "pump": 1.0},
        {"timestamp": int((start + timedelta(minutes=15)).timestamp() * 1000), "pump": 1.0},
        {"timestamp": int((start + timedelta(minutes=20)).timestamp() * 1000), "pump": 1.0},
        {"timestamp": int(t25.timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((start + timedelta(minutes=30)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int((start + timedelta(minutes=45)).timestamp() * 1000), "pump": 0.0},
        {"timestamp": int(t58.timestamp() * 1000), "pump": 0.0},
    ]

    res = compute_pump_runtime_analytics(items, start, end)
    # Expected on_duration is 15 minutes = 900 seconds
    assert abs(res["on_duration_seconds"] - 900.0) < 5.0
    # Expected ratio = 900 / 3600 = 25.0%
    assert abs(res["runtime_ratio_pct"] - 25.0) < 1.0
    assert res["current_status"] == "OFF"


def test_pump_runtime_stale_detection():
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=2)
    end = now

    # Last sample was 30 minutes ago (> 15 minutes threshold)
    items = [
        {"timestamp": int((start + timedelta(minutes=10)).timestamp() * 1000), "pump": 1.0},
        {"timestamp": int((now - timedelta(minutes=30)).timestamp() * 1000), "pump": 1.0},
    ]

    res = compute_pump_runtime_analytics(items, start, end)
    assert res["current_status"] == "STALE"


def test_pump_runtime_empty_items():
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=1)
    end = now

    res = compute_pump_runtime_analytics([], start, end, latest_pump_value=None)
    assert res["current_status"] == "UNKNOWN"
    assert res["runtime_ratio_pct"] == 0.0
    assert res["timeline"] == []

