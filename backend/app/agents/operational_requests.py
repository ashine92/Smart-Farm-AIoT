"""Resolve current-turn operational slots against authenticated farm inventory."""
import json
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import UUID

from app.agents.farm_lookup import valid_farm_id
from app.core.action_confirmation import create_pending_action, get_pending_action

logger = logging.getLogger(__name__)


def number_vi(text):
    value = text.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", value):
        value = value.replace('.', '')
    return float(value.replace(',', '.'))


def irrigation_slots(query):
    slots = {"date": datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()}
    area = re.search(r"([\d.,]+)\s*(m²|m2|ha)\b", query, re.I)
    flow = re.search(r"([\d.,]+)\s*m[³3]\s*/\s*(?:giờ|h)\b", query, re.I)
    if area:
        slots['irrigated_area_m2'] = number_vi(area[1]) * (10000 if area[2].lower() == 'ha' else 1)
    if flow:
        slots['flow_rate_m3_h'] = number_vi(flow[1])
    return slots


def operation_for_query(query, image_data=None):
    q = query.lower()
    if image_data:
        return 'classify_pineapple_disease'
    if ('gps' in q or 'tọa độ' in q or 'vĩ độ' in q) and any(x in q for x in ('cập nhật', 'đổi', 'update')):
        return 'farm_location_update'
    if ('bơm' in q or 'pump' in q) and ('lịch sử' in q or 'history' in q):
        return 'pump.get_history'
    if re.search(r'(?:bật|tắt|mở|đóng|turn on|turn off|start|stop)\s+(?:the\s+)?(?:máy\s+)?(?:bơm|pump)', q) and not re.search(r'có nên|nên.*không|should', q):
        return 'device.control'
    if re.search(r'(?:có\s*cần\s*tưới|cần\s*tưới\s*không|phân\s*tích.*tưới|nhu\s*cầu\s*tưới|irrigation need)', q):
        if re.search(r'so sánh|compare|trạm|stations|dự báo|forecast', q):
            return None  # Keep explicit multi-tool workflows intact.
        return 'irrigation.analyze_need'
    return None


def pump_device(device):
    # Generic actuators/gateways/sensors are not evidence that a device is a pump.
    return device.device_type.lower() in {'pump', 'irrigation_pump', 'pump_controller'} or (device.device_type.lower() == 'actuator' and ('pump' in device.name.lower() or 'bơm' in device.name.lower()))


def selection(tool, args, ctx, choices, title, field):
    action_id = create_pending_action(tool, dict(args), str(ctx.user_id), args.get('farm_id'), ctx.conversation_id)
    pending = get_pending_action(action_id)
    pending.interaction = {
        'kind': 'selection', 'action_id': action_id, 'status': pending.status,
        'title': title, 'field': field, 'choices': choices,
        'farm_id': args.get('farm_id'),
        'session_id': ctx.conversation_id,
        'confirm_label': 'Xem lịch sử' if tool == 'pump.get_history' else 'Tiếp tục',
        'expires_at': pending.expires_at.isoformat(),
    }
    return pending.interaction


