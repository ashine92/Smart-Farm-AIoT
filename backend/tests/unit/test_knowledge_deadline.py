import asyncio
from types import SimpleNamespace as NS
from uuid import uuid4
import pytest
from app.rag.pipeline import RAGPipeline
from app.rag.models import RAGContext
from app.rag.timing import deadline
from app.rag.embeddings.bge_m3 import EmbeddingService

@pytest.mark.asyncio
async def test_vector_timeout_preserves_approved_lexical_evidence_and_revalidates_candidates(monkeypatch):
    import time
    doc,point=str(uuid4()),str(uuid4())
    docs={doc:NS(id=doc,title="SIMULATED pH and slope",file_path="",source_url=None,content_hash="fixture")}
    text="SIMULATED: pH đất và độ dốc phải đối chiếu tài liệu áp dụng."
    chunks={point:dict(document_id=doc,text=text,metadata={},page=2,index=0,heading="Đất")}
    scopes=[]
    async def scope(ids=None,*,chunk_ids=None):
        scopes.append(chunk_ids)
        return docs,chunks
    monkeypatch.setattr("app.rag.retrieval.approved_scope.load_scope",scope)
    monkeypatch.setattr("app.citations.provenance.document_reference",lambda *a,**k:None)
    closed=asyncio.Event()
    async def vector(**kw):
        try:await asyncio.sleep(10)
        finally:closed.set()
    p=RAGPipeline.__new__(RAGPipeline);p.retriever=NS(retrieve=vector)
    token=deadline.set(time.monotonic()+.15)
    try:result=await p.search("pH đất và độ dốc",doc_ids=[doc])
    finally:deadline.reset(token)
    assert closed.is_set()
    assert scopes==[None,[point]]
    assert result["status"]=="success"
    assert result["documents"][0]["content"]==text
    assert result["retrieval_metadata"]["fallback_reason"]=="TimeoutError"
    assert result["retrieval_metadata"]["actual_legs"]==["bm25"]

@pytest.mark.asyncio
async def test_revoked_candidate_cannot_be_returned_after_vector_timeout(monkeypatch):
    calls=[]
    async def scope(ids=None,*,chunk_ids=None):
        calls.append(chunk_ids)
        return {},{}
    monkeypatch.setattr("app.rag.retrieval.approved_scope.load_scope",scope)
    p=RAGPipeline.__new__(RAGPipeline);p.retriever=NS()
    result=await p.search("pH và độ dốc",doc_ids=[])
    assert result["status"]=="no_results" and not result["documents"]
    assert calls==[None]


@pytest.mark.asyncio
async def test_cold_embedding_uses_revalidated_bm25_without_initializing_model(monkeypatch):
    doc,point=str(uuid4()),str(uuid4())
    docs={doc:NS(id=doc,title='SIMULATED pH đất',file_path='',source_url=None,content_hash='approved')}
    text='SIMULATED pH đất phải đối chiếu đúng tài liệu.'
    chunks={point:dict(document_id=doc,text=text,metadata={},page=2,index=0,heading='Đất')}
    scopes=[]
    async def scope(ids=None,*,chunk_ids=None):scopes.append(chunk_ids);return docs,chunks
    async def forbidden(**kwargs):pytest.fail('A request must not load a cold embedding model')
    monkeypatch.setattr('app.rag.retrieval.approved_scope.load_scope',scope)
    monkeypatch.setattr('app.citations.provenance.document_reference',lambda *a,**kw:None)
    pipeline=RAGPipeline.__new__(RAGPipeline)
    pipeline.embedding_service=NS(_initialized=False)
    pipeline.retriever=NS(retrieve=forbidden)
    result=await pipeline.search('pH đất',doc_ids=[doc])
    assert result['status']=='success' and scopes==[None,[point]]
    assert result['documents'][0]['content']==text
    assert result['retrieval_metadata']['fallback_reason']=='EMBEDDING_NOT_READY'
    assert result['retrieval_metadata']['actual_legs']==['bm25']

