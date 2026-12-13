"""Real BGE-M3 ranking probe: no LLM, business tool, RPC, or config mutation.

Only a process-local embedding switch is changed for comparison; persisted
configuration and production cache remain untouched. Model weights must exist.
"""
import os
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
import asyncio,json,logging,tempfile,time
from pathlib import Path
from uuid import UUID
from app.core.config import settings
from app.core.permissions import ROLE_PERMISSIONS
from app.core.database import engine
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.mcp.search.search_service import ToolSearchService
from app.mcp.search.semantic_index import ToolSemanticIndex
from app.rag.embeddings.bge_m3 import EmbeddingService
from scripts.benchmark_qwen_chat_latency import find_subject

QUERIES=[
 'Cho tôi thông tin trang trại gồm diện tích, địa chỉ và tọa độ GPS.',
 'Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.',
 'Cho tôi nhiệt độ, độ ẩm không khí, độ ẩm đất, pH và EC mới nhất.',
 'How deep should I dig the furrow to put fertilizer when basal dressing before planting?',
]

async def main():
    engine.echo=False
    original=settings.tool_search_embedding_enabled
    report={'configured_enabled':original,'model':settings.embedding_model,'device':settings.embedding_device,
        'request_timeout_seconds':settings.tool_search_embedding_timeout,'mock_vectors_allowed':False,
        'production_configuration_modified':False,'business_tools_executed':False,'cases':[]}
    try:
        register_all_tools()
        uid,role,farm,source=await find_subject()
        ctx=ToolExecutionContext(user_id=uid,user_role=role,permissions=ROLE_PERMISSIONS.get(role,set()),
            active_farm_id=farm,allowed_farm_ids={farm} if farm else set())
        snapshot=await tool_registry.get_catalog_snapshot(context=ctx)
        tools=snapshot.get_usable_tools()
        report.update(authorized_tool_count=len(tools),subject_resolution=source)
        service=EmbeddingService.get_instance()
        def forbid_mock(*args,**kwargs):raise RuntimeError('MOCK_VECTORS_FORBIDDEN')
        service._mock_embeddings=forbid_mock
        with tempfile.TemporaryDirectory(prefix='tool-embedding-probe-') as folder:
            index=ToolSemanticIndex(service,Path(folder)/'isolated-cache.json')
            search=ToolSearchService(semantic_index=index)
            baseline,meta=await search.search_tools_hybrid(QUERIES[0],tools,ctx,top_k=3)
            report['configured_baseline']={'method':meta['retrieval_method'],'names':[t.name for t in baseline],
                'semantic_fallback_reason':meta.get('semantic_fallback_reason')}
            settings.tool_search_embedding_enabled=True
            report['probe_override']='enabled only inside this process; no persistent changes'
            started=time.perf_counter()
            print('Loading real local BGE-M3 and warming an isolated authorized tool catalog...',flush=True)
            await search.warmup(tools)
            report['warmup_seconds']=round(time.perf_counter()-started,3)
            if not service._initialized or service._model is None:raise RuntimeError('REAL_MODEL_NOT_LOADED')
            report.update(real_model_loaded=True,model_class=type(service._model).__name__,
                vector_dimensions=sorted({len(vector) for vector in index.vectors.values()}),cached_tool_count=len(index.vectors))
            for query in QUERIES:
                # Cold query: use the exact configured request deadline.
                ranked,metadata=await search.search_tools_hybrid(query,tools,ctx,top_k=3)
                cold={'method':metadata['retrieval_method'],'names':[t.name for t in ranked],
                    'semantic_scores':metadata.get('semantic_scores'),
                    'fallback_reason':metadata.get('semantic_fallback_reason'),'latency_ms':metadata['search_latency_ms']}
                # A timed-out embedding job remains shielded. Await that same
                # job; do not spawn a duplicate encoder or enlarge config timeouts.
                started=time.perf_counter()
                scores=await index.rank(query,tools,ready_only=True)
                semantic=sorted(scores.items(),key=lambda item:item[1],reverse=True)[:5]
                ready,ready_meta=await search.search_tools_hybrid(query,tools,ctx,top_k=3)
                row={'query':query,'cold':cold,'semantic_top5':[{'tool':name,'score':round(score,6)} for name,score in semantic],
                    'ready':{'method':ready_meta['retrieval_method'],'names':[t.name for t in ready],
                        'semantic_scores':ready_meta.get('semantic_scores'),'fallback_reason':ready_meta.get('semantic_fallback_reason'),
                        'latency_ms':ready_meta['search_latency_ms']},'wait_for_same_embedding_job_ms':round((time.perf_counter()-started)*1000,3)}
                report['cases'].append(row)
                print(json.dumps(row,ensure_ascii=False),flush=True)
    except Exception as exc:
        report['error']={'type':type(exc).__name__,'message':str(exc)[:350]}
    finally:
        settings.tool_search_embedding_enabled=original
        await engine.dispose()
        Path('reports/tool_embedding_live.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
