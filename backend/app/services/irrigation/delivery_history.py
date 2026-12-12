"""Deterministic, read-only irrigation ledger. UNKNOWN is never a measured zero.

Physical volumes and the explicitly incomplete FAO scenario are separate fields.
All attribution is from versioned metadata, never a device name or chat history.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone
import math
from zoneinfo import ZoneInfo

from app.services.irrigation.delivery_config import area_m2, flow_l_min, mappings
from app.services.telemetry_service import _parse_pump_value


def milliseconds(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('timezone required')
    return int(value.timestamp() * 1000)


def iso(ts):
    return datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat()


class SampleSeries(dict):
    def __init__(self, values):
        super().__init__(values)
        self.stamps = sorted(values)


def points(series, keys, *, boolean=False, end):
    """Conflicting/invalid samples are barriers, not values to skip and bridge."""
    values = {}
    for key in keys:
        for point in series.get(key, []):
            ts = point.get('ts')
            if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts) or ts < 0 or ts > end:
                continue
            value = point.get('value')
            if boolean:
                value = _parse_pump_value(value)
            else:
                try:
                    value = None if isinstance(value, bool) else float(value)
                    if value is not None and (not math.isfinite(value) or value < 0): value = None
                except (ValueError, TypeError):
                    value = None
            values.setdefault(int(ts), set()).add(value)
    return SampleSeries({ts: next(iter(items)) if len(items) == 1 else None for ts, items in values.items()})


def bracket(samples, left, right, gap):
    stamps = samples.stamps if isinstance(samples, SampleSeries) else sorted(samples)
    i = bisect_right(stamps, left) - 1
    if i < 0 or i + 1 >= len(stamps): return None
    a, b = stamps[i:i + 2]
    if b < right or b - a > gap or samples[a] is None or samples[b] is None: return None
    return a, b, samples[a], samples[b]


def overlap(first, second, start, end):
    return max(start, first), min(end, second)


def compact_intervals(intervals):
    """Coalesce adjacent identical evidence classes; retain actual query anchors.

Counts are point references (not claimed unique samples); original telemetry is
re-readable by device/key/range. Avoid a multi-megabyte chat row for every minute.
"""
    result = []
    additive = ('runtime_minutes', 'volume_L', 'irrigation_gross_mm', 'irrigation_net_mm', 'cross_check_calibrated_volume_L')
    changing = {*additive, 'start', 'end', 'start_ts', 'end_ts', 'evidence'}
    def signature(row):
        return ({k: v for k, v in row.items() if k not in changing}, tuple(row.get(k) is None for k in additive))
    for item in intervals:
        previous = result[-1] if result else None
        if previous and previous['end_ts'] == item['start_ts'] and signature(previous) == signature(item):
            previous.update(end=item['end'], end_ts=item['end_ts'])
            for key in additive:
                if previous.get(key) is not None and item.get(key) is not None: previous[key] += item[key]
            for evidence in item['evidence']:
                base = {k: v for k, v in evidence.items() if k not in ('timestamps', 'values', 'states', 'point_reference_count')}
                old = next((e for e in previous['evidence'] if {k: v for k, v in e.items() if k not in ('timestamps', 'values', 'states', 'point_reference_count')} == base), None)
                if old:
                    stamps = sorted(set(old['timestamps'] + evidence['timestamps']))
                    old['point_reference_count'] = old.get('point_reference_count', len(old['timestamps'])) + len(evidence['timestamps'])
                    old['timestamps'] = [stamps[0], stamps[-1]]
                    old.pop('values', None); old.pop('states', None)
                else: previous['evidence'].append(evidence)
        else: result.append(item)
    return result


def select_mapping(devices, zone_id=None):
    candidates = []
    for device in devices:
        for row in mappings(device.metadata_ or {}):
            candidates.append((device, row))
    zones = {row.zone_id for _, row in candidates}
    if not zones:
        return zone_id, [], 'IRRIGATION_MAPPING_MISSING'
    if zone_id and zone_id not in zones:
        raise ValueError('IRRIGATION_ZONE_NOT_FOUND')
    if not zone_id:
        if len(zones) != 1:
            return None, [], 'IRRIGATION_ZONE_REQUIRED' if zones else 'IRRIGATION_MAPPING_MISSING'
        zone_id = next(iter(zones))
    selected = [(device, row) for device, row in candidates if row.zone_id == zone_id]
    # Multiple feeds need independently verified metering/allocation, not addition.
    if len({(str(d.id), r.channel_id) for d, r in selected}) != 1:
        raise ValueError('IRRIGATION_FEED_AMBIGUOUS')
    if len({r.timezone for _, r in selected}) != 1:
        raise ValueError('IRRIGATION_TIMEZONE_CONFLICT')
    return zone_id, selected, None


def daily_ledger(*, farm_id, zone_id, selected, histories, dates, as_of, timezone_name='Asia/Ho_Chi_Minh', warning=None):
    """No future samples, extrapolation, equal area splits, or double counting.

