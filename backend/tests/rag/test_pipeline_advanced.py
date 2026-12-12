import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from app.rag.pipeline import RAGPipeline
from app.rag.models import ChunkPayload
from app.models.enums import EmbeddingStatus

@pytest.mark.asyncio
async def test_qdrant_upsert_failure():
    """Verify that if Qdrant upsert fails, the document processing returns 0 or fails."""
    with patch("app.rag.ingestion.document_processor.DocumentProcessor.parse_file") as mock_parse:
        mock_parse.return_value = MagicMock(text="test content", metadata={}, content_hash="hash", processing_version="1.0")
        with patch("app.rag.ingestion.chunking.get_chunker") as mock_chunker:
            chunker = MagicMock()
            chunker.chunk.return_value = [MagicMock(chunk_id="1", text="chunk", chunk_type="section", parent_id=None, heading=None, heading_level=None, section_path=[], metadata={})]
            mock_chunker.return_value = chunker
            
            pipeline = RAGPipeline()
            pipeline.vector_store.upsert_chunks = AsyncMock(side_effect=Exception("Qdrant Error"))
            pipeline.vector_store.delete_by_doc_id = AsyncMock()
            pipeline.vector_store.delete_old_generations = AsyncMock()
            pipeline.embedding_service.encode_hybrid = AsyncMock(return_value=[MagicMock(dense=[], sparse=MagicMock())])
            
            with patch("pathlib.Path.exists", return_value=True), patch("pathlib.Path.name", "test.md"), patch("pathlib.Path.stem", "test"):
                # Call ingest
                # The pipeline catches the exception and logs it, but we can verify it was called.
                # In the real API, this failure causes doc.embedding_status = FAILED
                with pytest.raises(RuntimeError,match='VECTOR_INDEX_FAILED'):
                    await pipeline.ingest_document("test.md", "doc1")
                pipeline.vector_store.upsert_chunks.assert_called_once()
                # Generation cleanup should NOT be called because upsert failed
                assert pipeline.vector_store.delete_old_generations.call_count == 0


@pytest.mark.asyncio
async def test_delete_consistency_failure():
    """Verify Qdrant delete failure in API is handled correctly."""
    from app.api.v1.knowledge import delete_document
    from app.models.knowledge import KnowledgeDocument
    
    mock_doc = KnowledgeDocument(id="doc1", file_path="test.md", metadata_={})
    mock_db = AsyncMock()
    mock_db.get.return_value = mock_doc
    
    with patch("app.api.v1.knowledge.get_rag_pipeline") as mock_get_pipeline:
        pipeline = MagicMock()
        pipeline.vector_store.delete_by_doc_id = AsyncMock(side_effect=Exception("Offline"))
        mock_get_pipeline.return_value = pipeline
        
        result = await delete_document(document_id="doc1", db=mock_db, current_user=MagicMock())
        
        assert result["status"] == "partial_success"
        assert mock_doc.embedding_status == EmbeddingStatus.FAILED
        assert mock_doc.metadata_["cleanup_failed"] is True
        mock_db.commit.assert_called()

@pytest.mark.asyncio
async def test_safe_reindex_generation_id(monkeypatch):
    """Verify that reindex uses a new generation_id and deletes the old one ONLY on success."""
    with patch("app.rag.ingestion.document_processor.DocumentProcessor.parse_file") as mock_parse:
        mock_parse.return_value = MagicMock(text="test content", metadata={}, content_hash="hash", processing_version="1.0")
        with patch("app.rag.ingestion.chunking.get_chunker") as mock_chunker:
            chunker = MagicMock()
            chunker.chunk.return_value = [MagicMock(chunk_id="1", text="chunk", chunk_type="section", parent_id=None, heading=None, heading_level=None, section_path=[], metadata={})]
            mock_chunker.return_value = chunker
            
            pipeline = RAGPipeline()
            pipeline.vector_store.upsert_chunks = AsyncMock()
            pipeline.vector_store.delete_old_generations = AsyncMock()
            pipeline.embedding_service.encode_hybrid = AsyncMock(return_value=[MagicMock(dense=[], sparse=MagicMock())])
            
            from contextlib import asynccontextmanager
            from uuid import uuid4
            identifier=str(uuid4())
            @asynccontextmanager
            async def database():yield AsyncMock()
            monkeypatch.setattr('app.core.database.get_session_context',database)
            with patch("pathlib.Path.exists", return_value=True), patch("pathlib.Path.name", "test.md"), patch("pathlib.Path.stem", "test"):
                await pipeline.ingest_document("test.md", identifier)
                
                pipeline.vector_store.upsert_chunks.assert_called_once()
                pipeline.vector_store.delete_old_generations.assert_called_once()
                
                # Check that delete_old_generations was called with doc1 and the new generation_id
                args = pipeline.vector_store.delete_old_generations.call_args[0]
                assert args[0] == identifier
                assert args[1] is not None
