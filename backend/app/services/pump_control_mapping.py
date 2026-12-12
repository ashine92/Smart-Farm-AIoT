"""Backend-owned RPC bindings, independent of telemetry aliases."""
import hashlib
import json
import copy
import re
from uuid import UUID

from app.services.pump_sources import standalone_pump
from app.services.telemetry_service import thingsboard_device_id

CONTROL_PROFILE = 'stm32_pump_boolean_v1'
CONFIG_HELP = ('Quản trị viên mở Quản lý thiết bị → Sửa thiết bị → Điều khiển bơm, '
               'xác minh ThingsBoard ID và contract firmware trước khi lưu mapping. '
               'Cần channel_id, rpc_method; set_coil cần coil_name; chạy theo phút cần supports_timed_control=true đã được kiểm chứng. '
               'Không suy ra quyền điều khiển từ telemetry.')


def prepare_control_metadata(metadata):
    """Validate existing device.manage metadata; a fixed firmware profile is optional.

    No ID backfill, cross-device targets, arbitrary method or payload templates.
    The profile matches the boolean setValue contract found in STM32 main.c and
    explicitly does NOT assert a timer absent from that firmware.
    """
    meta = copy.deepcopy(metadata)
    if 'irrigation_zones' in meta:
        from app.services.irrigation.delivery_config import mappings
        try:
            mappings(meta)
        except (ValueError, KeyError) as error:
            raise ValueError('IRRIGATION_MAPPING_INVALID:' + str(error)) from None
    entry = meta.get('pump_control')
    if isinstance(entry, dict) and entry.get('profile') == CONTROL_PROFILE:
        canonical = {'rpc_method':'setValue','channel_id':'pump','supports_timed_control':False}
        if any(k in entry and (type(entry[k]) is not type(v) or entry[k] != v) for k,v in canonical.items()):
            raise ValueError('CONTROL_PROFILE_MISMATCH')
        meta['pump_control'] = {**entry, **canonical}
    issues = mapping_issues(type('MappingDevice', (), {'metadata_':meta})())
    if issues:
        raise ValueError('CONTROL_MAPPING_INVALID:' + ','.join(issues))
    return meta


def mapping_issues(device):
    if getattr(device,'control_mapping_errors',()): return list(device.control_mapping_errors)
    meta = getattr(device,'metadata_',None) or {}
    if not isinstance(meta,dict): return ['metadata:object_required']
    issues, entries = [], []
    if 'pump_control' in meta and meta['pump_control'] is not None:
        if not isinstance(meta['pump_control'],dict): return ['pump_control:object_required']
        entries.append(meta['pump_control'])
    channels = meta.get('pump_channels', [])
    if not isinstance(channels,list): return ['pump_channels:array_required']
    for channel in channels:
        if isinstance(channel,dict) and 'control' in channel:
            if not isinstance(channel['control'],dict): issues.append('control:object_required')
            else: entries.append({**channel['control'],'channel_id':channel.get('id')})
    seen = set()
    for item in entries:
        for key in ('channel_id','rpc_method'):
            if not isinstance(item.get(key),str) or not item[key].strip(): issues.append(key+':required_string')
        channel = item.get('channel_id')
        if isinstance(channel,str):
            if not re.fullmatch(r'[\w.:-]{1,80}',channel): issues.append('channel_id:invalid')
            if channel in seen: issues.append('channel_id:duplicate')
            seen.add(channel)
        method = item.get('rpc_method')
        if not isinstance(method,str) or method not in {'set_coil','setValue','setPump'}: issues.append('rpc_method:unsupported')
        if method=='set_coil' and (not isinstance(item.get('coil_name'),str) or not re.fullmatch(r'[\w.:-]{1,80}',item['coil_name'])):
            issues.append('coil_name:required_identifier')
        if 'supports_timed_control' in item and type(item['supports_timed_control']) is not bool:
            issues.append('supports_timed_control:boolean_required')
        if item.get('supports_timed_control') is True and method!='set_coil': issues.append('supports_timed_control:unsupported_method')
        if item.get('profile') and item['profile'] != CONTROL_PROFILE: issues.append('profile:unsupported')
        target = item.get('tb_device_id')
        physical = thingsboard_device_id(device)
        if target and target != physical: issues.append('tb_device_id:cross_device_not_supported')
    if entries:
        try: UUID(str(thingsboard_device_id(device)))
        except (ValueError,TypeError): issues.append('thingsboard_id:uuid_required')
    return sorted(set(issues))


def control_bindings(device):
    declared = getattr(device, 'control_channels', None)
    if declared:
        return list(declared)
    meta = getattr(device, 'metadata_', None) or {}
    if not isinstance(meta, dict): meta = {}
    if mapping_issues(device): return []
    tb_id = thingsboard_device_id(device)
    entries = []
    if isinstance(meta.get('pump_control'), dict):
        entries.append({**meta['pump_control'], 'source':'explicit_mapping'})
    for channel in meta.get('pump_channels', []) or []:
        if isinstance(channel, dict) and channel.get('id') and isinstance(channel.get('control'), dict):
            entries.append({**channel['control'], 'channel_id': channel['id'], 'label': channel.get('label', channel['id']), 'source':'explicit_mapping'})
    if not entries and standalone_pump(device):
        # Preserve the existing standalone transport contract; telemetry never
        # creates this binding. A real TB ID is still checked before execution.
        entries = [{'channel_id': 'pump', 'rpc_method': 'set_coil', 'coil_name': 'pump',
                    'supports_timed_control': meta.get('supports_timed_control') is True,
                    'source': 'standalone_contract'}]
    result = []
    for item in entries:
        if item.get('rpc_method') not in {'set_coil', 'setValue', 'setPump'}:
            continue
        if item.get('rpc_method') == 'set_coil' and not item.get('coil_name'):
            continue
        if item.get('tb_device_id') and str(item['tb_device_id']) != str(tb_id):
            continue  # Cross-device RPC needs a separately verified ownership mapping.
        binding = {'channel_id': str(item.get('channel_id') or 'pump'),
                   'label': str(item.get('label') or item.get('channel_id') or 'Bơm'),
                   'tb_device_id': tb_id, 'rpc_method': item['rpc_method'],
                   'coil_name': item.get('coil_name'),
                   'supports_timed_control': item.get('supports_timed_control', meta.get('supports_timed_control', False)) is True
                                             and item['rpc_method'] == 'set_coil',
                   'source': item.get('source', 'explicit_mapping')}
        binding['fingerprint'] = hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
        result.append(binding)
    return result


def control_binding(device, channel_id=None):
    bindings = control_bindings(device)
    if channel_id:
        return next((b for b in bindings if b['channel_id'] == channel_id), None)
    return bindings[0] if len(bindings) == 1 else None
