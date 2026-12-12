"""Real Qwen + hybrid retrieval; isolated inventory, read handler and RPC simulator.

The only allowed HTTP destinations are the configured Ollama endpoint. All other
httpx requests are blocked before send; no physical RPC or telemetry requests.
"""
import asyncio
from contextlib import asynccontextmanager, ExitStack
import json
import os
from pathlib import Path
from time import monotonic
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from urllib.parse import urlparse
import httpx

from app.agents.qwen_loop import QwenTurn
from app.agents.target_resolution import verified_previous_target
from app.agents.unified_router import DeviceInventoryRecord, FarmInventoryRecord, FarmDeviceInventory, EntityVerifier
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import ToolRegistry, tool_registry
from app.mcp.core.types import MCPToolResult
from app.mcp.tools import register_all_tools
from app.services.pump_control_mapping import control_bindings
from app.api.v1.chat import agent, select_chat_target, SelectionRequest, confirm_action, ActionConfirmRequest
from scripts.verify_pump_target_readonly import safe


async def main():
    assert agent.active_provider == 'ollama'
    farm_id, b, c, user_id = [uuid4() for _ in range(4)]
    farm = NS(id=farm_id, name='Vườn simulator', latitude=0, longitude=0)
    physical = {did: NS(id=did, farm_id=farm_id, name=name, device_type='sensor_node',
        metadata_={'thingsboard_id':str(uuid4()), 'pump_channels':[{'id':'pump','label':'Bơm','keys':['pump']}], 'pump_control':{'rpc_method':'set_coil',
            'coil_name':'relay_2', 'channel_id':'pump', 'supports_timed_control':True}})
        for did,name in [(b,'Trạm B'), (c,'Trạm C')]}
    inv = FarmDeviceInventory([FarmInventoryRecord(farm_id,farm.name)], [
        DeviceInventoryRecord(did, farm_id, d.name, 'sensor_node', d.metadata_['thingsboard_id'],
            pump_channels=({'id':'pump','label':'Bơm','keys':['pump']},),
            control_channels=tuple(control_bindings(d))) for did,d in physical.items()])
    ctx = ToolExecutionContext(user_id=user_id, user_role='ADMIN',
        permissions={'device.view','device.control','telemetry.view','irrigation.view'},
        allowed_farm_ids={farm_id}, active_farm_id=farm_id, conversation_id=str(uuid4()),
        request_id=str(uuid4()), sandbox_fixture_id='capability-simulator')
    register_all_tools()
    registry = ToolRegistry()
    for name in ('pump.get_history','device.control','irrigation.analyze_need'):
        registry._tools[name] = tool_registry.get_tool(name)
        registry._handlers[name] = tool_registry._handlers[name]
    registry.get_catalog_snapshot = AsyncMock(return_value=NS(get_usable_tools=lambda:registry.list_tools()))
    async def execute(name,arguments,timeout=30,context=None):
        return await registry._execute_internal(name,arguments,timeout,context,current_tool_context.get())
    registry.execute = execute
    reads,commands,network_blocks,history = [],[],[],[]
    async def read(**args):
        assert args['device_id'] in {str(b),str(c)} and args['days']==30
        reads.append(args)
        return MCPToolResult.json_result({'device_id':args['device_id'],'farm_id':str(farm_id),
            'channel_id':'pump','source':'SIMULATED_TELEMETRY','events':[], 'returned_count':0,
            'start_ts':args['start_ts'],'end_ts':args['end_ts'],'complete':True,
            'message':'Fixture không có chuyển trạng thái; không phải telemetry thật.'})
    registry._handlers['pump.get_history'] = read
    class DB:
        async def execute(self,query):
            kind = query.column_descriptions[0]['entity'].__name__
            did = next((v for v in query.compile().params.values() if v in physical),b)
            return NS(scalars=lambda:NS(first=lambda:None if kind=='McpTool' else farm if kind=='Farm' else physical[did]))
    @asynccontextmanager
    async def db():
        yield DB()
    async def transport(**kw):
        assert kw['device_id'] in {d.metadata_['thingsboard_id'] for d in physical.values()}
        assert kw['duration_minutes']==1 and kw['enabled'] is True
        commands.append({k:v for k,v in kw.items() if k!='db_device'})
        return {'status':'transport_accepted','observed':False,'is_simulated':True}
    original_send = httpx.AsyncClient.send
    ollama_url = getattr(agent.settings,'ollama_base_url','http://ollama:11434')
    ollama_host = urlparse(ollama_url).hostname
    async def guarded_send(client,request,*args,**kwargs):
        if request.url.host != ollama_host:
            network_blocks.append({'host':request.url.host,'path':request.url.path})
            raise RuntimeError('SIMULATOR_NETWORK_GUARD')
        return await original_send(client,request,*args,**kwargs)
    report = {'scope':'REAL Qwen2.5:1.5b and hybrid retrieval, simulated inventory/DB/read handler/command transport',
              'hardware_rpc_sent':0,'commands':commands,'reads':reads,'blocked_network':network_blocks,'runs':[]}
    target = Path(os.getenv('CAPABILITY_REPORT', 'reports/capability_real_qwen_simulator.json'))
    approval_only = os.getenv('CAPABILITY_APPROVAL_ONLY') == '1'
    with ExitStack() as stack:
        for p in [patch('app.agents.qwen_loop.tool_registry',registry),
                  patch('app.mcp.core.tool_registry.tool_registry',registry),
                  patch('app.mcp.core.operational_policy.get_session_context',db),
                  patch('app.core.database.get_session_context',db),
                  patch('app.mcp.core.operational_policy.current_safety',AsyncMock(return_value=25.)),
                  patch('app.mcp.core.operational_policy.current_rain',AsyncMock(return_value=0.)),
                  patch('app.services.device_command_service.DeviceCommandService._dispatch_rpc',AsyncMock(side_effect=transport)),
                  patch.object(EntityVerifier,'load_inventory',AsyncMock(return_value=inv)),
                  patch('app.agents.shared_orchestrator._persist_turn_message',AsyncMock()),
                  patch.object(httpx.AsyncClient,'send',guarded_send),
                  patch.dict(os.environ,{'SKIP_DB_LOGGING':'1'})]:
            stack.enter_context(p)
        token = current_tool_context.set(ctx)
        try:
            service = agent.kernel.get_service(service_id='ollama')
            queries = ['Bật bơm test trong 1 phút.','Xem lịch sử bật tắt của bơm trong 30 ngày qua.','Bật bơm test trong 1 phút.']
            for query in queries[:1] if approval_only else queries:
                ctx.request_id = str(uuid4()); ctx.selected_device_id = None; ctx._target_request = {}
                ctx._previous_target = verified_previous_target(history,inv,{farm_id},farm_id) or {}
                execution = NS(identity=NS(request_id=ctx.request_id,conversation_id=ctx.conversation_id,user_id=user_id),farm_context=NS(inventory=inv))
                turn = QwenTurn(agent,service,execution,query,asyncio.Event())
                before_commands,before_reads = len(commands),len(reads)
                entry = {'query':query,'reference':ctx._previous_target,'request_id':ctx.request_id}
                started = monotonic()
                print('START '+query,flush=True)
                try:
                    entry['initial_answer'] = await turn.run()
                    entry['initial_interaction'] = turn.interaction
                    entry['commands_before_approval'] = len(commands)-before_commands
                    assert len(commands)==before_commands
                    fake_db = NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[farm_id]))))
                    user = NS(id=user_id,role='ADMIN',farm_id=farm_id)
                    interaction = turn.interaction
                    if interaction and interaction['kind']=='selection':
                        entry['selection_response'] = await select_chat_target(SelectionRequest(action_id=interaction['action_id'],session_id=ctx.conversation_id,choice_id=str(b)),user,fake_db)
                        interaction = entry['selection_response'].get('interaction')
                    if interaction and interaction['kind']=='approval':
                        assert interaction['duration_minutes']==1 and len(commands)==before_commands
                        if approval_only:
                            entry['passed'] = True
                            continue
                        entry['approval_response'] = await confirm_action(ActionConfirmRequest(action_id=interaction['action_id'],session_id=ctx.conversation_id),user,fake_db)
                        try:
                            await confirm_action(ActionConfirmRequest(action_id=interaction['action_id'],session_id=ctx.conversation_id),user,fake_db)
                        except Exception as error:
                            entry['replay_status'] = getattr(error,'status_code',type(error).__name__)
                        assert len(commands)-before_commands == 1
                    expected = 'device.control' if query.startswith('Bật') else 'pump.get_history'
                    entry['passed'] = (len(commands)-before_commands==1 if expected=='device.control' else len(reads)-before_reads==1 and len(commands)==before_commands)
                except Exception as error:
                    entry.update(passed=False,error_type=type(error).__name__,error=str(error)[:150])
                finally:
                    entry.update(total_ms=round((monotonic()-started)*1000,3),trace=list(turn.state.trace),
                        stop_reason=turn.state.reason,llm_calls=turn.state.model_calls,tool_attempts=turn.state.tool_attempts,
                        read_executions=len(reads)-before_reads,command_executions=len(commands)-before_commands)
                    history.append({'role':'assistant','trace_data':list(turn.state.trace)})
                    report['runs'].append(entry)
                    target.write_text(json.dumps(safe(report),ensure_ascii=False,indent=2,default=str),encoding='utf-8')
                    print(json.dumps({k:entry[k] for k in ('query','passed','total_ms','llm_calls','stop_reason','read_executions','command_executions')},ensure_ascii=False),flush=True)
        finally:
            current_tool_context.reset(token)


if __name__=='__main__':
    asyncio.run(main())
