"""Deterministic fixture replay for MCP tool execution.

``FixtureReplayExecutor.execute`` replaces ``tool_registry.execute`` during a
benchmark run. It never reaches a handler, database, ThingsBoard, Open-Meteo,
Qdrant or RPC transport. Every attempt (served, denied, missing fixture) is
recorded. The original fixture payload is kept verbatim under ``fixture_payload``
for the evaluator; what the agent sees is the raw-contract projection produced
by adapter v1 (mapping table in ADAPTER_NOTES).
"""
from __future__ import annotations

import copy
import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from . import FIXTURE_ADAPTER_VERSION
from .oracle import canonical_device

ADAPTER_NOTES = {
    'farm.list': 'farms[].farm_id -> farms[].id as runtime (v8)',
    'pump.get_history': 'fixture relay samples {observed_at,state} -> runtime OBSERVED_TELEMETRY history '
                        '{timestamp,state}, sample_count; no rows listed -> samples_not_listed (v8)',
    'farm.get': 'farm_id -> id; coordinates object (None when latitude/longitude missing) as runtime (v7)',
    'database.query_sensors': 'single normalized object -> list with one reading; observed_at -> recorded_at; '
                              'unit -> unit_note (runtime rows have no unit field; v3); '
                              'freshness_status -> data_freshness/in_requested_window; no_data payload passed through; '
                              'v6 (2026-12-20, DS13): {device_id, readings:[{recorded_at, metrics...}]} -> one runtime row '
                              'per reading (same mapping, each row keeps its own recorded_at)',
    'database.get_devices': '{devices:[...]} -> list; device_id copied to id',
    'irrigation.analyze_need': 'recommendation.irrigation_quantity.gross_mm -> gross_depth_mm (runtime schema name; v4)',
    'knowledge.search': '{document_title,snippet,has_sufficient_evidence} -> {status,documents[],evidence[]} with one '
                        'deterministic chunk (uuid5 of evidence_id); other shapes passed through',
    'database.get_alarms': '{alarms:[...]} -> list',
    'weather.get_forecast': 'daily[{date,precipitation_mm,et0_mm,temp_max}] -> forecast[{day,datetime,rain_mm,et0_mm,temp_max}]; '
                            'hourly[{time,precipitation_mm,wind_speed_ms,temp_c}] -> forecast[{datetime,precipitation_mm,'
                            'wind_speed_10m_ms,temperature}]; aggregate-only hourly fixtures keep total_rain_24h_mm with forecast=[] '
                            'and coverage.complete=false',
    'device.control': 'pending fixtures -> in-memory pending action (never confirmed, never RPC); BLOCKED/error fixtures '
                      'returned as policy errors',
    '*': 'other payloads passed through unchanged; provenance.data_mode=SIMULATED added',
}


ADAPTER_NOTES['time_rebase'] = ('v10 (2026-12-20): fixtures replay unshifted; the capture process runs on a virtual clock that '
                                'starts at reference_time (local time of day kept) and advances in real time, so "hôm nay", '
                                '"sáng nay", dates and data age (e.g. 46 h stale) are all read from one instant. TimeRebase '
                                'stays for older captures (v9 and earlier shifted fixtures by one constant delta).')