Counter deltas need exact atom endpoints; a delta crossing a midnight/valve or
mapping boundary cannot be arbitrarily split. Calibrated relay estimation can
fill those atoms when its independent evidence is valid.
"""
    cutoff = milliseconds(as_of)
    tz = ZoneInfo(timezone_name)
    daily = []
    for day in sorted(dates):
        start = milliseconds(datetime.combine(day, time.min, tz))
        end = min(milliseconds(datetime.combine(day + timedelta(days=1), time.min, tz)), cutoff)
        if end <= start: raise ValueError('IRRIGATION_FUTURE_WINDOW')
        boundaries = {start, end}
        prepared = []
        warnings = {warning} if warning else set()
        for device, mapping in selected:
            left = max(start, milliseconds(mapping.valid_from))
            right = min(end, milliseconds(mapping.valid_to) if mapping.valid_to else end)
            if right <= left: continue
            history = histories.get((str(device.id), mapping.channel_id), {})
            series = history.get('_samples', {})
            state_keys = mapping.state_keys
            state = points(series, state_keys, boolean=True, end=cutoff)
            meter = points(series, [mapping.meter.key], end=cutoff) if mapping.meter else {}
            siblings = [row for row in mappings(device.metadata_ or {}) if row.channel_id == mapping.channel_id and row.zone_id != zone_id]
            valves = {key: points(series, [key], boolean=True, end=cutoff)
                      for key in {r.valve_key for r in [mapping, *siblings] if r.valve_key}}
            prepared.append((device, mapping, history, state, meter, valves, siblings, left, right))
            boundaries.update([left, right])
            for source in [state, meter, *valves.values()]:
                boundaries.update(ts for ts in source if left < ts < right)
            for cal in mapping.calibrations:
                boundaries.update(t for t in [milliseconds(cal.valid_from), milliseconds(cal.valid_to) if cal.valid_to else right] if left < t < right)
            for sibling in siblings:
                boundaries.update(t for t in [milliseconds(sibling.valid_from), milliseconds(sibling.valid_to) if sibling.valid_to else right] if left < t < right)
        intervals = []
        for left, right in zip(sorted(boundaries), sorted(boundaries)[1:]):
            item = dict(start=iso(left), end=iso(right), start_ts=left, end_ts=right,
                        farm_id=str(farm_id), zone_id=zone_id, timezone=timezone_name,
                        status='UNKNOWN', source_type='UNKNOWN', runtime_minutes=None,
                        volume_L=None, irrigation_gross_mm=None, irrigation_net_mm=None, evidence=[])
            active = [p for p in prepared if p[-2] <= left and right <= p[-1]]
            if len(active) != 1:
                item['reason'] = 'MAPPING_NOT_VALID_FOR_INTERVAL' if not active else 'IRRIGATION_FEED_AMBIGUOUS'
                intervals.append(item); continue
            device, mapping, history, state, meter, valves, siblings, _, _ = active[0]
            item.update(device_id=str(device.id), channel_id=mapping.channel_id,
                        mapping_version=mapping.version, mapping_source=mapping.source_reference,
                        area_m2=area_m2(mapping.area.value, mapping.area.unit), area_source=mapping.area.source_reference)
            gap = mapping.max_gap_seconds * 1000
            sb = bracket(state, left, right, gap)
            allowed_interpolation = mapping.interpolation == 'bounded_hold'
            if history.get('pagination', {}).get('truncated'):
                item['reason'] = 'HISTORY_TRUNCATED'; intervals.append(item); continue
            if not allowed_interpolation:
                item['reason'] = 'INTERPOLATION_POLICY_MISSING'; intervals.append(item); continue
            if mapping.state_semantics == 'transition_events':
                warnings.add('EVENT_LOG_COMPLETENESS_UNVERIFIED')
                # Transition-only logs have no heartbeat/completeness contract.
                sb = None
            delivery = True
            valve_evidence = []
            if mapping.delivery_mode == 'valve':
                for row in [mapping, *siblings]:
                    if milliseconds(row.valid_from) > left or (row.valid_to and milliseconds(row.valid_to) <= left): continue
                    vb = bracket(valves.get(row.valve_key, {}), left, right, gap)
                    expected = 1 if row.zone_id == zone_id else 0
                    if not vb or vb[2] != expected or vb[3] != expected:
                        delivery = False; break
                    valve_evidence.append({'provider': 'thingsboard.timeseries', 'key': row.valve_key, 'timestamps': list(vb[:2])})
            if not delivery:
                item['reason'] = 'VALVE_ALLOCATION_UNVERIFIED'; intervals.append(item); continue
            item['evidence'].extend(valve_evidence)
            minutes = (right - left) / 60000
            if sb:
                item['runtime_minutes'] = minutes if sb[2] == 1 else 0.0
                item['runtime_semantics'] = 'bounded_sample_hold_estimate_not_exact_switch_time'
            volume = source = None
            mb = bracket(meter, left, right, gap)
            if mapping.meter and mb:
                a, b, v0, v1 = mb
                sensor = mapping.meter
                if sensor.kind == 'counter' and (a, b) == (left, right):
                    delta = v1 - v0
                    if sensor.rollover_modulus and max(v0, v1) >= sensor.rollover_modulus:
                        delta = float('nan')  # outside counter domain; never serialize this sentinel
                    wrapped = False
                    if delta < 0 and sensor.rollover_modulus:
                        # A wrap is distinguishable from reset only near the configured modulus.
                        if v0 >= .9 * sensor.rollover_modulus and v1 <= .1 * sensor.rollover_modulus:
                            delta += sensor.rollover_modulus
                            wrapped = True
                            warnings.add('COUNTER_ROLLOVER_APPLIED')
                    if delta >= 0:
                        volume = delta * (1000 if sensor.unit == 'm3' else 1)
                        source = 'ESTIMATED_COUNTER_ROLLOVER' if wrapped else 'MEASURED_COUNTER_DELTA'
                    else: warnings.add('COUNTER_RESET_OR_INVALID_DELTA')
                elif sensor.kind == 'rate':
                    # Two valid bounding samples, explicit hold policy and max gap required.
                    q = v0 * (1000 / 60 if sensor.unit == 'm3/h' else 1)
                    q1 = v1 * (1000 / 60 if sensor.unit == 'm3/h' else 1)
                    if max(q, q1) <= sensor.max_flow_l_min:
                        volume, source = q * minutes, 'MEASURED_FLOW_INTEGRAL'
                        warnings.add('FLOW_INTEGRATION_USES_BOUNDED_HOLD')
                    else: warnings.add('FLOW_SENSOR_OUT_OF_RANGE')
                else: warnings.add('COUNTER_BOUNDARY_REQUIRES_SAMPLE')
                if volume is not None and volume / minutes > sensor.max_flow_l_min:
                    volume = source = None
                    warnings.add('FLOW_SENSOR_OUT_OF_RANGE')
                if source:
                    item['evidence'].append({'provider': 'thingsboard.timeseries', 'key': sensor.key,
                                             'timestamps': [a, b], 'values': [v0, v1], 'unit': sensor.unit,
                                             'source_reference': sensor.source_reference})
                    if volume > 0 and sb and sb[2] == 0: warnings.add('FLOW_RELAY_DISAGREEMENT')
            elif mapping.meter:
                warnings.add('FLOW_SENSOR_GAP_OR_INVALID')
            cal = next((c for c in mapping.calibrations if milliseconds(c.valid_from) <= left
                        and (c.valid_to is None or milliseconds(c.valid_to) >= right)), None)
            if volume is None and sb:
                if sb[2] == 0:
                    volume, source = 0.0, 'ESTIMATED_RELAY_OFF'
                elif cal:
                    volume = flow_l_min(cal.value, cal.unit) * minutes
                    source = 'ESTIMATED_FROM_CALIBRATED_FLOW'
                    item['calibration'] = cal.model_dump(mode='json')
                if source:
                    item['evidence'].append({'provider': 'thingsboard.timeseries', 'keys': state_keys,
                                             'timestamps': list(sb[:2]), 'states': list(sb[2:])})
                    warnings.add('RELAY_STATE_IS_NOT_PROOF_OF_WATER_FLOW')
            if volume is not None and (not math.isfinite(volume) or not math.isfinite(volume / item['area_m2'])):
                volume = None
                warnings.add('IRRIGATION_ARITHMETIC_INVALID')
            if volume is None:
                item['reason'] = 'CALIBRATED_FLOW_MISSING' if sb and sb[2] else 'TELEMETRY_GAP_OR_INCOMPLETE_STATE'
            else:
                efficiency = mapping.efficiency.value if mapping.efficiency else None
                gross = volume / item['area_m2']
                net = gross * efficiency if efficiency is not None else (0.0 if volume == 0 else None)
                item.update(status='KNOWN', source_type=source, volume_L=volume,
                            irrigation_gross_mm=gross, irrigation_net_mm=net,
                            efficiency=mapping.efficiency.model_dump() if mapping.efficiency else None)
                if net is None: warnings.add('HISTORICAL_EFFICIENCY_MISSING')
                if source.startswith('MEASURED') and cal and sb:
                    estimate = flow_l_min(cal.value, cal.unit) * (item['runtime_minutes'] or 0)
                    item['cross_check_calibrated_volume_L'] = estimate
                    if not math.isclose(volume, estimate, rel_tol=1e-6, abs_tol=1e-9): warnings.add('METER_CALIBRATED_FLOW_DISAGREEMENT')
            intervals.append(item)
        intervals = compact_intervals(intervals)
        known = [i for i in intervals if i['volume_L'] is not None]
        unknown = [i for i in intervals if i['volume_L'] is None]
        complete = not unknown
        total = sum(i['volume_L'] for i in known) if known else None
        verified_zero = complete and total == 0 and all(i['source_type'].startswith('MEASURED') for i in known)
        status = 'VERIFIED_ZERO' if verified_zero else 'KNOWN' if complete else 'PARTIAL' if known else 'UNKNOWN'
        usable = [i for i in known if i['irrigation_net_mm'] is not None]
        gross = sum(i['irrigation_gross_mm'] for i in usable)
        net = sum(i['irrigation_net_mm'] for i in usable)
        daily.append(dict(date=str(day), start=iso(start), end=iso(end), farm_id=str(farm_id), zone_id=zone_id,
                          timezone=timezone_name, status=status, intervals=intervals,
                          volume_L=total if complete else None, known_volume_L=total,
                          known_runtime_minutes=sum(i['runtime_minutes'] or 0 for i in intervals) if any(i['runtime_minutes'] is not None for i in intervals) else None,
                          irrigation_gross_mm=sum(i['irrigation_gross_mm'] for i in known) if complete else None,
                          irrigation_net_mm=net if complete and len(usable) == len(known) else None,
                          known_irrigation_gross_mm=sum(i['irrigation_gross_mm'] for i in known) if known else None,
                          known_irrigation_net_mm=net if usable else None,
                          coverage_fraction=sum(i['end_ts'] - i['start_ts'] for i in known) / (end - start),
                          unknown_intervals=[{'start': i['start'], 'end': i['end'], 'reason': i['reason']} for i in unknown],
                          warnings=sorted(warnings),
                          fao56_input_gross_mm=gross, fao56_input_net_mm=net,
                          fao56_efficiency=net / gross if gross else 1.0,
                          model_ready=complete and len(usable) == len(known)))
    complete = all(row['model_ready'] for row in daily)
    return dict(schema_version=1, farm_id=str(farm_id), zone_id=zone_id, timezone=timezone_name,
                mapping_verified=bool(selected),
                as_of=as_of.isoformat(), complete=complete, days=daily,
                missing_data_policy='COMPLETE_HISTORY' if complete else 'KNOWN_PORTION_ONLY_SCENARIO',
                limitations=['Trạng thái relay không chứng minh nước chảy; runtime lấy mẫu là ước tính có chính sách.',
                             'Phần chưa biết không phải 0 đã đo. Kịch bản chỉ đưa phần có đủ căn cứ vào FAO-56.',
                             'Depth là gross; pyfao56 áp dụng ieff một lần. Dr là cuối ngày mô hình; không đồng hóa VWC.'])


async def load_delivery_history(farm_id, zone_id, dates, as_of):
    """Reuse scoped repository and pump.get_history transport, without any RPC."""
    from uuid import UUID
    from app.core.database import get_session_context
    from app.mcp.core.context import current_tool_context
    from app.models.device import Device
    from app.models.farm import Farm
    from app.repositories.device_repository import DeviceRepository
    from app.services.pump_history import observed_pump_history
    ctx = current_tool_context.get()
    if not ctx or UUID(str(farm_id)) not in (ctx.allowed_farm_ids or set()):
        raise ValueError('FORBIDDEN_FARM_SCOPE')
    if not {'device.view', 'telemetry.view'} <= set(ctx.permissions or set()):
        return daily_ledger(farm_id=farm_id, zone_id=zone_id, selected=[], histories={}, dates=dates,
                            as_of=as_of, warning='IRRIGATION_TELEMETRY_PERMISSION_MISSING')
    async with get_session_context() as db:
        farm = await db.get(Farm, UUID(str(farm_id)))
        devices = list(await DeviceRepository(db).get_by_farm(UUID(str(farm_id)), limit=1001))
        if len(devices) > 1000:
            raise ValueError('IRRIGATION_INVENTORY_LIMIT_EXCEEDED')
    zone_id, selected, warning = select_mapping(devices, zone_id)
    tz_name = selected[0][1].timezone if selected else 'Asia/Ho_Chi_Minh'
    tz = ZoneInfo(tz_name)
    start = milliseconds(datetime.combine(min(dates), time.min, tz))
    end = min(milliseconds(datetime.combine(max(dates) + timedelta(days=1), time.min, tz)), milliseconds(as_of))
    histories = {}
    for device, row in selected:
        key = (str(device.id), row.channel_id)
        if key in histories: continue
        configs = mappings(device.metadata_ or {})
        keys = list({k for r in configs if r.channel_id == row.channel_id for k in
                     r.state_keys + ([r.meter.key] if r.meter else []) + ([r.valve_key] if r.valve_key else [])})
        try:
            histories[key] = await observed_pump_history(farm, device, dict(start_ts=start, end_ts=end,
                channel_id=row.channel_id, _include_samples=True, _additional_keys=keys))
        except ValueError:
            histories[key] = {}
            warning = 'IRRIGATION_TELEMETRY_UNAVAILABLE'
    return daily_ledger(farm_id=farm_id, zone_id=zone_id, selected=selected, histories=histories,
                        dates=dates, as_of=as_of, timezone_name=tz_name, warning=warning)
