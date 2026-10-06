"""
Unit tests for BGE-M3 Embedding Service.
"""

import pytest
from app.rag.embeddings.bge_m3 import EmbeddingService
from app.rag.models import HybridEmbedding


@pytest.mark.asyncio
async def test_embedding_service_singleton():
    s1 = EmbeddingService.get_instance()
    s2 = EmbeddingService.get_instance()
    assert s1 is s2


@pytest.mark.asyncio
async def test_encode_hybrid():
    service = EmbeddingService.get_instance()
    texts = [
        "Kỹ thuật bón phân kali cho dứa MD2",
        "Triệu chứng bệnh héo đỏ lá dứa do rệp sáp"
    ]

    hybrids = await service.encode_hybrid(texts)
    assert len(hybrids) == 2
    for h in hybrids:
        assert isinstance(h, HybridEmbedding)
        assert len(h.dense) == 1024
        assert len(h.sparse.indices) == len(h.sparse.values)


@pytest.mark.asyncio
async def test_encode_single_query():
    service = EmbeddingService.get_instance()
    query = "Độ pH đất cho dứa MD2"
    emb = await service.encode_single_query(query)
    assert len(emb.dense) == 1024
    assert isinstance(emb.sparse.indices, list)
