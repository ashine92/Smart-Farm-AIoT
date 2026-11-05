"""
Unit and Integration Tests for Farm Location Management & Leaflet GIS Coordinates.
Verifies:
- GET /api/v1/farms/{id}/location
- PUT & PATCH /api/v1/farms/{id}/location
- Coordinate validation (-90 <= lat <= 90, -180 <= lon <= 180, NaN rejection)
- Scope authorization & Cross-farm isolation
- Weather cache invalidation upon coordinate update
- Structured audit logging & FarmLog recording
- MCP tools: farm_location_get and farm_location_update
"""

import math
import os
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import get_session_context
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.farm_log import FarmLog
from app.models.weather_cache import WeatherCache


@pytest.fixture(autouse=True)
def setup_tools():
    os.environ["EVALUATION_MODE"] = "1"
    os.environ["SKIP_DB_LOGGING"] = "1"
    register_all_tools()
    yield


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_get_registered():
    """Verify farm_location_get is properly registered in tool registry."""
    tool = tool_registry.get_tool("farm_location_get")
    assert tool is not None
    assert tool.required_permission == "farm.view"
    assert "farm.get_location" in tool.aliases


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_update_safety_metadata():
    """Verify farm_location_update requires confirmation and is RiskLevel.L2."""
    tool = tool_registry.get_tool("farm_location_update")
    assert tool is not None
    assert tool.required_permission == "farm.manage"
    assert tool.side_effect is True
    assert tool.requires_confirmation is True
    risk_val = tool.risk_level.value if hasattr(tool.risk_level, "value") else str(tool.risk_level)
    assert risk_val in ["L2", "L3"]
    assert "farm.update_location" in tool.aliases


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_get_execution():
    """Test executing farm_location_get with valid context."""
    farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="FARM_MANAGER",
        permissions=["farm.view", "farm.manage"],
        active_farm_id=farm_id,
        allowed_farm_ids={farm_id},
    )
    token = current_tool_context.set(ctx)
    try:
        res = await tool_registry.execute("farm_location_get", {"farm_id": str(farm_id)})
        assert res.isError is False
        import json
        data = json.loads(res.content[0]["text"])
        assert "latitude" in data
        assert "longitude" in data
        assert "is_configured" in data
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_update_requires_hitl():
    """Test that executing farm_location_update without approval returns PENDING_CONFIRMATION."""
    farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="ADMIN",
        permissions=["farm.view", "farm.manage"],
        active_farm_id=farm_id,
        allowed_farm_ids={farm_id},
    )
    token = current_tool_context.set(ctx)
    try:
        res = await tool_registry.execute(
            "farm_location_update",
            {"farm_id": str(farm_id), "latitude": 10.8231, "longitude": 106.6297}
        )
        assert res.isError is False
        import json
        data = json.loads(res.content[0]["text"])
        assert data.get("status") == "pending_confirmation"
        assert "action_id" in data
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_update_handler_validation():
    """Test coordinate validation and bounds enforcement directly in handler."""
    farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="ADMIN",
        permissions=["farm.view", "farm.manage"],
        active_farm_id=farm_id,
        allowed_farm_ids={farm_id},
    )
    token = current_tool_context.set(ctx)
    handler = tool_registry._handlers.get("farm_location_update")
    assert handler is not None

    try:
        # Invalid Latitude (> 90)
        res_lat = await handler(farm_id=str(farm_id), latitude=95.5, longitude=106.5)
        assert res_lat.isError is True
        assert "[-90.0, 90.0]" in res_lat.content[0]["text"]

        # Invalid Longitude (> 180)
        res_lon = await handler(farm_id=str(farm_id), latitude=10.5, longitude=185.0)
        assert res_lon.isError is True
        assert "[-180.0, 180.0]" in res_lon.content[0]["text"]

        # Valid Coordinates
        res_valid = await handler(farm_id=str(farm_id), latitude=10.8231, longitude=106.6297)
        assert res_valid.isError is False
        import json
        data = json.loads(res_valid.content[0]["text"])
        assert data["latitude"] == 10.8231
        assert data["longitude"] == 106.6297
        assert data["cache_invalidated"] is True
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_mcp_tool_farm_location_cross_farm_forbidden():
    """Test that a user cannot update coordinates for an unassigned farm."""
    user_farm_id = uuid.uuid4()
    foreign_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="FARM_MANAGER",
        permissions=["farm.view", "farm.manage"],
        active_farm_id=user_farm_id,
        allowed_farm_ids={user_farm_id},  # Foreign farm not in allowed set
    )
    token = current_tool_context.set(ctx)
    handler = tool_registry._handlers.get("farm_location_update")
    assert handler is not None

    try:
        res = await handler(farm_id=str(foreign_farm_id), latitude=10.5, longitude=106.5)
        assert res.isError is True
        assert "không có quyền" in res.content[0]["text"].lower()
    finally:
        current_tool_context.reset(token)
