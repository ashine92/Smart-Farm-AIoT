import asyncio
import sys
from pathlib import Path

# Enforce UTF-8 stdout for Windows console
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Ensure backend directory is in sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.database import get_session_context
from app.mcp.tools import register_all_tools
from app.mcp.core.tool_registry import tool_registry
from app.services.mcp_tool_service import McpToolService
from app.models.mcp_tool import McpTool
from sqlalchemy import select

async def sync_all():
    print("=" * 60)
    print("🔄 BẮT ĐẦU ĐỒNG BỘ CÔNG CỤ MCP VÀO CƠ SỞ DỮ LIỆU...")
    print("=" * 60)
    
    # 1. Đăng ký toàn bộ công cụ vào bộ nhớ
    register_all_tools()
    tools = tool_registry.list_tools()
    print(f"[+] Tìm thấy {len(tools)} công cụ trong mã nguồn.")
    
    # 2. Đồng bộ vào PostgreSQL
    async with get_session_context() as db:
        service = McpToolService(db)
        tools_data = [
            {
                "name": t.name,
                "description": t.description,
                "inputSchema": t.inputSchema.model_dump(),
            }
            for t in tools
        ]
        await service.sync_tools(tools_data)
        
        # Đảm bảo tất cả tools đều được set enabled=True
        for t in tools:
            stmt = select(McpTool).where(McpTool.name == t.name)
            record = (await db.execute(stmt)).scalar_one_or_none()
            if record and not record.enabled:
                record.enabled = True
                
        await db.commit()
        
        # Kiểm tra lại số lượng bản ghi trong database
        stmt_count = select(McpTool)
        result = await db.execute(stmt_count)
        db_records = result.scalars().all()
        
        print("\n" + "=" * 60)
        print(f"✅ ĐỒNG BỘ THÀNH CÔNG! Bảng mcp_tools hiện có {len(db_records)} công cụ:")
        print("=" * 60)
        for r in db_records:
            status = "Hoạt động (Enabled)" if r.enabled else "Đang tắt"
            print(f"  • {r.name:30} | {status} | {r.description[:50]}...")

if __name__ == "__main__":
    asyncio.run(sync_all())
