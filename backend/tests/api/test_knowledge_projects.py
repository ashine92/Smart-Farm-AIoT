import pytest
from unittest.mock import patch, AsyncMock, MagicMock
import uuid
from app.api.v1.knowledge import create_project, update_project, delete_project, update_document
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.schemas.knowledge import KnowledgeProjectCreate, KnowledgeProjectUpdate, KnowledgeDocumentUpdate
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
