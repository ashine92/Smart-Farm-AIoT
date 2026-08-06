"""
Unit tests for Phase 2: Tool parsing, ToolRegistry validation, and timeout resilience.
"""

import asyncio
import pytest
from app.agents.farm_agent import FarmAgent
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult, ToolInputSchema


def test_extract_tool_call_fenced():
    """Test standard fenced markdown tool calls."""
    raw = '''Tôi sẽ kiểm tra thông số cảm biến:
```tool_call
{
  "tool": "thingsboard.get_telemetry",
  "arguments": {"keys": ["temperature", "humidity"]}
}
```
'''
    result = FarmAgent._extract_tool_call(raw)
    assert result is not None
    assert result["tool"] == "thingsboard.get_telemetry"
    assert result["arguments"]["keys"] == ["temperature", "humidity"]


def test_extract_tool_call_openai_format():
    """Test OpenAI standard function calling schema."""
    raw = '{"name": "weather.get_current", "arguments": {"city": "Da Lat"}}'
    result = FarmAgent._extract_tool_call(raw)
    assert result is not None
    assert result["tool"] == "weather.get_current"
    assert result["arguments"]["city"] == "Da Lat"


def test_extract_tool_call_with_think_tags():
    """Test Qwen/DeepSeek thinking tags stripping."""
    raw = '''<think>
Người dùng muốn biết thời tiết hôm nay. Ta cần gọi weather.get_current.
</think>
```json
{
  "tool": "weather.get_current",
  "arguments": {"location": "Lam Dong"}
}
```
'''
    result = FarmAgent._extract_tool_call(raw)
    assert result is not None
    assert result["tool"] == "weather.get_current"
    assert result["arguments"]["location"] == "Lam Dong"


def test_extract_tool_call_none():
    """Test direct conversational answer without tool calls."""
    raw = "Chào bạn! Nhiệt độ hôm nay rất thích hợp để chăm sóc cây dứa MD2."
    result = FarmAgent._extract_tool_call(raw)
    assert result is None


@pytest.mark.asyncio
async def test_tool_registry_validation_and_timeout():
    """Test ToolRegistry timeout guard and schema validation."""
    registry = ToolRegistry()

    # Fast tool
    async def fast_handler(city: str):
        return {"weather": "Sunny", "city": city}

    registry.register(
        name="test.weather",
        description="Get test weather",
        handler=fast_handler,
        input_schema=ToolInputSchema(
            type="object",
            properties={"city": {"type": "string"}},
            required=["city"],
        ),
    )

    # 1. Missing required field
    res_err = await registry.execute("test.weather", {})
    assert res_err.isError is True
    assert "Thiếu tham số bắt buộc" in res_err.content[0]["text"]

    # 2. Valid execution
    res_ok = await registry.execute("test.weather", {"city": "Hanoi"})
    assert res_ok.isError is False
    assert "Sunny" in res_ok.content[0]["text"]

    # 3. Timeout guard
    async def slow_handler():
        await asyncio.sleep(0.5)
        return "Done"

    registry.register(
        name="test.slow",
        description="Slow test tool",
        handler=slow_handler,
    )
    res_timeout = await registry.execute("test.slow", {}, timeout=0.1)
    assert res_timeout.isError is True
    assert "Quá thời gian thực thi" in res_timeout.content[0]["text"]
