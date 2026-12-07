"""
Sync MCP Tools into PostgreSQL mcp_tools table.
Performs hard cleanup: unlinks historical tool_executions references (sets tool_id=NULL)
and completely DELETES obsolete/deprecated tools from mcp_tools.
"""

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
from app.models.mcp_tool import McpTool
from sqlalchemy import select, text

OBSOLETE_INTERNAL_TOOLS = [
    "filesystem.read_file",
    "filesystem.write_report",
    "filesystem.list_reports",
    "system.request_tool_creation",
    "user.deactivate",
    "farm_location_get",
    "document.get_chunks",
    "qr.generate",
    "vision.detect_disease",
    "forecast.predict_environment",
    "forecast.predict_yield",
    "plot.list",
]


async def sync_all():
    print("=" * 65)
    print("🔄 BẮT ĐẦU ĐỒNG BỘ VÀ XÓA SẠCH CÔNG CỤ MCP CŨ KHỎI DATABASE...")
    print("=" * 65)

    # 1. Đăng ký toàn bộ công cụ vào bộ nhớ
    register_all_tools()
    tools = tool_registry.list_tools()
    active_tool_names = set(t.name for t in tools)
    print(f"[+] Tìm thấy {len(tools)} công cụ hoạt động trong registry.")

    # 2. Đồng bộ vào PostgreSQL
    async with get_session_context() as db:
        # Bước 1: Gỡ liên kết khóa ngoại trong tool_executions (đặt tool_id = NULL, bảo lưu tool_name)
        unlink_query = text("""
            UPDATE tool_executions 
            SET tool_id = NULL 
            WHERE tool_id IN (
                SELECT id FROM mcp_tools WHERE name = ANY(:names)
            )
        """)
        unlink_res = await db.execute(unlink_query, {"names": OBSOLETE_INTERNAL_TOOLS})
        if unlink_res.rowcount > 0:
            print(f"[*] Đã gỡ liên kết khóa ngoại cho {unlink_res.rowcount} bản ghi lịch sử trong tool_executions.")

        # Bước 2: XÓA CỨNG (Hard Delete) toàn bộ công cụ lỗi thời khỏi mcp_tools
        delete_query = text("""
            DELETE FROM mcp_tools 
            WHERE name = ANY(:names)
        """)
        del_res = await db.execute(delete_query, {"names": OBSOLETE_INTERNAL_TOOLS})
        if del_res.rowcount > 0:
            print(f"[-] Đã XÓA SẠCH {del_res.rowcount} công cụ lỗi thời khỏi bảng mcp_tools.")

        # Bước 3: Thêm mới hoặc cập nhật 30 công cụ hoạt động
        for t in tools:
            schema = t.inputSchema.model_dump() if hasattr(t.inputSchema, "model_dump") else t.inputSchema
            stmt = select(McpTool).where(McpTool.name == t.name)
            record = (await db.execute(stmt)).scalar_one_or_none()
            if record:
                record.description = t.description
                record.input_schema = schema
            else:
                db.add(
                    McpTool(
                        name=t.name,
                        description=t.description,
                        input_schema=schema,
                        enabled=True,
                    )
                )

        await db.commit()

        # Kiểm tra lại số lượng bản ghi nội bộ trong DB
        stmt_active = select(McpTool).where(McpTool.source_type == "INTERNAL")
        res_active = (await db.execute(stmt_active)).scalars().all()

        print("\n" + "=" * 65)
        print(f"✅ ĐÃ DỌN DẸP SẠCH SẼ! Bảng mcp_tools hiện chỉ còn {len(res_active)} công cụ nội bộ:")
        print("=" * 65)
        for idx, r in enumerate(sorted(res_active, key=lambda x: x.name), 1):
            print(f"  {idx:2d}. {r.name:32} | {r.description[:55]}...")


if __name__ == "__main__":
    asyncio.run(sync_all())
