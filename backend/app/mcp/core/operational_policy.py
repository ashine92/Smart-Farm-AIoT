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
    'BACKEND_TIMER_UNAVAILABLE':'Bộ đếm thời gian backend chưa hoạt động; chưa gửi lệnh. Hãy kiểm tra worker trước khi thử lại.',
    'CONTROL_IN_PROGRESS':'Kênh bơm đang xử lý một lệnh khác. Chưa gửi thêm lệnh.',
    'APPROVAL_REQUIRED_FOR_TIMED_CYCLE':'Chu kỳ bơm cần xác nhận đầy đủ thời lượng từ 1 đến 3600 giây và cả lệnh đảo.',
    'MISSING_CRITICAL_SENSOR_DATA': 'Chưa thể bật bơm vì chưa có dữ liệu độ ẩm đất mới để kiểm tra an toàn. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'INVALID_SENSOR_DATA': 'Chưa thể bật bơm vì dữ liệu cảm biến không hợp lệ. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'SENSOR_OUT_OF_BOUNDS': 'Chưa thể bật bơm vì cảm biến đang báo giá trị bất thường. Bạn hãy kiểm tra cảm biến rồi thử lại.',
    'HIGH_SOIL_MOISTURE_LOCKOUT': 'Chưa thể bật bơm vì đất đang quá ẩm; tưới thêm có thể gây úng.',
    'HEAVY_RAIN_FORECAST': 'Chưa thể bật bơm vì dự báo có mưa lớn.',
    'FORECAST_RAIN_LOCKOUT': 'Chưa thể bật bơm vì dự báo có mưa lớn; tưới thêm có thể gây úng.',
    'INVALID_WEATHER_DATA': 'Chưa thể bật bơm vì dữ liệu thời tiết dùng để kiểm tra an toàn không hợp lệ.',
    'MISSING_WEATHER_DATA':'Chưa thể bật bơm: thiếu dự báo hợp lệ đủ hôm nay và ngày mai theo tọa độ farm. Không coi dữ liệu thiếu là 0 mm.',
    'UNAUTHORIZED_ROLE': 'Bạn không có quyền điều khiển bơm.',
    'FORBIDDEN_SCOPE': 'Bạn không có quyền thao tác với trang trại hoặc bơm này.',
    'INVALID_TARGET': 'Không tìm thấy đối tượng hợp lệ. Vui lòng chọn lại trang trại hoặc bơm.',
    'APPROVAL_REQUIRED': 'Bạn cần xác nhận yêu cầu trong chat trước khi thực hiện.',
    'MAX_DURATION_EXCEEDED': 'Thời lượng bật bơm không hợp lệ hoặc vượt giới hạn an toàn.',
    'CONTROL_MAPPING_MISSING': 'Đã nhận diện thiết bị nhưng chưa có mapping điều khiển bơm hợp lệ. Telemetry trạng thái không cấp quyền RPC.',
    'CONTROL_MAPPING_INVALID': 'Cấu hình kênh/RPC của thiết bị thiếu trường, sai kiểu hoặc không khớp đích ThingsBoard. Quản trị viên hãy kiểm tra tại Quản lý thiết bị; chưa gửi lệnh.',
    'CONTROL_MAPPING_CHANGED': 'Mapping điều khiển đã thay đổi sau khi hiển thị. Vui lòng tạo yêu cầu xác nhận mới.',
    'TIMED_CONTROL_UNSUPPORTED': 'Đích điều khiển chưa hỗ trợ tự tắt an toàn theo thời lượng. Chưa gửi lệnh; hãy kiểm tra cấu hình thiết bị.',
    'DEVICE_TRANSPORT_UNCONFIGURED': 'Bơm chưa có ThingsBoard ID cho đích điều khiển.',
    'NO_PUMP_CAPABILITY': 'Thiết bị chưa có mapping hoặc telemetry hợp lệ cho kênh bơm. Hãy kiểm tra cấu hình trạm.',
    'PUMP_CHANNEL_REQUIRED': 'Cần chọn đúng kênh bơm trên thiết bị trước khi xem lịch sử.',
    'PUMP_HISTORY_SOURCE_UNCONFIGURED': 'Đã nhận diện bơm nhưng chưa có ThingsBoard ID để đọc lịch sử trạng thái.',
    'TELEMETRY_TIMEOUT': 'Dịch vụ telemetry quá thời gian; chưa đọc được lịch sử bơm. Vui lòng thử lại khi dịch vụ sẵn sàng.',
    'TELEMETRY_SERVICE_UNAVAILABLE': 'Dịch vụ telemetry chưa sẵn sàng; chưa đọc được lịch sử bơm. Vui lòng kiểm tra kết nối rồi thử lại.',
    'TELEMETRY_INVALID_RESPONSE': 'Dịch vụ telemetry trả dữ liệu không hợp lệ; chưa thể xác minh lịch sử.',
    'INVALID_HISTORY_WINDOW': 'Khoảng thời gian lịch sử chưa hợp lệ; hãy chọn khoảng từ 1 giờ đến 31 ngày.',
    'FORBIDDEN_PERMISSION': 'Bạn không có quyền đọc dữ liệu này.',
}

