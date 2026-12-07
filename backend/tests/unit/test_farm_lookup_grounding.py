"""Regression A–R: execute arguments through handlers, render actual tool results."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID
import time

import pytest

from app.agents.farm_lookup import execute_farm_lookup, render_farm_result
from app.agents.farm_agent import FarmAgent
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema
from app.mcp.tools.farm_tool import get_farm

IDS = [UUID(f"11497658-c7a1-43a8-a1f2-a973af70537{i}") for i in range(4)]


def record(i=0, **changes):
    return dict(id=str(IDS[i]), name=f"Nông trại thử nghiệm {i}", location="Củ Chi", area_m2=1200, latitude=0, longitude=0, crop_type=None, description=None, **changes)


@pytest.fixture
def scope():
    ctx = ToolExecutionContext(user_id=IDS[0], user_role="FARMER", permissions={"farm.view"}, active_farm_id=IDS[0], allowed_farm_ids=set(IDS[:2]))
    token = current_tool_context.set(ctx)
    yield ctx
    current_tool_context.reset(token)


@asynccontextmanager
async def db():
    yield MagicMock(commit=AsyncMock())


@pytest.mark.asyncio
@pytest.mark.parametrize("count,limit", [(4,10), (2,7), (4,2), (0,10)])
async def test_list_upper_bound(scope, count, limit):
    records = [record(i) for i in range(count)]
    registry = SimpleNamespace(execute=AsyncMock(return_value=MCPToolResult.json_result(records)))
    result,args,source = await execute_farm_lookup("farm.list", {"limit":50}, f"Liệt kê các trang trại tôi được phép truy cập, tối đa {limit} trang trại.", registry)
    assert registry.execute.call_args.args == ("farm.list", {"limit":limit})
    text = render_farm_result("farm.list", result, args, source)
    assert f"gồm {min(count,limit)} trang trại" in text
    assert text.count("ID:") == min(count,limit)
    for farm in records[:limit]:
        assert farm['id'] in text and farm['name'] in text
    assert "Tổng số" not in text and "tiếp theo" not in text


def test_list_duplicates_missing_and_units():
    a,b = record(0),record(1)
    b.update(name=a['name'], location=None, area_m2=None, area_ha=2)
    text = render_farm_result("farm.list", MCPToolResult.json_result([a,b,a]))
    assert text.count("ID:") == 2 and text.count(a['name']) == 2
    assert text.count(a['id']) == 1 and b['id'] in text
    assert "1200 m²" in text and "2 ha" in text and "Chưa có dữ liệu" in text
    b.pop('area_ha')
    assert "Diện tích: Chưa có dữ liệu" in render_farm_result("farm.list", MCPToolResult.json_result([b]))


@pytest.mark.parametrize("result,expected", [
    (MCPToolResult.error("Lỗi dịch vụ"), "Lỗi dịch vụ"),
    (MCPToolResult.text('{broken'), "payload không hợp lệ"),
    (MCPToolResult.json_result({'items':[{'name':'bad'}]}), "payload không hợp lệ"),
    (MCPToolResult.json_result({'items':[record()], 'total':25, 'has_more':True}), "Tổng số theo metadata: 25"),
])
def test_list_payload_and_metadata(result, expected):
    text = render_farm_result("farm.list", result)
    assert expected in text
    if '25' in expected:
        assert "gồm 1 trang trại" in text and "tiếp theo" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("query,arg,active,expected", [
    (f"Cho tôi thông tin trang trại {IDS[1]}, gồm diện tích, địa chỉ và tọa độ GPS.", str(IDS[0]), IDS[0], IDS[1]),
    ("Thông tin trang trại hiện tại", None, IDS[0], IDS[0]),
    ("Cho tôi thông tin trang trại <farm_id>, gồm diện tích, địa chỉ và tọa độ GPS.", '<farm_id>', IDS[0], IDS[0]),
    ("Thông tin trang trại <farm_id>", '<farm_id>', None, None),
    ("Thông tin trang trại not-a-uuid", 'not-a-uuid', IDS[0], None),
    ("Thông tin trang trại <farm_id>", None, None, None),
])
async def test_get_targets_and_real_handler(scope, query, arg, active, expected):
    scope.active_farm_id=active
    async def execute(name, args, **kwargs):
        assert name == 'farm.get'
        return await get_farm(**args)
    registry=SimpleNamespace(execute=AsyncMock(side_effect=execute))
    farm=SimpleNamespace(**record(1 if expected == IDS[1] else 0), devices=[])
    with patch('app.mcp.tools.farm_tool.get_session_context', db), patch('app.mcp.tools.farm_tool.FarmRepository') as repo:
        repo.return_value.get_by_id=AsyncMock(return_value=farm)
        result,args,source=await execute_farm_lookup('farm.get', {'farm_id':arg}, query, registry)
        text=render_farm_result('farm.get',result,args,source)
        if expected:
            assert registry.execute.call_args.args[1]['farm_id'] == str(expected)
            repo.return_value.get_by_id.assert_awaited_once_with(expected)
            assert str(expected) in text and '1200 m²' in text and 'Vĩ độ: 0' in text
            if source == 'active_context':
                assert 'trang trại đang chọn' in text
        else:
            registry.execute.assert_not_awaited()
            repo.return_value.get_by_id.assert_not_awaited()
            assert 'Vui lòng' in text
    assert scope.allowed_farm_ids == set(IDS[:2])


@pytest.mark.asyncio
@pytest.mark.parametrize('mode,expected', [('denied','không có quyền'),('not_found','Không tìm thấy'),('invalid','Định dạng farm_id không hợp lệ'),('service','Lỗi dịch vụ')])
async def test_get_errors(scope,mode,expected):
    target=IDS[2] if mode=='denied' else IDS[1]
    async def execute(name,args,**kwargs):
        if mode in ('invalid','service'):
            return MCPToolResult.error(expected)
        return await get_farm(**args)
    registry=SimpleNamespace(execute=AsyncMock(side_effect=execute))
    with patch('app.mcp.tools.farm_tool.get_session_context', db), patch('app.mcp.tools.farm_tool.FarmRepository') as repo:
        repo.return_value.get_by_id=AsyncMock(return_value=None)
        result,args,source=await execute_farm_lookup('farm.get',{'farm_id':str(target)},f'Thông tin trang trại {target}',registry)
        assert args['farm_id']==str(target)
        text=render_farm_result('farm.get',result,args,source)
        assert expected in text and 'website' not in text and 'liên hệ' not in text
        if mode=='denied':
            repo.return_value.get_by_id.assert_not_awaited()
            assert 'Củ Chi' not in text


@pytest.mark.asyncio
async def test_handler_no_arbitrary_fallback_and_empty_scope(scope):
    scope.active_farm_id=None
    with patch('app.mcp.tools.farm_tool.get_session_context', db), patch('app.mcp.tools.farm_tool.FarmRepository') as repo:
        assert (await get_farm()).isError
        assert (await get_farm('broken')).isError
        scope.allowed_farm_ids=set()
        assert (await get_farm(str(IDS[0]))).isError
        repo.return_value.get_by_id.assert_not_called()


def test_get_partial_coordinates_and_zero():
    farm=record(); farm.update(longitude=None, area_m2=0)
    text=render_farm_result('farm.get',MCPToolResult.json_result(farm))
    assert 'Vĩ độ: 0' in text and 'Kinh độ: Chưa có dữ liệu' in text and '0 m²' in text


@pytest.mark.asyncio
@pytest.mark.parametrize('tool', ['farm.list','farm.get'])
@pytest.mark.parametrize('error',[False,True])
async def test_qwen_stream_uses_renderer_not_synthesis(scope,tool,error):
    agent=FarmAgent.__new__(FarmAgent)
    agent.settings=SimpleNamespace(memory_extraction_enabled=False)
    agent.active_provider='ollama'
    agent._get_active_model_name=MagicMock(return_value='qwen2.5:1.5b')
    agent._log_observability=MagicMock()
    agent._choose_ollama_tool=AsyncMock(return_value={'action':'call_tool','tool_name':tool,'arguments':{'farm_id':'<farm_id>'} if tool=='farm.get' else {'limit':10}})
    agent._qwen_summarize=MagicMock(side_effect=AssertionError('Farm data must not reach synthesis'))
    query='Cho tôi thông tin trang trại <farm_id>, gồm diện tích, địa chỉ và tọa độ GPS.' if tool=='farm.get' else 'Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.'
    payload=record() if tool=='farm.get' else [record(i) for i in range(4)]
    definition=MCPTool(name=tool,description='farm',inputSchema=ToolInputSchema(properties={'farm_id':{'type':'string'}}))
    with patch('app.memory.reflection_engine.EpisodicReflectionEngine.retrieve_similar_experiences', AsyncMock(return_value=[])), patch('app.memory.reflection_engine.EpisodicReflectionEngine.reflect_and_store', AsyncMock()), patch('app.agents.farm_agent.tool_registry.resolve_name',side_effect=lambda n:n), patch('app.agents.farm_agent.tool_registry.has_tool',return_value=True), patch('app.agents.farm_agent.tool_registry.get_tool',return_value=definition), patch('app.agents.farm_agent.tool_registry.execute',AsyncMock(return_value=MCPToolResult.error('Định dạng farm_id không hợp lệ.') if error else MCPToolResult.json_result(payload))) as execute, patch('app.core.database.get_session_context',db), patch('app.repositories.chat_history_repository.ChatHistoryRepository') as repo:
        repo.return_value.add_message=AsyncMock()
        chunks=[chunk async for chunk in agent._ollama_deterministic_chat(query,'session',str(IDS[0]),str(IDS[0]),MagicMock(),[],asyncio.Event(),start_time=time.time())]
    text=FarmAgent._clean_response_for_storage(''.join(chunks))
    if error:
        assert 'Định dạng farm_id không hợp lệ' in text and 'website' not in text
    else:
        assert str(IDS[0]) in text
        assert text.count('ID:') == (4 if tool=='farm.list' else 1)
    args=execute.call_args.args[1]
    assert args == ({'limit':10} if tool=='farm.list' else {'farm_id':str(IDS[0])})
    agent._qwen_summarize.assert_not_called()

@pytest.mark.asyncio
@pytest.mark.parametrize('provider',['ollama','azure'])
@pytest.mark.parametrize('tool,error', [('farm.list',False),('farm.list',True),('farm.get',False),('farm.get',True)])
async def test_shared_execution_cloud_and_qwen(scope,provider,tool,error):
    from app.agents.shared_orchestrator import execute_non_llm_or_deterministic_route
    from app.agents.unified_router import PreLLMRouteDecision, RouteMode
    agent=FarmAgent.__new__(FarmAgent)
    agent.active_provider=provider
    agent._get_active_model_name=MagicMock(return_value=provider)
    agent._log_observability=MagicMock()
    args={'farm_id':'<farm_id>'} if tool=='farm.get' else {'limit':10}
    route=PreLLMRouteDecision(mode=RouteMode.DIRECT_TOOL,intent='FARM_LOOKUP',reason_code='test',primary_tool_name=tool,resolved_arguments=args)
    result=MCPToolResult.error('Định dạng farm_id không hợp lệ.') if error else MCPToolResult.json_result(record() if tool=='farm.get' else [record(i) for i in range(4)])
    with patch('app.agents.shared_orchestrator.tool_registry.execute',AsyncMock(return_value=result)) as execute, patch('app.agents.shared_orchestrator._persist_turn_message',AsyncMock()), patch('app.agents.shared_orchestrator.stream_bounded_synthesis',AsyncMock(side_effect=AssertionError('No synthesis'))) as synth:
        chunks=[chunk async for chunk in execute_non_llm_or_deterministic_route(agent=agent,pre_route=route,user_message='Thông tin trang trại <farm_id>' if tool=='farm.get' else 'Liệt kê tối đa 10 trang trại',session_id='test',user_id=str(IDS[0]),farm_id=str(IDS[0]),chat_service=MagicMock(),db_history=[],stop_event=asyncio.Event(),selected_doc_ids=None,start_time=time.time(),routing_ms=0,memory_context='stale farm data')]
    text=FarmAgent._clean_response_for_storage(''.join(chunks))
    assert execute.call_args.args[1] == ({'farm_id':str(IDS[0])} if tool=='farm.get' else {'limit':10})
    assert ('Định dạng farm_id không hợp lệ' in text) if error else (text.count('ID:') == (1 if tool=='farm.get' else 4))
    synth.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_real_handler_zero_scope(scope):
    from app.mcp.tools.farm_tool import list_farms
    scope.allowed_farm_ids=set()
    with patch('app.mcp.tools.farm_tool.get_session_context',db), patch('app.mcp.tools.farm_tool.FarmRepository') as repo:
        result=await list_farms(limit=10)
        repo.return_value.list.assert_not_called()
    assert 'gồm 0 trang trại' in render_farm_result('farm.list',result,{'limit':10})


@pytest.mark.asyncio
async def test_admin_multi_farm_context_does_not_select_first():
    from app.agents.execution_context import ExecutionContextBuilder
    from app.agents.unified_router import FarmDeviceInventory
    from app.mcp.core.catalog import CatalogSnapshot
    ctx=await ExecutionContextBuilder.build(user_id=IDS[0],user_role='ADMIN',session_id='test',user_message='Thông tin trang trại <farm_id>',allowed_farm_ids=set(IDS),permissions={'farm.view'},db_history_override=[],inventory_override=FarmDeviceInventory(),catalog_snapshot_override=CatalogSnapshot())
    assert ctx.farm_context.active_farm_id is None

@pytest.mark.asyncio
@pytest.mark.parametrize('records,expected', [([record(i) for i in range(4)],4),([record(0),record(0)],1),([],0)])
async def test_list_handler_arguments_and_raw_result(scope,records,expected):
    from app.mcp.tools.farm_tool import list_farms
    scope.user_role='ADMIN'
    async def execute(name,args,**kwargs):
        assert name=='farm.list'
        return await list_farms(**args)
    registry=SimpleNamespace(execute=AsyncMock(side_effect=execute))
    with patch('app.mcp.tools.farm_tool.get_session_context',db), patch('app.mcp.tools.farm_tool.FarmRepository') as repo:
        repo.return_value.list=AsyncMock(return_value=[SimpleNamespace(**f) for f in records])
        result,args,source=await execute_farm_lookup('farm.list',{},'Liệt kê tối đa 10 trang trại',registry)
        repo.return_value.list.assert_awaited_once_with(offset=0,limit=10)
        assert registry.execute.call_args.args[1]=={'limit':10}
    assert render_farm_result('farm.list',result,args,source).count('ID:')==expected


@pytest.mark.asyncio
@pytest.mark.parametrize('value',[None,'','<farm_id>','null'])
async def test_direct_handler_placeholder_without_selected_farm(scope,value):
    scope.active_farm_id=None
    result=await get_farm(value)
    assert result.isError
    assert 'chọn nông trại' in result.content[0]['text']


def test_get_wrong_result_id_is_not_presented():
    text=render_farm_result('farm.get',MCPToolResult.json_result(record(1)),{'farm_id':str(IDS[0])})
    assert 'không khớp' in text and 'Củ Chi' not in text
