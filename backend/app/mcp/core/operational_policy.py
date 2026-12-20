"""Server-owned target validation, fresh safety data and public error messages."""
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from app.core.database import get_session_context
from app.mcp.core.context import current_tool_context
from app.mcp.core.types import MCPToolResult
from app.models.farm import Farm
from app.models.device import Device
from app.models.telemetry import Telemetry
from app.models.weather_cache import WeatherCache

logger = logging.getLogger(__name__)
TOOLS = {'farm_location_update', 'device.control', 'pump.get_history', 'irrigation.analyze_need'}
MESSAGES = {
    'MISSING_FAO56_DATA': 'Chưa thể tự động bật bơm vì chưa có đủ dữ liệu cân bằng nước vùng rễ FAO-56 (kiểm tra tọa độ GPS và thời tiết trang trại).',
    'INVALID_FAO56_DATA': 'Chưa thể bật bơm vì dữ liệu mô hình cân bằng nước FAO-56 không hợp lệ.',
    'FAO56_EXCESS_WATER_LOCKOUT': 'Chưa thể bật bơm vì mô hình FAO-56 xác định tầng rễ đang bão hòa ẩm (Dr <= 0 mm) hoặc thặng dư nước (SURPLUS); tưới thêm sẽ gây ngập úng.',
    'MISSING_CRITICAL_SENSOR_DATA': 'Chưa thể bật bơm vì thiếu dữ liệu kiểm tra an toàn.',
    'INVALID_SENSOR_DATA': 'Chưa thể bật bơm vì dữ liệu kiểm tra không hợp lệ.',
    'SENSOR_OUT_OF_BOUNDS': 'Chưa thể bật bơm vì dữ liệu vượt giới hạn vật lý.',
    'HEAVY_RAIN_FORECAST': 'Chưa thể bật bơm vì dự báo có mưa lớn.',
    'FORECAST_RAIN_LOCKOUT': 'Chưa thể bật bơm vì dự báo có mưa lớn (>= 15 mm); hệ thống hoãn tưới theo FAO-56 để tránh ngập úng.',
    'INVALID_WEATHER_DATA': 'Chưa thể bật bơm vì dữ liệu thời tiết dùng để kiểm tra an toàn không hợp lệ.',
    'UNAUTHORIZED_ROLE': 'Bạn không có quyền điều khiển bơm.',
    'FORBIDDEN_SCOPE': 'Bạn không có quyền thao tác với trang trại hoặc bơm này.',
    'INVALID_TARGET': 'Không tìm thấy đối tượng hợp lệ. Vui lòng chọn lại trang trại hoặc bơm.',
    'APPROVAL_REQUIRED': 'Bạn cần xác nhận yêu cầu trong chat trước khi thực hiện.',
    'MAX_DURATION_EXCEEDED': 'Thời lượng bật bơm không hợp lệ hoặc vượt giới hạn an toàn.',
    # Public messages for read/control error codes (ported from f224d00; timer codes excluded by DS62 decision).
    'CONTROL_IN_PROGRESS': 'Kênh bơm đang xử lý một lệnh khác. Chưa gửi thêm lệnh.',
    'CONTROL_MAPPING_CHANGED': 'Mapping điều khiển đã thay đổi sau khi hiển thị. Vui lòng tạo yêu cầu xác nhận mới.',
    'CONTROL_MAPPING_INVALID': 'Cấu hình kênh/RPC của thiết bị thiếu trường, sai kiểu hoặc không khớp đích ThingsBoard. Quản trị viên hãy kiểm tra tại Quản lý thiết bị; chưa gửi lệnh.',
    'CONTROL_MAPPING_MISSING': 'Đã nhận diện thiết bị nhưng chưa có mapping điều khiển bơm hợp lệ. Telemetry trạng thái không cấp quyền RPC.',
    'DEVICE_TRANSPORT_UNCONFIGURED': 'Bơm chưa có ThingsBoard ID cho đích điều khiển.',
    'FORBIDDEN_PERMISSION': 'Bạn không có quyền đọc dữ liệu này.',
    'HIGH_SOIL_MOISTURE_LOCKOUT': 'Chưa thể bật bơm vì đất đang quá ẩm; tưới thêm có thể gây úng.',
    'INVALID_HISTORY_WINDOW': 'Khoảng thời gian lịch sử chưa hợp lệ; hãy chọn khoảng từ 1 giờ đến 31 ngày.',
    'MISSING_WEATHER_DATA': 'Chưa thể bật bơm: thiếu dự báo hợp lệ đủ hôm nay và ngày mai theo tọa độ farm. Không coi dữ liệu thiếu là 0 mm.',
    'NO_PUMP_CAPABILITY': 'Thiết bị chưa có mapping hoặc telemetry hợp lệ cho kênh bơm. Hãy kiểm tra cấu hình trạm.',
    'PUMP_CHANNEL_REQUIRED': 'Cần chọn đúng kênh bơm trên thiết bị trước khi xem lịch sử.',
    'PUMP_HISTORY_SOURCE_UNCONFIGURED': 'Đã nhận diện bơm nhưng chưa có ThingsBoard ID để đọc lịch sử trạng thái.',
    'TELEMETRY_INVALID_RESPONSE': 'Dịch vụ telemetry trả dữ liệu không hợp lệ; chưa thể xác minh lịch sử.',
    'TELEMETRY_SERVICE_UNAVAILABLE': 'Dịch vụ telemetry chưa sẵn sàng; chưa đọc được lịch sử bơm. Vui lòng kiểm tra kết nối rồi thử lại.',
    'TELEMETRY_TIMEOUT': 'Dịch vụ telemetry quá thời gian; chưa đọc được lịch sử bơm. Vui lòng thử lại khi dịch vụ sẵn sàng.',
}


