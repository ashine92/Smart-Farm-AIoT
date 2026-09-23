import asyncio
import os
import httpx
from app.agents.farm_agent import FarmAgent

async def main():
    agent = FarmAgent()
    print("Testing FarmAgent with 'gpt-5' via Azure...")
    try:
        # chat() requires user_message, session_id, user_id, etc.
        # It's an async generator
        async for chunk in agent.chat(
            user_message="What is the capital of France?",
            session_id="test_session",
            user_id="test_user",
            farm_id="test_farm",
            selected_tools=None,
            selected_doc_ids=None
        ):
            print(chunk, end="")
    except Exception as e:
        print(f"\nCrash Traceback: {e}")
    print("\nDone.")

if __name__ == "__main__":
    asyncio.run(main())