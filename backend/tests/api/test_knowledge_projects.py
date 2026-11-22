import pytest
from unittest.mock import patch, AsyncMock, MagicMock
import uuid
from datetime import date
import json
from fastapi import BackgroundTasks, UploadFile
import io
from app.api.v1.knowledge import (
    create_project, update_project, delete_project, update_document,
    batch_delete_documents, batch_move_documents, upload_documents_batch,
    get_batch_documents_status
)
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.schemas.knowledge import (
    KnowledgeProjectCreate, KnowledgeProjectUpdate, KnowledgeDocumentUpdate,
    KnowledgeBatchDeleteRequest, KnowledgeBatchMoveRequest
)
from app.models.user import User

@pytest.mark.asyncio
async def test_create_project_success():
    mock_db = AsyncMock()
    # No existing project with same name
    mock_res = MagicMock()
    mock_res.scalars.return_value.first.return_value = None
    mock_db.execute.return_value = mock_res
    
    mock_user = User(id=uuid.uuid4(), email="admin@test.com", role="ADMIN")
    body = KnowledgeProjectCreate(name="Thủy canh Cà chua", description="Tài liệu thủy canh", tags=["hydroponics"])
    
    res = await create_project(body=body, db=mock_db, current_user=mock_user)
    assert res.name == "Thủy canh Cà chua"
    assert res.tags == ["hydroponics"]
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_update_project_success():
    project_id = uuid.uuid4()
    mock_project = KnowledgeProject(id=project_id, name="Cũ", description="Cũ", tags=["other"])
    
    mock_db = AsyncMock()
    mock_db.get.return_value = mock_project
    mock_res = MagicMock()
    mock_res.scalars.return_value.first.return_value = None
    mock_db.execute.return_value = mock_res
    
    body = KnowledgeProjectUpdate(name="Mới", description="Mô tả mới", tags=["agriculture"])
    res = await update_project(project_id=project_id, body=body, db=mock_db, current_user=MagicMock())
    
    assert res.name == "Mới"
    assert res.description == "Mô tả mới"
    assert res.tags == ["agriculture"]
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_delete_project_with_cascade():
    project_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    mock_doc = KnowledgeDocument(id=doc_id, title="Doc 1", is_active=True)
    mock_project = KnowledgeProject(id=project_id, name="Xóa", documents=[mock_doc])
    
    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalars.return_value.first.return_value = mock_project
    mock_db.execute.return_value = mock_res
    
    with patch("app.api.v1.knowledge.get_rag_pipeline") as mock_rag:
        with patch("app.services.knowledge_pipeline.KnowledgePipelineService.hard_delete_document", new_callable=AsyncMock) as mock_hard_del:
            res = await delete_project(project_id=project_id, db=mock_db, current_user=MagicMock())
            assert res["status"] == "success"
            mock_hard_del.assert_called_once_with(mock_db, doc_id)
            mock_db.delete.assert_called_once_with(mock_project)
            mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_move_document_to_another_project():
    doc_id = uuid.uuid4()
    old_proj_id = uuid.uuid4()
    new_proj_id = uuid.uuid4()
    
    mock_doc = KnowledgeDocument(id=doc_id, title="Doc test", project_id=old_proj_id, metadata_={})
    mock_target_proj = KnowledgeProject(id=new_proj_id, name="Thư mục mới")
    
    mock_db = AsyncMock()
    mock_db.get.side_effect = lambda model, obj_id: mock_doc if model == KnowledgeDocument else mock_target_proj
    
    body = KnowledgeDocumentUpdate(project_id=new_proj_id)
    res = await update_document(document_id=doc_id, body=body, db=mock_db, current_user=MagicMock())
    
    assert res.project_id == new_proj_id
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_batch_delete_documents_success():
    doc_id_1 = uuid.uuid4()
    doc_id_2 = uuid.uuid4()
    mock_doc_1 = KnowledgeDocument(id=doc_id_1, title="Doc 1", is_active=True)
    mock_doc_2 = KnowledgeDocument(id=doc_id_2, title="Doc 2", is_active=True)

    mock_db = AsyncMock()
    mock_db.get.side_effect = lambda model, obj_id: mock_doc_1 if obj_id == doc_id_1 else mock_doc_2

    with patch("app.api.v1.knowledge.get_rag_pipeline"):
        with patch("app.services.knowledge_pipeline.KnowledgePipelineService.hard_delete_document", new_callable=AsyncMock) as mock_hard_del:
            body = KnowledgeBatchDeleteRequest(document_ids=[doc_id_1, doc_id_2])
            res = await batch_delete_documents(body=body, db=mock_db, current_user=MagicMock())
            assert res["status"] == "success"
            assert res["deleted_count"] == 2
            assert res["failed_count"] == 0
            assert mock_hard_del.call_count == 2


