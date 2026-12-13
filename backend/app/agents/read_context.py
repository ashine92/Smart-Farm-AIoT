"""Inherit only successful, same-farm execution arguments from this session."""
import re
from app.agents.action_contract import words
from app.sensors.sensor_registry import extract_requested_metrics

def requested_channel(query):
    match=re.search(r'\bchannel_id\s*[=:]\s*([^\s,;\]]+)|\bkênh\s+([\w.:-]+)',query,re.I)
    return (match[1] or match[2]) if match else None

def inherit(tool, args, query, history, ctx, inventory):
    args = dict(args)
    farm = str(args.get('farm_id') or ctx.active_farm_id)
    if any(f.name and f.name.casefold() in query.casefold() and str(f.id)!=farm for f in inventory.farms):
        return args
    previous = None
    for message in reversed(list(history or [])):
        get = message.get if isinstance(message, dict) else lambda k,d=None:getattr(message,k,d)
        if str(get('role','')).lower() != 'assistant': continue
        for event in reversed(get('trace_data',[]) or []):
            old = event.get('arguments') or {}
            if (event.get('phase')=='execution' and event.get('status') in {'returned','success','completed'}
                    and event.get('tool')==tool and str(old.get('farm_id'))==farm):
                previous = old; break
        if previous is not None: break
    if previous is None: return args
    q = words(query)
    if not any(p in q for p in ('tram do','bom do','cung trang trai','doi sang tram','van do am','xem lai')):
        return args
    device = previous.get('device_id')
    target = next((d for d in inventory.devices if str(d.farm_id)==farm and d.farm_id in ctx.allowed_farm_ids
                   and device in (str(d.id), d.tb_id)), None)
    explicit_target = any(str(v).casefold() in query.casefold() for d in inventory.devices for v in (d.id,d.tb_id,d.name) if v)
    has_uuid = bool(re.search(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b',query,re.I))
    if target and not explicit_target and not has_uuid and not re.search(r'\bALL\b|tất cả',query,re.I) and 'device_id' not in args:
        args['device_id'] = str(target.id)
    if tool=='pump.get_history':
        channel=requested_channel(query)
        same_device=target and args.get('device_id') in (str(target.id),target.tb_id)
        if channel:args['channel_id']=channel
        elif same_device and previous.get('channel_id'):args['channel_id']=previous['channel_id']
    metrics = extract_requested_metrics(query, allow_history_fallback=False) if tool=='database.query_sensors' else []
    if metrics:
        args['sensor_type'] = metrics[0] if len(metrics)==1 else ','.join(metrics)
    elif tool == 'database.query_sensors' and previous.get('sensor_type'):
        args['sensor_type'] = previous['sensor_type']
    current = re.search(r'(\d+)\s*(giờ|ngày|hours?|days?)',query,re.I)
    if current:
        key='days' if current[2].casefold() in {'ngày','day','days'} else 'hours'
        args.pop('hours' if key=='days' else 'days', None)
        if tool=='database.query_sensors':args['hours']=int(current[1])*(24 if key=='days' else 1)
        else:args[key]=int(current[1])
    else:
        for k in ('hours','days'):
            if k in previous:args[k]=previous[k]
    return args
