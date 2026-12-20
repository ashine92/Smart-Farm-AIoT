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


STATION_TYPES = ('sensor', 'station')


def unique_station(query, inventory, farm_id, allowed_farm_ids, allow_single=True):
    """B1: the one monitoring station a sensor read is about, or None when it is not determined.

    Determined means: the request names exactly one station of the target farm (name, alias,
    UUID or ThingsBoard id, as a whole token), or the farm has exactly one station and the
    request names none. Two or more named stations, "ALL"/"tất cả", or a farm with several
    stations and none named stay undetermined: the agent never guesses."""
    from app.agents.unified_router import EntityVerifier
    if re.search(r'\bALL\b|tất cả|các trạm|mọi trạm', query or '', re.I):
        return None
    stations = [d for d in inventory.devices
                if str(d.farm_id) == str(farm_id) and d.farm_id in (allowed_farm_ids or set())
                and any(t in str(d.device_type or '').lower() for t in STATION_TYPES)]
    if not stations:
        return None

    def token(value, *, exact_case):
        flags = 0 if exact_case else re.I
        return bool(value) and re.search(r'(?<![\w-])' + re.escape(str(value)) + r'(?![\w-])', query or '', flags)
    named = {str(d.id): d for d in stations
             if any(token(v, exact_case=True) for v in (d.name, *(getattr(d, 'aliases', ()) or ())))
             or any(token(v, exact_case=False) for v in (str(d.id), d.tb_id))}
    mention = EntityVerifier.extract_device_mention(query or '')
    for d in EntityVerifier.match_devices(mention, inventory) if mention else []:
        if d in stations:
            named[str(d.id)] = d
    if len(named) == 1:
        return next(iter(named.values()))
    if not named and allow_single and len(stations) == 1:
        return stations[0]
    return None


def named_stations(query, inventory, farm_id):
    """Stations of the farm the request names by name or alias (whole token, exact case), in mention order.
    2026-12-20 (DS07): two or more named stations are read one call per station."""
    if re.search(r'\bALL\b|tất cả|các trạm|mọi trạm', query or '', re.I):
        return []
    found = []
    for d in inventory.devices:
        if str(d.farm_id) != str(farm_id) or not any(t in str(d.device_type or '').lower() for t in STATION_TYPES):
            continue
        positions = [m.start() for v in (d.name, *(getattr(d, 'aliases', ()) or ())) if v
                     for m in [re.search(r'(?<![\w-])' + re.escape(str(v)) + r'(?![\w-])', query or '')] if m]
        if positions:
            found.append((min(positions), d))
    return [d for _, d in sorted(found, key=lambda pair: pair[0])]


def names_any_station(query, inventory, farm_id):
    """The request names at least one station of the farm (then nothing is inherited)."""
    from uuid import UUID
    farms = {UUID(str(farm_id))} if farm_id else set()
    return unique_station(query, inventory, farm_id, farms, allow_single=False) is not None or bool(
        re.search(r'\bALL\b|tất cả|các trạm|mọi trạm', query or '', re.I)) or _named_count(query, inventory, farm_id) > 1


def _named_count(query, inventory, farm_id):
    return sum(1 for d in inventory.devices if str(d.farm_id) == str(farm_id)
               and any(t in str(d.device_type or '').lower() for t in STATION_TYPES)
               and any(v and re.search(r'(?<![\w-])' + re.escape(str(v)) + r'(?![\w-])', query or '')
                       for v in (d.name, *(getattr(d, 'aliases', ()) or ()))))