def resolve_target(tool, args, ctx, inventory, query='', require_selection=False):
    """Returns (arguments, interaction, error); never consults conversation history."""
    args = dict(args)
    allowed = set(ctx.allowed_farm_ids or [])
    farms = [f for f in inventory.farms if f.id in allowed]
    supplied = args.get('farm_id')
    if supplied is not None and not valid_farm_id(supplied):
        return args, None, 'Mã trang trại không hợp lệ. Vui lòng chọn lại trang trại.'
    if supplied:
        farm = next((f for f in farms if str(f.id) == str(supplied)), None)
        if not farm:
            return args, None, 'Bạn không có quyền truy cập trang trại được yêu cầu.'
    else:
        farm = next((f for f in farms if f.id == ctx.active_farm_id), None)
        if not farm and len(farms) == 1:
            farm = farms[0]
        if not farm:
            if not farms:
                return args, None, 'Bạn chưa được cấp quyền truy cập trang trại nào.'
            return args, selection(tool, args, ctx, [{'id': str(f.id), 'label': f.name, 'farm_name': f.name} for f in farms], 'Chọn trang trại cho yêu cầu này', 'farm_id'), None
    args['farm_id'] = str(farm.id)
    if tool not in {'pump.get_history', 'device.control'}:
        return args, None, None
    devices = [d for d in inventory.devices if d.farm_id == farm.id and pump_device(d)]
    device_id = args.get('device_id')
    explicit_device = re.search(r'device_id\s*[=:]\s*([^\s\],;]+)', query, re.I) if query else None
    if explicit_device:
        device_id = explicit_device[1]
    if device_id in ('', '<device_id>', 'null'):
        device_id = None
    # An explicit device from this turn wins over the current UI selection.
    if not device_id and query:
        from app.agents.unified_router import EntityVerifier
        raw_ids = re.findall(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b', re.sub(r'\[farm_id=[^\]]+\]', '', query))
        if len(set(raw_ids)) > 1:
            return args, None, 'Vui lòng chỉ định một bơm cho yêu cầu này.'
        if raw_ids:
            device_id = raw_ids[0]
        mention = None if device_id else EntityVerifier.extract_device_mention(query)
        if mention and mention != '<device_id>':
            matches = [d for d in devices if d in EntityVerifier.match_devices(mention, inventory)]
            if len(matches) != 1:
                return args, None, 'Không tìm thấy bơm được chỉ định trong trang trại thuộc quyền truy cập.'
            device_id = str(matches[0].id)
        elif not device_id:
            for d in devices:
                if d.name.casefold() in query.casefold():
                    if device_id:
                        return args, None, 'Có nhiều bơm được nhắc đến. Vui lòng chọn một bơm.'
                    device_id = str(d.id)
    if not device_id:
        device_id = ctx.selected_device_id
    if device_id:
        device = next((d for d in devices if str(d.id) == str(device_id) or d.tb_id == str(device_id)), None)
        if not device:
            return args, None, 'Bơm đã chọn không thuộc trang trại này hoặc bạn không có quyền truy cập.'
    elif len(devices) == 1 and not require_selection:
        device = devices[0]
    else:
        if not devices:
            return args, None, f'Trang trại {farm.name} chưa có bơm phù hợp được đăng ký.'
        return args, selection(tool, args, ctx, [{'id': str(d.id), 'label': d.name, 'farm_name': farm.name} for d in devices], 'Chọn bơm cho yêu cầu này', 'device_id'), None
    args['device_id'] = str(device.id)
    return args, None, None


