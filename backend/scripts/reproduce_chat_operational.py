"""Reproduce the five operational prompts with real chat/DB/Ollama, no real RPC."""
import asyncio, base64, io, json, logging, sys
from pathlib import Path
from unittest.mock import patch, AsyncMock
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings
from sqlalchemy.engine import make_url
settings=get_settings()
settings.database_url=make_url(settings.async_database_url).set(host='127.0.0.1').render_as_string(hide_password=False)
settings.ollama_host='http://127.0.0.1:11434'
settings.edge_impulse_inference_url='http://127.0.0.1:1337'
settings.tool_search_embedding_enabled=False
settings.memory_extraction_enabled=False
logging.disable(logging.CRITICAL)
import app.models
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.models.user import User
from app.models.farm import Farm
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.agents.farm_agent import FarmAgent
from app.agents.execution_context import ExecutionContextBuilder
from app.mcp.core.tool_registry import tool_registry
from app.citations.manager import unpack_stream_chunk
from app.core.action_confirmation import get_pending_action
from app.mcp.core.context import current_tool_context
from PIL import Image

QUERIES=[
'Cập nhật GPS trang trại thành vĩ độ 10.8231, kinh độ 106.6297, lý do ‘Kiểm thử GPS’.',
'Xem lịch sử bật tắt của bơm trong 7 ngày qua.',
'Bật bơm test <device_id> trong 5 phút.',
'Hôm nay trang trại có cần tưới không? Diện tích tưới 1.000 m², lưu lượng bơm 5 m³/giờ.',
'Cây này có dấu hiệu bệnh gì? Hãy nêu độ tin cậy và hướng kiểm tra tiếp theo.',
]
async def main():
    async with get_session_context() as db:
        user=(await db.execute(select(User).where(User.role=='ADMIN',User.is_active==True))).scalars().first()
        selected=(await db.execute(select(User.farm_id).where(User.farm_id.is_not(None),User.is_active==True).limit(1))).scalar()
        allowed=set((await db.execute(select(Farm.id))).scalars().all())
        if not user or not selected:raise RuntimeError('No diagnostic account/farm assignment')
    agent=FarmAgent();agent.switch_provider('ollama')
    chat_service=agent.kernel.get_service('ollama')
    try:
        async with asyncio.timeout(45):
            smoke=await chat_service.get_chat_message_content(chat_history=__import__('semantic_kernel.contents.chat_history',fromlist=['ChatHistory']).ChatHistory(messages=[{'role':'user','content':'Trả lời đúng một từ: OK'}]),settings=agent._get_exec_settings(enable_native_tools=False,max_output_tokens=16))
        model_status='responded' if smoke.content else 'empty_response'
    except Exception as error:model_status=type(error).__name__
    png=io.BytesIO();Image.new('RGB',(96,96),(48,128,55)).save(png,format='PNG')
    image='data:image/png;base64,'+base64.b64encode(png.getvalue()).decode()
    report={'provider':'ollama','model':settings.ollama_model,'model_smoke':model_status,'scope':'Real FarmAgent.chat + PostgreSQL; operational router may resolve without an LLM call. RPC globally blocked by test mock. GPS confirmation is not approved. Image is a synthetic transport fixture, not a plant photo.', 'cases':[]}
    with patch('app.services.device_command_service.DeviceCommandService._dispatch_rpc',AsyncMock(side_effect=AssertionError('Real RPC prohibited'))) as rpc:
        for index,query in enumerate(QUERIES):
            sid=str(uuid4())
            ctx=await ExecutionContextBuilder.build(user_id=user.id,user_role='ADMIN',session_id=sid,user_message=query,requested_farm_id=str(selected),allowed_farm_ids=allowed,permissions=set(ROLE_PERMISSIONS[UserRole.ADMIN]),image_data=image if index==4 else None)
            events=[]
            try:
                async with asyncio.timeout(110):
                    async for chunk in agent.chat(query,sid,str(user.id),str(selected),tool_context=ctx.to_tool_context(),execution_context=ctx,image_data=image if index==4 else None):
                        events.append(unpack_stream_chunk(chunk))
                answer=next((e['sanitized_content'] for e in reversed(events) if 'sanitized_content' in e),agent._clean_response_for_storage(''.join(e.get('content','') for e in events)))
                traces=[]
                for event in events:
                    value=event.get('content','')
                    if '[AGENT_TRACE]' in value:
                        traces.extend(json.loads(value.split('[AGENT_TRACE]',1)[1].split('[/AGENT_TRACE]',1)[0]))
                interactions=[e['interaction'] for e in events if 'interaction' in e]
                record={'prompt':query,'image_source':'synthetic PNG fixture' if index==4 else None,'status':'completed','answer':answer,'trace':tool_registry._redact_sensitive(traces),'interactions':tool_registry._redact_sensitive(interactions),'route':ctx.tool_context_layer.route_mode,'reason':ctx.tool_context_layer.route_reason}
                assert '<device_id>' not in json.dumps([t.get('args') for t in traces])
                if index==3 and traces:
                    assert traces[0]['tool']=='irrigation.analyze_need'
                    assert traces[0]['args']['irrigated_area_m2']==1000 and traces[0]['args']['flow_rate_m3_h']==5
                report['cases'].append(record)
                print('COMPLETED',index+1,flush=True)
            except Exception as error:
                report['cases'].append({'prompt':query,'status':type(error).__name__})
                print('FAILED',index+1,type(error).__name__,flush=True)
        rpc.assert_not_awaited()
    output=Path(__file__).resolve().parents[1]/'reports'/'chat_operational_live_reproduction.json'
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print('REPORT',output,flush=True)
    await engine.dispose()
    if any(case['status']!='completed' for case in report['cases']):raise SystemExit(1)
if __name__=='__main__':asyncio.run(main())
