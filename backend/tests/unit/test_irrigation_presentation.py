"""Actual result -> renderer -> final trace snapshot, without changing science."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from app.agents.irrigation_presentation import irrigation_presentation
from app.agents.qwen_loop import QwenTurn
from app.mcp.core.types import MCPToolResult
from test_qwen_loop import env, proposal
from test_chat_interaction_ownership import owned


def test_projection_accepts_handler_provenance_mapping(data):
    data['input_provenance'] = {
        'irrigated_area_m2': 'user_literal',
        'flow_rate_m3_h': 'user_literal',
    }
    view = irrigation_presentation(data)
    assert view['input_provenance'] == [
        {'parameter': 'irrigated_area_m2', 'source': 'user_literal'},
        {'parameter': 'flow_rate_m3_h', 'source': 'user_literal'},
    ]


@pytest.fixture
def data():
    return json.loads((Path(__file__).resolve().parents[1] / 'fixtures/irrigation_analysis.json').read_text(encoding='utf-8'))


def test_projection_preserves_numbers_nulls_distinct_limits_and_provenance(data):
    original = deepcopy(data)
    data['auth_token'] = 'never-project'
    data['input_provenance'][0]['password'] = 'never-project'
    view = irrigation_presentation(data)
    assert view['recommendation']['root_zone_depletion_mm'] == 5.87
    assert view['recommendation']['irrigation_quantity'] is None
    assert view['quantity_availability']['volume'] == 'not_applicable'
    assert len(view['warnings']) == 2
    assert view['input_provenance'][1]['value'] == 0
    assert 'never-project' not in json.dumps(view)
    assert original['recommendation'] == data['recommendation']  # pure projection


def test_available_zero_and_unavailable_duration_are_separate(data):
    data['recommendation'].update(decision_status='IRRIGATION_RECOMMENDED',irrigation_quantity={
        'volume_m3':0, 'duration_minutes':None,'duration_calculation_note':'Thiếu lưu lượng bơm.'})
    view = irrigation_presentation(data)
    assert view['quantity_availability'] == {'volume':'available','duration':'unavailable','reason':'Thiếu lưu lượng bơm.'}
    assert view['recommendation']['irrigation_quantity']['volume_m3'] == 0
    data['recommendation']['decision_status'] = 'INSUFFICIENT_DATA'
    data['recommendation']['irrigation_quantity'] = None
    assert irrigation_presentation(data)['quantity_availability']['volume'] == 'unavailable'


def test_error_has_no_fake_success(data):
    view = irrigation_presentation({'message':'Dịch vụ thời tiết timeout.'},failed=True)
    assert view['analysis_status'] == 'error' and not view['recommendation']
    assert 'timeout' in view['error_message']
    assert irrigation_presentation({'unrelated':True}) is None


def test_response_attaches_typed_blocks_to_same_event_and_preserves_other_results(data):
    turn = QwenTurn.__new__(QwenTurn)
    turn.results = [('irrigation.analyze_need',{},MCPToolResult.json_result(data)),
                    ('farm.list',{},MCPToolResult.json_result({'farms':[],'total':0}))]
    turn.state = NS(trace=[{'phase':'response','event_id':'req-a:ev:9','request_id':'req-a'}],original='Phân tích tưới và liệt kê trang trại',reason='ANSWER')
    turn.target_failure = None; turn.action_failure_message = None; turn.interaction = None
    text = turn.response()
    assert 'Phân tích tưới' in text  # legacy/read aloud remains usable
    assert len(turn.state.trace)==1
    event=turn.state.trace[0]
    assert event['event_id']=='req-a:ev:9'
    blocks=event['presentation']['blocks']
    assert [b['type'] for b in blocks]==['irrigation_analysis','markdown']
    assert blocks[0]['data']['recommendation']['root_zone_depletion_mm']==5.87
    assert blocks[1]['content'] in text
    # A failure tail must remain visible alongside already collected results.
    turn.action_failure_message='Còn thiếu dữ liệu của phần yêu cầu khác.'
    turn._unsatisfied_parts=lambda:{'r2':'Phần còn thiếu'}
    turn.response()
    assert event['presentation']['blocks'][-2]['content']==turn.action_failure_message


@pytest.mark.asyncio
async def test_real_turn_emits_presentation_in_final_snapshot_and_persistence(env, data, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from app.agents.qwen_loop import stream_qwen_turn
    from app.mcp.core.types import ToolInputSchema
    data['farm_id']=str(env.farm)
    calls=[]
    async def analyze(**args):
        calls.append(args)
        return MCPToolResult.json_result(data)
    env.registry.register('irrigation.analyze_need','Phân tích nhu cầu tưới FAO-56',analyze,
        ToolInputSchema(properties={'farm_id':{'type':'string'},'date':{'type':'string'},
            'irrigated_area_m2':{'type':'number'},'flow_rate_m3_h':{'type':'number'}}),operation_kind='irrigation_analysis')
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target',AsyncMock(return_value=(NS(id=env.farm),None)))
    persisted=AsyncMock()
    monkeypatch.setattr('app.agents.shared_orchestrator._persist_turn_message',persisted)
    env.service.get_chat_message_content.return_value=NS(content=json.dumps(proposal('irrigation.analyze_need')))
    # This tests presentation after valid inputs, not bypass of the input gate.
    chunks=[chunk async for chunk in stream_qwen_turn(env.agent,env.service,env.execution,'Hôm nay trang trại có cần tưới không? Diện tích 2500 m², lưu lượng 3 m³/giờ.',asyncio.Event(),selected_tools=['irrigation.analyze_need'])]
    assert len(calls)==1, chunks
    snapshot=next(chunk for chunk in chunks if chunk.startswith('[AGENT_TRACE]'))
    trace=json.loads(snapshot.removeprefix('[AGENT_TRACE]').removesuffix('[/AGENT_TRACE]'))
    terminal=next(event for event in reversed(trace) if event['phase']=='response')
    assert terminal['stop_reason']=='ANSWER'
    assert terminal['request_id']==env.ctx.request_id
    assert terminal['presentation']['blocks'][0]['data']['recommendation']['root_zone_depletion_mm']==5.87
    assert persisted.await_count==1
    assert persisted.call_args.kwargs['tool_trace']==trace


@pytest.mark.asyncio
async def test_projection_round_trips_in_existing_message_json_column(owned, data):
    from app.services.chat_interaction_history import persist_assistant
    trace=[{'phase':'response','request_id':owned.request,'event_id':f'{owned.request}:response',
            'status':'success','stop_reason':'ANSWER','presentation':{'schema_version':1,'blocks':[
                {'type':'irrigation_analysis','data':irrigation_presentation(data)}]}}]
    row=await persist_assistant(owned.repo,owned.sid,str(owned.user.id),'Phân tích tưới',trace,{'request_id':owned.request},0)
    await owned.db.commit()
    await owned.db.refresh(row)
    assert row.id==owned.message.id
    assert row.trace_data==trace
    assert row.trace_data[0]['presentation']['blocks'][0]['data']['recommendation']['irrigation_quantity'] is None
