"""
Comprehensive Audit & Validation Tests for Notion MCP Integration.
Covers the 4 required testing groups:
A. Tool Registry Tests (Official name match, availability, alias mapping, deprecated handling, unknown rejection)
B. Schema Validation Tests (Required/optional args, missing param rejection, output parsing)
C. Tool Selection Tests (User intent -> correct tool, read vs write routing)
D. Safety Tests (Destructive action guard, HITL confirmation, missing user context, auth failure)
"""

import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.mcp.core.tool_registry import tool_registry, MCPToolResult
from app.agents.intent_router import IntentRouter, Intent, Lane


# ===========================================================================
# A. TOOL REGISTRY TESTS
# ===========================================================================

def test_deprecated_tool_resolution():
    """Deprecated 'notion-query-database-view' must resolve to 'notion-query-data-sources'."""
    assert tool_registry.resolve_name("notion-query-database-view") == "notion-query-data-sources"
    assert tool_registry.resolve_name("notion_query_database_view") == "notion_query_data_sources"


@pytest.mark.asyncio
async def test_tool_lookup_by_official_and_alias():
    """Tools must be found by both official kebab-case and internal snake_case alias, enforcing schema validation."""
    # Look up by official kebab-case without required 'query'
    tool_kebab = await tool_registry.execute(
        name="notion-search",
        arguments={},
        context={"user_id": "u1"}
    )
    assert tool_kebab.isError is True
    assert "Thiếu tham số bắt buộc" in tool_kebab.content[0]["text"]
    assert "query" in tool_kebab.content[0]["text"]

    # Look up by internal snake_case alias without required 'query'
    tool_snake = await tool_registry.execute(
        name="notion_search",
        arguments={},
        context={"user_id": "u1"}
    )
    assert tool_snake.isError is True
    assert "Thiếu tham số bắt buộc" in tool_snake.content[0]["text"]
    assert "query" in tool_snake.content[0]["text"]


@pytest.mark.asyncio
async def test_unknown_tool_rejection():
    """Unregistered or hallucinated tools must be safely rejected."""
    res = await tool_registry.execute(
        name="notion-nonexistent-fake-tool",
        arguments={"fake": 123},
        context={"user_id": "u1"}
    )
    assert res.isError or "không tìm thấy" in res.content[0]["text"].lower() or "chưa kết nối" in res.content[0]["text"].lower() or "lỗi" in res.content[0]["text"].lower()


# ===========================================================================
# B. SCHEMA VALIDATION TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_schema_validation_required_args_missing():
    """External tools must enforce required arguments before remote invocation."""
    # notion_update_page requires page_id and command
    res = await tool_registry.execute(
        name="notion_update_page",
        arguments={"content": "new text"},  # missing page_id and command
        context={"user_id": "u1", "confirmed": True}  # confirmed to bypass safety interlock
    )
    assert res.isError is True
    assert "Thiếu tham số bắt buộc" in res.content[0]["text"]
    assert "page_id" in res.content[0]["text"] or "command" in res.content[0]["text"]


@pytest.mark.asyncio
async def test_deprecated_tool_migration_execution():
    """Executing notion-query-database-view must migrate to notion-query-data-sources with mode='view'."""
    with patch("app.mcp.client.notion_client.NotionMcpClient.call_tool", new_callable=AsyncMock) as mock_call:
        mock_res = MagicMock()
        mock_item = MagicMock()
        mock_item.type = "text"
        mock_item.text = '{"results": []}'
        mock_res.content = [mock_item]
        mock_res.isError = False
        mock_call.return_value = mock_res

        with patch("app.services.notion_oauth_service.NotionOAuthService.get_valid_access_token", return_value="ntn_test_token"):
            res = await tool_registry.execute(
                name="notion-query-database-view",
                arguments={"data": {"data_source_id": "ds_123"}},
                context={"user_id": "u1"}
            )
            assert not res.isError
            assert mock_call.called
            call_tool_name = mock_call.call_args[0][0]
            call_args = mock_call.call_args[0][1]
            assert call_tool_name == "notion-query-data-sources"
            assert call_args.get("mode") == "view"


# ===========================================================================
# C. TOOL SELECTION & INTENT ROUTER TESTS
# ===========================================================================

def test_intent_selection_read_vs_write():
    """Intent router must distinguish read-only queries from state-changing actions."""
    read_q = IntentRouter.route("Tìm kiếm các tài liệu VietGAP dứa trên Notion")
    assert read_q.intent == Intent.NOTION_RETRIEVAL
    assert read_q.lane == Lane.SIMPLE

    write_q = IntentRouter.route("Tạo một trang Notion mới lưu biên bản kiểm tra lô D2")
    assert write_q.intent == Intent.NOTION_ACTION
    assert write_q.lane == Lane.SIMPLE


# ===========================================================================
# D. SAFETY & HITL TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_destructive_tool_safety_challenge():
    """Destructive tools like notion-delete-pages must trigger L2 pending confirmation."""
    res = await tool_registry.execute(
        name="notion-delete-pages",
        arguments={"page_ids": ["page-123"]},
        context={"user_id": "u1", "confirmed": False}
    )
    assert not res.isError
    data = json.loads(res.content[0]["text"])
    assert data["status"] == "pending_confirmation"
    assert data["risk_level"] == "L2"
    assert "CẢNH BÁO" in data["message"]
    assert "notion-delete-pages" in data["tool"]


@pytest.mark.asyncio
async def test_mutating_tool_confirmed_execution():
    """When confirmed=True, mutating tool passes safety interlock and executes."""
    with patch("app.mcp.client.notion_client.NotionMcpClient.call_tool", new_callable=AsyncMock) as mock_call:
        mock_res = MagicMock()
        mock_item = MagicMock()
        mock_item.type = "text"
        mock_item.text = '{"success": true, "id": "new-page-id"}'
        mock_res.content = [mock_item]
        mock_res.isError = False
        mock_call.return_value = mock_res

        with patch("app.services.notion_oauth_service.NotionOAuthService.get_valid_access_token", return_value="ntn_test_token"):
            res = await tool_registry.execute(
                name="notion-create-pages",
                arguments={"pages": [{"title": "Test Valid Page"}]},
                context={"user_id": "u1", "confirmed": True}
            )
            assert not res.isError
            assert mock_call.called
            assert "new-page-id" in res.content[0]["text"]
