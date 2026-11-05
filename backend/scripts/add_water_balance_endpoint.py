"""
Add water balance endpoint to backend/app/api/v1/farm.py.
"""

def update():
    file_path = "backend/app/api/v1/farm.py"
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    endpoint_code = '''
@router.get("/{farm_id}/weather/water-balance", response_model=ApiResponse[dict])
async def get_farm_water_balance(
    farm_id: UUID,
    past_days: int = 14,
    forecast_days: int = 7,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[dict]:
    """
    Get 14-day historical and 7-day forecast meteorological data for Water Balance B(t) = sum[P(d) - ETo(d)].
    """
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    lat = farm.latitude if farm.latitude is not None else 10.45
    lon = farm.longitude if farm.longitude is not None else 106.20

    from app.services.weather.service import WeatherService
    weather_svc = WeatherService()

    try:
        dataset = await weather_svc.fetch_dataset(lat, lon, past_days=past_days, forecast_days=forecast_days)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning(f"Error fetching live weather dataset: {e}; falling back to offline.")
        dataset = weather_svc._generate_offline_dataset(lat, lon, past_days=past_days, forecast_days=forecast_days)

    records = dataset.daily_records or []
    
    timeline = []
    running_balance = 0.0
    past_rain_total = 0.0
    past_eto_total = 0.0
    forecast_rain_total = 0.0
    forecast_eto_total = 0.0
    today_balance = 0.0

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for rec in records:
        d_str = str(rec.date)
        rain = float(rec.rain_mm or 0.0)
        eto = float(rec.et0_fao_reference_mm or 0.0)
        daily_diff = round(rain - eto, 2)
        running_balance = round(running_balance + daily_diff, 2)

        is_forecast = bool(rec.is_forecast)
        if not is_forecast:
            past_rain_total += rain
            past_eto_total += eto
            today_balance = running_balance
        else:
            forecast_rain_total += rain
            forecast_eto_total += eto

        timeline.append({
            "date": d_str,
            "tmax_c": rec.tmax_c,
            "tmin_c": rec.tmin_c,
            "rain_mm": rain,
            "et0_mm": eto,
            "daily_balance": daily_diff,
            "cumulative_balance": running_balance,
            "is_forecast": is_forecast,
            "is_today": (d_str == today_str),
        })

    if today_balance < -15.0:
        balance_status = "DEFICIT"
        recommendation = "Thâm hụt độ ẩm tích lũy nghiêm trọng. Cần kích hoạt chu kỳ tưới bù ẩm cho cây dứa MD2."
    elif today_balance > 15.0:
        balance_status = "SURPLUS"
        recommendation = "Thặng dư nước do lượng mưa lớn. Tạm dừng tưới tiêu và kiểm tra thoát nước để phòng thối rễ."
    else:
        balance_status = "OPTIMAL"
        recommendation = "Cân bằng nước khí hậu ở mức tối ưu cho sinh trưởng dứa MD2."

    return ApiResponse(
        data={
            "farm_id": str(farm.id),
            "farm_name": farm.name,
            "latitude": lat,
            "longitude": lon,
            "source": dataset.source,
            "current": dataset.current.to_dict() if dataset.current else None,
            "past_days_count": past_days,
            "forecast_days_count": forecast_days,
            "timeline": timeline,
            "summary": {
                "past_rain_total_mm": round(past_rain_total, 1),
                "past_eto_total_mm": round(past_eto_total, 1),
                "current_cumulative_balance_mm": round(today_balance, 1),
                "forecast_rain_total_mm": round(forecast_rain_total, 1),
                "forecast_eto_total_mm": round(forecast_eto_total, 1),
                "balance_status": balance_status,
                "recommendation": recommendation,
            }
        }
    )
'''

    if "/weather/water-balance" not in content:
        target = "@router.delete(\"/{farm_id}\", status_code=status.HTTP_204_NO_CONTENT)"
        content = content.replace(target, endpoint_code + "\n\n" + target)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    print("Added /weather/water-balance endpoint successfully!")

if __name__ == "__main__":
    update()

