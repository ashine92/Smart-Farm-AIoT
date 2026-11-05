import os
import sys

os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://smartfarm:smartfarm_secret_password@127.0.0.1:5432/smartfarm"
os.environ["QDRANT_URL"] = "http://127.0.0.1:6333"

import uuid
import asyncio
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from app.core.config import settings
from app.agents.farm_agent import FarmAgent
from app.mcp.core.context import ToolExecutionContext
from app.mcp.tools import register_all_tools

async def test_live_agent():
    print("Registering all tools...")
    register_all_tools()
    
    print("Initializing FarmAgent with Azure provider...")
    agent = FarmAgent()
    agent.active_provider = "azure"
    
    farm_id = "3fbe590c-03d6-4063-bf9d-9a37295b6a29"
    user_id = "c57c7f92-fee7-4185-86f1-dc8d47bf0186"
    session_id = str(uuid.uuid4())
    
    ctx = ToolExecutionContext(
        user_id=user_id,
        user_role="admin",
        farm_id=farm_id,
        session_id=session_id,
        permissions=["read:sensors", "write:actuators", "read:knowledge", "write:vietgap"]
    )
    
    print("\n--- Sending Chat Query to FarmAgent via Azure GPT-5 ---")
    query = "Độ ẩm đất hiện tại của khu vực zone_1 đang là bao nhiêu?"
    
    response_chunks = []
    tool_events = []
    
    async for item in agent.chat(
        user_message=query,
        session_id=session_id,
        user_id=user_id,
        farm_id=farm_id,
        tool_context=ctx
    ):
        if isinstance(item, str):
            response_chunks.append(item)
            print(item, end="", flush=True)
        elif isinstance(item, dict):
            tool_events.append(item)
            print(f"\n[Tool Event]: {item}\n")
            
    full_resp = "".join(response_chunks)
    print("\n\n--- Chat Completed ---")
    print("Full Response Length:", len(full_resp))

if __name__ == "__main__":
    asyncio.run(test_live_agent())
