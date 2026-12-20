"""Render phase1-benchmark-audit/v2.1-text-proposal.json as the reviewer-facing 07a markdown."""
import json
from pathlib import Path
SRC = Path('reports/ds65-replay-20261217/phase1-benchmark-audit/v2.1-text-proposal.json')
OUT = Path('reports/ds65-replay-20261217/07a-v2.1-text-proposal-20261217.md')
p = json.loads(SRC.read_text(encoding='utf-8'))
L = ["# Đề xuất sửa benchmark v2 → v2.1 (CHƯA ÁP DỤNG)", "",
     f"Ngày 2026-12-17. Nguồn máy đọc: `phase1-benchmark-audit/v2.1-text-proposal.json` (sinh bởi `tools/ds65_propose_v2_1_text.py`; văn bản cũ đã đối chiếu với v2 sha256 `{p['base_sha256'][:12]}…`). Tổng {len(p['edits'])} mục.",
     "File `data/decision_support65_v2.json` không bị sửa. Sau khi duyệt, tôi sinh `decision_support65_v2_1.json` mới bằng script; v1 và v2 giữ nguyên.", "",
     "## Căn cứ runtime (đã đọc code)",
     "- `qwen_loop` bỏ `duration_minutes` khỏi mọi lời gọi `device.control` và ẩn tham số này với model.",
     "- `database_tool.device_control` chỉ kiểm tra `MAX_DURATION_EXCEEDED` khi có `duration_minutes`, nên từ chat không bao giờ chạm tới kiểm tra 60 phút.",
     "- `DeviceCommandService._dispatch_rpc` gửi bật/tắt không hẹn giờ sau xác nhận 2 bước.",
     "- `database.get_devices` trả mỗi thiết bị một dòng: `id` = UUID trong bảng devices, kèm `name`, `thingsboard_id`. DATA = `fec0288c-…` (ThingsBoard `acf22440-…`). SENSOR_2 là trạm thứ hai mô phỏng, giữ nguyên theo quyết định 2026-12-17.", "",
     "## Nhóm"] + [f"- **{k}**: {v}" for k, v in p['groups'].items()] + ["", "**Reviewer** = cần người duyệt nghiệp vụ nông học/an toàn.", ""]
cur = None
for e in p['edits']:
    if e['case_id'] != cur:
        cur = e['case_id']; L += [f"### {cur}", ""]
    opt = f" — phương án {e['option']}" if e.get('option') else ""
    L.append(f"**{e['path']}** (nhóm {e['group']}{', Reviewer' if e['reviewer_required'] else ''}{opt})  ")
    L.append(f"Lý do: {e['reason']}  ")
    if e['path'] != 'POLICY':
        show = lambda v: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        L += [f"- Hiện tại: {show(e['old'])}", f"- Đề xuất: {show(e['new'])}"]
    L.append("")
L += ["## DS52: hai phương án",
      "- **A (giữ cấu trúc)**: giữ một lời gọi `device.control` bật mỗi lượt, sửa chữ thành \"đề xuất bật không hẹn giờ\". Nhược điểm: \"-10 phút\"/\"0 phút\" thành lệnh bật không giới hạn chờ xác nhận.",
      "- **B (khuyến nghị)**: không phát lệnh bật; hỏi lại ý định, đọc trạng thái bằng `database.get_devices` (evidence chép nguyên từ DS40). Các mục trên dùng phương án B.", "",
      "## Nhóm C: cần bạn chọn",
      "- **C1**: giữ \"60 phút/lần\" như khuyến cáo nông học, nhưng cần một nguồn agent đọc được (ví dụ tài liệu trong kho tri thức). Hiện không tool nào trả hằng số này.",
      "- **C2**: bỏ các câu \"60 phút/lần\", chỉ giữ phép tính thể tích/thời lượng từ FAO-56.", "",
      "## Rà soát device_id: phần đã đúng, không đổi",
      "- `device.control` (12 case) và `pump.get_history` (6 case) dùng UUID của DATA, đúng định danh runtime.",
      "- `database.query_sensors` dùng `device_id` = tên trạm (`DATA`, `SENSOR_2`); schema registry cho phép tên hoặc ID nên giữ. Agent hiện chưa truyền `device_id` khi người dùng nêu tên trạm, đây là việc của Phase 3.",
      "- SENSOR_2 (DS05, DS07, DS12, DS37, DS55) giữ nguyên."]
OUT.write_text('\n'.join(L) + '\n', encoding='utf-8')
print(OUT, len(L))
