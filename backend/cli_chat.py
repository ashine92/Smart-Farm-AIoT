import asyncio
import uuid
import sys
import os

# Thêm đường dẫn để có thể import app
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.agents.farm_agent import FarmAgent
from app.core.database import SessionLocal
from app.repositories.chat_history_repository import ChatHistoryRepository

async def main():
    print("=" * 60)
    print("🤖 FARM AI AGENT (QWEN 1.5B) - CLI TESTER")
    print("=" * 60)
    print("Khởi tạo Agent...")
    
    agent = FarmAgent()
    # Force Ollama provider
    agent.active_provider = "ollama"
    
    session_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    farm_id = str(uuid.uuid4())
    
    print(f"\n[+] Đã sẵn sàng! (Gõ 'exit' hoặc 'quit' để thoát)")
    print(f"[+] Session ID: {session_id}\n")
    
    while True:
        try:
            user_msg = input("\n👤 Bạn: ")
            if user_msg.lower() in ('exit', 'quit'):
                break
            if not user_msg.strip():
                continue
                
            print(f"🤖 Agent: ", end="", flush=True)
            
            async for chunk in agent.chat(
                user_message=user_msg,
                session_id=session_id,
                user_id=user_id,
                farm_id=farm_id,
                selected_doc_ids=None,
                selected_tools=None
            ):
                print(chunk, end="", flush=True)
                
            print()
            
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"\n❌ Lỗi: {e}")

if __name__ == "__main__":
    asyncio.run(main())
