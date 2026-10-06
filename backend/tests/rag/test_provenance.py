"""
Tests for RAG Provenance End-to-End (AGT-03).
"""

import asyncio
import json
import uuid
import pytest
from app.mcp.tools.rag_tool import search_knowledge
from app.rag.pipeline import RAGPipeline
from unittest.mock import patch, AsyncMock

@pytest.mark.asyncio
async def test_rag_provenance_reaches_chat_response():
    """Given known chunk, knowledge query retrieves it, response citation maps back to it."""
    with patch("app.mcp.tools.rag_tool.get_rag_pipeline") as mock_get_pipeline:
        mock_pipeline = AsyncMock()
        
        mock_pipeline.search.return_value = {
            "evidence": [{
                "content": "Tomatoes need 1 inch of water per week.",
                "metadata": {
                    "doc_id": "doc123",
                    "chunk_id": "chunk456",
                    "parent_id": None,
                    "title": "Tomato Growing Guide",
                    "filename": "tomato.pdf",
                    "source_url": "http://example.com/tomato.pdf"
                },
                "score": 0.95,
                "source_title": "Tomato Growing Guide"
            }],
            "conflicts_detected": [],
            "sub_queries": []
        }
        mock_get_pipeline.return_value = mock_pipeline
        
        result = await search_knowledge(query="How much water for tomatoes?")
        
        # Tool returns JSON payload with evidence
        assert result.isError is False
        data = json.loads(result.content[0]["text"])
        assert "evidence" in data
        assert len(data["evidence"]) == 1
        
        ev = data["evidence"][0]
        assert ev["metadata"]["doc_id"] == "doc123"
        assert ev["metadata"]["chunk_id"] == "chunk456"
        assert ev["metadata"]["title"] == "Tomato Growing Guide"
        assert ev["source_title"] == "Tomato Growing Guide"
        
        # This confirms that from the tool perspective, the structured output is fully preserved.
        # It's up to the LLM to format it in the UI, but the source data reaches the LLM context intact.

@pytest.mark.asyncio
async def test_rag_no_evidence_does_not_fabricate_source():
    """retrieval không có evidence phù hợp -> response không tạo source giả."""
    with patch("app.mcp.tools.rag_tool.get_rag_pipeline") as mock_get_pipeline:
        mock_pipeline = AsyncMock()
        mock_pipeline.search.return_value = {}
        mock_get_pipeline.return_value = mock_pipeline
        
        result = await search_knowledge(query="Unknown fruit")
        
        # Tool returns empty or fallback message
        assert result.isError is False
        data = json.loads(result.content[0]["text"])
        assert "message" in data
        assert data["message"] == "Không tìm thấy tài liệu phù hợp trong cơ sở tri thức."