@pytest.mark.asyncio
async def test_batch_move_documents_success():
    doc_id_1 = uuid.uuid4()
    doc_id_2 = uuid.uuid4()
    target_proj_id = uuid.uuid4()

    mock_doc_1 = KnowledgeDocument(id=doc_id_1, title="Doc 1", project_id=uuid.uuid4())
    mock_doc_2 = KnowledgeDocument(id=doc_id_2, title="Doc 2", project_id=uuid.uuid4())
    mock_target_proj = KnowledgeProject(id=target_proj_id, name="Thư mục Đích")

    def get_side_effect(model, obj_id):
        if model == KnowledgeProject:
            return mock_target_proj
        if obj_id == doc_id_1:
            return mock_doc_1
        if obj_id == doc_id_2:
            return mock_doc_2
        return None

    mock_db = AsyncMock()
    mock_db.get.side_effect = get_side_effect

    body = KnowledgeBatchMoveRequest(document_ids=[doc_id_1, doc_id_2], target_project_id=target_proj_id)
    res = await batch_move_documents(body=body, db=mock_db, current_user=MagicMock())

    assert res["status"] == "success"
    assert res["moved_count"] == 2
    assert mock_doc_1.project_id == target_proj_id
    assert mock_doc_2.project_id == target_proj_id
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_upload_documents_batch_success():
    proj_id = uuid.uuid4()
    mock_proj = KnowledgeProject(id=proj_id, name="Nông nghiệp")

    mock_db = AsyncMock()
    mock_db.get.return_value = mock_proj
    mock_res = MagicMock()
    mock_res.scalars.return_value.first.return_value = None
    mock_db.execute.return_value = mock_res

    file1 = UploadFile(filename="guide1.md", file=io.BytesIO(b"# Guide 1 content"))
    file2 = UploadFile(filename="guide2.txt", file=io.BytesIO(b"Guide 2 content"))
    bad_file = UploadFile(filename="malware.exe", file=io.BytesIO(b"bad binary"))

    bg_tasks = BackgroundTasks()
    mock_user = User(id=uuid.uuid4(), email="admin@test.com", role="ADMIN")

    with patch("app.services.knowledge_storage.save_original_to_review", return_value="/tmp/review/file"):
        res = await upload_documents_batch(
            project_id=proj_id,
            background_tasks=bg_tasks,
            files=[file1, file2, bad_file],
            titles=json.dumps(["Tài liệu 1", "Tài liệu 2", "Tệp lỗi"]),
            author_or_organization="Viện Nông nghiệp",
            publication_date=date(2026, 1, 15),
            document_type="TECHNICAL_GUIDELINE",
            db=mock_db,
            current_user=mock_user,
        )

    assert res["total_uploaded"] == 2
    assert res["total_failed"] == 1
    assert res["uploaded"][0].title == "Tài liệu 1"
    assert res["uploaded"][1].title == "Tài liệu 2"
    assert res["failed"][0].filename == "malware.exe"


