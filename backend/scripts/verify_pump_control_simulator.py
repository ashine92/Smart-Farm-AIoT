"""Real Qwen, isolated in-process registry/DB and command transport simulator. No hardware IO."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from app.agents.qwen_loop import QwenTurn
from app.agents.unified_router import DeviceInventoryRecord,FarmInventoryRecord,FarmDeviceInventory,EntityVerifier
from app.core.action_confirmation import get_pending_action
from app.mcp.core.context import current_tool_context,ToolExecutionContext
from app.mcp.core.tool_registry import ToolRegistry,tool_registry
from app.mcp.tools import register_all_tools
from app.services.pump_control_mapping import control_bindings
from app.api.v1.chat import agent,select_chat_target,SelectionRequest,confirm_action,ActionConfirmRequest
from scripts.verify_pump_target_readonly import safe


async def main():
    if agent.active_provider!='ollama': raise RuntimeError('Qwen required')
    farm_id,a,b,c,user_id=[uuid4() for _ in range(5)]
    ctx=ToolExecutionContext(user_id=user_id,user_role='ADMIN',permissions={'device.view','device.control','telemetry.view'},
        allowed_farm_ids={farm_id},active_farm_id=farm_id,conversation_id=str(uuid4()),request_id=str(uuid4()),sandbox_fixture_id='pump-target-simulator')
    farm=NS(id=farm_id,name='Vườn simulator',latitude=0,longitude=0)
    physical={did:NS(id=did,farm_id=farm_id,name=name,device_type='sensor_node',metadata_={'thingsboard_id':str(uuid4()),
        'pump_control':{'rpc_method':'set_coil','coil_name':'relay_2','channel_id':'pump','supports_timed_control':True}})
        for did,name in [(b,'Trạm điều khiển B'),(c,'Trạm điều khiển C')]}
    inv=FarmDeviceInventory([FarmInventoryRecord(farm_id,farm.name)],
        [DeviceInventoryRecord(a,farm_id,'Trạm trạng thái A','sensor_node',str(uuid4()),pump_channels=({'id':'pump','label':'Bơm','keys':['pump']},))]+[
         DeviceInventoryRecord(did,farm_id,d.name,'sensor_node',d.metadata_['thingsboard_id'],control_channels=tuple(control_bindings(d))) for did,d in physical.items()])
    ctx._previous_target={'farm_id':str(farm_id),'device_id':str(a),'channel_id':'pump','source':'verified_session_execution'}
    register_all_tools(); definition=tool_registry.get_tool('device.control');registry=ToolRegistry()
    registry._tools['device.control']=definition;registry._handlers['device.control']=tool_registry._handlers['device.control']
    registry.get_catalog_snapshot=AsyncMock(return_value=NS(get_usable_tools=lambda:registry.list_tools()))
    async def execute(name,arguments,timeout=30,context=None): return await registry._execute_internal(name,arguments,timeout,context,current_tool_context.get())
    registry.execute=execute
    class DB:
        async def execute(self,query):
            kind=query.column_descriptions[0]['entity'].__name__
            did=next((v for v in query.compile().params.values() if v in physical),b)
            return NS(scalars=lambda:NS(first=lambda:farm if kind=='Farm' else physical[did]))
    @asynccontextmanager
    async def db(): yield DB()
    commands=[]
    async def transport(**kw):
        assert kw['device_id']==physical[b].metadata_['thingsboard_id'] and kw['duration_minutes']==5
        commands.append({k:v for k,v in kw.items() if k!='db_device'})
        return {'status':'transport_accepted','observed':False,'is_simulated':True}
    async def shortlist(query,context,top_k,all_tools): return all_tools,{'retrieval_method':'isolated_simulator_catalog'}
    patches=[patch('app.agents.qwen_loop.tool_registry',registry),patch('app.mcp.core.tool_registry.tool_registry',registry),
        patch('app.mcp.core.operational_policy.get_session_context',db),
        patch('app.mcp.core.operational_policy.current_safety',AsyncMock(return_value=25.)),
        patch('app.mcp.core.operational_policy.current_rain',AsyncMock(return_value=0)),
        patch('app.services.device_command_service.DeviceCommandService._dispatch_rpc',AsyncMock(side_effect=transport)),
        patch.object(EntityVerifier,'load_inventory',AsyncMock(return_value=inv)),
        patch('app.agents.shared_orchestrator._persist_turn_message',AsyncMock()),
        patch('app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist',shortlist)]
    for p in patches:p.start()
    token=current_tool_context.set(ctx)
    report={'passed':False,'scope':'REAL Qwen, simulated inventory/policy DB/transport; no physical devices', 'commands':commands}
    try:
        service=agent.kernel.get_service(service_id='ollama')
        execution=NS(identity=NS(request_id=ctx.request_id,conversation_id=ctx.conversation_id,user_id=user_id),farm_context=NS(inventory=inv))
        turn=QwenTurn(agent,service,execution,'Bật bơm test trong 5 phút.',asyncio.Event(),selected_tools=['device.control'])
        print('Qwen decision started; transport simulator only',flush=True)
        report['initial_answer']=await turn.run();report['initial_trace']=list(turn.state.trace)
        report['selection']=turn.interaction
        assert turn.interaction and turn.interaction['kind']=='selection' and not commands
        assert str(a) not in [choice['id'] for choice in turn.interaction['choices']]
        fake_db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[farm_id]))))
        user=NS(id=user_id,role='ADMIN',farm_id=farm_id)
        print('Selection proposed; no commands before approval',flush=True)
        selected=await select_chat_target(SelectionRequest(action_id=turn.interaction['action_id'],session_id=ctx.conversation_id,choice_id=str(b)),user,fake_db)
        report['selection_response']=selected
        approval=selected.get('interaction');assert approval and approval['kind']=='approval' and approval['duration_minutes']==5 and not commands
        result=await confirm_action(ActionConfirmRequest(action_id=approval['action_id'],session_id=ctx.conversation_id),user,fake_db)
        report['approval_response']=result
        assert len(commands)==1
        try: await confirm_action(ActionConfirmRequest(action_id=approval['action_id'],session_id=ctx.conversation_id),user,fake_db)
        except Exception as error: report['replay_status']=getattr(error,'status_code',type(error).__name__)
        assert len(commands)==1
        report['passed']=True
    finally:
        current_tool_context.reset(token)
        for p in reversed(patches):p.stop()
        Path('reports/pump_control_real_qwen_simulator.json').write_text(json.dumps(safe(report),ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print(json.dumps({'passed':report.get('passed',False),'simulated_commands':len(commands)}))


if __name__=='__main__':asyncio.run(main())
