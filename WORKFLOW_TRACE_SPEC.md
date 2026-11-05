# ĐẶC TẢ DỮ LIỆU & GIAO DIỆN TRUY VẾT LUỒNG THỰC THI (WORKFLOW TRACE SPECIFICATION)
## Smart Farm AIoT System — Data Contract, Provenance Tracking & Safe Observability

---

## 1. MỤC TIÊU THIẾT KẾ (DESIGN OBJECTIVES)

Khối **Workflow Trace** cung cấp khả năng quan sát (Observability) và giải trình minh bạch cho mỗi phản hồi của Farm AI Agent:
1. **Minh bạch hóa quá trình ra quyết định:** Người dùng và kỹ sư quản trị nhìn thấy rõ AI đã trải qua những bước nào, đã gọi công cụ MCP nào, tốn bao nhiêu thời gian và lấy dữ liệu từ đâu.
2. **An toàn thông tin tuyệt đối (Zero Information Leak):** Tuyệt đối không để lộ System Prompts, Private Chain-of-Thought hay thông tin cấu hình nhạy cảm của máy chủ ra giao diện người dùng.
3. **Chuẩn hóa hợp đồng dữ liệu (Standard Data Contract):** Cung cấp cấu trúc JSON chuẩn mực giữa backend và frontend, hỗ trợ biểu đồ Waterfall/Gantt và danh sách tiến trình trực quan.

---

## 2. HỢP ĐỒNG DỮ LIỆU TRUY VẾT (DATA CONTRACT SCHEMA)

Khối trace được backend phát ra ở cuối luồng SSE dạng thẻ:
```
[AGENT_TRACE][
  {
    "tool": "canonical.tool_name",
    "tool_name": "canonical.tool_name",
    "args": { ... },
    "duration": 0.12,
    "duration_ms": 120,
    "status": "PASS",
    "data_source": "ThingsBoard Telemetry Engine",
    "result_preview": "...",
    "error": null
  }
][/AGENT_TRACE]
```

### 2.1. Chi tiết các trường dữ liệu

| Tên Trường | Kiểu Dữ Liệu | Bắt Buộc | Mô Tả & Quy Ước |
|---|---|---|---|
| `tool` / `tool_name` | `string` | **Có** | Định danh chuẩn của công cụ trong Tool Registry (ví dụ: `database.query_sensors`, `weather.get_current`, `device.control`). |
| `args` | `object` | **Có** | Bản sao tham số thực tế được truyền vào công cụ (đã được làm sạch các thông tin nhạy cảm). |
| `duration` | `float` | **Có** | Thời gian thực thi công cụ tính bằng giây (ví dụ: `0.045`). |
| `duration_ms` | `integer` | **Có** | Thời gian thực thi tính bằng mili-giây (ví dụ: `45`). |
| `status` | `string` | **Có** | Trạng thái thực thi của bước, nhận một trong các giá trị chuẩn: `PASS`, `RUNNING`, `FAIL`, `SKIPPED`, `BLOCKED`, `DECLINED`, `CANCELLED`, `PENDING`. |
| `data_source` | `string` | **Có** | Nguồn gốc dữ liệu (Provenance) cung cấp kết quả cho bước đó (xem mục 2.2). |
| `result_preview` | `string` | Không | Đoạn trích ngắn gọn tối đa 250 ký tự của kết quả trả về, dùng để kiểm tra nhanh. |
| `error` | `string` \| `null`| Không | Thông báo lỗi kỹ thuật nếu bước thực thi gặp sự cố (`FAIL`). |

### 2.2. Bảng định danh nguồn dữ liệu (Data Source Provenance Taxonomy)

| Phân Loại Công Cụ | Data Source Chuẩn |
|---|---|
| Cảm biến, chuỗi thời gian, độ ẩm đất | `ThingsBoard Telemetry Engine` |
| Bật/tắt máy bơm, van tưới | `ThingsBoard RPC Gateway` |
| Dự báo thời tiết, bốc thoát hơi nước | `Open-Meteo Weather API` |
| Sổ tay canh tác, tài liệu VietGAP, sâu bệnh | `Qdrant Vector Database (RAG)` |
| Đồng bộ trang, ghi chép ghi chú | `Notion Cloud Workspace MCP` |
| Tải tệp, xuất báo cáo đám mây | `Google Drive Cloud API` |
| Chẩn đoán hình ảnh bệnh dứa | `Edge Impulse ML Inference Model` |
| Tra cứu thị trường, tin tức giá cả | `DuckDuckGo Web Search Engine` |
| Nhật ký VietGAP mẫu C.1 - C.4 | `VietGAP Agronomic Compliance DB` |
| Cảnh báo sự cố ngập úng, khô hạn | `IoT Alarm Monitoring System` |
| Danh mục thiết bị, phân quyền | `PostgreSQL Device Registry` |

