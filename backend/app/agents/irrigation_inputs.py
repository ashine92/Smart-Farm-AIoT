"""Numeric irrigation inputs must come from user text, authenticated input or inventory."""
import math
import hashlib
import json
import re
from datetime import datetime, timezone
from app.agents.operational_requests import irrigation_slots

FIELDS = {'irrigated_area_m2': ('Diện tích tưới', 'm²'), 'flow_rate_m3_h': ('Lưu lượng bơm', 'm³/giờ')}


_QUANTITATIVE = re.compile(
    r'(?:thời\s*gian\s*tưới|thời\s*lượng|tưới\s*(?:trong\s*)?bao\s*lâu|(?:bơm|chạy|bật)\b[^.?!]{0,40}?bao\s*lâu'
    r'|bao\s*nhiêu\s*(?:phút|giờ|tiếng)|lượng\s*nước\s*(?:cần\s*)?tưới|thể\s*tích'
    r'|bao\s*nhiêu\s*(?:m3|m³|lít|lit|khối)\b|diện\s*tích|lưu\s*lượng)',
    re.I,
)
# Explaining an existing result is not a new calculation request.
_EXPLANATION = re.compile(r'(?:tại\s*sao|vì\s*sao|giải\s*thích|có\s*(?:thể\s*)?(?:hoàn\s*toàn\s*)?tin|có\s*chính\s*xác)', re.I)
_COMPUTE_VERB = re.compile(r'\btính\b', re.I)


def needs_irrigation_volume_or_duration(query: str, is_multi_part: bool = False) -> bool:
    """Return True only when the user asks for irrigation volume/duration (requiring area & flow rate).

    Status checks, "do I need to irrigate / when", explanations of an earlier result and other
    follow-ups are answered from the water balance (depth in mm) and never wait for area/flow.
    This decides only whether to ask for missing inputs; numeric inputs still come exclusively
    from the user's text, authenticated input or verified configuration (see ``bind``)."""
    q = (query or "").strip()
    if not q:
        return not is_multi_part
    if not _QUANTITATIVE.search(q):
        return False
    if _EXPLANATION.search(q) and not _COMPUTE_VERB.search(q):
        return False
    return True

def positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0

def verified_configured_flow(metadata):
    """A configured number alone is not a calibration/verification attestation."""
    if metadata.get('flow_rate_verified') is not True:return None
    try:
        timestamp=metadata.get('flow_rate_verified_at')
        if not isinstance(timestamp,str):return None
        verified_at=datetime.fromisoformat(timestamp.replace('Z','+00:00'))
        if isinstance(metadata['flow_rate_m3_h'],bool):return None
        value=float(metadata['flow_rate_m3_h'])
    except (KeyError, ValueError, TypeError):return None
    return value if verified_at.tzinfo and verified_at<=datetime.now(timezone.utc) and positive(value) else None

def bind(args, query, ctx, inventory, earlier=()):
    """earlier: user messages of earlier turns, oldest first. A value the user stated there (and has not
    restated now) is still the user's literal (2026-12-20, DS54: "lưu lượng thực tế là 4.0 m³/h" keeps the
    1000 m² of the first turn); the latest statement of each field wins, the current turn above all."""
    args = dict(args)
    stated = {}
    for text in earlier or ():
        stated.update({k: v for k, v in irrigation_slots(text).items() if positive(v)})
    farm = str(args.get('farm_id') or ctx.active_farm_id)
    literal = irrigation_slots(query)
    granted = getattr(ctx, '_irrigation_verified_inputs', {})
    configured = next((f for f in inventory.farms if str(f.id)==farm and f.id in ctx.allowed_farm_ids), None)
    sources = {}
    for key in FIELDS:
        args.pop(key, None)  # A model proposal is never a source.
        if key in literal:
            if positive(literal[key]):
                args[key] = literal[key]; sources[key] = 'user_literal'
        elif key in stated:
            args[key] = stated[key]; sources[key] = 'user_literal_earlier_turn'
        elif granted.get('farm_id') == farm and positive(granted.get(key)):
            args[key] = granted[key]; sources[key] = granted.get('_sources',{}).get(key,'authenticated_input')
        elif key == 'irrigated_area_m2' and configured and positive(configured.area_m2):
            args[key] = configured.area_m2; sources[key] = 'registered_farm_area'
        elif key == 'flow_rate_m3_h':
            devices=[d for d in inventory.devices if str(d.farm_id)==farm and positive(getattr(d,'verified_flow_m3_h',None))]
            if len(devices)==1:
                args[key]=devices[0].verified_flow_m3_h
                sources[key]='verified_device_configuration:'+str(devices[0].id)
    ctx._irrigation_verified_inputs = {'farm_id':farm, '_sources':sources, **{k:args[k] for k in FIELDS if k in args}}
    ctx._irrigation_input_provenance = sources
    return args

def request_missing(args, ctx):
    from app.core.action_confirmation import create_pending_action, get_pending_action
    missing = next((k for k in FIELDS if not positive(args.get(k))), None)
    if not missing:
        return None
    title, unit = FIELDS[missing]
    action_id = create_pending_action('irrigation.analyze_need', dict(args), str(ctx.user_id),
                                     args.get('farm_id'), ctx.conversation_id)
    pending = get_pending_action(action_id)
    pending.irrigation_inputs = dict(getattr(ctx, '_irrigation_verified_inputs', {}))
    pending.interaction = {'kind':'input','action_id':action_id,'status':pending.status,
        'field':missing,'title':'Nhập ' + title.lower(),'unit':unit,'input_type':'number',
        'farm_id':args.get('farm_id'),'session_id':ctx.conversation_id,
        'tool_name':'irrigation.analyze_need','expires_at':pending.expires_at.isoformat(),
        'confirm_label':'Tiếp tục phân tích','message':'Cần giá trị thực đã xác minh; không tự ước lượng.'}
    return pending.interaction

def accept(pending, value, ctx):
    if (pending.user_id!=str(ctx.user_id) or pending.session_id!=ctx.conversation_id
            or pending.status!='PENDING' or pending.expires_at<=datetime.now(timezone.utc)):
        raise ValueError('Input action owner, session or expiry mismatch')
    if hashlib.sha256(json.dumps(pending.arguments,sort_keys=True,default=str).encode()).hexdigest()!=pending.param_hash:
        raise ValueError('Input action arguments changed')
    field = pending.interaction.get('field')
    if field not in FIELDS or pending.tool_name != 'irrigation.analyze_need':
        raise ValueError('Invalid numeric input field')
    try:
        number = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        raise ValueError('Vui lòng nhập số dương hữu hạn.') from None
    if not positive(number):
        raise ValueError('Vui lòng nhập số dương hữu hạn.')
    farm = str(pending.arguments.get('farm_id'))
    if farm not in {str(f) for f in ctx.allowed_farm_ids}:
        raise ValueError('Farm input is outside current permissions')
    grant = {**getattr(pending,'irrigation_inputs',{}), 'farm_id':farm, field:number}
    grant['_sources']={**grant.get('_sources',{}),field:'authenticated_input'}
    ctx._irrigation_verified_inputs = grant
    return {**pending.arguments, field:number}