@pytest.mark.asyncio
async def test_upload_documents_batch_with_individual_metadata_success():
    proj_id = uuid.uuid4()
    mock_proj = KnowledgeProject(id=proj_id, name="Nông nghiệp")

    mock_db = AsyncMock()
    mock_db.get.return_value = mock_proj
    mock_res = MagicMock()
    mock_res.scalars.return_value.first.return_value = None
    mock_db.execute.return_value = mock_res

    file1 = UploadFile(filename="doc1.pdf", file=io.BytesIO(b"%PDF-1.4 file 1"))
    file2 = UploadFile(filename="doc2.docx", file=io.BytesIO(b"PK file 2 content"))

    bg_tasks = BackgroundTasks()
    mock_user = User(id=uuid.uuid4(), email="admin@test.com", role="ADMIN")

    meta_list = [
        {
            "title": "Tiêu chuẩn VietGAP Dứa",
            "author_or_organization": "Cục Trồng trọt",
            "publication_date": "2025-05-10",
            "document_type": "STANDARD",
        },
        {
            "title": "Nghiên cứu bệnh thối nõn",
            "author_or_organization": "Viện Bảo vệ Thực vật",
            "publication_date": "2026-02-20",
            "document_type": "RESEARCH_PAPER",
        },
    ]

    with patch("app.services.knowledge_storage.save_original_to_review", return_value="/tmp/review/file"):
        res = await upload_documents_batch(
            project_id=proj_id,
            background_tasks=bg_tasks,
            files=[file1, file2],
            metadata_list=json.dumps(meta_list),
            db=mock_db,
            current_user=mock_user,
        )

    assert res["total_uploaded"] == 2
    assert res["total_failed"] == 0
    assert res["uploaded"][0].title == "Tiêu chuẩn VietGAP Dứa"
    assert res["uploaded"][0].author_or_organization == "Cục Trồng trọt"
    assert res["uploaded"][0].document_type.value == "STANDARD"
    assert res["uploaded"][1].title == "Nghiên cứu bệnh thối nõn"
    assert res["uploaded"][1].author_or_organization == "Viện Bảo vệ Thực vật"
    assert res["uploaded"][1].document_type.value == "RESEARCH_PAPER"


@pytest.mark.asyncio
async def test_get_batch_documents_status_success():
    doc_id_1 = uuid.uuid4()
    doc_id_2 = uuid.uuid4()
    mock_doc_1 = KnowledgeDocument(
        id=doc_id_1,
        title="Doc 1",
        metadata_={"processing_stage": "EXTRACTING", "processing_progress": 40},
    )
    mock_doc_2 = KnowledgeDocument(
        id=doc_id_2,
        title="Doc 2",
        metadata_={"processing_stage": "READY_FOR_REVIEW", "processing_progress": 100},
    )

    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalars.return_value.all.return_value = [mock_doc_1, mock_doc_2]
    mock_db.execute.return_value = mock_res

    body = KnowledgeBatchDeleteRequest(document_ids=[doc_id_1, doc_id_2])
    res = await get_batch_documents_status(body=body, db=mock_db, current_user=MagicMock())

    assert len(res) == 2
    assert res[0].id == doc_id_1
    assert res[0].metadata_["processing_progress"] == 40
    assert res[1].id == doc_id_2
    assert res[1].metadata_["processing_progress"] == 100


@pytest.mark.asyncio
async def test_version_superseding_and_vector_tombstoning():
    """Verify TimelyRAG & Vector Tombstoning when a newer document supersedes an older document with a different filename."""
    from app.services.knowledge_pipeline import KnowledgePipelineService
    from app.models.enums import PublicationStatus, TrustTier

    old_doc_id = uuid.uuid4()
    new_doc_id = uuid.uuid4()

    old_doc = KnowledgeDocument(
        id=old_doc_id,
        title="Tiêu chuẩn kỹ thuật dứa (Bản scan cũ)",
        document_number="TCVN 11892-1",
        publication_date=date(2018, 4, 15),
        is_active=True,
        is_superseded=False,
        publication_status=PublicationStatus.PUBLISHED,
        trust_tier=TrustTier.GOLD_VERIFIED.value,
        metadata_={"filename": "scan_001_cu.pdf"},
    )

    new_doc = KnowledgeDocument(
        id=new_doc_id,
        title="Tiêu chuẩn kỹ thuật dứa cập nhật 2025",
        document_number="TCVN 11892-1",
        publication_date=date(2025, 9, 20),
        supersedes_document_id=old_doc_id,
        is_active=True,
        is_superseded=False,
        publication_status=PublicationStatus.PUBLISHED,
        trust_tier=TrustTier.GOLD_VERIFIED.value,
        metadata_={"filename": "QuyChuan_DinhDuong_2025_Final.pdf"},
    )

    mock_db = AsyncMock()
    mock_db.get.side_effect = lambda model, obj_id: old_doc if obj_id == old_doc_id else None
    mock_res = MagicMock()
    mock_res.scalars.return_value.all.return_value = [old_doc]
    mock_db.execute.return_value = mock_res

    mock_rag = MagicMock()
    mock_rag.vector_store.delete_by_doc_id = AsyncMock()
    mock_rag.retriever.fallback_search.remove_document = AsyncMock()

    pipeline_svc = KnowledgePipelineService(rag_pipeline=mock_rag)
    await pipeline_svc._supersede_older_versions(mock_db, new_doc)

    assert old_doc.is_superseded is True
    assert old_doc.publication_status == PublicationStatus.SUPERSEDED
    assert old_doc.metadata_["superseded_by_id"] == str(new_doc_id)
    assert new_doc.metadata_["supersedes_title"] == old_doc.title
    mock_rag.vector_store.delete_by_doc_id.assert_called_once_with(str(old_doc_id))