@pytest.mark.asyncio
async def test_embedding_timeout_shares_worker_and_cached_result():
    service=EmbeddingService.__new__(EmbeddingService);service.model_name="fixture"
    gate=asyncio.Event();calls=[]
    async def encode(query):
        calls.append(query);await gate.wait();return "embedding"
    service.encode_single_query=encode
    for _ in range(3):
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(service.encode_retrieval_query("same"),.01)
    assert calls==["same"]
    with pytest.raises(RuntimeError,match="WORKER_BUSY"):
        await service.encode_retrieval_query("other")
    gate.set()
    assert await service.encode_retrieval_query("same")=="embedding"
    assert await service.encode_retrieval_query("same")=="embedding"
    assert calls==["same"] and service._retrieval_job.done()

@pytest.mark.asyncio
async def test_outer_cancellation_is_not_a_successful_lexical_fallback(monkeypatch):
    async def scope(*a,**k):await asyncio.sleep(10)
    monkeypatch.setattr("app.rag.retrieval.approved_scope.load_scope",scope)
    p=RAGPipeline.__new__(RAGPipeline)
    task=asyncio.create_task(p.search("pH"))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):await task

def test_known_pdf_page_does_not_reindex_entire_document(monkeypatch,tmp_path):
    from app.citations import pdf_page_resolver as resolver
    monkeypatch.setattr(resolver,"_load_pdf_pages_index",lambda *a:pytest.fail("unexpected full PDF index"))
    actual=resolver.resolve_chunk_pdf_pages(chunk_text="Existing chunk",pdf_path=tmp_path/"doc.pdf",
        existing_physical_page=7,existing_printed_page="5")
    assert actual=={"physical_page":7,"printed_page":"5"}

@pytest.mark.asyncio
async def test_pdf_lookup_timeout_does_not_block_loop_or_invent_page(monkeypatch,tmp_path):
    import threading,time
    from app.citations import pdf_page_resolver as resolver
    gate=threading.Event();calls=[]
    def lookup(**kw):
        calls.append(kw);gate.wait(1)
        return {"physical_page":3,"printed_page":None}
    monkeypatch.setattr(resolver,"resolve_chunk_pdf_pages",lookup)
    monkeypatch.setattr(resolver,"_pending_page_resolution",None)
    token=deadline.set(time.monotonic()+.04)
    try:
        result=await resolver.resolve_chunk_pdf_pages_async(chunk_text="text",pdf_path=tmp_path/"test.pdf")
        assert result["physical_page"] is None and result["resolution_status"]=="timeout"
        other=await resolver.resolve_chunk_pdf_pages_async(chunk_text="other",pdf_path=tmp_path/"other.pdf")
        assert other["resolution_status"]=="worker_busy" and len(calls)==1
    finally:
        deadline.reset(token);gate.set()
        if resolver._pending_page_resolution:
            await asyncio.shield(resolver._pending_page_resolution)

def test_explicit_crop_filters_generic_soil_hits_without_changing_units():
    from app.rag.retrieval.query_processor import QueryProcessor
    query="Đất trồng dứa cần độ pH bao nhiêu và độ dốc thế nào?"
    assert not QueryProcessor.supports_explicit_crop(query,"Cây Long não thích hợp độ dốc 0–20°")
    assert QueryProcessor.supports_explicit_crop(query,"Đất trồng dứa có độ dốc thích hợp 3–10°")
    assert QueryProcessor.supports_explicit_crop("độ pH đất thế nào","Thông tin đất chưa có cây trồng xác định")

def test_incidental_pineapple_barrier_is_not_crop_scope():
    from app.rag.retrieval.query_processor import QueryProcessor
    assert not QueryProcessor.supports_explicit_crop("Đất trồng dứa có pH bao nhiêu?",
        "Đất trồng nhãn có PH từ 5,0-6,5. Trồng thêm các băng cây phân xanh hoặc dứa để cản bớt dòng chảy.")