---

## 3. TRẠNG THÁI BƯỚC THỰC THI (STEP STATUS STATE MACHINE)

```
       ┌───────────┐
       │  PENDING  │
       └─────┬─────┘
             │ (Bắt đầu)
             ▼
       ┌───────────┐
       │  RUNNING  │
       └─────┬─────┘
             │
   ┌─────────┼──────────────┬──────────────┬─────────────┐
   │         │              │              │             │
(Thành công) (Lỗi kỹ thuật) (Bị chốt chặn) (Người dùng)  (Không cần thiết)
   │         │              │              │ từ chối     │
   ▼         ▼              ▼              ▼             ▼
┌──────┐  ┌──────┐    ┌───────────┐  ┌──────────┐  ┌─────────┐
│ PASS │  │ FAIL │    │  BLOCKED  │  │ DECLINED │  │ SKIPPED │
└──────┘  └──────┘    └───────────┘  └──────────┘  └─────────┘
```

1. **`PASS` (Màu xanh lá):** Công cụ đã thực thi thành công và trả về dữ liệu hợp lệ.
2. **`RUNNING` (Màu xanh dương nhấp nháy):** Đang trong tiến trình gọi API hoặc suy luận.
3. **`FAIL` (Màu đỏ):** Xảy ra lỗi ngoại lệ, timeout hoặc không kết nối được dịch vụ.
4. **`BLOCKED` (Màu hổ phách):** Bị chặn chủ động bởi chốt an toàn nông học (ví dụ: `IoTSafetyInterlock` phát hiện đất quá ẩm $\ge 38\%$).
5. **`DECLINED` (Màu tím):** Bị từ chối bởi người dùng thông qua hộp thoại phê duyệt Human-in-the-Loop.
6. **`SKIPPED` (Màu xám):** Bước bị bỏ qua do điều kiện trước đó không thỏa mãn hoặc không cần thiết.
7. **`CANCELLED` (Màu xám đậm):** Bị hủy ngang do người dùng bấm nút Dừng phản hồi (`handleStop`).

---

## 4. QUY TẮC HIỂN THỊ GIAO DIỆN (UI RENDERING RULES)

Giao diện `frontend/src/pages/Chat.jsx` hiển thị khối Workflow Trace theo các quy tắc:
1. **Collapsible Accordion:** Khối được đặt trong thẻ `<details>` có thể thu gọn/mở rộng ở chân mỗi phản hồi, mặc định đóng để không làm rối mắt người đọc câu trả lời.
2. **Waterfall Gantt Chart:** Sử dụng component `LatencyWaterfallChart` để trực quan hóa tỷ lệ phần trăm độ trễ giữa các bước gọi công cụ so với tổng thời gian phản hồi.
3. **Step-by-Step Execution List:** Hiển thị thẻ danh sách gồm:
   - Huy hiệu số thứ tự: `Bước 1`, `Bước 2`, ...
   - Tên công cụ chuẩn tắc (`tool_name`).
   - Huy hiệu trạng thái với màu tương ứng (`PASS`, `FAIL`, `BLOCKED`, `DECLINED`...).
   - Độ trễ thực tế tính bằng mili-giây (`duration_ms`).
   - Nguồn gốc dữ liệu (`data_source`).
   - Tóm tắt tham số đầu vào dạng code JSON nhỏ gọn.
   - Hộp cảnh báo màu đỏ hiển thị chi tiết lỗi nếu bước đó gặp sự cố.

---

## 5. NGUYÊN TẮC BẢO MẬT & QUYỀN RIÊNG TƯ (PRIVACY INVARIANTS)

1. **Không rò rỉ System Prompts:** Tuyệt đối không đưa các chỉ dẫn hệ thống (`System Instructions`), prompt kỹ thuật hoặc context ẩn vào nội dung phản hồi hay trace.
2. **Không rò rỉ Chain-of-Thought nội bộ:** Không xuất raw monologue suy nghĩ của mô hình LLM. Chỉ xuất kết quả hành động (`Action`) và bằng chứng thu thập được (`Observation`).
3. **Mặt nạ hóa dữ liệu nhạy cảm:** Bất kỳ tham số nào chứa `access_token`, `refresh_token`, `password`, `api_key` đều phải được loại bỏ trước khi đóng gói `trace_entry`.

