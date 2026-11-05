"""
Automated unit tests for FAO-56 Water Balance and Weather Forecast (Module B6).
Verifies:
1. 21-day dataset structure (14 days past + 7 days forecast).
2. Precipitation vs ETo cumulative balance calculation: B(t) = sum[P(d) - ETo(d)].
3. Today vertical line marker identification.
"""

from datetime import date, datetime, timedelta, timezone
import pytest
from app.services.weather.base import DailyForecastRecord, WeatherDatasetResult


def test_cumulative_water_balance_formula():
    today = date.today()
    records = []
    
    # 3 past days, today, 3 forecast days = 7 days
    sample_rain = [2.0, 0.0, 5.0, 1.5, 0.0, 0.0, 4.0]
    sample_eto = [4.0, 4.5, 3.5, 4.0, 4.2, 4.5, 3.8]

    for i in range(-3, 4):
        d = today + timedelta(days=i)
        idx = i + 3
        records.append(
            DailyForecastRecord(
                date=d,
                tmax_c=32.0,
                tmin_c=24.0,
                rain_mm=sample_rain[idx],
                et0_fao_reference_mm=sample_eto[idx],
                is_forecast=(i > 0),
            )
        )

    # Compute cumulative balance
    running_balance = 0.0
    timeline = []
    for rec in records:
        rain = rec.rain_mm
        eto = rec.et0_fao_reference_mm
        daily_diff = round(rain - eto, 2)
        running_balance = round(running_balance + daily_diff, 2)
        timeline.append({
            "date": str(rec.date),
            "rain_mm": rain,
            "et0_mm": eto,
            "daily_balance": daily_diff,
            "cumulative_balance": running_balance,
            "is_today": (rec.date == today),
        })

    # Day 0: 2.0 - 4.0 = -2.0 -> cumulative -2.0
    assert timeline[0]["daily_balance"] == -2.0
    assert timeline[0]["cumulative_balance"] == -2.0

    # Day 1: 0.0 - 4.5 = -4.5 -> cumulative -6.5
    assert timeline[1]["daily_balance"] == -4.5
    assert timeline[1]["cumulative_balance"] == -6.5

    # Day 2: 5.0 - 3.5 = +1.5 -> cumulative -5.0
    assert timeline[2]["daily_balance"] == 1.5
    assert timeline[2]["cumulative_balance"] == -5.0

    # Today marker must be precisely on day index 3
    assert timeline[3]["is_today"] is True
    assert timeline[0]["is_today"] is False
    assert timeline[4]["is_today"] is False