def test_temporal_recency_and_conflict_resolution_in_aggregator():
    """Verify TimelyRAG recency boost, Tiered Trust weighting, and ConflictRAG TEMPORAL_UPDATE classification."""
    from app.rag.retrieval.aggregator import EvidenceAggregator
    from app.rag.models import RetrievalResult, SubQuery, ConflictType, VarietySpecificity

    aggregator = EvidenceAggregator()
    sq = SubQuery(id="sq1", query="Độ pH đất trồng dứa MD2 bao nhiêu?")

    # Older document (2018) with slightly higher raw semantic score (0.82)
    older_result = RetrievalResult(
        chunk_id="chunk_old_2018",
        doc_id="doc_2018",
        title="Sổ tay cũ 2018",
        filename="file_abc_old.pdf",
        text="Đối với cây dứa MD2, pH đất từ 4.0 đến 4.5 là phù hợp.",
        score=0.82,
        variety_specificity=VarietySpecificity.MD2_SPECIFIC.value,
        publication_date="2018-03-10",
        source_year=2018,
        trust_tier="GOLD_VERIFIED",
    )

    # Newer document (2025) with similar raw semantic score (0.80)
    newer_result = RetrievalResult(
        chunk_id="chunk_new_2025",
        doc_id="doc_2025",
        title="Quy chuẩn mới 2025",
        filename="xyz_final_2025.pdf",
        text="Theo quy chuẩn mới cho dứa MD2, pH đất từ 5.5 đến 6.2 giúp tối ưu năng suất.",
        score=0.80,
        variety_specificity=VarietySpecificity.MD2_SPECIFIC.value,
        publication_date="2025-11-01",
        source_year=2025,
        document_number="QCVN 01-2025/BNN",
        trust_tier="GOLD_VERIFIED",
    )

    # Unverified draft document (Silver tier)
    silver_result = RetrievalResult(
        chunk_id="chunk_silver",
        doc_id="doc_silver",
        title="Ghi chú chưa kiểm chứng",
        filename="note.txt",
        text="Thông tin tham khảo pH đất cho dứa.",
        score=0.83,
        variety_specificity=VarietySpecificity.MD2_SPECIFIC.value,
        publication_date="2024-01-01",
        source_year=2024,
        trust_tier="SILVER_UNVERIFIED",
    )

    rag_ctx = aggregator.aggregate(
        query=sq.query,
        sub_queries=[sq],
        retrieval_results_by_subquery={"sq1": [older_result, newer_result, silver_result]},
    )

    # 1. Newer GOLD_VERIFIED document (2025) must outrank older (2018) and SILVER_UNVERIFIED documents
    assert rag_ctx.evidence[0].doc_id == "doc_2025"
    assert rag_ctx.evidence[1].doc_id == "doc_2018"
    assert rag_ctx.evidence[2].doc_id == "doc_silver"

    # 2. ConflictRAG must detect TEMPORAL_UPDATE between 2025 and 2018 pH values
    assert len(rag_ctx.conflicts) == 1
    assert rag_ctx.conflicts[0].conflict_type == ConflictType.TEMPORAL_UPDATE
    assert "Quy chuẩn mới 2025" in rag_ctx.conflicts[0].description
    assert "[ĐÃ THẨM ĐỊNH - GOLD TIER]" in rag_ctx.context_text
    assert "[CHƯA KIỂM CHỨNG - SILVER TIER" in rag_ctx.context_text

