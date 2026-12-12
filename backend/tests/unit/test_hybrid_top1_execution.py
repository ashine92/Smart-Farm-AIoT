"""Hybrid chooses the tool; models may supply parameters, never reroute it."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,MagicMock
import pytest
from app.mcp.core.types import ToolInputSchema
from test_qwen_loop import env
from test_azure_shared_orchestrator import azure_env
from test_chat_operational_flows import scope,runtime,inventory,D1


def hybrid(monkeypatch,e):
    monkeypatch.setattr('app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist',AsyncMock(side_effect=
        lambda query,context,top_k,all_tools:(all_tools[:top_k],{'retrieval_method':'hybrid_rrf','semantic_scores':{t.name:.9-i*.1 for i,t in enumerate(all_tools[:top_k])}})))
    e.agent.settings.qwen_max_tool_calls=1


@pytest.mark.asyncio
async def test_no_argument_top1_executes_before_any_model_and_never_chooses_second(env,monkeypatch):
    hybrid(monkeypatch,env)
    turn=env.turn([{'evidence_ids':['e1'],'missing_parts':['r1']}],query='Kiểm tra A')
    await turn.run()
    assert [name for name,_ in env.calls]==['check.a']
    events=turn.state.trace
    selected=next(t for t in events if t.get('check')=='retrieval_top1')
    assert selected['tool']=='check.a' and selected['llm_tool_selection'] is False
    assert not any(t['phase']=='model_request' and t.get('purpose') in {'decision','arguments'} for t in events)


async def argument_case(e,monkeypatch):
    hybrid(monkeypatch,e)
    e.registry.get_tool('check.a').inputSchema=ToolInputSchema(properties={'query':{'type':'string'}},required=['query'])
    turn=e.turn([{'arguments':{'query':'current request'},'needs_clarification':False,'clarification':''},
        {'evidence_ids':['e1'],'missing_parts':['r1']}],query='Kiểm tra A')
    await turn.run()
    assert e.calls==[('check.a',{'query':'current request'})]
    request=e.service.get_chat_message_content.call_args_list[0]
    context=json.loads(request.kwargs['chat_history'].messages[-1].content)
    assert context['selection_policy']['selected_tool']=='check.a'
    assert [tool['name'] for tool in context['tools']]==['check.a']
    assert next(t for t in turn.state.trace if t['phase']=='model_request')['purpose']=='arguments'


@pytest.mark.asyncio
async def test_qwen_extracts_arguments_for_fixed_top1(env,monkeypatch):await argument_case(env,monkeypatch)


@pytest.mark.asyncio
async def test_azure_extracts_arguments_for_fixed_top1_without_native_invocation(azure_env,monkeypatch):
    await argument_case(azure_env,monkeypatch)
    assert all('tools' not in request and 'tool_choice' not in request for request in azure_env.azure_requests)


@pytest.mark.asyncio
async def test_model_cannot_override_top1_or_select_answer(env,monkeypatch):
    hybrid(monkeypatch,env)
    env.registry.get_tool('check.a').inputSchema=ToolInputSchema(properties={'query':{'type':'string'}},required=['query'])
    turn=env.turn([{'action':'call_tool','tool_name':'check.b','arguments':{}}]*3)
    await turn.run()
    assert env.calls==[] and turn.state.reason=='INVALID_DECISION_LIMIT'


@pytest.mark.asyncio
async def test_missing_parameters_asks_user_without_calling_another_tool(env,monkeypatch):
    hybrid(monkeypatch,env)
    env.registry.get_tool('check.a').inputSchema=ToolInputSchema(properties={'query':{'type':'string'}},required=['query'])
    turn=env.turn([{'arguments':{},'needs_clarification':True,'clarification':'Bạn muốn kiểm tra nội dung nào?'}])
    text=await turn.run()
    assert env.calls==[] and turn.state.reason=='CLARIFY'
    assert 'Bạn muốn kiểm tra nội dung nào?' in text


@pytest.mark.asyncio
async def test_top1_still_cannot_bypass_permissions(env,monkeypatch):
    hybrid(monkeypatch,env)
    env.registry.get_tool('check.a').required_permission='restricted.operation'
    turn=env.turn([])
    await turn.run()
    assert env.calls==[]
    assert any(t['phase']=='execution' and t.get('status')=='error' for t in turn.state.trace)


@pytest.mark.asyncio
async def test_hybrid_top1_pump_still_pauses_for_explicit_approval(scope,runtime,inventory,monkeypatch):
    import asyncio
    from app.agents.qwen_loop import ModelTurn
    from app.mcp.core.tool_registry import tool_registry
    service=NS(get_chat_message_content=AsyncMock(return_value=NS(content=json.dumps({
        'arguments':{'action':'on'},'needs_clarification':False,'clarification':''}))))
    execution=NS(identity=NS(request_id=scope.request_id,conversation_id=scope.conversation_id,user_id=scope.user_id),
        farm_context=NS(inventory=inventory))
    agent=NS(settings=NS(qwen_tool_selection_num_ctx=8192,qwen_tool_selection_timeout=1),_stop_events={},kernel=MagicMock())
    turn=ModelTurn(agent,service,execution,f'Bật bơm device_id={D1} trong 5 giây.',asyncio.Event())
    monkeypatch.setattr(turn,'catalog',AsyncMock(return_value=[tool_registry.get_tool('device.control')]))
    monkeypatch.setattr('app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist',AsyncMock(side_effect=
        lambda query,context,top_k,all_tools:(all_tools,{'retrieval_method':'hybrid_rrf','semantic_scores':{'device.control':.9}})))
    await turn.run()
    assert turn.interaction and turn.interaction['kind']=='approval',json.dumps(turn.state.trace,ensure_ascii=False,default=str)
    assert turn.interaction['tool_name']=='device.control'
    assert turn.interaction['duration_minutes']==5/60
    runtime.rpc.assert_not_awaited()