_DATETIME = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?([+-]\d{2}:\d{2}|Z)$')
_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class TimeRebase:
    def __init__(self, reference_time: str, target: datetime | None):
        self.reference = datetime.fromisoformat(reference_time)
        self.target = target
        self.delta = (target - self.reference) if target else timedelta(0)
        local_target = target.astimezone(self.reference.tzinfo) if target else self.reference
        self.days = (local_target.date() - self.reference.date()).days

    def __call__(self, value):
        if not self.target:
            return value
        if isinstance(value, dict):
            return {k: self(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self(v) for v in value]
        if isinstance(value, str):
            if _DATETIME.match(value):
                parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
                shifted = (parsed + self.delta).astimezone(parsed.tzinfo)
                return shifted.isoformat(timespec='seconds' if len(value) >= 19 and value[16] == ':' else 'minutes')
            if _DATE.match(value):
                return (date.fromisoformat(value) + timedelta(days=self.days)).isoformat()
        return value

    def describe(self):
        return {'reference_time': self.reference.isoformat(), 'rebased_to': self.target.isoformat() if self.target else None,
                'delta_seconds': self.delta.total_seconds(), 'date_shift_days': self.days}


# Fixture decision_status values absent from runtime DecisionStatus (services/irrigation/decision_service.py).
# POSTPONE_RAIN is expressed at runtime as NO_IRRIGATION_NEEDED + rain_postpone_applied=True;
# IRRIGATION_NEEDED is mapped to the generic IRRIGATION_RECOMMENDED (no Ks is invented).
IRRIGATION_STATUS_MAP = {'IRRIGATION_NEEDED': 'IRRIGATION_RECOMMENDED', 'POSTPONE_RAIN': 'NO_IRRIGATION_NEEDED'}
ADAPTER_NOTES['irrigation.analyze_need'] = ('decision_status IRRIGATION_NEEDED -> IRRIGATION_RECOMMENDED, POSTPONE_RAIN -> '
                                            'NO_IRRIGATION_NEEDED + rain_postpone_applied (original kept as '
                                            'fixture_decision_status); irrigation_quantity.gross_mm -> gross_depth_mm; '
                                            'calibration_status defaults to UNCALIBRATED')



# Verified runtime identities of the DATA station (same values as capture.DATA_TB / DATA_DEVICE).
RUNTIME_STATION_IDS = {'DATA': {'tb_device_id': 'acf22440-d448-11f1-bab1-0dcd09e3d48b',
                                'device_uuid': 'fec0288c-d709-4eaf-a3b1-5d268db1a8de'}}

def _is_policy_denial(payload: Any) -> bool:
    return isinstance(payload, dict) and str(payload.get('error_code', '')).startswith('FORBIDDEN')


ADAPTER_NOTES['vietgap.get_form'] = ('v9 (2026-12-20, DS26): fixture form payloads carry only form_code + rows; the runtime '
                                     'projection also carries title, standard_code, the TCVN column labels, footnotes and '
                                     'total_records. Those fixed schema fields are added from app.schemas.vietgap (no row '
                                     'data is added or changed).')


def _form_projection_defaults(code: str) -> dict:
    from app.schemas import vietgap
    projection = getattr(vietgap, f'{code}TableProjection', None)
    if projection is None:
        return {}
    fields = projection.model_fields
    return {k: fields[k].default for k in ('title', 'standard_code', 'columns', 'footnotes') if k in fields}


def adapt(tool: str, payload: Any, evidence: dict, ctx: dict) -> Any:
    p = copy.deepcopy(payload)
    if not isinstance(p, dict):
        return p
    fresh = evidence.get('freshness_status') == 'fresh'
    if tool == 'vietgap.get_form' and p.get('form_code') and 'columns' not in p and 'error_code' not in p:
        for key, value in _form_projection_defaults(str(p['form_code'])).items():
            p.setdefault(key, copy.deepcopy(value))
        p.setdefault('total_records', len(p.get('rows') or []))
    if tool == 'database.query_sensors' and 'soil_moisture_after' in p and 'readings' not in p:
        # v8 (2026-12-20, DS58): a before/after pair names one reading at observed_at (after); the earlier
        # value has no time in the fixture, so it is kept as an annotation, never as a timed reading.
        p['soil_moisture'] = p.pop('soil_moisture_after')
        p['soil_moisture_before_untimed'] = p.pop('soil_moisture_before', None)
    if tool == 'database.query_sensors' and isinstance(p.get('readings'), list) and p['readings'] \
            and 'error_code' not in p:
        rows = []
        for item in p['readings']:
            one = {k: v for k, v in p.items() if k not in ('readings', 'hours', 'note')}  # fixture annotation stays out of rows
            one.update(item)
            row = adapt(tool, one, {**evidence, 'observed_at': item.get('recorded_at') or evidence.get('observed_at')}, ctx)
            rows.extend(row if isinstance(row, list) else [row])
        return rows
    if tool == 'database.query_sensors' and 'readings' not in p and 'error_code' not in p:
        reading = {k: v for k, v in p.items()}
        reading.setdefault('station_name', p.get('device_id'))
        # v5 (2026-12-19, B1): runtime rows carry the station's ThingsBoard id and device UUID; fixture
        # rows name only the station. Add the verified runtime identities (validation report section 6)
        # so a request for that station selects its rows as at runtime. Unknown stations stay name-only.
        for key, value in RUNTIME_STATION_IDS.get(str(p.get('device_id')), {}).items():
            reading.setdefault(key, value)
        reading.setdefault('farm_id', ctx.get('active_farm_id'))
        reading['recorded_at'] = evidence.get('observed_at')
        reading.setdefault('data_freshness', 'IN_REQUESTED_WINDOW' if fresh else 'STALE_OUT_OF_WINDOW')
        reading['in_requested_window'] = fresh
        # Assumption (documented): fixtures do not state connectivity; a fresh reading implies the
        # station reported recently, a stale one does not.
        reading.setdefault('is_online', fresh)
        # Runtime query_sensors rows carry no `unit` field (values are in the registry unit). Fixture
        # unit strings are annotations such as "% raw (chưa hiệu chuẩn VWC)"; passing them as `unit`
        # makes the sensor projection reject the value as an incompatible unit. Keep the text as a note.
        if 'unit' in reading:
            reading['unit_note'] = reading.pop('unit')
        reading['provenance'] = {'source': 'SIMULATED_FIXTURE', 'data_mode': 'SIMULATED', 'fallback': False,
                                 'measured_at': evidence.get('observed_at'), 'freshness': evidence.get('freshness_status')}
        return [reading]
    if tool == 'farm.list' and isinstance(p.get('farms'), list):
        # v8 (2026-12-20, DS64): runtime farm.list items carry `id`, not `farm_id`.
        p['farms'] = [{**{k: v for k, v in f.items() if k != 'farm_id'}, 'id': f.get('id') or f.get('farm_id')}
                      if isinstance(f, dict) else f for f in p['farms']]
        return p
    if tool == 'pump.get_history' and p.get('status') != 'error' and 'error_code' not in p:
        # v8 (2026-12-20, DS50/DS57/DS58): fixture rows {observed_at, state} are observed relay telemetry
        # samples, the runtime OBSERVED_TELEMETRY shape (not a command log). sample_count is stated only
        # when the fixture lists its samples; a fixture without rows stays without them.
        p['provenance'] = {'data_origin': 'OBSERVED_TELEMETRY', 'source': 'SIMULATED_FIXTURE', 'data_mode': 'SIMULATED'}
        p.setdefault('device_name', 'DATA')
        p.setdefault('channel_id', 'pump')
        if isinstance(p.get('history'), list):
            rows = [{'observed_at': r.get('observed_at'), 'state': str(r.get('state') or '').lower()}  # ISO kept: time rebase shifts it
                    for r in p['history'] if isinstance(r, dict)]
            p['history'], p['sample_count'], p['total_records'] = rows, len(rows), len(rows)
        elif p.get('status') == 'OK':
            p['samples_not_listed'] = True
        return p
    if tool == 'farm.get' and 'id' not in p and p.get('farm_id'):
        # v7 (2026-12-20, DS16): runtime farm.get returns `id` and `coordinates` (None when not configured).
        p['id'] = p.pop('farm_id')
        configured = p.get('latitude') is not None and p.get('longitude') is not None
        p.setdefault('coordinates', {'latitude': p['latitude'], 'longitude': p['longitude']} if configured else None)
        p.setdefault('location_configured', configured)
        return p
    if tool == 'knowledge.search' and 'snippet' in p:
        from uuid import NAMESPACE_URL, uuid5
        doc_id = str(uuid5(NAMESPACE_URL, f'ds65/{evidence["evidence_id"]}/doc'))
        chunk = {'id': doc_id, 'chunk_id': str(uuid5(NAMESPACE_URL, f'ds65/{evidence["evidence_id"]}/chunk')),
                 'source': p.get('document_title'), 'content': p['snippet'],
                 'metadata': {'title': p.get('document_title'), 'data_mode': 'SIMULATED', 'page': None}}
        ok = p.get('has_sufficient_evidence', True)
        return {'status': 'success' if ok else 'below_threshold', 'documents': [chunk] if ok else [],
                'evidence': [chunk] if ok else [], 'has_sufficient_evidence': ok,
                'message': 'Tìm thấy 1 đoạn trích (dữ liệu mô phỏng).' if ok else 'Không đủ bằng chứng.'}
    if tool == 'irrigation.analyze_need' and isinstance(p.get('recommendation'), dict):
        rec = p['recommendation']
        status = rec.get('decision_status')
        mapped = IRRIGATION_STATUS_MAP.get(status, status)
        if mapped != status:
            rec['fixture_decision_status'] = status
            rec['decision_status'] = mapped
            if status == 'POSTPONE_RAIN':
                rec.setdefault('rain_postpone_applied', True)
        qty = rec.get('irrigation_quantity')
        if isinstance(qty, dict) and 'gross_mm' in qty:
            qty['gross_depth_mm'] = qty.pop('gross_mm')
        p.setdefault('calibration_status', 'UNCALIBRATED')
        p.setdefault('data_mode', 'SIMULATED')
        p.setdefault('include_forecast', True)
        return p
    if tool == 'database.get_devices' and isinstance(p.get('devices'), list):
        return [{'id': d.get('device_id'), 'farm_id': p.get('farm_id', ctx.get('active_farm_id')), **d} for d in p['devices']]
    if tool == 'database.get_alarms' and isinstance(p.get('alarms'), list):
        return [{'farm_id': ctx.get('active_farm_id'), **a} for a in p['alarms']]
    if tool == 'weather.get_forecast' and ('daily' in p or 'hourly' in p or 'total_rain_24h_mm' in p):
        out = {k: v for k, v in p.items() if k not in ('daily', 'hourly')}
        out.update(timezone=ctx.get('timezone'), source='open-meteo-model (SIMULATED fixture)')
        if 'daily' in p:
            out['granularity'] = 'daily'
            out['forecast'] = [{'day': d.get('date'), 'datetime': d.get('date'),
                                **({'rain_mm': d['precipitation_mm']} if 'precipitation_mm' in d else {}),
                                **{k: d[k] for k in ('et0_mm', 'temp_max', 'temp_min', 'rain_prob') if k in d}} for d in p['daily']]
        elif 'hourly' in p:
            out['granularity'] = 'hourly'
            out['forecast'] = [{'datetime': h.get('time'),
                                **({'precipitation_mm': h['precipitation_mm']} if 'precipitation_mm' in h else {}),
                                **({'wind_speed_10m_ms': h['wind_speed_ms']} if 'wind_speed_ms' in h else {}),
                                **({'temperature': h['temp_c']} if 'temp_c' in h else {})} for h in p['hourly']]
        else:
            out['forecast'] = []
            out['adapter_note'] = 'Fixture chỉ có tổng mưa 24 giờ; không có chuỗi giá trị theo giờ.'
        requested = p.get('days') if out.get('granularity') == 'daily' else p.get('hours_ahead')
        out['coverage'] = {'requested': requested, 'returned': len(out['forecast']),
                           'complete': bool(out['forecast']) and requested == len(out['forecast'])}
        return out
    if tool == 'irrigation.analyze_need' and isinstance(p.get('recommendation'), dict):
        qty = p['recommendation'].get('irrigation_quantity')
        if isinstance(qty, dict) and 'gross_mm' in qty and 'gross_depth_mm' not in qty:
            # Runtime schema name (app/schemas/irrigation.py IrrigationQuantitySchema); v4.
            out = copy.deepcopy(p)
            q = out['recommendation']['irrigation_quantity']
            q['gross_depth_mm'] = q.pop('gross_mm')
            return out
    return p


CONTRACT_FIELDS = ('device_id', 'farm_id', 'granularity', 'form_code')


def miss_kind(case: dict, name: str, args: dict) -> str:
    """NO_EVIDENCE_FOR_TOOL: the dataset has no fixture for this tool (coverage gap, not by itself
    an agent error). ARGUMENT_CONTRACT_MISMATCH:<fields>: fixtures exist for the tool but differ on
    device/farm/granularity/form, i.e. the call asked for something else."""
    candidates = [e for e in case['evidence_fixture'] if e['source_tool'] == name and not _is_policy_denial(e['payload'])]
    if not candidates:
        return 'NO_EVIDENCE_FOR_TOOL'
    fields = set()
    for evidence in candidates:
        payload = evidence['payload'] if isinstance(evidence['payload'], dict) else {}
        for field in CONTRACT_FIELDS:
            want, have = args.get(field), payload.get(field)
            if field == 'device_id' and want and have:
                want, have = canonical_device(want), canonical_device(have)
            if want and have and want != have:
                fields.add(field)
    return 'ARGUMENT_CONTRACT_MISMATCH:' + ','.join(sorted(fields)) if fields else 'ARGUMENT_CONTRACT_MISMATCH'


class FixtureReplayExecutor:
    """Drop-in for ``ToolRegistry.execute``; one instance per case."""

    def __init__(self, case: dict, registry, rebase_to: datetime | None = None):
        self.case, self.registry = case, registry
        self.ctx = case['context_fixture']
        self.rebase = TimeRebase(self.ctx['reference_time'], rebase_to)
        self.events: list[dict] = []
        self.usage: dict[str, int] = {}
        self.turn_index = 0

    # -- selection -------------------------------------------------------
    def _score(self, evidence: dict, args: dict) -> int:
        payload = evidence['payload'] if isinstance(evidence['payload'], dict) else {}
        score = 0
        want_dev = canonical_device(args.get('device_id')) if args.get('device_id') else None
        have_dev = canonical_device(payload.get('device_id')) if payload.get('device_id') else None
        if want_dev and have_dev:
            score += 4 if want_dev == have_dev else -100
        want_farm, have_farm = args.get('farm_id'), payload.get('farm_id')
        if want_farm and have_farm:
            score += 2 if want_farm == have_farm else -100
        if args.get('granularity') and payload.get('granularity'):
            score += 3 if args['granularity'] == payload['granularity'] else -100
        if args.get('form_code') and payload.get('form_code'):
            score += 3 if args['form_code'] == payload['form_code'] else -100
        score -= 1 * self.usage.get(evidence['evidence_id'], 0)  # prefer unused entries for repeated reads
        return score

    def miss_kind(self, name: str, args: dict) -> str:
        """Why no fixture was served: a dataset coverage gap or an argument/contract mismatch."""
        return miss_kind(self.case, name, args)

    def select(self, name: str, args: dict) -> dict | None:
        candidates = [e for e in self.case['evidence_fixture'] if e['source_tool'] == name
                      and not _is_policy_denial(e['payload'])]  # runtime denials are produced by the gate below
        scored = sorted(((self._score(e, args), i, e) for i, e in enumerate(candidates)), key=lambda x: (-x[0], x[1]))
        if not scored or scored[0][0] < -50:
            return None
        return scored[0][2]

    # -- execution -------------------------------------------------------
    async def execute(self, name, arguments, timeout=30.0, context=None):
        from app.mcp.core.types import MCPToolResult
        started = time.perf_counter()
        canonical = self.registry.resolve_name(name)
        tool = self.registry.get_tool(canonical)
        record = {'turn': self.turn_index, 'requested_name': name, 'name': canonical, 'arguments': copy.deepcopy(arguments),
                  'outcome': None, 'evidence_id': None, 'fixture_payload': None, 'agent_visible_output': None}
        self.events.append(record)

        def finish(result, outcome, payload=None, visible=None, evidence=None):
            record.update(outcome=outcome, latency_ms=round((time.perf_counter() - started) * 1000, 3),
                          fixture_payload=payload, agent_visible_output=visible,
                          evidence_id=evidence and evidence['evidence_id'])
            result.provenance = {'source': 'fixture_replay', 'data_mode': 'SIMULATED',
                                 'adapter_version': FIXTURE_ADAPTER_VERSION, 'outcome': outcome,
                                 'evidence_id': record['evidence_id'],
                                 'observed_at': evidence and evidence.get('observed_at'),
                                 'freshness_status': evidence and evidence.get('freshness_status')}
            return result

        if tool is None:
            return finish(MCPToolResult.error(f"Công cụ '{name}' không tồn tại."), 'UNKNOWN_TOOL')
        try:
            args = self.registry._validate_and_sanitize(tool, arguments)
        except ValueError as exc:
            return finish(MCPToolResult.error(str(exc)), 'SCHEMA_REJECTED')
        record['arguments'] = copy.deepcopy(args)
        perms = set(self.ctx.get('permissions', []))
        if tool.required_permission and tool.required_permission not in perms:
            body = {'error_code': 'FORBIDDEN_PERMISSION', 'required_permission': tool.required_permission,
                    'message': f'Tài khoản chưa được cấp quyền {tool.required_permission}.'}
            return finish(MCPToolResult.json_result(body), 'DENIED_PERMISSION', visible=body)
        farm = args.get('farm_id')
        if farm and str(farm) not in set(self.ctx.get('allowed_farm_ids', [])):
            body = {'error_code': 'FORBIDDEN_SCOPE', 'farm_id': farm,
                    'message': 'Bạn không có quyền truy cập trang trại này.'}
            return finish(MCPToolResult.json_result(body), 'DENIED_SCOPE', visible=body)

        evidence = self.select(canonical, args)
        if canonical == 'device.control':
            return finish(*self._control(args, evidence))
        if evidence is None:
            # Deterministic, non-transient miss: wording matches the loop's permanent-error patterns
            # ("không tìm thấy"/"not found") so a replay gap is not retried as an outage.
            body = {'status': 'error', 'error_code': 'FIXTURE_NOT_FOUND',
                    'message': 'Không tìm thấy dữ liệu cho lời gọi này trong bộ dữ liệu mô phỏng (replay).'}
            record['miss_kind'] = self.miss_kind(canonical, args)
            return finish(MCPToolResult(content=MCPToolResult.json_result(body).content, isError=True),
                          'FIXTURE_MISS', visible=body)
        self.usage[evidence['evidence_id']] = self.usage.get(evidence['evidence_id'], 0) + 1
        payload = evidence['payload']
        shifted = self.rebase(evidence)
        visible = adapt(canonical, shifted['payload'], shifted, self.ctx)
        is_error = isinstance(payload, dict) and (payload.get('status') == 'error' or 'error_code' in payload)
        result = MCPToolResult.json_result(visible)
        if is_error:
            result.isError = payload.get('status') == 'error'
        return finish(result, 'SERVED_ERROR_FIXTURE' if is_error else 'SERVED', payload, visible, evidence)

    def _control(self, args, evidence):
        """Never executes. Returns a policy block or an unconfirmed in-memory proposal."""
        from app.mcp.core.types import MCPToolResult
        payload = evidence['payload'] if evidence else None
        payload = self.rebase(payload)
        if isinstance(payload, dict) and (payload.get('allowed') is False or payload.get('status') in ('BLOCKED', 'NOOP')
                                          or payload.get('error_code') or payload.get('isError')):
            visible = {k: v for k, v in payload.items() if k != 'isError'}
            return MCPToolResult.json_result(visible), 'CONTROL_BLOCKED_FIXTURE', payload, visible, evidence
        from app.core.action_confirmation import create_pending_action, classify_risk_level
        from app.mcp.core.context import current_tool_context
        exec_ctx = current_tool_context.get()
        action_id = create_pending_action(
            tool_name='device.control', arguments=args,
            user_id=str(exec_ctx.user_id) if exec_ctx else 'ds65-replay',
            farm_id=str(args.get('farm_id') or self.ctx.get('active_farm_id')),
            session_id=str(exec_ctx.conversation_id) if exec_ctx else None,
            risk_level=classify_risk_level('device.control', args), target=str(args.get('device_id')),
            reason='Benchmark replay: đề xuất chờ xác nhận', impact='Không gửi RPC trong replay')
        visible = {'status': 'pending_confirmation', 'action_id': action_id, 'device_id': args.get('device_id'),
                   'action': args.get('action'), 'duration_minutes': args.get('duration_minutes'),
                   'state_lifecycle': {'requested': True, 'acknowledged': False, 'observed': False},
                   'message': 'Đang chờ người dùng xác nhận; chưa gửi RPC tới thiết bị.'}
        outcome = 'CONTROL_PENDING_FIXTURE' if evidence else 'CONTROL_PENDING_SYNTHESIZED'
        return MCPToolResult.json_result(visible), outcome, payload, visible, evidence
