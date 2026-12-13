"""Server-owned target validation, fresh safety data and public error messages."""
import logging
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
    'MISSING_CRITICAL_SENSOR_DATA': 'Chưa thể bật bơm vì chưa có dữ liệu độ ẩm đất mới để kiểm tra an toàn. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'INVALID_SENSOR_DATA': 'Chưa thể bật bơm vì dữ liệu cảm biến không hợp lệ. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'SENSOR_OUT_OF_BOUNDS': 'Chưa thể bật bơm vì cảm biến đang báo giá trị bất thường. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'HIGH_SOIL_MOISTURE_LOCKOUT': 'Chưa thể bật bơm vì đất đang quá ẩm; tưới thêm có thể gây úng.',
    'HEAVY_RAIN_FORECAST': 'Chưa thể bật bơm vì dự báo có mưa lớn.',
    'FORECAST_RAIN_LOCKOUT': 'Chưa thể bật bơm vì dự báo có mưa lớn; tưới thêm có thể gây úng.',
    'INVALID_WEATHER_DATA': 'Chưa thể bật bơm vì dữ liệu thời tiết dùng để kiểm tra an toàn không hợp lệ.',
    'UNAUTHORIZED_ROLE': 'Bạn không có quyền điều khiển bơm.',
    'FORBIDDEN_SCOPE': 'Bạn không có quyền thao tác với trang trại hoặc bơm này.',
    'INVALID_TARGET': 'Không tìm thấy đối tượng hợp lệ. Vui lòng chọn lại trang trại hoặc bơm.',
    'APPROVAL_REQUIRED': 'Bạn cần xác nhận yêu cầu trong chat trước khi thực hiện.',
    'MAX_DURATION_EXCEEDED': 'Thời lượng bật bơm không hợp lệ hoặc vượt giới hạn an toàn.',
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
        farm_id = UUID(str(args.get('farm_id') or ctx.active_farm_id))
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
            if not device or device.farm_id != farm_id or (tool=='device.control' and not is_pump(device)):
                raise ValueError('FORBIDDEN_SCOPE')
            # Read capability is verified by observed_pump_history/discover_channels.
            # A readable relay on a sensor station does not grant control rights.
        if tool == 'device.control' and not device:
            raise ValueError('INVALID_TARGET')
        return farm, device


async def current_safety(farm_id):
    # Never accept model/user-supplied moisture as a substitute for fresh telemetry.
    async with get_session_context() as db:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
        value = (await db.execute(select(Telemetry.soil_moisture).where(Telemetry.farm_id == UUID(str(farm_id)), Telemetry.recorded_at >= cutoff, Telemetry.soil_moisture.is_not(None)).order_by(Telemetry.recorded_at.desc()).limit(1))).scalar()
        return value


async def current_rain(farm_id):
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    async with get_session_context() as db:
        cached = (await db.execute(select(WeatherCache).where(WeatherCache.farm_id == UUID(str(farm_id)), WeatherCache.fetched_at >= datetime.now(timezone.utc) - timedelta(hours=3)).order_by(WeatherCache.fetched_at.desc()).limit(1))).scalars().first()
        if not cached or not isinstance(cached.data, dict):
            return None
        records = cached.data.get('daily_records') or []
        values = [row.get('rain_mm') for row in records if row.get('is_forecast') and str(row.get('date')) in {today.isoformat(), (today + timedelta(days=1)).isoformat()}]
        return sum(values) if values and all(isinstance(value, (int, float)) for value in values) else None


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
    'HISTORY_TRUNCATED': 'Kết quả lịch sử đã được giới hạn theo kích thước trang dữ liệu.',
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
    return DATA_WARNINGS.get(text, text)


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
