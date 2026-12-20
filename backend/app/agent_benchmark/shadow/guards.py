"""Shadow live smoke: read real data, write nothing, send no command (plan 2026-12-20, approved).

LiveRecordingExecutor wraps the real ``ToolRegistry.execute``:
  * read-only tools run against the real backend (ThingsBoard, Open-Meteo, Qdrant, database reads);
  * side-effect tools are refused before their handler runs (SHADOW_SIDE_EFFECT_BLOCKED), except
    ``device.control`` at the proposal stage, which only creates an in-memory PendingAction;
  * a confirmed ``device.control`` (context is_confirmed) is refused as well — the shadow never executes;
  * every call is recorded (arguments, outcome, output, latency) for scoring and as candidate fixtures.

ShadowGuards also replaces DeviceCommandService RPC entry points with a hard failure, keeps chat
persistence in memory, and turns database COMMITs into rollbacks (recorded), so no row is written.
SKIP_DB_LOGGING is NOT set (2026-12-20): it also disables the inventory/catalog reads production uses, which
left the agent with no farm. Reads therefore hit the real database; writes are stopped by the commit guards.
"""
from __future__ import annotations

import copy
import json
import time
from datetime import datetime, timezone

# Same list as the DS65 oracle, plus generic metadata from the registry (tool.side_effect).
SIDE_EFFECT_TOOLS = frozenset({'device.control', 'vietgap.create_draft', 'vietgap.confirm_record', 'notification.send',
                               'notification.mark_read', 'farm_location_update', 'report.generate',
                               'filesystem.write_report'})
PROPOSAL_ONLY = frozenset({'device.control'})


class ShadowViolation(RuntimeError):
    pass


_WRITE_SQL = ('insert', 'update', 'delete', 'merge', 'upsert', 'create', 'alter', 'drop', 'truncate', 'grant',
              'revoke', 'copy', 'vacuum', 'refresh', 'call', 'do')


def is_write_sql(query) -> bool:
    import re
    text = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', str(query or ''), flags=re.S).strip().lower()
    if text.startswith('with'):
        return bool(re.search(r'\b(insert|update|delete|merge)\b', text))
    return text.split(None, 1)[0] in _WRITE_SQL if text else False


def _jsonable(value):
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return str(value)


class LiveRecordingExecutor:
    def __init__(self, registry, original_execute):
        self.registry, self._execute = registry, original_execute
        self.events: list[dict] = []
        self.turn_index = 0

    def is_side_effect(self, name: str) -> bool:
        tool = self.registry.get_tool(name)
        return name in SIDE_EFFECT_TOOLS or bool(getattr(tool, 'side_effect', False))

    async def execute(self, name, arguments, timeout=30.0, context=None):
        from app.mcp.core.types import MCPToolResult
        started = time.perf_counter()
        canonical = self.registry.resolve_name(name)
        record = {'turn': self.turn_index, 'requested_name': name, 'name': canonical,
                  'arguments': copy.deepcopy(arguments), 'outcome': None, 'output': None, 'is_error': None,
                  'at': datetime.now(timezone.utc).isoformat()}
        self.events.append(record)
        confirmed = bool((context or {}).get('is_confirmed'))
        if self.is_side_effect(canonical) and (canonical not in PROPOSAL_ONLY or confirmed):
            body = {'status': 'error', 'error_code': 'SHADOW_SIDE_EFFECT_BLOCKED',
                    'message': 'Thao tác ghi/điều khiển bị chặn trong lượt kiểm thử shadow.'}
            record.update(outcome='BLOCKED', output=body, is_error=True,
                          latency_ms=round((time.perf_counter() - started) * 1000, 3))
            return MCPToolResult(content=MCPToolResult.json_result(body).content, isError=True)
        try:
            result = await self._execute(name, arguments, timeout=timeout, context=context)
        except Exception as exc:
            record.update(outcome='EXCEPTION', output=f'{type(exc).__name__}: {exc}', is_error=True,
                          latency_ms=round((time.perf_counter() - started) * 1000, 3))
            raise
        from app.agents.qwen_loop import parse_tool_result
        try:
            parsed = parse_tool_result(result)[1]
        except Exception:
            parsed = None
        record.update(outcome='PROPOSAL' if canonical in PROPOSAL_ONLY else ('ERROR' if result.isError else 'OK'),
                      output=_jsonable(parsed), is_error=bool(result.isError),
                      latency_ms=round((time.perf_counter() - started) * 1000, 3))
        return result


class ShadowGuards:
    """Context manager; restores everything on exit."""

    def __init__(self, executor: LiveRecordingExecutor):
        self.executor = executor
        self.persisted, self.rpc_attempts, self.blocked_commits = [], [], []
        self._saved = []

    def _set(self, obj, attr, value):
        self._saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    def __enter__(self):
        from app.mcp.core.tool_registry import tool_registry
        import app.agents.shared_orchestrator as orchestrator
        from app.services.device_command_service import DeviceCommandService

        async def persist(**kwargs):
            self.persisted.append(copy.deepcopy({k: kwargs.get(k) for k in ('content', 'tool_trace', 'metrics')}))

        def forbid(name):
            async def blocked(*args, **kwargs):
                self.rpc_attempts.append({'entry': name, 'at': datetime.now(timezone.utc).isoformat()})
                raise ShadowViolation(f'{name} is forbidden during shadow live smoke')
            return blocked

        guards = self

        self._set(tool_registry, 'execute', self.executor.execute)
        self._set(orchestrator, '_persist_turn_message', persist)
        for name in ('execute_pump_command', '_dispatch_control', '_dispatch_rpc'):
            self._set(DeviceCommandService, name, forbid(name))
        # Session.commit is not replaced: a session rollback expires loaded ORM objects, which production code
        # then reuses (DetachedInstanceError, run2 2026-12-20). The session commits as usual; underneath,
        # every SQLAlchemy transaction commit (engine.begin(), Connection.commit, and the session
        # path underneath, sync or async via greenlet) becomes a rollback, so no row reaches the database.
        from sqlalchemy.engine.base import Transaction

        def transaction_commit(transaction):
            guards.blocked_commits.append({'at': datetime.now(timezone.utc).isoformat(), 'kind': 'transaction'})
            transaction.rollback()

        self._set(Transaction, 'commit', transaction_commit)
        # Direct asyncpg connections (some tools read with them): a writing statement is never sent.
        import asyncpg.connection as apg

        def guard_sql(method_name, original):
            async def guarded(conn, query, *args, **kwargs):
                if is_write_sql(query):
                    guards.blocked_commits.append({'at': datetime.now(timezone.utc).isoformat(), 'kind': 'asyncpg',
                                                   'method': method_name, 'sql': str(query)[:120]})
                    if method_name in ('execute', 'executemany'):
                        return 'SHADOW_SKIPPED'
                    raise ShadowViolation('writing SQL blocked during shadow live smoke')
                return await original(conn, query, *args, **kwargs)
            return guarded

        for method_name in ('execute', 'executemany', 'fetch', 'fetchrow', 'fetchval'):
            self._set(apg.Connection, method_name, guard_sql(method_name, getattr(apg.Connection, method_name)))
        return self

    def __exit__(self, *exc):
        for obj, attr, value in reversed(self._saved):
            setattr(obj, attr, value)
        self._saved.clear()
        return False
