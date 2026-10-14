import asyncio
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.config import settings
from app.rag.pipeline import RAGPipeline
from app.rag.stores.qdrant_store import QdrantVectorStore
from app.rag.embeddings.bge_m3 import EmbeddingService

queries = [
    "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?",
    "Bệnh héo đỏ trên cây dứa",
    "Pineapple mealybug wilt disease symptoms",
    "PMWaV symptoms in pineapple",
    "Pineapple mealybug wilt associated virus"
]

async def test_retrieval():
    pipeline = RAGPipeline()
    embedding_service = EmbeddingService.get_instance()
    vector_store = QdrantVectorStore()

    for q in queries:
        print("\n" + "=" * 70)
        print(f"QUERY: '{q}'")
        print("=" * 70)

        # 1. Raw Hybrid search on Qdrant
        hybrid_emb = await embedding_service.encode_single_query(q)
        raw_results = await vector_store.hybrid_search(
            query_dense=hybrid_emb.dense,
            query_sparse=hybrid_emb.sparse,
            limit=5,
            dense_weight=0.5,
            sparse_weight=0.5
        )
        print(f"Raw Qdrant hybrid_search hits ({len(raw_results)}):")
        for idx, r in enumerate(raw_results, 1):
            print(f"  [{idx}] score={r.score:.5f} | method={r.retrieval_method} | doc_id={r.doc_id} | title={r.title[:40]}")
            print(f"       text snippet: {r.text[:120]}...")

        # 2. Pipeline search
        p_res = await pipeline.search(query=q, limit=5)
        evidence = p_res.get("evidence", [])
        print(f"Pipeline.search results ({len(evidence)} evidence chunks, filtered_low={p_res.get('filtered_low_confidence')}):")
        for idx, ev in enumerate(evidence, 1):
            print(f"  [{idx}] score={ev['score']:.5f} | tier={ev['metadata'].get('confidence_tier')} | title={ev['metadata'].get('title', '')[:40]}")

if __name__ == "__main__":
    asyncio.run(test_retrieval())
