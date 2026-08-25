import asyncio
import json
import time
import uuid
import logging
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from typing import Dict, Any

from app.core.config import get_settings
from app.agents.farm_agent import FarmAgent
from semantic_kernel.contents.chat_history import ChatHistory

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TEST_CASES = [
    {
        "id": "RAG-001",
        "query": "Bạn là chuyên gia nông nghiệp. Hãy mô tả các triệu chứng của bệnh Mealybug Wilt trên cây khóm và trích dẫn nguồn tài liệu."
    },
    {
        "id": "RAG-002",
        "query": "Điều kiện nhiệt độ, độ ẩm và pH đất phù hợp cho cây khóm MD2 là bao nhiêu?"
    },
    {
        "id": "RAG-006",
        "query": "Bệnh đạo ôn trên cây lúa ảnh hưởng như thế nào đến cây khóm?"
    }
]

async def run_experiment():
    print("========================================")
    print("🚀 Starting A/B RAG Experiment")
    print("========================================")
    
    agent = FarmAgent()
    farm_id = "cecb1dd7-b3bb-45da-8256-9fc8c77d42fc"  # Default farm ID used in tests
    
    results = []

    for test in TEST_CASES:
        print(f"\n▶ Running Test: {test['id']}")
        
        test_result = {
            "test_id": test["id"],
            "query": test["query"],
            "retrieval": {},
            "qwen_1_5b": {},
            "gpt_5": {}
        }
        
        # 1. RETRIEVAL PHASE (Run once)
        print("  - Running pre-emptive retrieval...")
        t0 = time.time()
        
        # We need a db session context for tool execution to work correctly if they need it
        # but _preemptive_execute_tools handles its own logic, however some tools might need app context
        # FarmAgent._preemptive_execute_tools is an async method
        preemptive_context, preemptive_trace = await agent._preemptive_execute_tools(test["query"], farm_id)
        
        retrieval_latency = time.time() - t0
        
        # Extract knowledge search trace
        retrieved_chunks = []
        for trace in preemptive_trace:
            if trace["tool"] == "knowledge.search":
                try:
                    res = json.loads(trace.get("result_preview", "[]"))
                    retrieved_chunks = res
                except:
                    retrieved_chunks = [{"error": "Could not parse preview", "raw": trace.get("result_preview")}]
        
        test_result["retrieval"] = {
            "latency_s": round(retrieval_latency, 2),
            "context_length_chars": len(preemptive_context),
            "tool_trace": preemptive_trace,
            "extracted_chunks": retrieved_chunks
        }
        
        # Prepare history
        tools_to_inject = agent._filter_tools_by_intent(test["query"])
        system_prompt = agent._build_system_prompt(farm_id, tools_to_inject)
        
        history = ChatHistory(system_message=system_prompt)
        if preemptive_context:
            history.add_system_message(preemptive_context)
        history.add_user_message(test["query"])
        
        test_result["final_context_system"] = system_prompt + "\n\n" + preemptive_context
        
        # 2. QWEN 1.5B PHASE (SKIPPED)
        print("  - Skipping Qwen 2.5:1.5B...")
        test_result["qwen_1_5b"] = {
            "ttft_s": 0,
            "total_latency_s": 0,
            "answer": "Skipped in this run"
        }
        
        # 3. GPT-5 PHASE
        print("  - Running Generation with GPT-5 (Azure)...")
        try:
            agent.switch_provider("azure")
            azure_service = agent.kernel.get_service("azure")
            
            from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.azure_chat_prompt_execution_settings import AzureChatPromptExecutionSettings
            azure_settings = AzureChatPromptExecutionSettings()
            
            gpt_ttft = None
            gpt_start = time.time()
            gpt_full = ""
            
            stream = azure_service.get_streaming_chat_message_content(
                chat_history=history,
                settings=azure_settings,
                kernel=agent.kernel,
            )
            async for chunk in stream:
                if chunk.content:
                    if gpt_ttft is None:
                        gpt_ttft = time.time() - gpt_start
                    gpt_full += chunk.content
            gpt_latency = time.time() - gpt_start
        except Exception as e:
            gpt_full = f"ERROR: {str(e)}"
            gpt_latency = time.time() - gpt_start
            gpt_ttft = 0

        test_result["gpt_5"] = {
            "ttft_s": round(gpt_ttft, 2) if gpt_ttft else 0,
            "total_latency_s": round(gpt_latency, 2),
            "answer": gpt_full
        }
        
        results.append(test_result)
        
        print(f"    Qwen Latency: {test_result['qwen_1_5b']['total_latency_s']}s")
        print(f"    GPT-5 Latency: {test_result['gpt_5']['total_latency_s']}s")

    # Write results
    out_file = "/app/app/scripts/ab_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print(f"\n✅ Experiment complete. Results saved to {out_file}")

if __name__ == "__main__":
    asyncio.run(run_experiment())
