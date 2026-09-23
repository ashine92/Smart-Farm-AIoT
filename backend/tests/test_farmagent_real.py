import asyncio
import os
import sys

# Add backend directory to sys.path to avoid circular imports
sys.path.insert(0, os.path.abspath('d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend'))

from app.agents.farm_agent import FarmAgent

async def main():
    agent = FarmAgent()
    print("Testing FarmAgent with 'gpt-5' via Azure...")
    try:
        async for chunk in agent.chat(
            user_message="What is the capital of France?",
            session_id="test_session",
            user_id="test_user",
            farm_id="test_farm",
            selected_tools=None,
            selected_doc_ids=None
        ):
            print(chunk, end="", flush=True)
    except Exception as e:
        print(f"\nCrash Traceback: {e}")
    print("\nDone.")

if __name__ == "__main__":
    asyncio.run(main())