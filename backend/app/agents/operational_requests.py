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


def explicit_location_name(query):
    """An update reason is never a new address or a farm display name."""
    match=re.search(r'(?:địa chỉ(?: mới)?|tên địa điểm(?: mới)?|location_name)\s*(?:thành|là|[:=])\s*(?:[“\"‘\']([^”\"’\']+)[”\"’\']|([^,;\n]+))',query,re.I)
    return (match[1] or match[2]).strip(' .') if match else None


def irrigation_slots(query):
    slots = {"date": datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()}
    area = re.search(r"([+-]?[\d.,]+)\s*(m²|m2|ha)\b", query, re.I)
    flow = re.search(r"([+-]?[\d.,]+)\s*m[³3]\s*/\s*(?:giờ|h)\b", query, re.I)
    if area:
        slots['irrigated_area_m2'] = number_vi(area[1]) * (10000 if area[2].lower() == 'ha' else 1)
    if flow:
        slots['flow_rate_m3_h'] = number_vi(flow[1])
    return slots


def operation_for_query(query, image_data=None):
    q = query.lower()
    if image_data:
        return 'classify_pineapple_disease'
    if ('gps' in q or 'tọa độ' in q or 'vĩ độ' in q) and any(x in q for x in ('cập nhật', 'đổi', 'thay đổi', 'chỉnh', 'sửa', 'update', 'change')):
        return 'farm_location_update'
    if ('bơm' in q or 'pump' in q) and ('lịch sử' in q or 'history' in q or 'xem lại' in q):
        return 'pump.get_history'
    if re.search(r'(?:bật|tắt|mở|đóng|turn on|turn off|start|stop)\s+(?:the\s+)?(?:(?:máy|nút|công\s*tắc)\s+)?(?:bơm|pump)', q) and not re.search(r'có nên|nên.*không|should', q):
        return 'device.control'
    if irrigation_request(q):
        if re.search(r'so sánh|compare|trạm|stations|dự báo|forecast|bón\s*phân|phân\s*bón|thông\s*số|cảm\s*biến|báo\s*cáo', q):
            return None  # Keep explicit multi-tool workflows intact.
        return 'irrigation.analyze_need'
    return None


def irrigation_request(query):
    from app.agents.action_contract import words
    from app.agents.intent_router import is_agronomic_irrigation_guideline_query
    if is_agronomic_irrigation_guideline_query(query):
        return False
    q = words(query)
    if 'tinh lai' in q.split() or 'tinh lai' in q:
        if any(p in q for p in ('thoi luong', 'luong nuoc', 'thoi gian tuoi')) and any(
                p in q for p in ('luu luong', 'dien tich', 'tuoi', 'bom')):
            return True
    return any(p in q for p in (
        'can bang nuoc', 'nhu cau tuoi', 'co can tuoi', 'co nen tuoi', 'can tuoi bao nhieu',
        'phan tich tuoi', 'thoi gian tuoi', 'luong nuoc tuoi', 'irrigation need', 'water balance',
        'khi nao can tuoi', 'khi nao toi can tuoi', 'khi nao nen tuoi', 'khi nao tuoi cay',
        'bao gio can tuoi', 'bao gio toi can tuoi', 'bao gio tuoi',
    ))


def unavailable_capabilities(query, tools, registry=None):
    from app.agents.action_contract import words
    if registry is None:
        from app.mcp.core.tool_registry import tool_registry as registry
    q = words(query); tools = set(tools); missing = []
    operations={getattr(registry.get_tool(t),'operation_kind',None) for t in tools}
    if 'email' in q and any(v in q.split() for v in ('gui', 'send')) and 'email_send' not in operations and 'notification.send' not in tools:
        missing.append('gửi email')
    if 'web' in q and any(v in q.split() for v in ('tim', 'search')) and 'web.search' not in tools and 'web_search' not in operations:
        missing.append('tìm web')
    return missing


def pump_device(device):
    # Generic actuators/gateways/sensors are not evidence that a device is a pump.
    from app.services.pump_sources import standalone_pump
    return standalone_pump(device)


