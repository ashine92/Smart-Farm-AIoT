import asyncio
import sys
import os

# Add backend directory to path
sys.path.insert(0, os.path.abspath('.'))

from app.agents.farm_agent import FarmAgent

async def main():
    agent = FarmAgent()
    print("Agent created.")
    try:
        async for chunk in agent.chat(
            user_message="Hello, test gpt-5.",
            session_id="test_session",
            user_id="test_user",
            farm_id="test_farm"
        ):
            print(chunk, end="", flush=True)
    except Exception as e:
        print(f"\nError: {e}")

if __name__ == "__main__":
    asyncio.run(main())