WARNING_MESSAGES = {
    'TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS': (
        'Dữ liệu telemetry có khoảng thưa hoặc ngắt quãng nên hệ thống chỉ hiển thị các mẫu thực tế đã nhận, '
        'không suy đoán số lần bật/tắt trong khoảng trống.'
    ),
    'HISTORY_TRUNCATED': (
        'Lịch sử chỉ được truy xuất một phần do đạt giới hạn trang đọc an toàn; đây chưa phải danh sách đầy đủ cho toàn bộ khoảng thời gian.'
    ),
    'CONFLICTING_ALIASES': (
        'Một số khóa telemetry của kênh bơm trả giá trị mâu thuẫn tại cùng thời điểm và đã được bỏ qua để tránh kết luận sai.'
    ),
    'INVALID_SAMPLES_IGNORED': (
        'Một số bản ghi telemetry không hợp lệ đã được loại bỏ khi tổng hợp lịch sử.'
    ),
}


def translate_data_warning(code_or_text):
    """Map technical warning/error codes to user-facing Vietnamese without leaking raw internal codes."""
    if not code_or_text:
        return ''
    raw = str(code_or_text).strip()
    if not raw:
        return ''
    if raw in WARNING_MESSAGES:
        return WARNING_MESSAGES[raw]
    if raw in MESSAGES:
        return MESSAGES[raw]
    import re
    if re.fullmatch(r'[A-Z][A-Z0-9_]{2,}', raw):
        return 'Nguồn dữ liệu có cảnh báo kỹ thuật về độ đầy đủ; kết quả dưới đây chỉ phản ánh phần dữ liệu đã xác minh.'
    return raw


def translate_data_warnings(warnings):
    """Return deduplicated user-facing Vietnamese notes for a sequence of warning codes/strings."""
    seen = set()
    translated = []
    for item in warnings or ():
        msg = translate_data_warning(item)
        if msg and msg not in seen:
            seen.add(msg)
            translated.append(msg)
    return translated


