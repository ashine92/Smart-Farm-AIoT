"""Live retrieval check; --select also tests one Ollama choice without executing tools.

Run from backend: python -m scripts.benchmark_tool_search --select
"""

import argparse
import asyncio
import json
import logging
import time
from uuid import uuid4

from app.core.config import settings
from app.core.permissions import ROLE_PERMISSIONS
from app.models.enums import UserRole
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.search import tool_search_service
from app.mcp.tools import register_all_tools

CASES = [
    ("How many days after planting should I check the field to prop up fallen plants and replace dead shoots?", "knowledge.search"),
    ("Sau trồng bao lâu cần kiểm tra cây đổ và trồng dặm chồi chết?", "knowledge.search"),
    ("Which planting material should I choose for even growth?", "knowledge.search"),
    ("What is the current measured soil moisture at SENSOR_2?", "database.query_sensors"),
    ("Độ ẩm đất hiện tại trạm SENSOR_2 là bao nhiêu?", "database.query_sensors"),
    ("Will it rain at the farm tomorrow?", "weather.get_forecast"),
]


async def main(select, selection_only=False):
    logging.basicConfig(level=logging.WARNING)
    register_all_tools()
    tools = tool_registry.list_tools()
    if selection_only:
        # Isolate Ollama latency without loading a second embedding model beside the API.
        settings.tool_search_embedding_enabled = False
    context = ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions=ROLE_PERMISSIONS[UserRole.FARMER])
    started = time.perf_counter()
    if settings.tool_search_embedding_enabled:
        from app.rag.embeddings.bge_m3 import EmbeddingService
        await EmbeddingService.get_instance().encode_dense(["Tool search warm-up"])
    await tool_search_service.warmup(tools)
    print(json.dumps({"warmup_seconds": round(time.perf_counter() - started, 2),
                      "embedding_model": settings.embedding_model, "mode": settings.qwen_tool_search_mode}), flush=True)
    lexical_hits, hybrid_hits = 0, 0
    for query, expected in ([] if selection_only else CASES):
        lexical, _ = tool_search_service.search_tools(query, [t for t in tools if t.name != "system.search_tools"], context, top_k=3)
        ranked, meta = await tool_search_service.search_tools_hybrid(query, tools, context, top_k=3)
        lexical_names, names = [t.name for t in lexical], [t.name for t in ranked]
        lexical_hits += expected in lexical_names
        hybrid_hits += expected in names
        print(json.dumps({"query": query, "expected": expected, "bm25": lexical_names,
                          "hybrid": names, "metadata": meta}, ensure_ascii=False), flush=True)
    if not selection_only:
        print(json.dumps({"cases": len(CASES), "bm25_hits_at_3": lexical_hits, "hybrid_hits_at_3": hybrid_hits}), flush=True)
    if select or selection_only:
        from app.agents.farm_agent import FarmAgent
        agent = FarmAgent()
        token = current_tool_context.set(context)
        try:
            started = time.perf_counter()
            decision = await agent._qwen_model_guided_tool_selection(
                CASES[0][0], agent.kernel.get_service(service_id="ollama"), asyncio.Event(),
            )
            print(json.dumps({"selection_seconds": round(time.perf_counter() - started, 2),
                              "decision": decision}, ensure_ascii=False), flush=True)
            if not decision or decision.get("tool_name") != "knowledge.search":
                raise SystemExit("Live Ollama selection did not choose knowledge.search")
        finally:
            current_tool_context.reset(token)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--select", action="store_true")
    parser.add_argument("--selection-only", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.select, args.selection_only))
