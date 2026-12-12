"""Database is the authority even if revoked vectors remain in Qdrant."""
import hashlib
import asyncio
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import time
from sqlalchemy import select, func
from app.core.database import get_session_context
from app.mcp.tools.document_scope import readable_documents
from app.models.knowledge_chunk import KnowledgeChunk
from app.mcp.search.indexer import ToolCatalogIndexer,tokenize
from app.rag.models import Evidence

_indexes=OrderedDict()
_chunk_snapshots=OrderedDict()
_lexical_job=None
_lexical_key=None
_lexical_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='kb-lexical')


async def async_lexical_evidence(query,docs,chunks,limit):
    """One CPU worker shared by warm-up and requests; cancellation never spawns duplicates."""
    global _lexical_job,_lexical_key
    key=(query,id(chunks),tuple(sorted(docs)),limit)
    while _lexical_job is not None and not _lexical_job.done():
        if key==_lexical_key:break
        await asyncio.shield(_lexical_job)
    # Embeddings, PDF resolution and HTTP transports also use the default
    # executor. A queued lexical lookup must not wait behind a cold model load.
    queued=time.monotonic()
    context=copy_context()
    loop=asyncio.get_running_loop()
    def work():
        started=time.monotonic()
        result=lexical_evidence(query,docs,chunks,limit)
        return result,started-queued,time.monotonic()-started
    if _lexical_job is None or _lexical_job.done():
        _lexical_key=key
        _lexical_job=asyncio.ensure_future(loop.run_in_executor(_lexical_executor,context.run,work))
        _lexical_job.add_done_callback(lambda task:None if task.cancelled() else task.exception())
    job=_lexical_job
    result,queue_elapsed,worker_elapsed=await asyncio.shield(job)
    from app.core.turn_trace import emit
    emit('rag',tool='knowledge.search',rag_phase='bm25_worker',status='completed',
         duration_ms=round(worker_elapsed*1000,3),queue_ms=round(queue_elapsed*1000,3))
    return result

async def load_scope(requested_ids=None, *, chunk_ids=None):
    async with get_session_context() as db:
        stmt=readable_documents()
        if requested_ids is not None:
            from uuid import UUID
            from app.models.knowledge import KnowledgeDocument
            stmt=stmt.where(KnowledgeDocument.id.in_([UUID(str(value)) for value in requested_ids]))
        docs=(await db.execute(stmt)).scalars().all()
        docs={str(d.id):d for d in docs if requested_ids is None or str(d.id) in requested_ids}
        if not docs:return {},{}
        stmt=select(KnowledgeChunk).where(KnowledgeChunk.document_id.in_([d.id for d in docs.values()]))
        snapshot_key=None
        if chunk_ids is None:
            revision=(await db.execute(select(func.count(KnowledgeChunk.id),func.max(KnowledgeChunk.updated_at))
                .where(KnowledgeChunk.document_id.in_([d.id for d in docs.values()])))).one()
            snapshot_key=(tuple(sorted((key,str(d.content_hash),str(d.updated_at)) for key,d in docs.items())),
                          revision[0],str(revision[1]))
            if snapshot_key in _chunk_snapshots:
                _chunk_snapshots.move_to_end(snapshot_key)
                return docs,_chunk_snapshots[snapshot_key]
        if chunk_ids is not None:
            if not chunk_ids:return docs,{}
            stmt=stmt.where(KnowledgeChunk.qdrant_point_id.in_(chunk_ids))
        chunks=(await db.execute(stmt)).scalars().all()
        rows={str(c.qdrant_point_id):{'document_id':str(c.document_id),'text':(c.metadata_ or {}).get('text') or c.text_preview,
            'metadata':c.metadata_ or {},'page':(c.metadata_ or {}).get('page'),'index':c.chunk_index,'heading':c.heading} for c in chunks}
        if snapshot_key is not None:
            _chunk_snapshots[snapshot_key]=rows
            while len(_chunk_snapshots)>2:_chunk_snapshots.popitem(last=False)
        return docs,rows

def lexical_evidence(query,docs,chunks,limit):
    from app.rag.retrieval.query_processor import QueryProcessor
    texts={key:row['text'] for key,row in chunks.items() if row['text']}
    fingerprint=hashlib.sha256(repr(sorted(texts.items())).encode()).hexdigest()
    if fingerprint not in _indexes:
        index=ToolCatalogIndexer();index.build_text_index(texts);_indexes[fingerprint]=index
        while len(_indexes)>4:_indexes.popitem(last=False)
    index=_indexes[fingerprint];tokens=tokenize(query)
    scored=sorted(((index.score(tokens,key),key) for key in texts
                   if QueryProcessor.supports_explicit_crop(query,
                       texts[key]+"\n"+str(chunks[key]['heading'] or "")+"\n"+docs[chunks[key]['document_id']].title)),reverse=True)
    results=[]
    for score,key in scored[:limit]:
        if score<=0:continue
        row=chunks[key];doc=docs[row['document_id']]
        results.append(Evidence(evidence_id='bm25:'+key,chunk_id=key,doc_id=str(doc.id),text=row['text'],score=score,
            retrieval_method='bm25',title=doc.title,filename=doc.file_path or '',section=row['heading'],page=row['page'],
            source_url=doc.source_url,metadata={'bm25_score':score,'score_type':'bm25','content_hash':doc.content_hash}))
    return results

def fuse(current,bm25,chunks,limit):
    merged={};scores={};legs={}
    for name,items in [('bge_dense_learned_sparse',current),('bm25',bm25)]:
        for rank,item in enumerate(items):
            row=chunks.get(item.chunk_id)
            # Index content must match the current approved DB generation.
            if not row or row['document_id']!=item.doc_id or ' '.join(row['text'].split())!=' '.join(item.text.split()):continue
            key=item.chunk_id;merged[key]=item
            scores[key]=scores.get(key,0)+1/(60+rank+1)
            method=name if name=='bm25' else (item.retrieval_method if 'fallback' in item.retrieval_method else name)
            legs.setdefault(key,[]).append(method)
    results=[]
    for key in sorted(scores,key=scores.get,reverse=True)[:limit]:
        item=merged[key].model_copy(deep=True);item.score=scores[key]
        item.retrieval_method='+'.join(legs[key])
        item.metadata={**item.metadata,'score_type':'rrf_rank','retrieval_legs':legs[key],'score_is_not_expert_confidence':True}
        results.append(item)
    return results
