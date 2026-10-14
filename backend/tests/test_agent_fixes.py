"""
Regression & Verification Tests for Farm AI Agent:
1. BUG 01: GPT-5 tool calling continuation & guaranteed synthesis / non-empty answer.
2. BUG 02: Ollama RAG retrieval & calibrated threshold & structured Unicode output.
"""

import asyncio
import os
import sys
import pytest
import json

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.rag.pipeline import RAGPipeline
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.agents.handlers import handle_knowledge_search
from app.agents.intent_router import RouteResult, Lane, Intent
from app.agents.farm_agent import FarmAgent, AgentState
from app.mcp.core.context import current_tool_context, ToolExecutionContext
from app.core.permissions import ROLE_PERMISSIONS
from app.models.enums import UserRole
import uuid as uuid_mod


@pytest.fixture(autouse=True)
def setup_mcp_context():
    """Ensure tool execution context with ADMIN permissions is present for all tests."""
    ctx = ToolExecutionContext(
        user_id=uuid_mod.uuid4(),
        user_role=UserRole.ADMIN.value,
        permissions=ROLE_PERMISSIONS.get(UserRole.ADMIN, set()),
        active_farm_id=None,
        conversation_id="test_session",
    )
    token = current_tool_context.set(ctx)
    yield
    current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_rag_pipeline_retrieval_wilt_symptoms():
    """Verify RAG Pipeline retrieves PMWaV/Wilt disease chunks with calibrated RRF threshold."""
    pipeline = RAGPipeline()
    query = "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"
    result = await pipeline.search(query=query, limit=5)

    assert result.get("status") == "success", f"Expected status 'success', got '{result.get('status')}'"
    docs = result.get("documents", [])
    assert len(docs) > 0, "No documents returned by RAG pipeline"
    
    # Check top document score and content
    top_doc = docs[0]
    score = top_doc.get("score", 0)
    content = top_doc.get("content", "").lower()
    assert score >= 0.004, f"Top doc score {score} below minimum threshold"
    assert "héo" in content or "wilt" in content or "pmwav" in content
    metadata = result.get("retrieval_metadata", {})
    assert "rrf" in metadata.get("score_type", "").lower()
    assert metadata.get("threshold") == 0.004


@pytest.mark.asyncio
async def test_rag_pipeline_multilingual_english():
    """Verify English query retrieves relevant Vietnamese documentation via BGE-M3 hybrid search."""
    pipeline = RAGPipeline()
    query = "Pineapple mealybug wilt disease symptoms"
    result = await pipeline.search(query=query, limit=5)

    assert result.get("status") == "success"
    docs = result.get("documents", [])
    assert len(docs) > 0
    assert any("héo" in d.get("content", "").lower() or "wilt" in d.get("content", "").lower() or "pmwav" in d.get("content", "").lower() for d in docs)


@pytest.mark.asyncio
async def test_rag_tool_execution_unicode():
    """Verify tool_registry execute('knowledge.search') returns unescaped Vietnamese text."""
    register_all_tools()
    assert tool_registry.has_tool("knowledge.search")

    tool_res = await tool_registry.execute(
        "knowledge.search",
        {"query": "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?", "limit": 3}
    )

    assert not getattr(tool_res, "isError", False)
    content_text = tool_res.content[0]["text"]
    
    # Verify no raw unicode escape sequences like \u1ef9 or \u0111
    assert "\\u" not in content_text, "Found escaped unicode sequences in tool response"
    assert "héo" in content_text.lower() or "dứa" in content_text.lower()


@pytest.mark.asyncio
async def test_handler_knowledge_search_formatting():
    """Verify handle_knowledge_search parses structured results and passes clean evidence to LLM."""
    register_all_tools()
    route = RouteResult(
        intent=Intent.KNOWLEDGE_SEARCH,
        lane=Lane.KNOWLEDGE,
        entities={},
        confidence="high",
        raw_query="Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?",
    )

    handler_res = await handle_knowledge_search(route=route, farm_id="test_farm")
    
    assert handler_res.status == "success"
    assert handler_res.needs_llm is True
    assert len(handler_res.evidence) > 0
    # Clean formatted evidence should have section and document headings
    assert "### [Tài liệu" in handler_res.evidence
    # Trace citations should be populated
    assert len(handler_res.trace) > 0
    citations = handler_res.trace[0].get("citations", [])
    assert len(citations) > 0
    assert any("MD2" in c or "Lâm Đồng" in c or ".pdf" in c for c in citations)


def test_agent_grounded_fallback():
    """Verify _build_grounded_fallback_from_trace generates structured synthesis if model loop terminates."""
    agent = FarmAgent()
    mock_trace = [
        {
            "tool": "knowledge.search",
            "result_preview": "Bệnh héo khô đầu lá (Wilt) do virus PMWaV truyền bởi rệp sáp Dysmicoccus brevipes. Triệu chứng lá chuyển màu đỏ từ chóp lan dần xuống.",
            "citations": ["Ky_thuat_trong_va_cham_soc_dua_MD2.pdf"]
        }
    ]
    fallback = agent._build_grounded_fallback_from_trace(
        mock_trace, "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"
    )

    assert len(fallback.strip()) > 50
    assert "Bệnh héo khô đầu lá" in fallback or "Wilt" in fallback
    assert "Nguồn trích dẫn" in fallback
    assert "Ky_thuat_trong_va_cham_soc_dua_MD2.pdf" in fallback


