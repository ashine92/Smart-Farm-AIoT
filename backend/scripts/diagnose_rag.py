import asyncio
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.config import settings
from app.core.database import get_session_context
from app.models.knowledge import KnowledgeDocument
from app.models.enums import ApprovalStatus, PublicationStatus, EmbeddingStatus
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sqlalchemy import select

async def run_diag():
    print("=" * 60)
    print("1. CHECKING QDRANT CONNECTION & COLLECTIONS")
    print("=" * 60)
    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)
    try:
        colls = client.get_collections().collections
        print("Existing collections:", [c.name for c in colls])
        col_name = settings.qdrant_collection
        if any(c.name == col_name for c in colls):
            col_info = client.get_collection(col_name)
            print(f"Collection '{col_name}': points_count={col_info.points_count}, status={col_info.status}")
            # Peek at some points
            points, _ = client.scroll(collection_name=col_name, limit=5, with_payload=True)
            print(f"Sample points ({len(points)}):")
            for p in points:
                pl = p.payload or {}
                print(f"  Point ID: {p.id}")
                print(f"    doc_id: {pl.get('doc_id')}")
                print(f"    title: {pl.get('title')}")
                print(f"    topic: {pl.get('topic')}")
                print(f"    text snippet: {pl.get('text', '')[:100]}...")
        else:
            print(f"Collection '{col_name}' DOES NOT EXIST!")
    except Exception as e:
        print(f"Qdrant connection error: {e}")

    print("\n" + "=" * 60)
    print("2. CHECKING DATABASE KNOWLEDGE DOCUMENTS")
    print("=" * 60)
    try:
        async with get_session_context() as db:
            stmt = select(KnowledgeDocument)
            res = await db.execute(stmt)
            docs = res.scalars().all()
            print(f"Total KnowledgeDocuments in DB: {len(docs)}")
            for d in docs:
                print(f"  ID: {d.id} | Title: {d.title}")
                print(f"    approval_status: {d.approval_status}")
                print(f"    publication_status: {d.publication_status}")
                print(f"    embedding_status: {d.embedding_status}")
                print(f"    is_active: {d.is_active}")
                print(f"    chunk_count: {d.chunk_count}")
    except Exception as e:
        print(f"Database error: {e}")

    print("\n" + "=" * 60)
    print("3. TESTING RAG SEARCH PIPELINE FOR TARGET QUERY")
    print("=" * 60)
    test_query = "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"
    print(f"Test query: '{test_query}'")
    try:
        from app.mcp.tools.rag_tool import search_knowledge
        result = await search_knowledge(test_query, limit=5)
        print("search_knowledge MCP Result:")
        print(f"  isError: {getattr(result, 'isError', False)}")
        if hasattr(result, "content") and result.content:
            for item in result.content:
                print(f"  Content: {item.get('text')[:300]}...")
        else:
            print(f"  Result: {result}")
    except Exception as e:
        print(f"search_knowledge error: {e}")

if __name__ == "__main__":
    asyncio.run(run_diag())
