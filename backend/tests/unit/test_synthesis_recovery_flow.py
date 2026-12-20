"""Real registry/validation and whole-turn recovery with scripted model output."""
import asyncio,json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import pytest
from app.mcp.core.types import MCPToolResult,ToolInputSchema
from app.agents.knowledge_synthesis import synthesize_knowledge
from test_qwen_loop import env,proposal
from test_knowledge_synthesis import make_turn


def summary(statements):
    return {'r1':{'statements':[{'text':text,'source_index':index} for text,index in statements]}}


def research(env,internal='Tài liệu nội bộ chỉ mô tả cách chọn chồi giống.',web='Nguồn Web kiểm thử ghi ngưỡng nhiệt độ là 35°C.'):
    for name in ('check.a','check.b','check.c'):env.registry._tools.pop(name,None)
    env.ctx.permissions.update({'kb.view','ai.web_search.use'})
    for name,content,category,permission in [('knowledge.search',internal,'research','kb.view'),('web.search',web,'knowledge','ai.web_search.use')]:
        async def handler(query,_name=name,_content=content):
            env.calls.append((_name,{'query':query}))
            if _name=='web.search':
                return MCPToolResult.json_result({'status':'success','results':[{'title':'Nguồn Web kiểm thử',
                    'url':'https://example.test/thermal-fixture','snippet':_content}]})
            return MCPToolResult.json_result({'status':'success','has_sufficient_evidence':True,
                'documents':[{'id':'fixture-'+_name,'source':_name+' fixture','content':_content}]})
        env.registry.register(name,'Tra cứu nguồn kỹ thuật '+name,handler,
            ToolInputSchema(properties={'query':{'type':'string'}},required=['query']),
            category=category,required_permission=permission)


