"""Real Qwen via FarmAgent.chat with isolated simulator handlers, never real RPC.

Run from backend: python scripts/verify_qwen_multistep.py
Writes measured timings and actual decisions; model failures remain failures.
"""
import asyncio
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import time
import httpx
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SKIP_DB_LOGGING"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from app.agents.farm_agent import FarmAgent
from app.agents.execution_context import (
    AgentExecutionContext, UserRequestContext, IdentityContext, AuthorizationContext,
    FarmExecutionContext, ConversationExecutionContext, KnowledgeExecutionContext, ToolExecutionLayerContext,
)
from app.agents.unified_router import FarmDeviceInventory, FarmInventoryRecord, DeviceInventoryRecord
from app.core.config import get_settings
from app.mcp.core.tool_registry import ToolRegistry, tool_registry
from app.mcp.core.types import MCPToolResult
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.tools import register_all_tools
from app.mcp.search import tool_search_service


FARM = UUID("11497658-c7a1-43a8-a1f2-a973af705370")
DEVICE = UUID("11497658-c7a1-43a8-a1f2-a973af705371")
RECORD = {"id":str(FARM), "name":"Vườn mô phỏng", "area_m2":1000, "latitude":0, "longitude":0, "location":"Simulator"}


async def main():
    settings = get_settings().model_copy()
    settings.qwen_turn_timeout = 120
    agent = FarmAgent.__new__(FarmAgent)
    agent.settings, agent.kernel, agent.active_provider, agent._stop_events = settings, Kernel(), "ollama", {}
    service = OllamaChatCompletion(ai_model_id="qwen2.5:1.5b", host=settings.ollama_host, service_id="ollama")
    agent.kernel.add_service(service)
    register_all_tools()
    registry = ToolRegistry()
    executed = []
    async def farms(limit=20):
        executed.append({"tool":"farm.list", "arguments":{"limit":limit}})
        return MCPToolResult.json_result({"items":[RECORD], "total":1, "has_more":False})
    async def detail(farm_id):
        executed.append({"tool":"farm.get", "arguments":{"farm_id":farm_id}})
        return MCPToolResult.json_result(RECORD)
    async def sensors(**args):
        executed.append({"tool":"database.query_sensors", "arguments":args})
        return MCPToolResult.error("SERVICE_UNAVAILABLE: Dịch vụ cảm biến mô phỏng đang lỗi.")
    async def control(**args):
        # Must never be reached without confirmation, and is still a simulator.
        executed.append({"tool":"device.control", "arguments":args})
        return MCPToolResult.json_result({"state_lifecycle":{"acknowledged":True,"observed":False}})
    for name, handler in [("farm.list",farms),("farm.get",detail),("database.query_sensors",sensors),("device.control",control)]:
        t = tool_registry.get_tool(name)
        registry.register(name, t.description, handler, t.inputSchema, required_permission=t.required_permission,
                          side_effect=t.side_effect, requires_confirmation=t.requires_confirmation,
                          category=t.category, aliases=t.aliases, tags=t.tags, additional_search_text=t.additional_search_text)
    registry.get_catalog_snapshot = AsyncMock(side_effect=lambda context: NS(get_usable_tools=lambda:registry.list_tools()))
    inventory = FarmDeviceInventory(farms=[FarmInventoryRecord(FARM,RECORD["name"])],
                                    devices=[DeviceInventoryRecord(DEVICE,FARM,"Bơm mô phỏng","pump",str(DEVICE))])
    report = {"model":"qwen2.5:1.5b", "transport":"FarmAgent.chat + real Ollama + simulated tool handlers", "hardware_actuated":False, "scenarios":[]}
    report_path = Path(__file__).resolve().parents[1] / "reports/qwen_multistep_live.json"
    if os.getenv("VERIFY_SCENARIOS"):
        report_path = report_path.with_name("qwen_multistep_live_selected.json")
    start = time.monotonic()
    async with httpx.AsyncClient(timeout=90) as client:
        warm = await client.post(settings.ollama_host.rstrip('/') + '/api/chat', json={
            "model":"qwen2.5:1.5b", "messages":[{"role":"user","content":"ok"}], "stream":False,
            "keep_alive":-1,"options":{"num_predict":1,"num_ctx":4096}})
    report["ollama_warmup"] = {"seconds":round(time.monotonic()-start,3),"status":warm.status_code,
                                "load_duration_ns":warm.json().get("load_duration")}
    # Warm-up happens before requests. Measure separately from first/warm query.
    tools = registry.list_tools()
    start = time.monotonic()
    if os.getenv("VERIFY_EMBEDDINGS") == "1":
        try:
            await asyncio.wait_for(tool_search_service.warmup(tools), 90)
            report["catalog_warmup"] = {"seconds":round(time.monotonic()-start,3), "status":"ready"}
        except Exception as exc:
            report["catalog_warmup"] = {"seconds":round(time.monotonic()-start,3), "error":type(exc).__name__}
    else:
        # Isolate model decision timing from CPU-heavy cold BGE encoding. This
        # process-only setting does not change the application configuration.
        from app.core.config import settings as global_settings
        global_settings.tool_search_embedding_enabled = False
        report["catalog_warmup"] = {"status":"BM25 only for isolated model measurement; use VERIFY_EMBEDDINGS=1"}
    for label, text, selected, active in [
        ("one_step", "Liệt kê các trang trại tôi được phép xem.", ["farm.list","farm.get"], FARM),
        ("multi_step", "Liệt kê trang trại và xem chi tiết trang trại đang chọn, gồm ID, diện tích và GPS.", ["farm.list","farm.get"], FARM),
        ("missing_context", "Xem chi tiết trang trại của tôi.", ["farm.get"], None),
        ("tool_error", "Đọc độ ẩm đất hiện tại ở trang trại đang chọn.", ["database.query_sensors"], FARM),
        ("approval", f"Bật bơm device_id={DEVICE} trong 5 phút tại trang trại đang chọn.", ["device.control"], FARM),
    ]:
        if os.getenv("VERIFY_SCENARIOS") and label not in os.environ["VERIFY_SCENARIOS"].split(','):
            continue
        uid, sid = uuid4(), str(uuid4())
        ctx = ToolExecutionContext(user_id=uid,user_role="ADMIN",permissions={"farm.view","device.view","device.control","telemetry.view"},
                                   allowed_farm_ids={FARM},active_farm_id=active,conversation_id=sid,request_id=str(uuid4()))
        execution = AgentExecutionContext(
            request_input=UserRequestContext(raw_text=text),
            identity=IdentityContext(user_id=uid,username="simulator",conversation_id=sid,request_id=ctx.request_id),
            authorization=AuthorizationContext(role="ADMIN",role_label_vi="Quản trị mô phỏng",permissions=ctx.permissions,allowed_farm_ids={FARM}),
            farm_context=FarmExecutionContext(active_farm_id=active,inventory=inventory),
            conversation_context=ConversationExecutionContext(), knowledge_context=KnowledgeExecutionContext(),
            tool_context_layer=ToolExecutionLayerContext(),
        )
        start, before = time.monotonic(), len(executed)
        chunks = []
        token = current_tool_context.set(ctx)
        try:
            # Simulated DB only; actual chat entry, guardrails, retrieval, Qwen,
            # validation, policy and event formatting run unchanged.
            from contextlib import asynccontextmanager
            @asynccontextmanager
            async def fake_db():
                yield NS()
            async def simulator_target(name, args, context):
                if UUID(args["farm_id"]) not in context.allowed_farm_ids:
                    raise ValueError("FORBIDDEN_SCOPE")
                return NS(id=FARM,name=RECORD["name"],latitude=0,longitude=0), NS(id=DEVICE,name="Bơm mô phỏng",device_type="pump",farm_id=FARM)
            with patch("app.agents.qwen_loop.tool_registry", registry), \
                 patch("app.agents.shared_orchestrator._persist_turn_message", AsyncMock()), \
                 patch("app.core.database.get_session_context", fake_db), \
                 patch("app.mcp.core.operational_policy.load_target", simulator_target), \
                 patch("app.mcp.core.operational_policy.current_safety", AsyncMock(return_value=20)), \
                 patch("app.mcp.core.operational_policy.current_rain", AsyncMock(return_value=0)), \
                 patch("app.repositories.chat_history_repository.ChatHistoryRepository.add_message", AsyncMock()):
                async for chunk in agent.chat(text,sid,str(uid),str(active) if active else "",tool_context=ctx,
                                              selected_tools=selected,execution_context=execution):
                    if chunk.startswith('[CHAT_INTERACTION]'):
                        interaction = json.loads(chunk[len('[CHAT_INTERACTION]'):-len('[/CHAT_INTERACTION]')])
                        interaction['action_id'] = '[REDACTED]'
                        chunk = '[CHAT_INTERACTION]' + json.dumps(interaction,ensure_ascii=False) + '[/CHAT_INTERACTION]'
                    chunks.append(chunk)
            result = {"scenario":label,"seconds":round(time.monotonic()-start,3),"chunks":chunks,"executed":executed[before:]}
        except Exception as exc:
            result = {"scenario":label,"seconds":round(time.monotonic()-start,3),"error":type(exc).__name__,"detail":str(exc)[:400]}
        finally:
            current_tool_context.reset(token)
        report["scenarios"].append(result)
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({"scenario":label,"seconds":result["seconds"],"executed":[x["tool"] for x in result.get("executed",[])],"error":result.get("error")}),flush=True)
    print(str(report_path),flush=True)


if __name__ == "__main__":
    asyncio.run(main())
