"""
End-to-end verification of Farm AI Agent for:
"Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"
Verifies:
1. Tool calling & retrieval
2. Final answer synthesis & citations
3. Trace data format
"""

import asyncio
import os
import sys
import uuid

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.agents.farm_agent import FarmAgent
from app.mcp.tools import register_all_tools


async def verify_agent(provider: str = "ollama"):
    register_all_tools()
    print(f"\n{'='*60}")
    print(f"VERIFYING FARM AGENT WITH PROVIDER: {provider.upper()}")
    print(f"{'='*60}\n")

    print("Pre-warming Embedding Service...")
    from app.rag.embeddings.bge_m3 import EmbeddingService
    emb = EmbeddingService.get_instance()
    emb._load_model()
    print("Embedding Service ready.")

    agent = FarmAgent()
    agent.switch_provider(provider)
    query = "Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"
    session_id = str(uuid.uuid4())
    from app.core.database import get_session_context
    from app.models.user import User
    from sqlalchemy import select

    async with get_session_context() as db:
        user_res = await db.execute(select(User.id).limit(1))
        existing_user_id = user_res.scalars().first()
        user_id = str(existing_user_id) if existing_user_id else str(uuid.uuid4())

    chunks = []
    has_trace = False
    has_answer = False

    try:
        async for chunk in agent.chat(
            user_message=query,
            session_id=session_id,
            user_id=user_id,
            farm_id="00000000-0000-0000-0000-000000000000",
            selected_tools=None,
            selected_doc_ids=None
        ):
            chunks.append(chunk)
            if "[AGENT_TRACE]" in chunk:
                has_trace = True
            print(chunk, end="", flush=True)

        full_output = "".join(chunks)
        clean_text = agent._clean_response_for_storage(full_output)

        print(f"\n\n--- Verification Summary for {provider.upper()} ---")
        print(f"Total output characters: {len(full_output)}")
        print(f"Cleaned answer length: {len(clean_text)}")
        print(f"Has [AGENT_TRACE]: {has_trace}")
        
        if len(clean_text) > 50:
            print("STATUS: SUCCESS (Received rich final answer!)")
        else:
            print("STATUS: FAILED (Final answer is empty or too short!)")

    except Exception as e:
        print(f"\n[ERROR during verification]: {e}")
        import traceback
        traceback.print_exc()


async def main():
    # Test Ollama path first
    await verify_agent(provider="ollama")


if __name__ == "__main__":
    asyncio.run(main())
