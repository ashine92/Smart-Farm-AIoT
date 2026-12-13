"""Read-only source-service diagnostics; no LLM, paid eval or device calls."""
import asyncio,cProfile,io,json,pstats,time
from pathlib import Path

async def main():
    from app.core.database import engine
    from app.rag.retrieval.approved_scope import load_scope,lexical_evidence
    from app.mcp.core.catalog import UnifiedToolCatalog
    report={}
    started=time.perf_counter();docs,chunks=await load_scope()
    report['scope']={'ms':round((time.perf_counter()-started)*1000,2),'documents':len(docs),'chunks':len(chunks),
        'characters':sum(len(c['text'] or '') for c in chunks.values())}
    def profile():
        profiler=cProfile.Profile();profiler.enable()
        found=lexical_evidence('Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?',docs,chunks,6)
        profiler.disable();out=io.StringIO();pstats.Stats(profiler,stream=out).sort_stats('cumulative').print_stats(16)
        return len(found),out.getvalue()
    started=time.perf_counter();count,stats=await asyncio.to_thread(profile)
    report['bm25']={'ms':round((time.perf_counter()-started)*1000,2),'results':count,'profile':stats}
    report['catalog']=[]
    for _ in range(3):
        started=time.perf_counter()
        try:
            rows,_,_=await UnifiedToolCatalog()._load_runtime_db_state(None)
            result={'tools':len(rows)}
        except Exception as exc:result={'error':type(exc).__name__,'cause':type(exc.__cause__).__name__}
        report['catalog'].append({**result,'ms':round((time.perf_counter()-started)*1000,2)})
    root=Path('reports/source-services');root.mkdir(exist_ok=True)
    (root/'diagnostic-before.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True));await engine.dispose()

if __name__=='__main__':asyncio.run(main())