def plan_operation(query, ctx, inventory, snapshot, image_data=None, selected_tools=None):
    from app.agents.unified_router import PreLLMRouteDecision, RouteMode, EntityVerifier
    tool = operation_for_query(query, image_data)
    if not tool:
        return None
    entry = snapshot.resolve(tool)
    if not entry or not entry.enabled or not entry.in_active_catalog or (entry.tool.required_permission and entry.tool.required_permission not in ctx.permissions) or (selected_tools is not None and tool not in selected_tools):
        return PreLLMRouteDecision(RouteMode.DENY, 'OPERATIONAL', f'PERMISSION_DENIED:{tool}', response_message='Bạn chưa có quyền dùng chức năng này hoặc chức năng đang tạm ngừng.')
    args = {}
    if tool == 'classify_pineapple_disease':
        if ctx.active_farm_id and ctx.active_farm_id not in (ctx.allowed_farm_ids or set()):
            return PreLLMRouteDecision(RouteMode.DENY, 'IMAGE_ANALYSIS', 'IMAGE_FARM_OUT_OF_SCOPE', response_message='Bạn không có quyền sử dụng ngữ cảnh trang trại này.')
        args = {'image_data': image_data}
        if ctx.active_farm_id:
            args['farm_id'] = str(ctx.active_farm_id)
        return PreLLMRouteDecision(RouteMode.DIRECT_TOOL, 'IMAGE_ANALYSIS', 'CURRENT_TURN_IMAGE', primary_tool_name=tool, resolved_arguments=args)
    if tool == 'farm_location_update':
        lat = re.search(r'vĩ\s*độ\s*([+-]?[\d.,]+)', query, re.I)
        lon = re.search(r'kinh\s*độ\s*([+-]?[\d.,]+)', query, re.I)
        if not lat or not lon:
            return PreLLMRouteDecision(RouteMode.CLARIFY, 'GPS_UPDATE', 'GPS_COORDINATES_MISSING', response_message='Vui lòng cung cấp cả vĩ độ và kinh độ cần cập nhật.')
        reason = re.search(r'lý\s*do\s*[:：]?\s*(.+)', query, re.I)
        try:
            args.update(latitude=float(lat[1].rstrip('.,').replace(',', '.')), longitude=float(lon[1].rstrip('.,').replace(',', '.')), reason=reason[1].strip(" .‘’'\"“”") if reason else 'Theo yêu cầu người dùng')
        except ValueError:
            return PreLLMRouteDecision(RouteMode.CLARIFY, 'GPS_UPDATE', 'INVALID_COORDINATES', response_message='Tọa độ chưa hợp lệ. Vui lòng kiểm tra lại vĩ độ và kinh độ.')
    elif tool == 'pump.get_history':
        days = re.search(r'(\d+)\s*(?:ngày|days)', query, re.I)
        args['days'] = int(days[1]) if days else 7
    elif tool == 'device.control':
        duration = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:phút|minutes)', query, re.I)
        args['action'] = 'off' if re.search(r'tắt|đóng|turn off|stop', query, re.I) else 'on'
        if duration:
            args['duration_minutes'] = float(duration[1].replace(',', '.'))
    else:
        args.update(irrigation_slots(query))
    farm_tag = re.search(r'farm_id\s*[=:]\s*([^\s\],;]+)', query, re.I)
    mentioned = EntityVerifier.match_mentioned_farms(query, inventory)
    if farm_tag:
        args['farm_id'] = farm_tag[1]
    elif len(mentioned) == 1:
        args['farm_id'] = str(mentioned[0].id)
    elif len(mentioned) > 1:
        return PreLLMRouteDecision(RouteMode.CLARIFY, 'OPERATIONAL', 'AMBIGUOUS_FARM', response_message='Vui lòng chỉ định một trang trại cho yêu cầu này.')
    # Raw farm UUIDs in the request must not fall back to the selected farm.
    elif tool not in {'device.control', 'pump.get_history'}:
        ids = re.findall(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b', query)
        if ids:
            args['farm_id'] = ids[0]
    args, interaction, error = resolve_target(tool, args, ctx, inventory, query)
    logger.info('operational_route tool=%s outcome=%s request_id=%s', tool, 'deny' if error else 'selection' if interaction else 'ready', ctx.request_id)
    intent = {'device.control':'DEVICE_CONTROL','irrigation.analyze_need':'IRRIGATION_ANALYSIS'}.get(tool, 'OPERATIONAL')
    return PreLLMRouteDecision(RouteMode.CLARIFY if interaction or error else RouteMode.DIRECT_TOOL, intent, 'CURRENT_TURN_OPERATION', primary_tool_name=tool if not interaction and not error else None, resolved_arguments=args, missing_fields=[interaction['field']] if interaction else ['device_id'] if error and tool in {'device.control','pump.get_history'} else [], response_message=error or ('Vui lòng chọn đối tượng để tiếp tục yêu cầu.' if interaction else None), interaction=interaction, needs_confirmation=tool in {'device.control', 'farm_location_update'})


def interaction_event(payload):
    return '[CHAT_INTERACTION]' + json.dumps(payload, ensure_ascii=False) + '[/CHAT_INTERACTION]'