def selection(tool, args, ctx, choices, title, field):
    action_id = create_pending_action(tool, dict(args), str(ctx.user_id), args.get('farm_id'), ctx.conversation_id)
    pending = get_pending_action(action_id)
    pending.evaluation_case_key = getattr(ctx, '_evaluation_case_key', None)
    pending.target_resolution = dict(getattr(ctx, '_target_request', {}) or {})
    pending.previous_target = dict(getattr(ctx, '_previous_target', {}) or {})
    state = pending.target_resolution
    reason = ('TARGET_CHANGE_SELECTION' if state.get('mode') == 'different' else
              'INHERITED_TARGET_INCOMPATIBLE' if state.get('context_source') == 'inherited_target_incompatible' else
              'AMBIGUOUS_TARGET' if len(choices)>1 else 'MISSING_TARGET')
    pending.interaction = {
        'kind': 'selection', 'action_id': action_id, 'status': pending.status,
        'title': title, 'field': field, 'choices': choices,
        'farm_id': args.get('farm_id'),
        'tool_name': tool,
        'pump_action': args.get('action') if tool == 'device.control' else None,
        'duration_minutes': args.get('duration_minutes') if tool == 'device.control' else None,
        'session_id': ctx.conversation_id,
        'confirm_label': 'Xem lịch sử' if tool == 'pump.get_history' else 'Tiếp tục',
        'expires_at': pending.expires_at.isoformat(),
        'reason_code': reason,
    }
    return pending.interaction


