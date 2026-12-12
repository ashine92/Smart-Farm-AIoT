"""Read capabilities of physical stations. Telemetry is never a control grant."""
import asyncio
from dataclasses import replace

import httpx


def standalone_pump(device):
    kind = str(getattr(device.device_type, 'value', device.device_type)).lower()
    meta = getattr(device, 'metadata_', None) or {}
    return kind in {'pump', 'irrigation_pump', 'pump_controller'} or (
        kind == 'actuator' and (meta.get('actuator_type') == 'pump' or
                               any(word in device.name.lower() for word in ('pump', 'bơm'))))


def configured_channels(device):
    # Optional explicit mappings support several independent channels on one station.
    # The aliases of the ordinary single pump are defined only in telemetry_service.
    if getattr(device, 'pump_channels', None):
        return list(device.pump_channels)
    meta = getattr(device, 'metadata_', None) or {}
    channels = []
    for item in meta.get('pump_channels', []) if isinstance(meta.get('pump_channels', []), list) else []:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str):
            continue
        keys = item.get('keys')
        if isinstance(keys, list) and keys and all(isinstance(k, str) and k and ',' not in k for k in keys):
            channels.append({'id': item['id'], 'label': str(item.get('label') or item['id']),
                             'keys': list(dict.fromkeys(keys))})
    return channels


def observed_channels(series):
    from app.services.telemetry_service import SENSOR_ALIASES, _parse_pump_value
    keys = [key for key in SENSOR_ALIASES['pump'] if any(
        _parse_pump_value(point.get('value')) is not None for point in series.get(key, []))]
    # A valid current alias proves capability, but older samples may use another
    # alias. Query the shared alias family so a firmware key change loses no events.
    return [{'id': 'pump', 'label': 'Bơm', 'keys': list(SENSOR_ALIASES['pump']), 'observed_keys': keys}] if keys else []


async def discover_channels(device):
    from app.services.telemetry_service import SENSOR_ALIASES, thingsboard_device_id, get_tb_token
    from app.core.config import get_settings
    from app.mcp.core.context import current_tool_context
    configured = configured_channels(device)
    if configured:
        return configured
    tb_id = thingsboard_device_id(device)
    if standalone_pump(device):
        return [{'id': 'pump', 'label': 'Bơm', 'keys': list(SENSOR_ALIASES['pump'])}]
    if not tb_id:
        return []
    ctx = current_tool_context.get()
    cache = getattr(ctx, '_pump_source_cache', {}) if ctx else {}
    cache_key = (str(device.id), tb_id)
    if cache_key in cache:
        return cache[cache_key]
    token = await get_tb_token()
    if not token:
        raise ValueError('TELEMETRY_SERVICE_UNAVAILABLE')
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=min(settings.thingsboard_request_timeout_seconds, 8)) as client:
            response = await client.get(
                f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{tb_id}/values/timeseries",
                params={'keys': ','.join(SENSOR_ALIASES['pump'])}, headers={'X-Authorization': f'Bearer {token}'})
            response.raise_for_status()
            try:
                series = response.json()
            except ValueError:
                raise ValueError('TELEMETRY_INVALID_RESPONSE') from None
            if not isinstance(series, dict) or any(not isinstance(v, list) or any(not isinstance(p, dict) for p in v) for v in series.values()):
                raise ValueError('TELEMETRY_INVALID_RESPONSE')
            channels = observed_channels(series)
    except httpx.TimeoutException:
        raise ValueError('TELEMETRY_TIMEOUT') from None
    except (httpx.HTTPError, TypeError):
        raise ValueError('TELEMETRY_SERVICE_UNAVAILABLE') from None
    cache[cache_key] = channels
    if ctx:
        ctx._pump_source_cache = cache
    return channels


async def prepare_history_inventory(inventory, ctx):
    """Enrich only authorized devices, after tool selection. Never changes device_type."""
    if not {'device.view', 'telemetry.view'} <= set(ctx.permissions or set()):
        return
    semaphore = asyncio.Semaphore(4)
    async def enrich(device):
        if device.farm_id not in (ctx.allowed_farm_ids or set()):
            return device
        async with semaphore:
            try:
                channels = await discover_channels(device)
                return replace(device, pump_channels=tuple(channels), pump_resolution_error=None)
            except ValueError as error:
                return replace(device, pump_resolution_error=str(error))
    inventory.devices = list(await asyncio.gather(*(enrich(d) for d in inventory.devices)))


def freeze_history_window(args, now=None):
    from datetime import datetime, timedelta, timezone
    args = dict(args)
    if args.get('start_ts') is None and args.get('end_ts') is None:
        end = now or datetime.now(timezone.utc)
        hours = args.get('hours')
        amount = hours if hours is not None else args.get('days', 7)
        if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            raise ValueError('INVALID_HISTORY_WINDOW')
        duration = timedelta(hours=amount) if hours is not None else timedelta(days=amount)
        args.update(start_ts=int((end - duration).timestamp()*1000), end_ts=int(end.timestamp()*1000))
    start, end = args.get('start_ts'), args.get('end_ts')
    if (not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool)
            or start < 0 or end <= start or end-start > 31*86400000):
        raise ValueError('INVALID_HISTORY_WINDOW')
    return args