@pytest.mark.asyncio
async def test_wrong_number_repairs_same_sources_before_answer_without_web(env):
    research(env,internal='Nguồn nội bộ kiểm thử ghi ngưỡng nhiệt độ là 35°C.')
    turn=env.turn([proposal('knowledge.search',{'query':'ngưỡng nhiệt độ'}),
        summary([('Ngưỡng nhiệt độ là 99°C.',1)]),summary([('Nguồn nội bộ ghi ngưỡng nhiệt độ là 35°C.',1)])],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    text=await turn.run()
    assert turn.state.reason=='ANSWER' and '35°C' in text and '99°C' not in text
    assert [n for n,_ in env.calls]==['knowledge.search']
    assert not turn._knowledge_recovery_attempted
    assert any(t['phase']=='synthesis_repair' for t in turn.state.trace)
    assert not any(t['phase']=='decision' and t.get('action')=='answer' for t in turn.state.trace)
    assert next(i for i,t in enumerate(turn.state.trace) if t['phase']=='synthesis_coverage') < next(i for i,t in enumerate(turn.state.trace) if t['phase']=='response')


@pytest.mark.asyncio
@pytest.mark.parametrize('prior_calls',[0,100])
async def test_missing_sources_model_selects_web_without_resetting_evidence_or_budget(env,prior_calls):
    research(env)
    turn=env.turn([proposal('knowledge.search',{'query':'ngưỡng nhiệt độ'}),summary([]),
        proposal('web.search',{'query':'ngưỡng nhiệt độ chính thức'}),
        summary([('Nguồn Web kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)])],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    turn.state.tool_attempts=prior_calls
    text=await turn.run()
    assert turn.state.reason=='ANSWER' and '35°C' in text, json.dumps({'calls':env.calls,'trace':turn.state.trace,'outcome':getattr(turn,'knowledge_synthesis_outcome',{})},ensure_ascii=False)
    assert [n for n,_ in env.calls]==['knowledge.search','web.search']
    assert turn.state.tool_attempts==prior_calls+2
    assert [o['id'] for o in turn.state.observations]==['e1','e2']
    assert len(turn.state.completed_calls)==2 and turn.state.remaining<300
    assert turn.state.model_calls==4 and turn.state.decisions==2
    assert len([t for t in turn.state.trace if t['phase']=='source_recovery'])==1
    contexts=[json.loads(c.kwargs['chat_history'].messages[-1].content) for c in env.service.get_chat_message_content.call_args_list
              if c.kwargs['chat_history'].messages[-1].content.startswith('{"kind":"decision_context"')]
    assert contexts[-1]['source_recovery']['active'] is True
    assert contexts[-1]['observations'][0]['id']=='e1'


@pytest.mark.skip(reason='Single-part questions always search the complete user clause (commit 36c3c53); a model-chosen alternate internal query is no longer possible.')
@pytest.mark.asyncio
async def test_model_can_choose_new_internal_query_instead_of_web(env):
    research(env)
    async def read(query):
        env.calls.append(('knowledge.search',{'query':query}))
        content='Chỉ có thông tin chọn chồi.' if query=='first' else 'Nguồn mới ghi ngưỡng nhiệt độ là 35°C.'
        return MCPToolResult.json_result({'status':'success','has_sufficient_evidence':True,'documents':[{'id':query,'source':'fixture','content':content}]})
    env.registry._handlers['knowledge.search']=read
    turn=env.turn([proposal('knowledge.search',{'query':'first'}),summary([]),
        proposal('knowledge.search',{'query':'missing thermal threshold'}),summary([('Nguồn mới ghi ngưỡng nhiệt độ là 35°C.',1)])],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    await turn.run()
    assert turn.state.reason=='ANSWER' and [n for n,_ in env.calls]==['knowledge.search','knowledge.search'],json.dumps({'calls':env.calls,'outcome':getattr(turn,'knowledge_synthesis_outcome',{}),'synthesis':[t for t in turn.state.trace if t['phase']=='synthesis']},ensure_ascii=False)


@pytest.mark.asyncio
async def test_generation_failure_is_not_misclassified_as_missing_sources(env):
    research(env,internal='Nguồn kiểm thử: ngưỡng nhiệt độ là 35°C.')
    turn=env.turn([proposal('knowledge.search',{'query':'temperature'}),summary([('Ngưỡng nhiệt độ là 99°C.',1)]),
        summary([('Ngưỡng nhiệt độ là 99°C.',1)]),{'evidence_ids':['e1'],'missing_parts':['r1']}],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    await turn.run()
    assert turn.state.reason=='SYNTHESIS_FAILED' and not turn._knowledge_recovery_attempted
    assert 'lỗi tổng hợp' in turn.knowledge_summary and '99°C' not in turn.knowledge_summary
    assert 'Trích nguồn đã lấy' not in turn.knowledge_summary
    assert [n for n,_ in env.calls]==['knowledge.search']
    assert turn.knowledge_synthesis_outcome['kind']=='generation_error'


@pytest.mark.asyncio
@pytest.mark.parametrize('constraint',['permission','deselected','decision_budget'])
async def test_source_recovery_cannot_restore_permission_selection_or_budget(env,constraint):
    research(env)
    chosen=['knowledge.search'] if constraint=='deselected' else None
    if constraint=='permission':env.ctx.permissions.discard('ai.web_search.use')
    if constraint=='decision_budget':env.agent.settings.qwen_max_decisions=1
    turn=env.turn([proposal('knowledge.search',{'query':'temperature'}),summary([]),
        proposal('web.search',{'query':'temperature'}),{'action':'cannot_complete','missing':'Thiếu nguồn hợp lệ'},
        {'evidence_ids':['e1'],'missing_parts':['r1']}],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?',selected_tools=chosen)
    await turn.run()
    assert [n for n,_ in env.calls]==['knowledge.search']
    assert turn.state.reason!='ANSWER'


@pytest.mark.asyncio
async def test_repeated_missing_sources_get_only_one_recovery_round(env):
    research(env)
    turn=env.turn([proposal('knowledge.search',{'query':'temperature'}),summary([]),proposal('web.search',{'query':'temperature'}),summary([]),summary([]),
        {'evidence_ids':['e1','e2'],'missing_parts':['r1']}],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    await turn.run()
    assert turn.state.reason=='SYNTHESIS_PARTIAL' and len(env.calls)==2
    assert len([t for t in turn.state.trace if t['phase']=='source_recovery'])==1


@pytest.mark.asyncio
async def test_no_candidates_records_missing_sources_for_acquisition(env):
    turn=make_turn();turn.state.observations[0]['is_error']=True
    await synthesize_knowledge(turn)
    assert turn.knowledge_synthesis_outcome['kind']=='missing_sources'
    assert turn.knowledge_synthesis_outcome['missing_parts']==turn.requested_parts


@pytest.mark.asyncio
async def test_empty_internal_result_still_allows_authorized_source_recovery(env):
    research(env)
    async def empty(query):
        env.calls.append(('knowledge.search',{'query':query}))
        return MCPToolResult.json_result({'status':'no_results','has_sufficient_evidence':False,'documents':[]})
    env.registry._handlers['knowledge.search']=empty
    turn=env.turn([proposal('knowledge.search',{'query':'temperature'}),proposal('web.search',{'query':'temperature'}),
        summary([('Nguồn Web kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)])],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    await turn.run()
    assert turn.state.reason=='ANSWER' and [n for n,_ in env.calls]==['knowledge.search','web.search']
    assert turn.state.observations[0]['is_error'] and not turn.state.observations[1]['is_error']


@pytest.mark.asyncio
@pytest.mark.parametrize('first_tool',['knowledge.search','web.search'])
async def test_partial_internal_claim_survives_web_supplement_with_correct_citations(first_tool):
    from app.agents.knowledge_synthesis import synthesize_web_supplement
    turn=make_turn('Đất trồng dứa có pH phù hợp 5,6–6,0.')
    first_document_id=turn.evidence_store['e1']['documents'][0]['id']
    if first_tool=='web.search':
        turn.state.observations[0]['tool']='web.search'
        turn.evidence_store['e1']={'status':'success','results':[{'title':'Nguồn pH','url':'https://example.test/ph','snippet':'Đất trồng dứa có pH phù hợp 5,6–6,0.'}]}
    turn.complete_model_decision.return_value=NS(content=json.dumps({'r1':{'statements':[{'text':'Đất trồng dứa có pH phù hợp 5,6–6,0.','source_index':1}]},'r2':{'statements':[]}}))
    await synthesize_knowledge(turn)
    assert turn.knowledge_missing_parts=={'r2':'độ dốc'}
    turn._knowledge_recovery_observation_start=1
    turn.state.observations.append({'id':'e2','tool':'web.search','is_error':False})
    turn.evidence_store['e2']={'status':'success','results':[{'title':'Nguồn độ dốc','url':'https://example.test/slope','snippet':'Độ dốc phù hợp cho đất trồng dứa là 3–10°.'}]}
    turn.complete_model_decision.return_value=NS(content=json.dumps({'r2':{'statements':[{'text':'Độ dốc phù hợp cho đất trồng dứa là 3–10°.','source_index':1}]}}))
    await synthesize_web_supplement(turn)
    assert turn.state.reason=='ANSWER' and '5,6–6,0' in turn.knowledge_summary and '3–10°' in turn.knowledge_summary
    assert len(turn.knowledge_summary_citations)==2
    if first_tool=='knowledge.search':assert turn.knowledge_summary_citations[0]['document_id']==first_document_id
    else:assert turn.knowledge_summary_citations[0]['url']=='https://example.test/ph'
    assert turn.knowledge_summary_citations[1]['url']=='https://example.test/slope'


@pytest.mark.asyncio
async def test_duplicate_knowledge_search_is_withheld_during_recovery(env):
    research(env)
    turn=env.turn([proposal('knowledge.search',{'query':'same'}),summary([]),
        proposal('knowledge.search',{'query':'same'}),
        summary([])],query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    await turn.run()
    # Single-part questions search with the complete user clause (commit 36c3c53), not the model's keyword.
    # 2026-12-19 (report 12, rule A1.2): one lookup per goal; an empty result is not a reason to search
    # the same topic again, so the recovery proposal is withheld before execution (was: executed twice).
    assert env.calls==[('knowledge.search',{'query':'Ngưỡng nhiệt độ giới hạn là bao nhiêu?'})]
    assert any(t.get('error_code')=='KNOWLEDGE_RESEARCH_WITHOUT_REASON' for t in turn.state.trace)
    assert turn.state.reason=='SYNTHESIS_PARTIAL'
    assert not any(t.get('error_code') in {'DUPLICATE_CALL','REPEATED_FAILED_CALL'} for t in turn.state.trace)
    assert len([t for t in turn.state.trace if t['phase']=='source_recovery'])==1


@pytest.mark.asyncio
async def test_identical_knowledge_search_executes_once(env,monkeypatch):
    research(env,internal='Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.')
    # The withheld repeat ends acquisition and goes straight to synthesis over the first result.
    turn=env.turn([proposal('knowledge.search',{'query':'same'}),proposal('knowledge.search',{'query':'same'}),
        summary([('Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)])],
        query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?',selected_doc_ids=[])
    monkeypatch.setattr(turn,'_can_complete_directly_after_structured_lookup',lambda *args:False)
    await turn.run()
    # Single-part questions search with the complete user clause (commit 36c3c53), not the model's keyword.
    # 2026-12-19 (report 12, rule A1.2): a repeated lookup on the same topic without a recorded reason
    # is withheld before execution, however often the model proposes it (was: each one executed).
    assert env.calls==[('knowledge.search',{'query':'Ngưỡng nhiệt độ giới hạn là bao nhiêu?'})]
    assert len(turn.state.observations)==1
    assert turn.state.reason=='ANSWER' and '35°C' in (turn.knowledge_summary or '')
    assert not any(t.get('error_code') in {'DUPLICATE_CALL','REPEATED_FAILED_CALL'} for t in turn.state.trace)


@pytest.mark.asyncio
async def test_supplement_provider_failure_is_not_empty_success():
    from app.agents.knowledge_synthesis import synthesize_web_supplement
    turn=make_turn()
    turn.knowledge_missing_parts={'r1':'phần chưa xác minh'}
    turn.knowledge_summary='Phần đã xác minh vẫn được giữ.'
    turn._knowledge_recovery_observation_start=1
    turn.state.observations.append({'id':'e2','tool':'web.search','is_error':True})
    turn.evidence_store['e2']={'status':'error','message':'provider unavailable'}
    await synthesize_web_supplement(turn)
    assert turn.state.reason=='TOOL_ERROR'
    assert turn.knowledge_synthesis_outcome['kind']=='provider_error'
    assert 'Phần đã xác minh' in turn.knowledge_summary
    assert 'không truy xuất được' in turn.knowledge_summary


@pytest.mark.asyncio
async def test_initial_synthesis_uses_both_already_acquired_source_tiers():
    turn=make_turn('Đất trồng dứa có pH phù hợp 5,6–6,0.')
    turn.state.observations.append({'id':'e2','tool':'web.search','is_error':False})
    turn.evidence_store['e2']={'status':'success','results':[{'title':'Nguồn độ dốc','url':'https://example.test/slope','snippet':'Độ dốc phù hợp cho đất trồng dứa là 3–10°.'}]}
    turn.complete_model_decision.return_value=NS(content=json.dumps({
        'r1':{'statements':[{'text':'Đất trồng dứa có pH phù hợp 5,6–6,0.','source_index':1}]},
        'r2':{'statements':[{'text':'Độ dốc phù hợp cho đất trồng dứa là 3–10°.','source_index':2}]}}))
    await synthesize_knowledge(turn)
    assert turn.state.reason=='ANSWER' and not turn.knowledge_missing_parts
    assert len(turn.knowledge_summary_citations)==2
    assert turn.complete_model_decision.call_count==1
