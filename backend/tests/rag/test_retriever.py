"""
Unit tests for QueryProcessor, EvidenceAggregator, and KnowledgeRetriever.
"""

import pytest
from app.rag.retrieval.query_processor import QueryProcessor
from app.rag.retrieval.aggregator import EvidenceAggregator
from app.rag.models import RetrievalResult, SubQuery, VarietySpecificity
from app.rag.retrieval.retriever import KnowledgeRetriever


@pytest.mark.asyncio
async def test_query_processor_atomic_vs_complex():
    qp = QueryProcessor(enabled=True)

    # Atomic query
    atomic_res = await qp.process("pH đất cho dứa MD2")
    assert len(atomic_res) == 1
    assert atomic_res[0].cultivar == "MD2"

    # Complex query with conjunction
    complex_res = await qp.process("Quy trình bón phân NPK cho dứa MD2 và cách xử lý bệnh héo đỏ lá do rệp sáp")
    assert len(complex_res) >= 2
    # Verify context preservation across sub-queries
    for sq in complex_res:
        assert sq.crop == "pineapple"
        assert sq.cultivar == "MD2"


def test_evidence_aggregator_specificity_priority():
    agg = EvidenceAggregator()
    query = "Liều lượng phân bón cho dứa"

    c_crop = RetrievalResult(
        chunk_id="1",
        text="Cây trồng chung cần bón 100kg NPK.",
        score=0.85,
        doc_id="doc1",
        variety_specificity=VarietySpecificity.GENERAL_CROP.value
    )
    c_md2 = RetrievalResult(
        chunk_id="2",
        text="Dứa MD2 yêu cầu 300kg NPK giai đoạn 3 tháng.",
        score=0.80,
        doc_id="doc2",
        variety_specificity=VarietySpecificity.MD2_SPECIFIC.value
    )

    ctx = agg.aggregate(
        query=query,
        sub_queries=[SubQuery(id="sq1", query=query)],
        retrieval_results_by_subquery={"sq1": [c_crop, c_md2]}
    )

    # Even though c_crop had raw score 0.85 and c_md2 had 0.80,
    # MD2_SPECIFIC boost (1.25x -> 1.0) puts MD2 first.
    assert ctx.evidence[0].variety_specificity == VarietySpecificity.MD2_SPECIFIC.value
    assert len(ctx.citations) == 2


@pytest.mark.asyncio
async def test_knowledge_retriever_fallback():
    retriever = KnowledgeRetriever()
    # Execute query (which automatically falls back to disk search if Qdrant is offline in unit test env)
    ctx = await retriever.retrieve(query="bón phân dứa MD2", limit=2)
    assert ctx.query == "bón phân dứa MD2"
    assert isinstance(ctx.evidence, list)
