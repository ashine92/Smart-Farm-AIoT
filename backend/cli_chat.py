import asyncio
import uuid
import sys
import os

# Thêm đường dẫn để có thể import app
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.agents.farm_agent import FarmAgent
from app.mcp.tools import register_all_tools
from app.core.database import get_session_context
from app.models.user import User
from sqlalchemy import select

async def main():
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')

    print("=" * 60)
    print("🤖 FARM AI AGENT (QWEN 1.5B) - CLI TESTER")
    print("=" * 60)
    print("Khởi tạo Agent & Nạp MCP Tools...")
    
    register_all_tools()
    agent = FarmAgent()
    # Force Ollama provider
    agent.active_provider = "ollama"
    
    session_id = str(uuid.uuid4())
    
    # Lấy user hợp lệ trong database
    async with get_session_context() as db:
        res = await db.execute(select(User).limit(1))
        user = res.scalars().first()
        user_id = str(user.id) if user else str(uuid.uuid4())
        farm_id = str(user.farm_id) if user and user.farm_id else "00000000-0000-0000-0000-000000000000"
    
    print(f"\n[+] Đã sẵn sàng! (User: {user.username if user else 'Guest'}, Farm ID: {farm_id})")
    print(f"[+] Session ID: {session_id} (Gõ 'exit' hoặc 'quit' để thoát)\n")
    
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