def resolve_target(tool, args, ctx, inventory, query='', require_selection=False):
    """Resolve a capability/identity, never a tool. History text is not authority."""
    from app.agents.target_resolution import ResolutionFailure, reference_intent
    from app.services.pump_control_mapping import control_bindings, mapping_issues, CONFIG_HELP
    def fail(code, message): return args, None, ResolutionFailure(code, message)
    args = dict(args)
    read = tool == 'pump.get_history'
    if read:
        if not {'device.view', 'telemetry.view'} <= set(ctx.permissions or set()):
            return fail('FORBIDDEN_PERMISSION', 'Bạn không có quyền xem thiết bị hoặc dữ liệu telemetry của bơm.')
        from app.services.pump_sources import freeze_history_window
        args = freeze_history_window(args)
    farms = [f for f in inventory.farms if f.id in (ctx.allowed_farm_ids or set())]
    supplied = args.get('farm_id')
    if supplied is not None and not valid_farm_id(supplied):
        return fail('INVALID_TARGET', 'Mã trang trại không hợp lệ. Vui lòng chọn lại trang trại.')
    if supplied:
        farm = next((f for f in farms if str(f.id) == str(supplied)), None)
        if not farm: return fail('FORBIDDEN_SCOPE', 'Bạn không có quyền truy cập trang trại được yêu cầu.')
    else:
        farm = next((f for f in farms if f.id == ctx.active_farm_id), None)
        if not farm and len(farms) == 1: farm = farms[0]
        if not farm:
            if not farms: return fail('FORBIDDEN_SCOPE', 'Bạn chưa được cấp quyền truy cập trang trại nào.')
            return args, selection(tool, args, ctx, [{'id':str(f.id),'label':f.name,'farm_name':f.name} for f in farms], 'Chọn trang trại cho yêu cầu này', 'farm_id'), None
    args['farm_id'] = str(farm.id)
    if tool not in {'pump.get_history', 'device.control'}: return args, None, None
    scoped = [d for d in inventory.devices if d.farm_id == farm.id]
    devices = [d for d in scoped if pump_device(d) or getattr(d,'pump_channels',())] if read else [d for d in scoped if control_bindings(d)]
    intent = dict(getattr(ctx, '_target_request', {}) or reference_intent(query))
    if query: intent.update(reference_intent(query))
    reference = getattr(ctx, '_previous_target', {}) or {}
    if reference.get('farm_id') != str(farm.id): reference = {}
    changing = intent.get('mode') == 'different'
    resolved_selection = intent.get('selection_resolved', False)
    def eligible_channels(d):
        values = list(getattr(d,'pump_channels',()) or [{'id':'pump','label':'Bơm'}]) if read else [dict(b,id=b['channel_id']) for b in control_bindings(d)]
        if changing and reference and intent.get('scope')=='channel' and str(d.id)==reference.get('device_id'):
            values = [c for c in values if c['id'] != reference.get('channel_id')]
        return values
    ctx._target_request = intent
    device_id = args.get('device_id')
    source = 'action_selection' if device_id and resolved_selection else 'model_argument' if device_id else 'unspecified'
    explicit = re.search(r'device_id\s*[=:]\s*([^\s\],;]+)', query, re.I) if query else None
    clean_query = re.sub(r'\[?\bfarm_id\s*[=:]\s*[^\s\],;]+\]?', '', query, flags=re.I)
    ids = re.findall(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b', clean_query)
    named = [d for d in scoped if any(re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)', query, re.I)
             for name in (d.name, *getattr(d,'aliases',())) if isinstance(name,str) and len(name)>1)] if query else []
    if query and not explicit and not ids and not named:
        from app.agents.unified_router import EntityVerifier
        cue = EntityVerifier.extract_device_mention(query)
        if cue and cue != '<device_id>':
            named = EntityVerifier.match_devices(cue, inventory, farm_scope={farm.id})
    is_explicit = bool(explicit or ids or named)
    if explicit:
        device_id, source = explicit[1], 'current_request_id'
    elif len(set(ids)) > 1 or len(named) > 1:
        matches = [d for d in scoped if str(d.id) in ids or d.tb_id in ids] if ids else named
        if not matches or any(d not in devices for d in matches) or (ids and any(not any(str(d.id)==value or d.tb_id==value for d in matches) for value in ids)):
            return fail('INVALID_TARGET', 'Có đối tượng không hợp lệ hoặc không có capability phù hợp. Vui lòng kiểm tra các đối tượng đã chỉ định.')
        return args, selection(tool,args,ctx,[{'id':str(d.id),'label':d.name,'farm_name':farm.name} for d in matches], 'Chọn một đối tượng trong yêu cầu', 'device_id'), None
    elif ids:
        device_id, source = ids[0], 'current_request_id'
    elif named:
        device_id, source = str(named[0].id), 'current_request_name'
    elif changing and not resolved_selection:
        device_id, source = None, 'reference_change'
        args.pop('channel_id', None)
    elif not device_id:
        device_id = ctx.selected_device_id
        source = 'ui_selection' if device_id else source
        if not device_id and reference:
            device_id, source = reference['device_id'], 'verified_session_execution'
            if read and not args.get('channel_id'): args['channel_id'] = reference.get('channel_id', 'pump')
    if device_id in ('', '<device_id>', 'null'):
        return fail('INVALID_TARGET', 'Mã thiết bị không hợp lệ. Vui lòng chọn lại nguồn bơm.')
    ctx._target_request = {**intent, 'context_source':source, 'requested_device_id':str(device_id) if device_id else None,
                           'capability':'history_read' if read else 'pump_control', 'reference':reference}
    if changing and reference:
        if intent.get('scope') == 'device':
            devices = [d for d in devices if str(d.id) != reference['device_id']]
        else:
            devices = [d for d in devices if eligible_channels(d)]
    device = None
    if device_id:
        # Internal device_id wins in its own namespace; TB IDs are aliases only
        # when no internal match exists, and an ambiguous alias is not selected.
        known = next((d for d in scoped if str(d.id)==str(device_id)), None)
        aliases = [d for d in scoped if d.tb_id==str(device_id)]
        if known is None and len(aliases)>1:
            return fail('AMBIGUOUS_TARGET', 'ThingsBoard ID đang ánh xạ nhiều thiết bị. Hãy kiểm tra mapping hoặc chỉ định UUID nội bộ.')
        known = known or (aliases[0] if aliases else None)
        if not known:
            try: UUID(str(device_id))
            except (ValueError, TypeError):
                return fail('INVALID_TARGET', 'Mã thiết bị không đúng định dạng. Vui lòng chọn lại thiết bị.')
            return fail('DEVICE_FARM_MISMATCH', 'Bơm đã chọn không thuộc trang trại này hoặc bạn không có quyền truy cập.')
        device = next((d for d in devices if d.id == known.id), None)
        if not device:
            if not read and not is_explicit and not resolved_selection:
                device_id = None  # Inherited read target is not a control selection.
                source = 'inherited_target_incompatible'
                ctx._target_request.update(context_source=source, incompatible_device_id=str(known.id))
            elif changing:
                return fail('REFERENCE_TARGET_EXCLUDED', 'Trạm vừa dùng không phải trạm khác. Vui lòng chọn lại.')
            elif read and getattr(known,'pump_resolution_error',None):
                return fail('TELEMETRY_SERVICE_UNAVAILABLE', 'Dịch vụ telemetry chưa sẵn sàng; chưa thể xác minh kênh bơm của thiết bị đã chọn.')
            else:
                if not read and mapping_issues(known):
                    return fail('CONTROL_MAPPING_INVALID', 'Mapping điều khiển của thiết bị đã chọn không hợp lệ. '+CONFIG_HELP)
                return fail('NO_PUMP_CAPABILITY' if read else 'CONTROL_MAPPING_MISSING',
                    'Thiết bị đã chọn chưa có mapping hoặc telemetry hợp lệ chứng minh có kênh bơm.' if read else
                    'Đã xác định thiết bị nhưng chưa có mapping điều khiển bơm hợp lệ; telemetry trạng thái không cấp quyền RPC.')
    if not device:
        if not devices:
            if changing:
                return fail('NO_ALTERNATE_TARGET', 'Không có trạm/kênh bơm khác phù hợp trong trang trại này. Không đổi sang trang trại khác.')
            if read:
                if any(getattr(d,'pump_resolution_error',None) for d in scoped):
                    return fail('TELEMETRY_SERVICE_UNAVAILABLE', 'Dịch vụ telemetry chưa sẵn sàng; chưa thể xác minh nguồn dữ liệu bơm.')
                return fail('NO_PUMP_CAPABILITY', f'Trang trại {farm.name} chưa có mapping/capability hoặc telemetry bơm hợp lệ; hãy kiểm tra cấu hình kênh tại trạm.')
            invalid = any(mapping_issues(d) for d in scoped)
            return fail('CONTROL_MAPPING_INVALID' if invalid else 'CONTROL_MAPPING_MISSING',
                f'Đã nhận diện yêu cầu điều khiển bơm. Trang trại {farm.name} '+
                ('có cấu hình mapping sai hoặc thiếu trường bắt buộc. ' if invalid else 'chưa khai báo mapping điều khiển hợp lệ cho thiết bị/trạm. ')+CONFIG_HELP)
        auto = read and len(devices)==1 and not changing and not any(getattr(d,'pump_resolution_error',None) for d in scoped)
        if auto or (len(devices)==1 and not require_selection and not changing): device = devices[0]
        else:
            choices = [{'id':str(d.id),'label':d.name + ' — '+', '.join(c.get('label',c['id']) for c in eligible_channels(d)),'farm_name':farm.name,
                        'channels':[c.get('label',c['id']) for c in eligible_channels(d)]} for d in devices]
            return args, selection(tool,args,ctx,choices,'Chọn trạm khác' if changing else 'Chọn bơm/trạm cho yêu cầu này','device_id'), None
    args['device_id'] = str(device.id)
    channels = eligible_channels(device)
    channel_id = args.get('channel_id')
    if channel_id and not any(c['id']==channel_id for c in channels):
        return fail('INVALID_CHANNEL', 'Kênh bơm được chỉ định không thuộc đối tượng phù hợp đã chọn.')
    if not channels: return fail('NO_ALTERNATE_TARGET', 'Không có kênh bơm khác phù hợp trong trang trại này.')
    if not channel_id and len(channels)>1:
        return args, selection(tool,args,ctx,[{'id':c['id'],'label':device.name+' — '+c['label'],'farm_name':farm.name} for c in channels],'Chọn kênh bơm','channel_id'), None
    args['channel_id'] = channel_id or channels[0]['id']
    if not read:
        binding = next(c for c in channels if c['id']==args['channel_id'])
        if binding.get('source') != 'standalone_contract' or binding.get('tb_device_id'):
            args['control_binding_hash'] = binding['fingerprint']
    ctx._target_request = {**intent, 'context_source':source,'resolved_device_id':str(device.id),
                           'resolved_channel_id':args['channel_id'],'reference':reference,
                           'capability':'history_read' if read else 'pump_control'}
    logger.info('target_resolution request_id=%s tool=%s source=%s device_id=%s channel=%s mode=%s reference_device=%s',
                ctx.request_id,tool,source,device.id,args['channel_id'],intent.get('mode'),reference.get('device_id'))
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
        location=explicit_location_name(query)
        if location:args['location_name']=location
    elif tool == 'pump.get_history':
        days = re.search(r'(\d+)\s*(?:ngày|days)', query, re.I)
        args['days'] = int(days[1]) if days else 7
    elif tool == 'device.control':
        args['action'] = 'off' if re.search(r'tắt|đóng|turn off|stop', query, re.I) else 'on'
        args.pop('duration_minutes', None)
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
    from app.core.action_confirmation import get_pending_action, public_interaction
    pending = get_pending_action(payload.get("action_id")) if isinstance(payload, dict) else None
    if pending:
        pending.interaction = {**getattr(pending, "interaction", {}), **payload}
        payload = public_interaction(pending)
    return '[CHAT_INTERACTION]' + json.dumps(payload, ensure_ascii=False) + '[/CHAT_INTERACTION]'
