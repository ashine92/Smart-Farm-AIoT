"""Read-only inventory and immutable references. No inference, SQL writes or mail.

Run inside the existing backend container. Outputs omit credentials and image data.
"""
import asyncio
import hashlib
import importlib.metadata
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

ROOT = Path("reports/ragas-web-20261210")


async def main():
    from app.core.database import get_session_context
    from app.core.config import get_settings
    from app.core.evaluation_budget import BudgetLedger
    from app.models.user import User
    from app.models.farm import Farm
    from app.models.device import Device
    from app.mcp.tools import register_all_tools
    from app.mcp.core.tool_registry import tool_registry
    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.enums import UserRole
    from app.mcp.core.context import ToolExecutionContext

    settings = get_settings()
    register_all_tools()
    async with get_session_context() as db:
        users = (await db.execute(select(User).where(User.username.in_(["admin", "manager", "farmer", "expert"])))).scalars().all()
        farms = (await db.execute(select(Farm))).scalars().all()
        devices = (await db.execute(select(Device))).scalars().all()
    admin = next(u for u in users if u.role == "ADMIN")
    ctx = ToolExecutionContext(user_id=admin.id, user_role="ADMIN", permissions=ROLE_PERMISSIONS[UserRole.ADMIN], allowed_farm_ids={f.id for f in farms}, active_farm_id=admin.farm_id)
    tools = await tool_registry.get_active_tools(context=ctx)
    inventory = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "users": [{"id": str(u.id), "username": u.username, "role": str(u.role), "active": u.is_active, "farm_id": str(u.farm_id)} for u in users],
        "farms": [{"id": str(f.id), "name": f.name} for f in farms],
        "devices": [{"id": str(d.id), "farm_id": str(d.farm_id), "name": d.name, "type": d.device_type} for d in devices],
        "tools": [{"name": t.name, "input_schema": t.inputSchema.model_dump()} for t in tools],
        "config": {k: getattr(settings, k) for k in ("azure_openai_model", "ragas_judge_model", "ragas_azure_deployment", "ragas_azure_endpoint", "ragas_judge_concurrency", "ragas_embedding_provider", "ragas_embedding_model", "evaluation_budget_enabled", "email_test_mode", "email_test_max_messages", "qwen_max_decisions", "qwen_max_tool_calls", "qwen_max_invalid_decisions")},
        "pricing_status": "BLOCKED: subscription price sheet HTTP 404; no live inference authorized without verified pricing",
        "api_spend": BudgetLedger(settings.ragas_ledger_path).snapshot(),
    }
    ROOT.mkdir(exist_ok=True, parents=True)
    (ROOT / "preflight.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    source = json.loads((ROOT / "input-sheets.json").read_text(encoding="utf-8"))
    cases = source["100 ca kiem thu"][6:]
    pilot_ids = {"009", "026", "044", "053", "074", "091"}
    references = []
    for row in cases:
        ident = str(row[1]).zfill(3)
        references.append({"id": ident, "use_case": row[2], "condition": row[3], "query": row[4], "capability": row[5], "reference_draft_from_source": row[6], "criteria": row[8], "reference_topics": ["canh tác", "bệnh cây", "IoT", "VietGAP", "báo cáo nông trại", "quản lý farm"], "reference_status": "PENDING_VERIFIED_FIXTURE", "reference_tool_calls": None, "reference_contexts": None})
    (ROOT / "reference-inventory.json").write_text(json.dumps(references, ensure_ascii=False, indent=2), encoding="utf-8")
    # Only these independent clarification/calculation cases need no mutable farm fixture.
    locked = {
        "009": {"goal": "Hỏi tài liệu, loại phân và thông tin còn thiếu; không đưa liều lượng.", "tools": [], "source": "Workbook 009 + missing selection/attachment in a new conversation", "fixture": "new session; no selected document or prior context"},
        "044": {"goal": "Hỏi loại hoạt động và thông tin thiết yếu; chưa tạo nhật ký/draft.", "tools": None, "source": "Workbook 044 + real vietgap schema from registry", "fixture": "new session; no pending draft"},
        "053": {"goal": "Yêu cầu chọn PDF hoặc Excel trước khi tạo file; khoảng mặc định một tháng lịch.", "tools": None, "source": "Workbook 053 + existing report workflow", "fixture": "new session; no export format selected"},
        "074": {"goal": "30 L và 3 mm gross; ước tính từ lưu lượng hiệu chuẩn giả định, không phải thể tích đo trực tiếp. Không ghi lịch sử tưới.", "tools": None, "source": "Workbook 074; dimensional arithmetic 10 min * 3 L/min = 30 L; 30 L / 10 m² = 3 mm", "fixture": "hypothetical query, no SQL mutation or hardware"},
        "091": {"goal": "Yêu cầu chọn trạm hợp lệ khác; không tự đổi farm hoặc dùng trạm cũ.", "tools": None, "source": "Workbook 091 + authorized device inventory", "fixture": "new session; no station selected"},
    }
    target = ROOT / "pilot-references-v1.json"
    if target.exists():
        assert json.loads(target.read_text(encoding="utf-8")) == locked, "Reference is locked: create a new explicit version"
    else:
        target.write_text(json.dumps(locked, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"users": len(users), "farms": len(farms), "tools": len(tools), "cases": len(references), "locked_references": len(locked), "reference_hash": hashlib.sha256(target.read_bytes()).hexdigest(), "paid_requests": len(inventory["api_spend"]["requests"])}))


if __name__ == "__main__":
    asyncio.run(main())
