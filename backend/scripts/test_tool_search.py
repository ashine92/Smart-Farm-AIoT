import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, "backend")

from app.mcp.tools import register_all_tools
from app.mcp.core.tool_registry import tool_registry
from app.mcp.search import tool_search_service, tool_shortlist_builder, ToolSearchMode

register_all_tools()
all_tools = tool_registry.list_tools()
print(f"Total tools registered: {len(all_tools)}")

queries = [
    "Cho tôi biết độ ẩm đất hiện tại của khu vực zone_1",
    "Tôi muốn ghi nhật ký bón phân NPK sáng nay cho dứa MD2",
    "Cây dứa bị thối nõn Phytophthora thì điều trị theo VietGAP như thế nào?",
    "Đất đang khô, hãy phân tích nhu cầu nước tưới và bật máy bơm nếu cần",
    "Dự báo thời tiết ngày mai có mưa lớn không?",
]

from app.mcp.core.context import ToolExecutionContext
import uuid

test_ctx = ToolExecutionContext(
    user_id=uuid.uuid4(),
    user_role="admin",
    permissions={"telemetry.view", "device.control", "vietgap.create", "vietgap.view", "kb.view", "weather.view"}
)

for q in queries:
    matched, meta = tool_shortlist_builder.get_shortlist(q, context=test_ctx, mode=ToolSearchMode.PRE_ROUTED, top_k=3)
    print(f"\n[Query]: {q}")
    print(f"  Found {len(matched)} tools in {meta['search_latency_ms']}ms (Token savings: {meta['token_savings_pct']}%)")
    for t in matched:
        print(f"    - {t.name} (score={meta['top_scores'].get(t.name)})")
