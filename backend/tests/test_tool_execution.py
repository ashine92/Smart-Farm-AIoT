"""
Tool Execution Pipeline Tests for Smart Farm AI Agent.

Tests the full pipeline: Tool Schema → Input → Validation → Execution → Tool Result
for every registered tool, ensuring they can be called and return valid structured data.
"""

import asyncio
import json
import os
import sys
import pytest

# Ensure backend is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module", autouse=True)
def register_tools():
    """Register all tools before tests run."""
    from app.mcp.tools import register_all_tools
    register_all_tools()


@pytest.fixture
def tool_registry():
    from app.mcp.core.tool_registry import tool_registry
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    import uuid
    # Set a mock context for testing
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="ADMIN",
        permissions={"telemetry.view", "device.view", "alarm.view", "device.control", "ai.web_search.use", "kb.view", "farm_log.create", "farm_log.view", "alarm.manage"},
        active_farm_id=uuid.uuid4()
    )
    current_tool_context.set(ctx)
    return tool_registry


# ---------------------------------------------------------------------------
# 1. Registry Completeness
# ---------------------------------------------------------------------------

class TestToolRegistration:
    """Ensure all expected tools are registered."""

    EXPECTED_TOOLS = [
        "weather.get_current",
        "weather.get_forecast",
        "database.query_sensors",
        "database.get_devices",
        "database.get_alarms",
        "qr.generate",
        "filesystem.write_report",
        "filesystem.read_file",
        "filesystem.list_reports",
        "notification.send",
        "web.search",
        "classify_pineapple_disease",
        "forecast.predict_yield",
        "forecast.predict_environment",
        "knowledge.search",
    ]

    def test_all_expected_tools_registered(self, tool_registry):
        """All expected tools must be registered."""
        registered = [t.name for t in tool_registry.list_tools()]
        for tool_name in self.EXPECTED_TOOLS:
            assert tool_name in registered, f"Tool '{tool_name}' not registered"
        # Verify alias resolution
        assert tool_registry.get_tool("vision.detect_disease") is not None

    def test_each_tool_has_description(self, tool_registry):
        """Each tool must have a non-empty description."""
        for tool in tool_registry.list_tools():
            assert tool.description, f"Tool '{tool.name}' has empty description"

    def test_tool_count_minimum(self, tool_registry):
        """At least 14 tools should be registered."""
        assert tool_registry.count >= 14, f"Only {tool_registry.count} tools registered"


# ---------------------------------------------------------------------------
# 2. Tool Schema Validation
# ---------------------------------------------------------------------------

class TestToolSchemaValidation:
    """Test that tool registry validates inputs correctly."""

    @pytest.mark.asyncio
    async def test_missing_required_param_returns_error(self, tool_registry):
        """Missing required params should produce a validation error, not crash."""
        result = await tool_registry.execute("notification.send", {})
        assert result.isError is True
        text = result.content[0]["text"]
        assert "tham số" in text.lower() or "missing" in text.lower() or "thiếu" in text.lower()

    @pytest.mark.asyncio
    async def test_nonexistent_tool_returns_error(self, tool_registry):
        """Calling a non-existent tool should return a structured error."""
        result = await tool_registry.execute("nonexistent.tool", {})
        assert result.isError is True

    @pytest.mark.asyncio
    async def test_similar_tool_suggestion(self, tool_registry):
        """Fuzzy matching should suggest similar tools."""
        result = await tool_registry.execute("weather.current", {})
        assert result.isError is True
        text = result.content[0]["text"]
        # Should suggest the correct tool name
        assert "weather.get_current" in text


# ---------------------------------------------------------------------------
# 3. Weather Tools
# ---------------------------------------------------------------------------

class TestWeatherTools:
    """Test weather tool execution."""

    @pytest.mark.asyncio
    async def test_get_current_weather_returns_json(self, tool_registry):
        """weather.get_current should return structured JSON with source field."""
        result = await tool_registry.execute("weather.get_current", {})
        assert result.isError is False, f"Weather tool error: {result.content}"
        
        data = json.loads(result.content[0]["text"])
        assert "temperature" in data
        assert "humidity" in data
        assert "source" in data  # Source-of-Truth field
        assert data["source"] in ("openweathermap", "dữ liệu_mẫu")

    @pytest.mark.asyncio
    async def test_get_forecast_returns_json(self, tool_registry):
        """weather.get_forecast should return forecast array with source."""
        result = await tool_registry.execute("weather.get_forecast", {"days": 3})
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert "forecast" in data
        assert "source" in data
        assert isinstance(data["forecast"], list)


# ---------------------------------------------------------------------------
# 4. QR Code Tool
# ---------------------------------------------------------------------------

class TestQRTool:
    """Test QR code generation."""

    @pytest.mark.asyncio
    async def test_generate_qr_success(self, tool_registry):
        """QR code generation with valid data should succeed."""
        result = await tool_registry.execute("qr.generate", {"data": "test_device_001"})
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert data["status"] == "success"
        assert "base64_image" in data
        assert data["base64_image"].startswith("data:image/png;base64,")


# ---------------------------------------------------------------------------
# 5. Filesystem Tools
# ---------------------------------------------------------------------------

