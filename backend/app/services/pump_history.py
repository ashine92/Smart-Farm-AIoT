"""Bounded, unaggregated observed-state history; never dispatches commands."""
import asyncio
import logging
import math
import time
from datetime import datetime, timezone

import httpx

from app.core.config import get_settings
from app.services.telemetry_service import _parse_pump_value, thingsboard_device_id, get_tb_token
from app.services.pump_sources import discover_channels, freeze_history_window

logger = logging.getLogger(__name__)


def _valid_timestamp(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value >= 0


def state_history(series, keys, start, end, *, max_gap_ms):
    """A first sample is a baseline, not a transition; gaps break continuity."""
    samples = {}
    warnings = set()
    invalid = 0
    for key in keys:
        for point in series.get(key, []):
            value = _parse_pump_value(point.get('value'))
            ts = point.get('ts')
            if value is None or not _valid_timestamp(ts):
                invalid += 1
                continue
            samples.setdefault(int(ts), set()).add(bool(value))
    prior, prior_ts = None, None
    initial, events, gaps, count = None, [], [], 0
    first_ts = last_ts = None
    for ts, values in sorted(samples.items()):
        if ts > end:
            continue
        if len(values) != 1:
            warnings.add('CONFLICTING_ALIASES')
            prior = prior_ts = None
            continue
        state = next(iter(values))
        if ts < start:
            prior, prior_ts = state, ts
            continue
        count += 1
        first_ts = ts if first_ts is None else first_ts
        last_ts = ts
        if initial is None:
            initial = {'timestamp': ts, 'state': 'ON' if state else 'OFF', 'is_transition': False}
        if prior_ts is not None and ts-prior_ts > max_gap_ms:
            gaps.append({'from_ts': max(start, prior_ts), 'to_ts': ts,
                         'state_changed': prior != state})
        elif prior is not None and prior != state:
            events.append({'timestamp': ts, 'observed_at': datetime.fromtimestamp(ts/1000, timezone.utc).isoformat(),
                           'previous_sample_ts': prior_ts, 'action': 'on' if state else 'off',
                           'state': 'ON' if state else 'OFF', 'source': 'observed_telemetry',
                           'time_semantics': 'first_observed_sample_not_exact_switch_time'})
        prior, prior_ts = state, ts
    if gaps:
        warnings.add('TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS')
    if first_ts is not None:
        if first_ts-start > max_gap_ms and (not gaps or gaps[0]['to_ts'] != first_ts):
            gaps.insert(0, {'from_ts': start, 'to_ts': first_ts, 'state_changed': None})
        if end-last_ts > max_gap_ms:
            gaps.append({'from_ts': last_ts, 'to_ts': end, 'state_changed': None})
        if gaps:
            warnings.add('TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS')
    if invalid:
        warnings.add('INVALID_SAMPLES_IGNORED')
    return {'history': events, 'total_records': len(events), 'sample_count': count,
            'initial_observation': initial, 'gaps': gaps, 'warnings': sorted(warnings),
            'coverage': {'first_sample_ts': first_ts, 'last_sample_ts': last_ts,
                         'retention_verified': False, 'continuous_coverage_verified': False}}


async def observed_pump_history(farm, device, args):
    from app.mcp.core.context import current_tool_context, current_tool_call_id
    args = freeze_history_window(args)
    tb_id = thingsboard_device_id(device)
    if not tb_id:
        raise ValueError('PUMP_HISTORY_SOURCE_UNCONFIGURED')
    channels = await discover_channels(device)
    channel_id = args.get('channel_id')
    if not channel_id and len(channels) == 1:
        channel_id = channels[0]['id']
    channel = next((c for c in channels if c['id'] == channel_id), None)
    if not channel:
        raise ValueError('PUMP_CHANNEL_REQUIRED' if channels else 'NO_PUMP_CAPABILITY')
    token = await get_tb_token()
    if not token:
        raise ValueError('TELEMETRY_SERVICE_UNAVAILABLE')
    settings = get_settings()
    start, end = args['start_ts'], args['end_ts']
    page_size, max_pages = settings.pump_history_page_size, settings.pump_history_max_pages
    # Internal consumers reuse the same bounded read for flow/valve telemetry.
    # The public pump history contract remains observed relay-state history.
    read_keys = list(dict.fromkeys([*channel['keys'], *args.get('_additional_keys', [])]))
    series = {key: [] for key in read_keys}
    queries = pages = 0
    truncated = False
    latest = {}
    started = time.monotonic()
    ctx = current_tool_context.get()
    url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{tb_id}/values/timeseries"
    try:
        async with asyncio.timeout(settings.pump_history_timeout_seconds):
            async with httpx.AsyncClient(timeout=min(settings.thingsboard_request_timeout_seconds, 8)) as client:
                async def fetch(params):
                    nonlocal queries
                    queries += 1
                    response = await client.get(url, params=params, headers={'X-Authorization': f'Bearer {token}'})
                    response.raise_for_status()
                    try:
                        data = response.json()
                    except ValueError:
                        raise ValueError('TELEMETRY_INVALID_RESPONSE') from None
                    if not isinstance(data, dict):
                        raise ValueError('TELEMETRY_INVALID_RESPONSE')
                    if any(not isinstance(v, list) or any(not isinstance(p, dict) for p in v) for v in data.values()):
                        raise ValueError('TELEMETRY_INVALID_RESPONSE')
                    return data
                for key in read_keys:
                    cursor = start
                    while cursor <= end:
                        if pages >= max_pages:
                            truncated = True
                            break
                        data = await fetch({'keys': key, 'startTs': cursor, 'endTs': end,
                                            'limit': page_size, 'agg': 'NONE', 'orderBy': 'ASC'})
                        pages += 1
                        points = data.get(key, [])
                        series[key].extend(points)
                        if len(points) < page_size:
                            break
                        timestamps = [p['ts'] for p in points if _valid_timestamp(p.get('ts')) and p['ts'] >= cursor]
                        if not timestamps:
                            truncated = True
                            break
                        cursor = int(max(timestamps))+1
                    # One actual pre-window sample supplies a baseline, without
                    # treating the first in-window OFF/ON as a switch by itself.
                    before = await fetch({'keys': key, 'startTs': 0, 'endTs': start-1, 'limit': 1,
                                          'agg': 'NONE', 'orderBy': 'DESC'})
                    series[key].extend(before.get(key, []))
                latest = await fetch({'keys': ','.join(channel['keys'])})
    except (httpx.TimeoutException, TimeoutError):
        raise ValueError('TELEMETRY_TIMEOUT') from None
    except httpx.HTTPError:
        raise ValueError('TELEMETRY_SERVICE_UNAVAILABLE') from None
    result = state_history(series, channel['keys'], start, end,
                           max_gap_ms=int(settings.telemetry_reporting_interval_seconds *
                                          settings.telemetry_fresh_interval_multiplier*1000))
    latest_points = [p for k in channel['keys'] for p in latest.get(k, [])
                     if _parse_pump_value(p.get('value')) is not None and _valid_timestamp(p.get('ts'))]
    point = max(latest_points, key=lambda p: p['ts']) if latest_points else None
    current = {'timestamp': point['ts'], 'state': 'ON' if _parse_pump_value(point['value']) else 'OFF',
               'in_requested_window': start <= point['ts'] <= end} if point else None
    status = 'OK' if result['sample_count'] else ('CURRENT_ONLY_NO_HISTORY' if current else 'NO_HISTORY')
    if truncated:
        result['warnings'].append('HISTORY_TRUNCATED')
    days_raw = round((end - start) / 86400000, 6)
    days_clean = int(round(days_raw)) if abs(days_raw - round(days_raw)) < 1e-6 else days_raw
    hours_raw = round((end - start) / 3600000, 6)
    hours_clean = int(round(hours_raw)) if abs(hours_raw - round(hours_raw)) < 1e-6 else hours_raw
    result.update(status=status, farm_id=str(farm.id), farm_name=farm.name, device_id=str(device.id),
                  device_name=device.name, tb_device_id=tb_id, channel_id=channel_id,
                  channel_label=channel.get('label') or channel_id, telemetry_keys=channel['keys'],
                  start_ts=start, end_ts=end, days_queried=days_clean,
                  hours_queried=hours_clean, latest_observation=current,
                  pagination={'pages': pages, 'page_size': page_size, 'max_pages': max_pages,
                              'truncated': truncated, 'exhausted': not truncated},
                  provenance={'source': 'thingsboard.timeseries', 'data_origin': 'OBSERVED_TELEMETRY',
                              'is_simulated': False, 'query_count': queries, 'aggregation': 'NONE',
                              'retention_verified': False})
    if args.get('_include_samples'):
        result['_samples'] = series
    from app.core.turn_trace import emit
    emit('telemetry', tool='pump.get_history', phase_label='Đọc lịch sử trạng thái bơm', status=status,
         device_id=str(device.id), tb_device_id=tb_id, channel_id=channel_id, telemetry_keys=channel['keys'],
         start_ts=start, end_ts=end, query_count=queries, sample_count=result['sample_count'],
         record_count=result['total_records'], truncated=truncated,
         duration_ms=round((time.monotonic()-started)*1000, 3), source='thingsboard.timeseries')
    logger.info('pump_history request_id=%s tool_call_id=%s device_id=%s channel=%s start_ts=%s end_ts=%s queries=%s samples=%s events=%s status=%s duration_ms=%.3f',
                getattr(ctx, 'request_id', None), current_tool_call_id.get(), device.id, channel_id, start, end,
                queries, result['sample_count'], result['total_records'], status, (time.monotonic()-started)*1000)
    return result