def public_error(code, message=None):
    ctx = current_tool_context.get()
    request_id = getattr(ctx, 'request_id', None)
    logger.warning('operational_block code=%s request_id=%s', code, request_id)
    return MCPToolResult(content=[{'type': 'text', 'text': __import__('json').dumps({'status':'error', 'error_code':code, 'message':message or MESSAGES.get(code, 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.'), 'request_id':request_id}, ensure_ascii=False)}], isError=True)


def is_pump(device):
    from app.services.pump_sources import standalone_pump
    return standalone_pump(device)


async def load_target(tool, args, ctx):
    if tool == 'pump.get_history' and not {'device.view', 'telemetry.view'} <= set(ctx.permissions or set()):
        raise ValueError('FORBIDDEN_PERMISSION')
    try:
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
            if tool == 'device.control':
                from app.services.pump_control_mapping import control_binding, mapping_issues
                if mapping_issues(device): raise ValueError('CONTROL_MAPPING_INVALID')
                binding = control_binding(device, args.get('channel_id'))
                if not binding:
                    raise ValueError('CONTROL_MAPPING_MISSING')
                if not binding.get('tb_device_id'):
                    raise ValueError('DEVICE_TRANSPORT_UNCONFIGURED')
                if args.get('control_binding_hash') and args['control_binding_hash'] != binding['fingerprint']:
                    raise ValueError('CONTROL_MAPPING_CHANGED')
            if tool == 'pump.get_history':
                from app.services.pump_sources import discover_channels
                channels = await discover_channels(device)
                if not channels:
                    raise ValueError('NO_PUMP_CAPABILITY')
                if args.get('channel_id') and not any(c['id'] == args['channel_id'] for c in channels):
                    raise ValueError('NO_PUMP_CAPABILITY')
                if len(channels) > 1 and not args.get('channel_id'):
                    raise ValueError('PUMP_CHANNEL_REQUIRED')
        if tool in {'device.control', 'pump.get_history'} and not device:
            raise ValueError('INVALID_TARGET')
        return farm, device


async def current_safety(farm_id,device_id=None):
    # Never accept model/user-supplied moisture as a substitute for fresh telemetry.
    async with get_session_context() as db:
        from app.core.config import settings
        from app.services.safety_inputs import fresh_vwc
        now=datetime.now(timezone.utc)
        stmt=select(Telemetry,Device).join(Device,Telemetry.device_id==Device.id).where(Telemetry.farm_id==UUID(str(farm_id)),Device.farm_id==UUID(str(farm_id)))
        if not device_id:return None
        stmt=stmt.where(Device.id==UUID(str(device_id)))
        row=(await db.execute(stmt.order_by(Telemetry.recorded_at.desc()).limit(1))).first()
        if not row:return None
        reading,device=row
        value=fresh_vwc(reading.soil_moisture,reading.recorded_at,device.metadata_,now,settings.safety_sensor_max_age_seconds)
        from app.citations.provenance import record_source
        record_source('safety_telemetry','Telemetry dùng kiểm tra an toàn',provider='database',
            state='measured' if value is not None else 'not_verified',scope={'farm_id':str(farm_id),'device_id':str(device_id)},
            data_time=reading.recorded_at.isoformat() if reading.recorded_at else None,
            fields=[{'parameter':'soil_moisture','value':reading.soil_moisture,'unit':'% VWC (metadata xác nhận)' if value is not None else 'raw %, chưa xác minh VWC'}],
            limitations=[] if value is not None else ['Dữ liệu không đáp ứng độ mới/chất lượng/calibration metadata cho interlock.'])
        return value


async def current_rain(farm_id):
    from app.core.config import settings
    from app.services.safety_inputs import forecast_calendar_rain
    async with get_session_context() as db:
        cached = (await db.execute(select(WeatherCache).where(WeatherCache.farm_id == UUID(str(farm_id)), WeatherCache.fetched_at >= datetime.now(timezone.utc) - timedelta(hours=3)).order_by(WeatherCache.fetched_at.desc()).limit(1))).scalars().first()
        if not cached or not isinstance(cached.data, dict):
            return None
        farm=await db.get(Farm,UUID(str(farm_id)))
        if not farm:return None
        value=forecast_calendar_rain(cached.data,cached.fetched_at,farm.latitude,farm.longitude,datetime.now(timezone.utc),settings.safety_weather_max_age_seconds)
        from app.citations.provenance import record_source
        record_source('safety_forecast','Mưa dự báo dùng kiểm tra an toàn',provider=cached.source,state='forecast_model',
            scope={'farm_id':str(farm_id),'latitude':farm.latitude,'longitude':farm.longitude,'cache_fetched_at':str(cached.fetched_at),'window':'Hôm nay và ngày mai theo Asia/Ho_Chi_Minh'},
            fields=[{'parameter':'forecast_rain_mm','value':value,'unit':'mm'}],
            limitations=['Tổng theo hai ngày lịch; không phải số đo mưa tại ruộng.'])
        return value


def approval_display(tool, args, farm, device):
    from app.services.pump_control_mapping import control_binding
    binding = control_binding(device,args.get('channel_id')) if tool == 'device.control' and device else None
    return {
        'kind':'approval', 'farm_name':farm.name,
        'tool_name':tool, 'pump_action':args.get('action') if tool == 'device.control' else None,
        'timed_control_configured':bool(binding and binding.get('supports_timed_control')),
        'backend_timed_control':tool == 'device.control',
        'reversal_action':('off' if args.get('action')=='on' else 'on') if tool=='device.control' and args.get('duration_minutes') else None,
        'device_name':device.name if device else None,
        'title':'Cập nhật GPS' if tool == 'farm_location_update' else ('Bật bơm' if args.get('action') == 'on' else 'Tắt bơm'),
        'current_coordinates':{'latitude':farm.latitude,'longitude':farm.longitude} if tool == 'farm_location_update' else None,
        'proposed_coordinates':{'latitude':args.get('latitude'),'longitude':args.get('longitude')} if tool == 'farm_location_update' else None,
        'duration_minutes':args.get('duration_minutes'), 'reason':args.get('reason'),
        'channel_id': args.get('channel_id'),
        'confirm_label':'Xác nhận cập nhật' if tool == 'farm_location_update' else ('Xác nhận bật bơm' if args.get('action') == 'on' else 'Xác nhận tắt bơm'),
    }
