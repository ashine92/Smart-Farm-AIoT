"""
Script to wipe all points in Qdrant collection 'smart_farm_knowledge'
and re-ingest all APPROVED documents from PostgreSQL database.
"""

import asyncio
import os
import sys
from pathlib import Path
from datetime import datetime

# UTF-8 stdout for Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# Setup backend import path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.config import settings
from app.core.database import get_session_context
from app.models.knowledge import KnowledgeDocument
from app.models.enums import ApprovalStatus, PublicationStatus, EmbeddingStatus
from app.rag.pipeline import RAGPipeline
from app.rag.stores.qdrant_store import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sqlalchemy import select


async def main():
    print("=" * 80)
    print("BƯỚC 1: KẾT NỐI QDRANT VÀ XÓA TOÀN BỘ POINT CŨ")
    print("=" * 80)

    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)
    collection_name = settings.qdrant_collection

    # Kiểm tra số lượng point hiện tại
    try:
        col_info = client.get_collection(collection_name)
        initial_points = col_info.points_count
        print(f"Collection '{collection_name}' hiện có: {initial_points} points.")
    except Exception as e:
        print(f"Collection '{collection_name}' chưa tồn tại hoặc lỗi: {e}")
        initial_points = 0

    # Xóa collection hoặc xóa toàn bộ points
    print(f"Đang xóa sạch collection '{collection_name}'...")
    try:
        client.delete_collection(collection_name)
        print(f"-> Đã xóa collection '{collection_name}'.")
    except Exception as e:
        print(f"-> Không cần xóa collection: {e}")

    # Khởi tạo lại collection với cấu hình chuẩn (Dense 1024 + Sparse BGE-M3 + Payload Indexes)
    print("Đang tạo mới lại collection với schema chuẩn (Dense 1024 Cosine + Sparse BGE-M3)...")
    vector_store = QdrantVectorStore()
    await vector_store.ensure_collection()

    col_info = client.get_collection(collection_name)
    print(f"-> Collection '{collection_name}' đã được làm sạch hoàn toàn: {col_info.points_count} points (0 points).")

    print("\n" + "=" * 80)
    print("BƯỚC 2: TRUY VẤN CÁC TÀI LIỆU ĐÃ APPROVE TỪ DATABASE")
    print("=" * 80)

    rag_pipeline = RAGPipeline()
    rag_pipeline.vector_store = vector_store
    kb_root = Path(settings.knowledge_base_dir).resolve()

    async with get_session_context() as db:
        stmt = select(KnowledgeDocument).where(KnowledgeDocument.approval_status == ApprovalStatus.APPROVED)
        res = await db.execute(stmt)
        approved_docs = res.scalars().all()

        if not approved_docs:
            print("Không tìm thấy tài liệu nào có trạng thái APPROVED trong Database!")
            return

        print(f"Tìm thấy {len(approved_docs)} tài liệu đã APPROVED:")
        for idx, doc in enumerate(approved_docs, 1):
            print(f"  [{idx}] ID: {doc.id} | Tiêu đề: {doc.title}")

        print("\n" + "=" * 80)
        print("BƯỚC 3: TIẾN HÀNH CHUNKING, EMBEDDING VÀ NẠP VÀO QDRANT")
        print("=" * 80)

        total_ingested_chunks = 0
        for idx, doc in enumerate(approved_docs, 1):
            print(f"\n--- Đang xử lý [{idx}/{len(approved_docs)}]: '{doc.title}' ---")
            
            # Xác định đường dẫn file content.md
            candidates = [
                kb_root / "documents" / str(doc.id) / "content.md",
                backend_dir.parent / "knowledge_base" / "documents" / str(doc.id) / "content.md",
                Path(doc.file_path) if doc.file_path and os.path.exists(doc.file_path) else None,
                Path(doc.normalized_markdown_path) if doc.normalized_markdown_path and os.path.exists(doc.normalized_markdown_path) else None,
                backend_dir / "storage" / "knowledge" / "review" / str(doc.id) / "content.md",
            ]

            target_file = None
            for cand in candidates:
                if cand and cand.exists():
                    target_file = cand
                    break

            if not target_file:
                print(f"❌ Không tìm thấy file markdown trên đĩa cho doc {doc.id}!")
                continue

            print(f"📄 Nguồn file: {target_file}")
            print(f"⏳ Đang thực hiện Chunking và tạo Hybrid Vector (Dense + Sparse)...")

            # Chuẩn bị metadata
            metadata = doc.metadata_ or {}
            metadata["title"] = doc.title
            metadata["source_type"] = doc.source_type
            metadata["project_id"] = str(doc.project_id) if doc.project_id else None
            metadata["author_or_organization"] = doc.author_or_organization
            metadata["publication_date"] = doc.publication_date.isoformat() if doc.publication_date else None
            metadata["document_type"] = doc.document_type
            metadata["publisher"] = doc.publisher
            metadata["document_number"] = doc.document_number
            metadata["version"] = doc.version
            metadata["language"] = doc.language or "vi"
            metadata["source_url"] = doc.source_url

            chunks_created = await rag_pipeline.ingest_document(
                file_path=str(target_file),
                doc_id=str(doc.id),
                metadata=metadata
            )

            print(f"✅ Đã nạp thành công {chunks_created} chunks vào Qdrant!")
            total_ingested_chunks += chunks_created

            # Cập nhật thông tin trong DB
            doc.chunk_count = chunks_created
            doc.embedding_status = EmbeddingStatus.COMPLETED
            doc.publication_status = PublicationStatus.PUBLISHED
            doc.published_at = datetime.utcnow()
            doc.indexed_at = datetime.utcnow()
            doc.error_code = None
            doc.error_message = None

        await db.commit()
        print(f"\n-> Đã cập nhật xong database cho toàn bộ {len(approved_docs)} tài liệu.")

    print("\n" + "=" * 80)
    print("BƯỚC 4: KIỂM TRA LẠI SỐ LƯỢNG VÀ TRUY VẤN MẪU TRÊN QDRANT")
    print("=" * 80)

    final_info = client.get_collection(collection_name)
    print(f"Tổng số Points trong Qdrant '{collection_name}' hiện tại: {final_info.points_count}")

    # Đếm số point theo doc_id
    for doc in approved_docs:
        count_res = client.count(
            collection_name=collection_name,
            count_filter=qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="doc_id",
                        match=qmodels.MatchValue(value=str(doc.id))
                    )
                ]
            )
        )
        print(f"  • {doc.title[:45]} (ID: {doc.id}): {count_res.count} chunks")

    print("\n" + "=" * 80)
    print("HOÀN TẤT THÀNH CÔNG!")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