class TestFilesystemTools:
    """Test filesystem operations."""

    @pytest.mark.asyncio
    async def test_write_and_read_report(self, tool_registry):
        """Write a report then read it back."""
        test_content = "Test report content: 温度正常"
        
        # Write
        write_result = await tool_registry.execute(
            "filesystem.write_report",
            {"filename": "_test_report.md", "content": test_content},
            context={"is_confirmed": True}
        )
        assert write_result.isError is False
        
        write_data = json.loads(write_result.content[0]["text"])
        assert write_data["status"] == "written"
        filepath = write_data["path"]
        
        # Read back
        read_result = await tool_registry.execute(
            "filesystem.read_file", {"filepath": filepath}
        )
        assert read_result.isError is False
        assert test_content in read_result.content[0]["text"]
        
        # Cleanup
        if os.path.exists(filepath):
            os.remove(filepath)

    @pytest.mark.asyncio
    async def test_list_reports(self, tool_registry):
        """filesystem.list_reports should return a files array."""
        result = await tool_registry.execute("filesystem.list_reports", {})
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert "files" in data
        assert isinstance(data["files"], list)


# ---------------------------------------------------------------------------
# 6. Web Search Tool
# ---------------------------------------------------------------------------

class TestWebSearchTool:
    """Test web search returns structured JSON (Qwen 1.5B compatible)."""

    @pytest.mark.asyncio
    async def test_search_returns_structured_json(self, tool_registry):
        """Web search must always return structured JSON, even on error."""
        result = await tool_registry.execute("web.search", {"query": "dứa MD2 Việt Nam"})
        assert result.isError is False  # Should never use MCPToolResult.error
        
        data = json.loads(result.content[0]["text"])
        assert "status" in data
        assert "results" in data
        assert "query" in data
        assert isinstance(data["results"], list)


# ---------------------------------------------------------------------------
# 7. Vision Tool
# ---------------------------------------------------------------------------

class TestVisionTool:
    """Test vision/disease detection tool."""

    @pytest.mark.asyncio
    async def test_detect_disease_returns_structured(self, tool_registry):
        """Vision tool should return structured detection result from Edge Impulse model."""
        import base64
        tiny_b64 = "data:image/jpeg;base64," + base64.b64encode(
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9"
        ).decode()
        result = await tool_registry.execute(
            "vision.detect_disease",
            {"image_url": tiny_b64}
        )
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert "predicted_class" in data
        assert "scores" in data
        assert "confidence" in data


# ---------------------------------------------------------------------------
# 8. Forecast Tools
# ---------------------------------------------------------------------------

class TestForecastTools:
    """Test ML forecast tools (mock mode)."""

    @pytest.mark.asyncio
    async def test_predict_yield_mock(self, tool_registry):
        """Yield prediction should return mock data with source indicator."""
        result = await tool_registry.execute(
            "forecast.predict_yield",
            {"farm_id": "test-farm-id", "crop_type": "Dứa MD2"}
        )
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert "predicted_yield_kg" in data
        assert data.get("status") == "mock" or data.get("source") == "dữ liệu_mô_phỏng"

    @pytest.mark.asyncio
    async def test_predict_environment_mock(self, tool_registry):
        """Env prediction should return predictions array with source."""
        result = await tool_registry.execute(
            "forecast.predict_environment",
            {"farm_id": "test-farm-id"}
        )
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert "predictions" in data
        assert isinstance(data["predictions"], list)
        assert len(data["predictions"]) > 0
        assert data.get("status") == "mock" or data.get("source") == "dữ liệu_mô_phỏng"


# ---------------------------------------------------------------------------
# 9. State Isolation
# ---------------------------------------------------------------------------

class TestStateIsolation:
    """Ensure no state leaks between tool executions."""

    @pytest.mark.asyncio
    async def test_consecutive_weather_calls_independent(self, tool_registry):
        """Two consecutive weather calls should be independent."""
        result1 = await tool_registry.execute("weather.get_current", {})
        result2 = await tool_registry.execute("weather.get_current", {})
        
        # Both should succeed independently
        assert result1.isError is False
        assert result2.isError is False

    @pytest.mark.asyncio
    async def test_different_tools_no_cross_contamination(self, tool_registry):
        """Results from one tool should not leak into another."""
        # Call weather first
        weather_result = await tool_registry.execute("weather.get_current", {})
        weather_data = json.loads(weather_result.content[0]["text"])
        
        # Call QR next — should not contain weather data
        qr_result = await tool_registry.execute("qr.generate", {"data": "test123"})
        qr_data = json.loads(qr_result.content[0]["text"])
        
        assert "temperature" not in qr_data
        assert "base64_image" in qr_data


# ---------------------------------------------------------------------------
# 10. Intent Router Tests (supplement existing)
# ---------------------------------------------------------------------------

class TestIntentRouterImageSupport:
    """Test that IMAGE_ANALYSIS intent exists and works."""

    def test_image_analysis_intent_exists(self):
        from app.agents.intent_router import Intent
        assert hasattr(Intent, "IMAGE_ANALYSIS")

    def test_image_analysis_in_simple_intents(self):
        from app.agents.intent_router import Intent, SIMPLE_INTENTS
        assert Intent.IMAGE_ANALYSIS in SIMPLE_INTENTS
