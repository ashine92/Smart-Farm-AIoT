import os
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import asyncio
import json
import re
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult, ToolInputSchema, MCPTool
from app.agents.prompts import build_system_prompt

def extract_tool_call(text: str):
    """Mirror of FarmAgent._extract_tool_call"""
    if not text:
        return None

    cleaned_text = re.sub(r'<think>[\s\S]*?</think>', '', text).strip()

    def normalize(data):
        if not isinstance(data, dict):
            return None
        tool_name = (
            data.get("tool")
            or data.get("name")
            or data.get("tool_name")
            or (data.get("function", {}).get("name") if isinstance(data.get("function"), dict) else None)
        )
        if not tool_name or not isinstance(tool_name, str):
            return None
        
        args = (
            data.get("arguments")
            or data.get("args")
            or data.get("parameters")
            or data.get("params")
            or (data.get("function", {}).get("arguments") if isinstance(data.get("function"), dict) else {})
            or {}
        )
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        if not isinstance(args, dict):
            args = {}

        return {"tool": tool_name.strip(), "arguments": args}

    blocks = re.findall(r'```(?:tool_call|json)?\s*([\s\S]*?)\s*```', cleaned_text)
    for block in blocks:
        try:
            parsed = json.loads(block.strip())
            norm = normalize(parsed)
            if norm:
                return norm
        except (json.JSONDecodeError, ValueError):
            pass

    json_candidates = re.findall(r'(\{(?:[^{}]|(?:\{[^{}]*\}))*\})', cleaned_text)
    for candidate in json_candidates:
        try:
            parsed = json.loads(candidate.strip())
            norm = normalize(parsed)
            if norm:
                return norm
        except (json.JSONDecodeError, ValueError):
            pass

    return None



def test_tool_extraction():
    print("Testing tool call extraction...")
    
    # 1. Fenced tool call
    raw1 = '''Tôi sẽ kiểm tra thông số:
```tool_call
{"tool": "thingsboard.get_telemetry", "arguments": {"keys": ["temperature"]}}
```'''
    res1 = extract_tool_call(raw1)
    assert res1 == {"tool": "thingsboard.get_telemetry", "arguments": {"keys": ["temperature"]}}, f"Failed 1: {res1}"

    # 2. OpenAI format
    raw2 = '{"name": "weather.get_current", "arguments": {"city": "Da Lat"}}'
    res2 = extract_tool_call(raw2)
    assert res2 == {"tool": "weather.get_current", "arguments": {"city": "Da Lat"}}, f"Failed 2: {res2}"

    # 3. Thinking tags
    raw3 = '<think>Suy nghĩ...</think>```json\n{"tool": "weather.get_forecast", "arguments": {"days": 3}}\n```'
    res3 = extract_tool_call(raw3)
    assert res3 == {"tool": "weather.get_forecast", "arguments": {"days": 3}}, f"Failed 3: {res3}"

    # 4. No tool
    raw4 = 'Nhiệt độ hiện tại trong vườn là 25 độ C.'
    res4 = extract_tool_call(raw4)
    assert res4 is None, f"Failed 4: {res4}"

    print("✅ All tool extraction tests passed!")


async def test_tool_registry():
    print("Testing ToolRegistry validation and timeouts...")
    registry = ToolRegistry()

    async def sample_handler(crop: str, ec_target: float = 1.5):
        return {"crop": crop, "ec_target": ec_target}

    registry.register(
        name="test.crop_guide",
        description="Get crop guide",
        handler=sample_handler,
        input_schema=ToolInputSchema(
            type="object",
            properties={"crop": {"type": "string"}, "ec_target": {"type": "number"}},
            required=["crop"],
        ),
    )

    # 1. Validation failure: missing required
    err_res = await registry.execute("test.crop_guide", {})
    assert err_res.isError is True, "Expected error on missing required field"
    assert "Thiếu tham số bắt buộc" in err_res.content[0]["text"]

    # 2. Success execution
    ok_res = await registry.execute("test.crop_guide", {"crop": "pineapple"})
    assert ok_res.isError is False
    assert "pineapple" in ok_res.content[0]["text"]

    # 3. Timeout handling
    async def slow_func():
        await asyncio.sleep(0.5)
        return "Done"

    registry.register(name="test.slow", description="Slow", handler=slow_func)
    timeout_res = await registry.execute("test.slow", {}, timeout=0.1)
    assert timeout_res.isError is True
    assert "Quá thời gian thực thi" in timeout_res.content[0]["text"]

    print("✅ All ToolRegistry tests passed!")


def test_prompts():
    print("Testing prompt generation...")
    from app.mcp.core.types import MCPTool
    tool = MCPTool(name="weather.get_current", description="Get current weather")
    prompt = build_system_prompt("farm_01", [tool])
    assert "Farm ID: farm_01" in prompt
    assert "weather.get_current" in prompt
    assert "Chuyên gia Nông học" in prompt
    print("✅ All Prompt tests passed!")


if __name__ == "__main__":
    test_tool_extraction()
    test_prompts()
    asyncio.run(test_tool_registry())
    print("\n🎉 ALL PHASE 2 TESTS PASSED SUCCESSFULLY!")
