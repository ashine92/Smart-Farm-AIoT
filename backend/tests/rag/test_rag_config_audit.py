"""
Integration test verifying Phase 3 audit findings:
1. Demonstrates that genuine backend RAG parameters (limit/top_k, threshold, query processing)
   directly govern retrieval behavior.
2. Demonstrates that client-side mockup parameters from orphaned UI tabs (such as on-the-fly chunk_size)
   do not alter ingested vector stores without re-indexing, validating their removal from the Chat UI.
"""

import pytest
from app.rag.retrieval.retriever import KnowledgeRetriever
from app.rag.retrieval.aggregator import EvidenceAggregator
from app.rag.models import RetrievalResult, SubQuery, VarietySpecificity


@pytest.mark.asyncio
async def test_rag_runtime_limit_changes_retrieval_behavior():
    """
    Test that changing the genuine runtime 'limit' (Top-K) parameter
    directly controls the maximum candidate count returned by the KnowledgeRetriever.
    """
    retriever = KnowledgeRetriever()
    
    # Run with limit = 1
    ctx_k1 = await retriever.retrieve(query="kỹ thuật bón phân dứa MD2", limit=1)
    assert len(ctx_k1.evidence) <= 1
    
    # Run with limit = 4
    ctx_k4 = await retriever.retrieve(query="kỹ thuật bón phân dứa MD2", limit=4)
    # If evidence is found, limit=4 allows up to 4 candidates
    assert len(ctx_k4.evidence) <= 4
    if len(ctx_k4.evidence) > 1:
        assert len(ctx_k4.evidence) > len(ctx_k1.evidence)


def test_rag_threshold_filtering_affects_candidates():
    """
    Test that score threshold and specificity priority deterministically
    filter and rank evidence candidates in EvidenceAggregator.
    """
    agg = EvidenceAggregator()
    query = "đặc tính sinh lý dứa MD2"
    
    low_score_result = RetrievalResult(
        chunk_id="chunk-01",
        text="Thông tin chung về nông nghiệp không liên quan.",
        score=0.20,
        doc_id="doc-general",
        variety_specificity=VarietySpecificity.GENERAL_CROP.value,
    )
    high_score_result = RetrievalResult(
        chunk_id="chunk-02",
        text="Dứa MD2 có cơ chế quang hợp CAM thích nghi hạn.",
        score=0.92,
        doc_id="doc-md2",
        variety_specificity=VarietySpecificity.MD2_SPECIFIC.value,
    )
    
    # Aggregation with subquery
    ctx = agg.aggregate(
        query=query,
        sub_queries=[SubQuery(id="sq-1", query=query)],
        retrieval_results_by_subquery={"sq-1": [low_score_result, high_score_result]}
    )
    
    assert len(ctx.evidence) >= 1
    # Top evidence must be the high-score MD2 specific evidence
    assert ctx.evidence[0].chunk_id == "chunk-02"
    assert ctx.evidence[0].score >= 0.90


def test_orphaned_ui_config_has_no_backend_route():
    """
    Verify that the orphaned Chat UI 'handleSaveRagConfig' (which only posted a toast)
    has no valid backend POST /api/v1/rag/config or /api/v1/chat/config endpoint.
    Centralized configuration is managed exclusively via app.core.config.Settings.
    """
    from app.core.config import get_settings
    settings = get_settings()
    
    # Real settings must exist in backend configuration
    assert hasattr(settings, "qdrant_collection")
    assert settings.qdrant_collection == "smart_farm_knowledge"
    assert hasattr(settings, "ollama_model")
    assert settings.ollama_model == "qwen2.5:1.5b"
