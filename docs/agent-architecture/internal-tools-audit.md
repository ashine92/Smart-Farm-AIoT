# Báo Cáo Kiểm Kê & Đề Xuất Dọn Dẹp Công Cụ (Internal Tools Inventory & Cleanup Proposal)

---

## 1. Bảng Kiểm Kê Toàn Bộ Công Cụ Trong Hệ Thống (Inventory)

| Tên Đăng Ký (Tool Name) | Loại (Type) | Nguồn Thực Thi (Source) | Tác Động (Side Effects) | Cấp Rủi Ro | Phê Duyệt (HITL) | Tình Trạng & Đề Xuất | Lý Do / Minh Chứng |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`knowledge.search`** | Internal / MCP | `app.mcp.tools.rag_tool` | Read-only | L0 | Không | **KEEP / MERGE** | Trụ cột RAG. Thiết lập alias `kb.search` để tương thích chuẩn S01. |
| **`table.query`** | Internal / MCP | `app.mcp.tools.table_tool` | Read-only | L0 | Không | **KEEP** | Động cơ Table QA tất định vừa hoàn thiện, phục vụ S01 & S03. |
| **`web.search`** | Built-in MCP | `app.mcp.tools.web_search` | External Read | L0 | Không | **KEEP** | Fallback khi RAG thiếu tài liệu trong S01 & S04. |
| **`database.query_sensors`**| Internal / MCP | `app.mcp.tools.database_tool`| Read-only | L0 | Không | **KEEP** | Thu thập telemetry ThingsBoard, dùng chung cho S02 và S03. |
| **`database.get_devices`** | Internal / MCP | `app.mcp.tools.database_tool`| Read-only | L0 | Không | **KEEP** | Đọc danh sách thiết bị phục vụ S02 & S06. |
| **`database.get_alarms`** | Internal / MCP | `app.mcp.tools.database_tool`| Read-only | L0 | Không | **KEEP** | Lấy cảnh báo phục vụ S02 & S05. |
| **`weather.get_current`** | Internal / MCP | `app.mcp.tools.weather_tool` | External Read | L0 | Không | **KEEP** | Lấy vi khí hậu thực địa, dùng chung cho S02 và S03. |
| **`weather.get_forecast`**| Internal / MCP | `app.mcp.tools.weather_tool` | External Read | L0 | Không | **KEEP** | Lấy dự báo 1–7 ngày cho S02, S03 và S06 (khóa mưa). |
| **`irrigation.analyze_need`**| Internal / MCP| `app.mcp.tools.irrigation_tool`| Read-only (Math)| L0 | Không | **KEEP** | Tính toán cân bằng nước FAO-56 Penman-Monteith cho S03. |
| **`classify_pineapple_disease`**| Internal / MCP| `app.mcp.tools.vision_tool`| Read-only (AI) | L0 | Không | **KEEP** | Mô hình Edge Impulse phân loại bệnh dứa MD2 cho S04. |
| **`vision.detect_disease`** | Internal / MCP | `app.mcp.tools.vision_tool`| Read-only (AI) | L0 | Không | **MERGE / ALIAS** | Trùng lặp chức năng với `classify_pineapple_disease`. Gộp thành alias. |
| **`forecast.predict_yield`**| Internal / MCP| `app.mcp.tools.forecast_tool`| Read-only (AI) | L0 | Không | **KEEP** | Dự báo năng suất thu hoạch cho S03/S05. |
| **`forecast.predict_environment`**| Internal/MCP| `app.mcp.tools.forecast_tool`| Read-only (AI)| L0 | Không | **KEEP** | Dự báo vi khí hậu nhà màng cho S02/S03. |
| **`qr.generate`** | Internal / MCP | `app.mcp.tools.qr_tool` | Read-only | L0 | Không | **KEEP** | Sinh mã QR truy xuất cho S05. |
| **`filesystem.write_report`**| Internal / MCP| `app.mcp.tools.filesystem_tool`| File Write | L1 | Conditional | **REFACTOR** | Chuẩn hóa alias thành `report.write` phục vụ S05. |
| **`filesystem.read_file`** | Internal / MCP | `app.mcp.tools.filesystem_tool`| Read-only | L0 | Không | **KEEP** | Đọc artifact báo cáo đã lưu. |
| **`filesystem.list_reports`**| Internal / MCP| `app.mcp.tools.filesystem_tool`| Read-only | L0 | Không | **KEEP** | Liệt kê danh mục báo cáo. |
| **`notification.send`** | Internal / MCP | `app.mcp.tools.notification_tool`| Webhook/Email | L1 | Conditional | **KEEP / REFACTOR** | Gửi thông báo theo rule; gửi ngoài scope cần duyệt. |
| **`device.control`** | Internal / MCP | `app.mcp.tools.database_tool`| **Physical RPC**| **L2** | **BẮT BUỘC** | **REFACTOR** | Thao tác phần cứng vật lý. Áp dụng chuẩn bí danh `iot.pump_start` / `iot.pump_stop`. |
| **`system.request_tool_creation`**| Built-in MCP| `app.mcp.tools.system_tool` | Metadata | L1 | Conditional | **KEEP** | Cơ chế đề xuất tool động. |

---

## 2. Kế Hoạch Chuẩn Hóa & Hợp Nhất (Canonical Aliasing)

Để đảm bảo vừa đáp ứng đặc tả 6 Skills mới, vừa duy trì **tính tương thích ngược 100% (Zero Breaking Change)** với giao diện và các bài kiểm thử cũ:
1. **`knowledge.search` $\leftrightarrow$ `kb.search`:** Trỏ về cùng một handler RAG.
2. **`device.control` $\leftrightarrow$ `iot.pump_start` / `iot.pump_stop`:** Trỏ về cùng một handler an toàn có khóa liên động và HITL.
3. **`filesystem.write_report` $\leftrightarrow$ `report.write`:** Trỏ về cùng một pipeline tạo báo cáo chuẩn.
4. **`classify_pineapple_disease` $\leftrightarrow$ `vision.detect_disease`:** Trỏ về cùng Edge Impulse AI vision engine.

> [!NOTE]
> Theo Principle C, **KHÔNG CÓ TOOL NÀO BỊ XÓA BỎ ĐỘT NGỘT**. Các tool được giữ nguyên đăng ký thực tế và được gắn thêm Canonical Aliases qua Shared Tool Registry để các Skill tham chiếu thống nhất.