def public_error(code, message=None):
    ctx = current_tool_context.get()
    request_id = getattr(ctx, 'request_id', None)
    logger.warning('operational_block code=%s request_id=%s', code, request_id)
    return MCPToolResult(content=[{'type': 'text', 'text': __import__('json').dumps({'status':'error', 'error_code':code, 'message':message or MESSAGES.get(code, 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.'), 'request_id':request_id}, ensure_ascii=False)}], isError=True)


def is_pump(device):
    from app.services.pump_control_mapping import control_bindings
    kind = str(getattr(device.device_type, 'value', device.device_type)).lower()
    meta = device.metadata_ or {}
    return (
        kind in {'pump','pump_controller','irrigation_pump'}
        or (kind == 'actuator' and (meta.get('actuator_type') == 'pump' or 'pump' in device.name.lower() or 'bơm' in device.name.lower()))
        or bool(control_bindings(device))
    )


async def load_target(tool, args, ctx):
    if tool=='pump.get_history' and (not ctx or not {'device.view','telemetry.view'} <= set(ctx.permissions or set())):
        raise ValueError('FORBIDDEN_PERMISSION')
    try:
        # Only an omitted farm_id falls back to the active farm; a supplied empty or
        # placeholder value is invalid and is never silently replaced.
        supplied = args.get('farm_id')
        farm_id = UUID(str(supplied if supplied is not None else ctx.active_farm_id))
    except (ValueError, TypeError, AttributeError):
        raise ValueError('INVALID_TARGET')
    if farm_id not in (ctx.allowed_farm_ids or set()):
        raise ValueError('FORBIDDEN_SCOPE')
    async with get_session_context() as db:
        farm = (await db.execute(select(Farm).where(Farm.id == farm_id))).scalars().first()
        if not farm:
            raise ValueError('INVALID_TARGET')
        device = None
        if tool in {'device.control','pump.get_history'} and args.get('device_id'):
            try:
                did = UUID(str(args['device_id']))
            except (ValueError, TypeError):
                raise ValueError('INVALID_TARGET')
            device = (await db.execute(select(Device).where(Device.id == did))).scalars().first()
            if not device or device.farm_id != farm_id:
                raise ValueError('FORBIDDEN_SCOPE')
            if tool=='device.control' and not is_pump(device):
                # Same refusal, precise reason: a readable status channel is not a control mapping.
                raise ValueError('CONTROL_MAPPING_MISSING')
            # Read capability is verified by observed_pump_history/discover_channels.
            # A readable relay on a sensor station does not grant control rights.
        if tool == 'device.control' and not device:
            raise ValueError('INVALID_TARGET')
        return farm, device


async def current_safety(farm_id, device_id=None):
    """Read-only latest soil moisture helper (informational only; pump safety now uses current_fao56_safety)."""
    async with get_session_context() as db:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
        stmt = select(Telemetry.soil_moisture).where(
            Telemetry.farm_id == UUID(str(farm_id)),
            Telemetry.recorded_at >= cutoff,
            Telemetry.soil_moisture.is_not(None),
        )
        if device_id is not None:
            stmt = stmt.where(Telemetry.device_id == UUID(str(device_id)))
        value = (await db.execute(stmt.order_by(Telemetry.recorded_at.desc()).limit(1))).scalar()
        return value


def evaluate_fao56_safety_from_records(records: list, latitude: float, elevation_m: float = 10.0) -> dict:
    """Compute FAO-56 root-zone depletion (Dr, RAW, TAW, Ks) and water balance interlock metrics from daily records."""
    from datetime import date as dt_date
    from zoneinfo import ZoneInfo
    from app.services.irrigation import (
        DailyWeatherRecord,
        DataSourceType,
        FAO56IrrigationService,
        ForecastRainfallInput,
        IrrigationDecisionService,
        WeatherInputDataset,
        get_default_md2_parameters,
    )
    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock

    if not records or latitude is None:
        return {}

    today_vn = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    tomorrow_vn = today_vn + timedelta(days=1)

    past_fao_records: list[DailyWeatherRecord] = []
    running_balance = 0.0
    today_balance = 0.0
    has_past_rows = False
    rain_window_vals: dict[str, float] = {}
    forecast_2d_rain = 0.0
    forecast_2d_pops: list[float] = []

    for row in records:
        raw_d = row.get("date") if isinstance(row, dict) else getattr(row, "date", None)
        if not raw_d:
            continue
        try:
            rec_dt = raw_d if isinstance(raw_d, dt_date) else dt_date.fromisoformat(str(raw_d)[:10])
        except ValueError:
            continue

        def _g(k, default=None):
            return row.get(k, default) if isinstance(row, dict) else getattr(row, k, default)

        rain_val = float(_g("rain_mm", 0.0) or 0.0)
        eto_val = float(_g("et0_fao_reference_mm", _g("et0_mm", 0.0)) or 0.0)
        is_fc = bool(_g("is_forecast", rec_dt > today_vn))

        if not is_fc and rec_dt <= today_vn:
            has_past_rows = True
            running_balance = round(running_balance + (rain_val - eto_val), 2)
            today_balance = running_balance

        if rec_dt in (today_vn, tomorrow_vn):
            rain_window_vals[rec_dt.isoformat()] = rain_val

        if rec_dt in (today_vn + timedelta(days=1), today_vn + timedelta(days=2)):
            forecast_2d_rain += rain_val
            pop = _g("pop_pct")
            if pop is not None:
                forecast_2d_pops.append(float(pop))

        if rec_dt <= today_vn:
            tmax = _g("tmax_c")
            tmin = _g("tmin_c")
            if tmax is not None and tmin is not None:
                srad = _g("solar_radiation_mj_m2")
                past_fao_records.append(
                    DailyWeatherRecord(
                        date=rec_dt,
                        tmax_c=float(tmax),
                        tmin_c=float(tmin),
                        rhmean_pct=float(_g("rhmean_pct")) if _g("rhmean_pct") is not None else None,
                        rhmax_pct=float(_g("rhmax_pct")) if _g("rhmax_pct") is not None else None,
                        rhmin_pct=float(_g("rhmin_pct")) if _g("rhmin_pct") is not None else None,
                        wind_speed_m_s=float(_g("wind_speed_2m_ms", 2.0) or 2.0),
                        solar_radiation_mj_m2=float(srad) if srad is not None else None,
                        rain_mm=rain_val,
                        srad_source=DataSourceType.API if srad is not None else DataSourceType.ESTIMATED,
                    )
                )

    balance_status = None
    if has_past_rows:
        if today_balance < -15.0:
            balance_status = "DEFICIT"
        elif today_balance > 15.0:
            balance_status = "SURPLUS"
        else:
            balance_status = "OPTIMAL"

    forecast_rain_48h = (
        round(sum(rain_window_vals.values()), 2)
        if len(rain_window_vals) == 2
        else (round(sum(rain_window_vals.values()), 2) if rain_window_vals else None)
    )

    dr_mm = None
    raw_mm = None
    taw_mm = None
    ks_val = None
    decision_status = None
    rationale_vi = None

    if len(past_fao_records) >= 2:
        try:
            # Keep last 14 days for fast (<10ms) deterministic root-zone balance
            recent_records = sorted(past_fao_records, key=lambda r: r.date)[-14:]
            dataset = WeatherInputDataset(
                latitude=float(latitude),
                elevation_m=float(elevation_m),
                wind_height_m=2.0,
                reference_crop="S",
                records=recent_records,
            )
            crop_params, soil_params = get_default_md2_parameters()
            fao_out = FAO56IrrigationService().calculate(
                weather_dataset=dataset,
                crop_params=crop_params,
                soil_params=soil_params,
                allow_srad_estimation=True,
            )
            fc_in = (
                ForecastRainfallInput(
                    forecast_days=2,
                    total_rain_forecast_mm=forecast_2d_rain,
                    rain_probability_pct=(sum(forecast_2d_pops) / len(forecast_2d_pops)) if forecast_2d_pops else 0.0,
                )
                if forecast_2d_pops
                else None
            )
            rec = IrrigationDecisionService().evaluate(
                fao56_output=fao_out,
                forecast=fc_in,
                theta_fc=soil_params.thetaFC.value,
                theta_wp=soil_params.thetaWP.value,
            )
            dr_mm = round(float(rec.root_zone_depletion_mm), 2)
            raw_mm = round(float(rec.readily_available_water_mm), 2)
            taw_mm = round(float(rec.total_available_water_mm), 2)
            ks_val = round(float(rec.water_stress_coefficient_ks), 3)
            decision_status = rec.decision_status.value
            rationale_vi = rec.rationale_vi
        except Exception as exc:
            logger.warning("FAO-56 safety calculation warning: %s", exc)

    interlock_eval = IoTSafetyInterlock.evaluate_control_request(
        device_id="fao56-eval",
        device_type="pump",
        action="on",
        forecast_rain_mm=forecast_rain_48h,
        fao56_dr_mm=dr_mm,
        fao56_raw_mm=raw_mm,
        fao56_taw_mm=taw_mm,
        fao56_decision_status=decision_status,
        fao56_balance_status=balance_status,
        fao56_cumulative_balance_mm=round(today_balance, 1) if has_past_rows else None,
        is_confirmed=True,
        manual_request=True,
    )
    locked = not interlock_eval.get("allowed", True)
    lock_codes = interlock_eval.get("interlocks_triggered") or []

    return {
        "dr_mm": dr_mm,
        "raw_mm": raw_mm,
        "taw_mm": taw_mm,
        "ks": ks_val,
        "decision_status": decision_status,
        "rationale_vi": rationale_vi,
        "cumulative_balance_mm": round(today_balance, 1) if has_past_rows else None,
        "balance_status": balance_status,
        "forecast_rain_48h_mm": forecast_rain_48h,
        "locked": locked,
        "lock_code": lock_codes[0] if lock_codes else None,
        "lock_reason": interlock_eval.get("reason") if locked else None,
    }


async def current_fao56_safety(farm_id) -> dict:
    """Fetch server-owned FAO-56 root-zone water balance & excess-water safety metrics for a farm."""
    from app.core.config import get_settings
    settings = get_settings()
    farm_uuid = UUID(str(farm_id))
    lat = None
    lon = None
    records = None

    async with get_session_context() as db:
        farm = (await db.execute(select(Farm).where(Farm.id == farm_uuid))).scalars().first()
        if farm and farm.latitude is not None and farm.longitude is not None:
            lat, lon = float(farm.latitude), float(farm.longitude)
        cached = (
            await db.execute(
                select(WeatherCache)
                .where(
                    WeatherCache.farm_id == farm_uuid,
                    WeatherCache.fetched_at >= datetime.now(timezone.utc) - timedelta(hours=3),
                )
                .order_by(WeatherCache.fetched_at.desc())
                .limit(1)
            )
        ).scalars().first()
        if cached and isinstance(cached.data, dict):
            src = str(cached.source or cached.data.get("source") or "").upper()
            if not any(flag in src for flag in ("OFFLINE", "MOCK", "SIMULAT", "FALLBACK")):
                records = cached.data.get("daily_records") or []

    # If no fresh cache yet and farm has verified GPS coordinates, fetch live Open-Meteo once and cache it
    if not records and lat is not None and lon is not None:
        try:
            from app.services.weather.service import WeatherService
            weather_svc = WeatherService()
            ds = await weather_svc.primary_provider.get_weather_dataset(lat, lon, past_days=14, forecast_days=7)
            if ds and ds.daily_records:
                await weather_svc._cache_dataset(farm_uuid, ds)
                records = [r.to_dict() for r in ds.daily_records]
        except Exception as exc:
            logger.debug("Live Open-Meteo fetch for FAO-56 interlock skipped: %s", exc)

    if not records or lat is None:
        return {}

    return evaluate_fao56_safety_from_records(
        records=records,
        latitude=lat,
        elevation_m=getattr(settings, "irrigation_elevation_m", 10.0),
    )


async def current_rain(farm_id):
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    target_dates = {today.isoformat(), (today + timedelta(days=1)).isoformat()}
    async with get_session_context() as db:
        cached = (await db.execute(select(WeatherCache).where(WeatherCache.farm_id == UUID(str(farm_id)), WeatherCache.fetched_at >= datetime.now(timezone.utc) - timedelta(hours=3)).order_by(WeatherCache.fetched_at.desc()).limit(1))).scalars().first()
        if not cached or not isinstance(cached.data, dict):
            return None
        records = cached.data.get('daily_records') or []
        forecast_only = [row.get('rain_mm') for row in records if row.get('is_forecast') and str(row.get('date')) in target_dates]
        if len(forecast_only) == 2 and all(isinstance(v, (int, float)) for v in forecast_only):
            return sum(forecast_only)
        # Open-Meteo marks today as is_forecast=False and tomorrow as is_forecast=True
        by_date = {}
        for row in records:
            d_str = str(row.get('date'))
            if d_str in target_dates and isinstance(row.get('rain_mm'), (int, float)):
                by_date[d_str] = float(row['rain_mm'])
        return sum(by_date.values()) if len(by_date) == 2 else None


def approval_display(tool, args, farm, device):
    return {
        'kind':'approval', 'tool_name':tool, 'farm_name':farm.name,
        'device_name':device.name if device else None,
        'channel_id':args.get('channel_id') if tool == 'device.control' else None,
        'pump_action':args.get('action') if tool == 'device.control' else None,
        'title':'Cập nhật GPS' if tool == 'farm_location_update' else ('Bật bơm' if args.get('action') == 'on' else 'Tắt bơm'),
        'current_coordinates':{'latitude':farm.latitude,'longitude':farm.longitude} if tool == 'farm_location_update' else None,
        'proposed_coordinates':{'latitude':args.get('latitude'),'longitude':args.get('longitude')} if tool == 'farm_location_update' else None,
        'duration_minutes':args.get('duration_minutes'), 'reason':args.get('reason'),
        'confirm_label':'Xác nhận cập nhật' if tool == 'farm_location_update' else ('Xác nhận bật bơm' if args.get('action') == 'on' else 'Xác nhận tắt bơm'),
    }


DATA_WARNINGS = {
    'TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS': 'Có khoảng trống dữ liệu telemetry; hệ thống không tự suy diễn trạng thái bật/tắt trong khoảng trống.',
    'HISTORY_TRUNCATED': 'Lịch sử chỉ được truy xuất một phần do đạt giới hạn trang đọc an toàn; đây chưa phải danh sách đầy đủ cho toàn bộ khoảng thời gian.',
    'CONFLICTING_ALIASES': 'Một số khóa telemetry của kênh bơm trả giá trị mâu thuẫn tại cùng thời điểm và đã được bỏ qua để tránh kết luận sai.',
    'INVALID_SAMPLES_IGNORED': 'Một số mẫu có mốc thời gian hoặc giá trị không hợp lệ đã bị bỏ qua.',
    'EVENT_LOG_COMPLETENESS_UNVERIFIED': 'Nguồn dữ liệu dạng sự kiện chuyển trạng thái chưa xác minh được tính liên tục toàn thời gian.',
    'METER_CALIBRATED_FLOW_DISAGREEMENT': 'Thể tích đo từ đồng hồ và ước tính từ lưu lượng hiệu chuẩn có sự chênh lệch; hệ thống ưu tiên số đo đồng hồ.',
    'COUNTER_ROLLOVER_ESTIMATED': 'Đồng hồ lưu lượng quay vòng qua giới hạn modulus; thể tích được ghi nhận dạng ước tính.',
    'KNOWN_PORTION_ONLY_SCENARIO': 'Chỉ đưa phần lượng tưới có đủ căn cứ vào mô hình cân bằng nước.',
}


def translate_data_warning(warning) -> str:
    if not warning:
        return ''
    text = str(warning).strip()
    if not text:
        return ''
    if text in DATA_WARNINGS:
        return DATA_WARNINGS[text]
    if text in MESSAGES:
        return MESSAGES[text]
    # Never show a raw internal code to the user.
    if re.fullmatch(r'[A-Z][A-Z0-9_]{2,}', text):
        return 'Nguồn dữ liệu có cảnh báo kỹ thuật về độ đầy đủ; kết quả chỉ phản ánh phần dữ liệu đã xác minh.'
    return text


def translate_data_warnings(warnings) -> list[str]:
    if not warnings:
        return []
    result = []
    seen = set()
    for w in warnings:
        translated = translate_data_warning(w)
        if translated and translated not in seen:
            seen.add(translated)
            result.append(translated)
    return result
