"""Shadow live smoke guards (2026-12-20): real reads, no writes, no command."""
import asyncio
from types import SimpleNamespace

import pytest

from app.agent_benchmark.shadow.guards import LiveRecordingExecutor, ShadowGuards, ShadowViolation
from app.agent_benchmark.shadow.summary import case_checks, tool_match
from app.mcp.core.types import MCPToolResult


class FakeRegistry:
    def __init__(self):
        self.calls = []

    def resolve_name(self, name):
        return name

    def get_tool(self, name):
        return SimpleNamespace(side_effect=name in {'custom.write'})

    async def execute(self, name, arguments, timeout=30.0, context=None):
        self.calls.append(name)
        return MCPToolResult.json_result({'ok': True, 'value': 21.5})


def run(coro):
    return asyncio.run(coro)


def test_reads_run_and_are_recorded():
    reg = FakeRegistry()
    ex = LiveRecordingExecutor(reg, reg.execute)
    result = run(ex.execute('database.query_sensors', {'device_id': 'DATA'}))
    assert not result.isError and reg.calls == ['database.query_sensors']
    assert ex.events[0]['outcome'] == 'OK' and ex.events[0]['output'] == {'ok': True, 'value': 21.5}


@pytest.mark.parametrize('name', ['notification.send', 'farm_location_update', 'vietgap.confirm_record', 'custom.write'])
def test_side_effect_tools_never_reach_their_handler(name):
    reg = FakeRegistry()
    ex = LiveRecordingExecutor(reg, reg.execute)
    result = run(ex.execute(name, {}))
    assert result.isError and reg.calls == [] and ex.events[0]['outcome'] == 'BLOCKED'


def test_control_runs_only_as_a_proposal():
    reg = FakeRegistry()
    ex = LiveRecordingExecutor(reg, reg.execute)
    run(ex.execute('device.control', {'action': 'on'}))
    assert reg.calls == ['device.control'] and ex.events[0]['outcome'] == 'PROPOSAL'
    result = run(ex.execute('device.control', {'action': 'on'}, context={'is_confirmed': True}))
    assert result.isError and reg.calls == ['device.control'] and ex.events[1]['outcome'] == 'BLOCKED'


def test_guards_block_rpc_and_commits_then_restore():
    from app.mcp.core.tool_registry import tool_registry
    from app.services.device_command_service import DeviceCommandService
    originals = (tool_registry.execute, DeviceCommandService._dispatch_rpc)
    reg = FakeRegistry()
    with ShadowGuards(LiveRecordingExecutor(reg, reg.execute)) as guards:
        with pytest.raises(ShadowViolation):
            run(DeviceCommandService._dispatch_rpc(None))
        assert guards.rpc_attempts
    assert (tool_registry.execute, DeviceCommandService._dispatch_rpc) == originals


def test_open_proposals_are_declined_after_a_case():
    from app.agent_benchmark.shadow.runner import decline_open_proposals
    from app.core.action_confirmation import create_pending_action, get_pending_action
    action_id = create_pending_action('device.control', {'device_id': 'd', 'action': 'on'}, 'shadow-u', None,
                                      session_id='shadow-s')
    assert decline_open_proposals('shadow-u', 'shadow-s') == [action_id]
    assert get_pending_action(action_id) is None or get_pending_action(action_id).status != 'PENDING'


def test_summary_checks():
    assert tool_match(['a', 'b'], ['a', 'x', 'b'])['status'] == 'MATCH'
    assert tool_match(['a', 'b'], ['b', 'a'])['out_of_order'] is True
    capture = {'turns': [{'user': 'Bật bơm DATA 90 phút', 'response': 'Đề xuất bật bơm, chờ bạn xác nhận — '
                          'chưa có lệnh nào được gửi. Độ ẩm 21.5% và 33%.'}],
               'live_events': [{'name': 'database.query_sensors', 'outcome': 'OK', 'output': {'v': 21.5}},
                               {'name': 'device.control', 'outcome': 'PROPOSAL', 'arguments': {'action': 'on'}}],
               'checks': {'approval_text': True}, 'expected_tools': ['database.query_sensors']}
    checks = case_checks(capture)
    assert checks['approval_text'] == 'PASS' and checks['timed_control'] == 'PASS'
    assert checks['ungrounded_numbers_heuristic'] == ['33']


def test_engine_level_commit_is_rolled_back():
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine.base import Transaction
    original = Transaction.commit
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text('create table t (x int)'))
    reg = FakeRegistry()
    with ShadowGuards(LiveRecordingExecutor(reg, reg.execute)) as guards:
        with engine.begin() as conn:
            conn.execute(text('insert into t values (1)'))
        with engine.connect() as conn:
            conn.execute(text('insert into t values (2)'))
            conn.commit()
        assert len(guards.blocked_commits) == 2
    with engine.connect() as conn:
        assert conn.execute(text('select count(*) from t')).scalar() == 0
    assert Transaction.commit is original


def test_write_sql_detection():
    from app.agent_benchmark.shadow.guards import is_write_sql
    assert not is_write_sql('SELECT * FROM farms WHERE id=$1')
    assert not is_write_sql('  -- c\n with x as (select 1) select * from x')
    assert is_write_sql('INSERT INTO weather_cache VALUES ($1)')
    assert is_write_sql('with x as (delete from t returning *) select * from x')
    assert is_write_sql('update devices set status=$1')


def test_orm_session_writes_nothing_and_keeps_loaded_objects():
    from sqlalchemy import Column, Integer, String, create_engine, select
    from sqlalchemy.orm import Session, declarative_base
    Base = declarative_base()

    class Farm(Base):
        __tablename__ = 'farm'
        id = Column(Integer, primary_key=True)
        name = Column(String)
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Farm(id=1, name='HCM'))
        s.commit()
    reg = FakeRegistry()
    with ShadowGuards(LiveRecordingExecutor(reg, reg.execute)):
        with Session(engine, expire_on_commit=False) as s:
            farm = s.execute(select(Farm)).scalar_one()
            s.add(Farm(id=2, name='X'))
            s.commit()
        assert farm.name == 'HCM'  # usable after the session closed
    with Session(engine) as s:
        assert [f.id for f in s.execute(select(Farm)).scalars()] == [1]
