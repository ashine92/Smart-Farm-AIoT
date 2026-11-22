"""
Unit tests for McpToolSyncService and automatic reconciliation mechanism.
Tests dynamic discovery, schema evolution, Vietnamese localization preservation,
and soft-deprecation for Google Drive and Notion MCP tools.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.models.mcp_tool import McpTool
from app.services.mcp_tool_sync_service import (
    infer_notion_category,
    infer_risk_metadata,
    reconcile_mcp_tools,
    McpToolSyncService,
)


def test_infer_notion_category_canonical():
    """Verify that canonical Notion tools map to their exact 7 official categories."""
    assert infer_notion_category("notion-search") == "Search and read information"
    assert infer_notion_category("notion-fetch") == "Search and read information"
    assert infer_notion_category("notion-create-comment") == "Work together in Notion"
    assert infer_notion_category("notion-create-pages") == "Create and organize pages"
    assert infer_notion_category("notion-create-database") == "Manage databases and views"
    assert infer_notion_category("notion-upload-file") == "Work with files"
    assert infer_notion_category("notion-manage-custom-instructions") == "Reuse instructions and delegate work"
    assert infer_notion_category("notion-query-meeting-notes") == "Search and read information"


def test_infer_notion_category_heuristics():
    """Verify that newly released or unknown tools are categorized correctly via heuristics."""
    assert infer_notion_category("notion-inspect-workspace") == "Search and read information"
    assert infer_notion_category("notion-collaborative-whiteboard") == "Work together in Notion"
    assert infer_notion_category("notion-create-wiki-document") == "Create and organize pages"
    assert infer_notion_category("notion-sync-database-schema") == "Manage databases and views"
    assert infer_notion_category("notion-attach-pdf-attachment") == "Work with files"
    assert infer_notion_category("notion-delegate-agent-prompt") == "Reuse instructions and delegate work"
    assert infer_notion_category("notion-schedule-calendar-reminder") == "Manage your time"


def test_infer_risk_metadata_from_annotations():
    """Verify that upstream MCP protocol annotations dictate risk classification."""
    # Destructive annotation -> L2, requires confirmation
    dest_meta = infer_risk_metadata("notion", "any-tool", annotations={"destructiveHint": True})
    assert dest_meta["is_mutating"] is True
    assert dest_meta["destructive"] is True
    assert dest_meta["risk_level"] == "L2"
    assert dest_meta["requires_confirmation"] is True

    # Read-only annotation -> L0, safe
    ro_meta = infer_risk_metadata("google_drive", "any-tool", annotations={"readOnlyHint": True})
    assert ro_meta["is_mutating"] is False
    assert ro_meta["destructive"] is False
    assert ro_meta["risk_level"] == "L0"
    assert ro_meta["requires_confirmation"] is False


def test_infer_risk_metadata_from_keywords():
    """Verify keyword fallbacks when annotations are absent."""
    del_meta = infer_risk_metadata("notion", "notion-delete-pages")
    assert del_meta["risk_level"] == "L2"
    assert del_meta["requires_confirmation"] is True

    create_meta = infer_risk_metadata("notion", "notion-create-database")
    assert create_meta["risk_level"] == "L1"
    assert create_meta["is_mutating"] is True
    assert create_meta["requires_confirmation"] is True

    search_meta = infer_risk_metadata("google_drive", "search_files")
    assert search_meta["risk_level"] == "L0"
    assert search_meta["is_mutating"] is False
    assert search_meta["requires_confirmation"] is False


@pytest.mark.asyncio
async def test_reconcile_mcp_tools_add_new():
    """Test adding brand-new discovered tools from upstream server."""
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = mock_result

    remote_tools = [
        {
            "name": "notion-new-feature",
            "description": "Brand new upstream Notion tool",
            "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
        }
    ]

    res = await reconcile_mcp_tools(
        db=mock_db,
        server_id="notion",
        remote_tools=remote_tools,
        endpoint_url="https://mcp.notion.com/mcp",
    )

    assert len(res["added"]) == 1
    assert res["added"][0]["remote_tool_name"] == "notion-new-feature"
    assert mock_db.add.called
    assert mock_db.commit.called


@pytest.mark.asyncio
async def test_reconcile_preserves_vietnamese_localization():
    """
    CRITICAL REQUIREMENT:
    When upstream server updates schema, the local Vietnamese display_name
    and description MUST be preserved and not overwritten with English.
    """
    mock_db = AsyncMock()
    
    # Existing tool in DB with Vietnamese translation
    existing_tool = McpTool(
        name="notion_search",
        remote_tool_name="notion-search",
        display_name="Notion: Tìm kiếm trang & cơ sở dữ liệu",
        description="Tìm kiếm trang, cơ sở dữ liệu hoặc tài liệu trong toàn bộ workspace Notion theo từ khóa.",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
        enabled=True,
        version=1,
        server_id="notion",
    )

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [existing_tool]
    mock_db.execute.return_value = mock_result

    # Upstream server updates input schema (adds new filter parameter)
    remote_tools = [
        {
            "name": "notion-search",
            "description": "Upstream English description which must NOT overwrite Vietnamese",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "filter_by_author": {"type": "string"},
                },
            },
        }
    ]

    res = await reconcile_mcp_tools(
        db=mock_db,
        server_id="notion",
        remote_tools=remote_tools,
    )

    assert len(res["updated"]) == 1
    assert res["updated"][0]["schema_changed"] is True
    assert existing_tool.version == 2
    # Verify Vietnamese description was strictly preserved!
    assert "Tìm kiếm trang, cơ sở dữ liệu" in existing_tool.description
    assert existing_tool.display_name == "Notion: Tìm kiếm trang & cơ sở dữ liệu"
    # Verify new schema was applied
    assert "filter_by_author" in existing_tool.input_schema["properties"]


@pytest.mark.asyncio
async def test_reconcile_soft_deprecation():
    """
    Test that tools removed from upstream server are soft-deprecated (enabled=False),
    never hard-deleted, to protect tool_executions audit trail.
    """
    mock_db = AsyncMock()
    
    existing_tool = McpTool(
        name="notion_deprecated_feature",
        remote_tool_name="notion-deprecated-feature",
        display_name="Notion: Tính năng cũ",
        description="Mô tả công cụ cũ",
        input_schema={},
        enabled=True,
        version=1,
        server_id="notion",
        metadata_config={"status": "ACTIVE"},
    )

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [existing_tool]
    mock_db.execute.return_value = mock_result

    # Remote tools list is empty (tool removed from upstream server)
    remote_tools = []

    res = await reconcile_mcp_tools(
        db=mock_db,
        server_id="notion",
        remote_tools=remote_tools,
    )

    assert len(res["deprecated"]) == 1
    assert existing_tool.enabled is False
    assert existing_tool.metadata_config.get("status") == "DEPRECATED"
    assert mock_db.commit.called


@pytest.mark.asyncio
async def test_reconcile_reactivates_deprecated_tool():
    """Test that a previously deprecated tool is re-enabled if it returns in tools/list."""
    mock_db = AsyncMock()
    
    existing_tool = McpTool(
        name="notion_restored_feature",
        remote_tool_name="notion-restored-feature",
        display_name="Notion: Tính năng phục hồi",
        description="Mô tả",
        input_schema={},
        enabled=False,
        version=2,
        server_id="notion",
        metadata_config={"status": "DEPRECATED"},
    )

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [existing_tool]
    mock_db.execute.return_value = mock_result

    remote_tools = [
        {
            "name": "notion-restored-feature",
            "description": "Remote description",
            "inputSchema": {},
        }
    ]

    res = await reconcile_mcp_tools(
        db=mock_db,
        server_id="notion",
        remote_tools=remote_tools,
    )

    assert len(res["updated"]) == 1
    assert res["updated"][0]["reactivated"] is True
    assert existing_tool.enabled is True
    assert "status" not in existing_tool.metadata_config
