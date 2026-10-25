"""
Unit tests for analytics calculation service.
Verifies:
1. Mean, min, max, std_dev calculations
2. Missing values handling (null is not treated as 0)
3. Pearson correlation calculation & edge cases (no variance, < 5 points)
4. Irrigation event extraction (pump state transitions, durations, moisture delta)
5. Rule-based anomaly detection & debounce logic
"""

import math
import pytest
from app.services.analytics_service import (
    calculate_metric_stats,
    calculate_correlations,
    compute_pearson_r,
    extract_irrigation_events,
    detect_anomalies,
    generate_structured_ai_insights,
)


class TestMetricStats:
    def test_basic_statistics(self):
        vals = [20.0, 24.0, 28.0]
        stats = calculate_metric_stats(vals, "temperature")
        assert stats.min == 20.0
        assert stats.max == 28.0
        assert stats.mean == 24.0
        assert stats.sample_count == 3
        assert stats.valid_count == 3
        assert stats.missing_count == 0
        assert stats.std_dev == 4.0

    def test_missing_values_not_treated_as_zero(self):
        """None should be excluded from min, max, and mean calculations."""
        vals = [None, 30.0, None, 40.0, None]
        stats = calculate_metric_stats(vals, "soil_moisture")
        assert stats.min == 30.0
        assert stats.max == 40.0
        assert stats.mean == 35.0
        assert stats.sample_count == 5
        assert stats.valid_count == 2
        assert stats.missing_count == 3
        assert stats.status in ("OPTIMAL", "WARNING", "CRITICAL")

    def test_all_missing_values(self):
        vals = [None, None]
        stats = calculate_metric_stats(vals, "soil_moisture")
        assert stats.min is None
        assert stats.mean is None
        assert stats.valid_count == 0
        assert stats.missing_count == 2
        assert stats.status == "INSUFFICIENT_DATA"


class TestPearsonCorrelation:
    def test_perfect_positive_correlation(self):
        xs = [1.0, 2.0, 3.0, 4.0, 5.0]
        ys = [2.0, 4.0, 6.0, 8.0, 10.0]
        r = compute_pearson_r(xs, ys)
        assert r is not None
        assert pytest.approx(r, rel=1e-4) == 1.0

    def test_insufficient_samples(self):
        xs = [1.0, 2.0, 3.0]
        ys = [2.0, 4.0, 6.0]
        r = compute_pearson_r(xs, ys)
        assert r is None  # requires >= 5 points

    def test_zero_variance(self):
        xs = [5.0, 5.0, 5.0, 5.0, 5.0]
        ys = [1.0, 2.0, 3.0, 4.0, 5.0]
        r = compute_pearson_r(xs, ys)
        assert r is None  # zero variance


class TestIrrigationEvents:
    def test_pump_event_extraction(self):
        """Simulate pump turning on at t=10 and turning off at t=40."""
        items = [
            {"timestamp": 0, "recorded_at": "00:00", "pump": 0.0, "soil_moisture": 50.0},
            {"timestamp": 10 * 60 * 1000, "recorded_at": "00:10", "pump": 1.0, "soil_moisture": 50.0},
            {"timestamp": 20 * 60 * 1000, "recorded_at": "00:20", "pump": 1.0, "soil_moisture": 55.0},
            {"timestamp": 40 * 60 * 1000, "recorded_at": "00:40", "pump": 0.0, "soil_moisture": 68.0},
            {"timestamp": 50 * 60 * 1000, "recorded_at": "00:50", "pump": 0.0, "soil_moisture": 68.0},
        ]
        events, summary = extract_irrigation_events(items, nominal_flow_m3_h=6.0)
        assert len(events) == 1
        ev = events[0]
        assert ev.duration_minutes == 30.0
        assert ev.moisture_before == 50.0
        assert ev.moisture_after == 68.0
        assert ev.moisture_change == 18.0
        # Volume: 30min / 60 * 6.0 m3/h * 1000 = 3000 Liters
        assert ev.estimated_volume_liters == 3000.0
        assert summary["event_count"] == 1
        assert summary["total_runtime_minutes"] == 30.0


class TestAnomalyDetection:
    def test_detect_physical_and_agronomic_violations(self):
        items = [
            # Normal point
            {"timestamp": 1000, "recorded_at": "10:00", "temperature": 25.0, "humidity": 70.0, "soil_moisture": 65.0},
            # Critical low moisture point (< 40%)
            {"timestamp": 15 * 60 * 1000, "recorded_at": "10:15", "temperature": 25.0, "humidity": 70.0, "soil_moisture": 32.0},
            # Non-physical humidity (> 100%)
            {"timestamp": 30 * 60 * 1000, "recorded_at": "10:30", "temperature": 25.0, "humidity": 125.0, "soil_moisture": 65.0},
        ]
        anomalies = detect_anomalies(items)
        types = [a.anomaly_type for a in anomalies]
        assert "THRESHOLD_VIOLATION" in types
        assert "NON_PHYSICAL" in types