def test_clean_response_for_storage():
    """Verify tool calls and markers are stripped cleanly from final answer text."""
    agent = FarmAgent()
    raw = (
        "```tool_call\n{\"tool\": \"knowledge.search\", \"arguments\": {}}\n```\n"
        "⚙️ **Đang gọi: `knowledge.search`...**\n"
        "✅ **Đã có kết quả từ `knowledge.search`...**\n"
        "Triệu chứng bệnh héo đỏ Wilt bao gồm: chóp lá chuyển màu đỏ, cong mép lá, hệ rễ bị thối đen do rệp sáp Dysmicoccus truyền virus PMWaV."
    )
    cleaned = agent._clean_response_for_storage(raw)
    assert "```tool_call" not in cleaned
    assert "⚙️ **Đang gọi" not in cleaned
    assert "✅ **Đã có kết quả" not in cleaned
    assert "Triệu chứng bệnh héo đỏ Wilt bao gồm:" in cleaned


def test_agent_observability_logging(caplog):
    """Verify _log_observability emits valid JSON formatted observability logs."""
    import logging
    agent = FarmAgent()
    with caplog.at_level(logging.INFO):
        agent._log_observability(
            request_id="test-session-123",
            provider="azure",
            model="gpt-5",
            agent_phase="RETRIEVAL",
            iteration=2,
            tool_name="knowledge.search",
            tool_status="success",
            tool_duration_ms=45.67,
            retrieval_query="héo đỏ wilt",
            retrieval_candidate_count=5,
            retrieval_accepted_count=2,
            retrieval_threshold=0.004,
            retrieval_score_type="hybrid_rrf",
        )

    # Check that log was emitted and contains json payload
    matching_records = [r for r in caplog.records if "[AgentObservability]" in r.message]
    assert len(matching_records) >= 1
    record = matching_records[-1]
    json_part = record.message.split("[AgentObservability] ")[1]
    parsed = json.loads(json_part)

    assert parsed["request_id"] == "test-session-123"
    assert parsed["provider"] == "azure"
    assert parsed["model"] == "gpt-5"
    assert parsed["agent_phase"] == "RETRIEVAL"
    assert parsed["iteration"] == 2
    assert parsed["tool_name"] == "knowledge.search"
    assert parsed["tool_status"] == "success"
    assert parsed["tool_duration_ms"] == 45.67
    assert parsed["retrieval_query"] == "héo đỏ wilt"
    assert parsed["retrieval_candidate_count"] == 5
    assert parsed["retrieval_accepted_count"] == 2
    assert parsed["retrieval_score_type"] == "hybrid_rrf"
    assert "timestamp" in parsed


@pytest.mark.asyncio
async def test_handler_rag_fallback_to_web_search(monkeypatch):
    """Verify that when RAG returns no documents, handle_knowledge_search falls back to web.search."""
    from unittest.mock import AsyncMock
    from app.mcp.core.types import MCPToolResult

    register_all_tools()

    # Mock tool_registry.execute:
    # 1. knowledge.search -> returns no documents
    # 2. web.search -> returns web search results
    real_execute = tool_registry.execute

    async def mock_execute(name, args, **kw):
        if name == "knowledge.search":
            return MCPToolResult.json_result({
                "status": "db_no_documents",
                "documents": [],
                "message": "Không tìm thấy tài liệu phù hợp trong cơ sở tri thức.",
            })
        elif name == "web.search":
            return MCPToolResult.json_result({
                "status": "success",
                "results": [
                    {
                        "title": "Kỹ thuật canh tác dứa xuất khẩu",
                        "snippet": "Dứa MD2 đòi hỏi đất thoát nước tốt, pH từ 4.5 đến 5.5.",
                        "url": "https://nongnghiep.vn/ky-thuat-dua-md2"
                    }
                ],
                "query": args.get("query", "")
            })
        return await real_execute(name, args, **kw)

    monkeypatch.setattr(tool_registry, "execute", mock_execute)

    route = RouteResult(
        intent=Intent.KNOWLEDGE_SEARCH,
        lane=Lane.KNOWLEDGE,
        entities={},
        confidence="high",
        raw_query="Giá bán và thị trường dứa MD2 hiện nay?",
    )

    res = await handle_knowledge_search(route=route, farm_id="test_farm")

    assert res.status == "success"
    assert res.needs_llm is True
    # Evidence must contain the fallback note and web results
    assert "WEB SEARCH FALLBACK" in res.evidence
    assert "Kỹ thuật canh tác dứa xuất khẩu" in res.evidence
    assert "https://nongnghiep.vn/ky-thuat-dua-md2" in res.evidence

    # Trace must contain both knowledge.search (first priority) AND web.search (fallback)
    tool_names = [t["tool"] for t in res.trace]
    assert "knowledge.search" in tool_names
    assert "web.search" in tool_names
    # knowledge.search must be executed before web.search
    assert tool_names.index("knowledge.search") < tool_names.index("web.search")

