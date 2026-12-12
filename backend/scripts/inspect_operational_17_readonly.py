"""Read-only production inventory/science inspection. No email/RPC or DB fixture writes."""
import asyncio,json
from pathlib import Path
from time import monotonic
from uuid import uuid4
from sqlalchemy import select,text,or_
from app.core.database import get_session_context
from app.models.farm import Farm
from app.models.device import Device
from app.models.knowledge import KnowledgeDocument
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.mcp.tools.document_scope import readable_documents
from app.mcp.tools.document_tool import get_document
from app.mcp.tools.toc_tool import query_document_toc
from app.mcp.tools.irrigation_tool import analyze_irrigation_need
from app.agents.knowledge_fallback import parse_tool_result

async def main():
    report={'scope':'Read-only SQL inventory + real irrigation tool/Open-Meteo; no control/email; no fixture writes to production'}
    async with get_session_context() as db:
        await db.execute(text('SET TRANSACTION READ ONLY'))
        farm=(await db.execute(select(Farm).where(Farm.name=='Nông trại Dứa HCM'))).scalar_one_or_none()
        docs=(await db.execute(readable_documents().where(or_(KnowledgeDocument.title.ilike('%VietGAP%'),KnowledgeDocument.title.ilike('%Lâm Đồng%'),KnowledgeDocument.author_or_organization.ilike('%Lâm Đồng%'),KnowledgeDocument.publisher.ilike('%Lâm Đồng%'))).limit(20))).scalars().all()
        report['documents']=[{'id':str(d.id),'title':d.title,'publisher':d.publisher,'chunks':d.chunk_count} for d in docs]
        if farm:
            devices=(await db.execute(select(Device).where(Device.farm_id==farm.id))).scalars().all()
            report['farm']={'id':str(farm.id),'name':farm.name,'latitude':farm.latitude,'longitude':farm.longitude,'area_m2':farm.area_m2,'crop_type':farm.crop_type}
            report['devices']=[{'id':str(d.id),'type':d.device_type,'profile':(d.metadata_ or {}).get('pump_control',{}),'other_metadata_keys':[k for k in (d.metadata_ or {}) if 'token' not in k and 'secret' not in k]} for d in devices]
    if farm:
        context=ToolExecutionContext(user_id=uuid4(),user_role='ADMIN',permissions={'farm.view','kb.view','telemetry.view'},active_farm_id=farm.id,allowed_farm_ids={farm.id},request_id=str(uuid4()))
        token=current_tool_context.set(context)
        try:
            start=monotonic();result=await analyze_irrigation_need(farm_id=str(farm.id));report['irrigation']={'is_error':result.isError,'elapsed_ms':round((monotonic()-start)*1000,3),'result':parse_tool_result(result)[1]}
            books=[d for d in docs if 'VietGAP' in d.title and 'Sổ tay' in d.title]
            if len(books)==1:
                result=await get_document(str(books[0].id),include_chunks=True,limit=10)
                report['document_first_10']={'is_error':result.isError,'result':parse_tool_result(result)[1]}
                result=await query_document_toc('quản lý nước tưới',doc_id=str(books[0].id))
                report['toc']={'is_error':result.isError,'result':parse_tool_result(result)[1] or parse_tool_result(result)[0]}
        finally:current_tool_context.reset(token)
    Path('reports/operational_17_real_readonly.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print(json.dumps({'farm_found':bool(farm),'documents':len(docs),'irrigation_error':report.get('irrigation',{}).get('is_error')},ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())
