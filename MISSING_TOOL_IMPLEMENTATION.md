# BÁO CÁO TRIỂN KHAI CÔNG CỤ NỘI BỘ (MISSING TOOL IMPLEMENTATION)

## 1. NGUYÊN TẮC THIẾT KẾ KIẾN TRÚC
Tất cả các công cụ MCP mới được bổ sung đều tuân thủ chặt chẽ mô hình kiến trúc phân tầng 4 lớp (Clean 4-Tier Architecture):

```
┌─────────────────────────────────────────────────────────────┐
│                    MCP Tool Handler                         │
│  - Input Schema Validation (JSON Schema)                    │
│  - Context Scope Extraction (User ID, Farm Scope, Role)     │
│  - Server-side RBAC Pre-check                               │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                      Service Layer                          │
│  - Business Invariants & Agricultural Rules                 │
│  - HITL Token Validation & Nonce Verification               │
│  - Audit Logging & Structured Exception Handling            │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│             Repository / External Adapter Layer             │
│  - Farm Tenant Isolation Filter (WHERE farm_id = ...)       │
│  - ThingsBoard REST/Telemetry Client                        │
│  - Open-Meteo Weather Gateway Adapter                       │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                  Database / Hardware Fleet                  │
│  - PostgreSQL 16 (ACID Transactions)                        │
│  - Qdrant Vector Engine (Cosine Distance)                   │
│  - Physical Actuators (Relay ESP32 / ThingsBoard RPC)       │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. CHI TIẾT CÁC CÔNG CỤ ĐÃ TRIỂN KHAI

### 2.1. Nhóm Quản Lý Trang Trại & Lô Thửa (`farm_tool.py`)
- **`farm.list`**:
  - **Mô tả**: Liệt kê danh sách trang trại mà tài khoản hiện tại được cấp quyền truy cập.
  - **Quyền yêu cầu**: `farm.view` (RBAC).
  - **Input Schema**: `limit` (int, default 50), `offset` (int, default 0).
  - **Xử lý phạm vi (Tenant Isolation)**:
    - `ADMIN`: Toàn quyền xem mọi trang trại trong cơ sở dữ liệu.
    - `FARM_MANAGER` / `FARMER`: Tự động áp dụng bộ lọc `Farm.id.in_(assigned_farm_ids)`. Tuyệt đối không cho phép xem dữ liệu ngoài phạm vi chỉ định.
- **`farm.get`**:
  - **Mô tả**: Truy xuất thông số chi tiết (tọa độ GPS, diện tích đất m², loại cây trồng chủ lực) của trang trại.
  - **Input Schema**: `farm_id` (string, optional - tự động lấy active farm từ ngữ cảnh người dùng).
- **`plot.list`**:
  - **Mô tả**: Liệt kê danh sách các lô/thửa canh tác (VD: Lô D1 - Dứa MD2, Lô D2 - Dứa Queen).
  - **Input Schema**: `farm_id` (string, optional).

### 2.2. Nhóm Quản Trị Người Dùng & An Toàn Hệ Thống (`user_tool.py`)
- **`user.list`**:
  - **Mô tả**: Tra cứu danh sách nhân sự, nông dân, quản lý trang trại theo vai trò và trạng thái hoạt động.
  - **Quyền yêu cầu**: `user.manage` hoặc vai trò `ADMIN`.
- **`user.get`**:
  - **Mô tả**: Xem thông tin định danh và phân quyền chi tiết của một tài khoản.
- **`user.deactivate` (Thao tác rủi ro cao - Cấp L3)**:
  - **Mô tả**: Khóa mềm (Soft-deactivate) tài khoản người dùng vi phạm quy chuẩn hoặc nghỉ việc.
  - **Quyền yêu cầu**: `user.manage` hoặc vai trò `ADMIN`.
  - **Cơ chế an toàn tối thượng (Safety Invariants)**:
    1. **Bảo vệ tự hủy**: Quản trị viên không thể tự khóa tài khoản của chính mình (`caller_id == target_id` $\rightarrow$ REJECT).
    2. **Bảo vệ Administrator cuối cùng**: Kiểm tra số lượng Admin đang kích hoạt; từ chối thực hiện nếu chỉ còn duy nhất 1 Admin trong toàn hệ thống.
    3. **Bắt buộc Human-in-the-Loop**: Tool được cấu hình `requires_confirmation=True`, `risk_level="L3"`, `side_effect=True`. Agent không thể tự ý kích hoạt mà phải tạo yêu cầu phê duyệt gửi đến giao diện người dùng.

### 2.3. Nhóm Truy Vết Tri Thức & RAG Provenance (`document_tool.py`)
- **`document.get`**:
  - **Mô tả**: Truy xuất metadata tài liệu trong Knowledge Base (tiêu đề, nguồn dữ liệu, tổng số chunks, trạng thái hiệu lực).
  - **Quyền yêu cầu**: `kb.view`.
- **`document.get_chunks`**:
  - **Mô tả**: Cho phép AI Agent và Người dùng đối soát từng phân đoạn văn bản thực tế trong cơ sở dữ liệu để phục vụ kiểm chứng trích dẫn (RAG Citation Verification).
  - **Trả về**: `chunk_index`, `heading`, `section_path`, `qdrant_point_id`, `text_preview`.

### 2.4. Nhóm Thiết Bị & Lịch Sử Vận Hành Bơm (`database_tool.py`)
- **`device.get_detail`**:
  - **Mô tả**: Xem chi tiết cấu hình phần cứng, phiên bản firmware, địa chỉ IP và trạng thái kết nối MQTT/ThingsBoard của một thiết bị cụ thể.
  - **Quyền yêu cầu**: `device.view`.
- **`pump.get_history`**:
  - **Mô tả**: Truy xuất lịch sử các lần kích hoạt máy bơm nước tưới (thời điểm bắt đầu, thời điểm kết thúc, thời lượng chạy phút, tổng lưu lượng nước m³, tác nhân kích hoạt: tự động theo mô hình FAO-56 hay thủ công bởi công nhân).
  - **Quyền yêu cầu**: `device.view`.

### 2.5. Nhóm Quản Lý Thông Báo & Cảnh Báo Ngưỡng (`notification_tool.py`)
- **`notification.list`**:
  - **Mô tả**: Truy xuất danh sách thông báo và cảnh báo sự cố gửi cho tài khoản hiện tại với bộ lọc chưa đọc (`unread_only`).
  - **Quyền yêu cầu**: `alarm.view`.
- **`notification.mark_read`**:
  - **Mô tả**: Cập nhật trạng thái đã đọc cho thông báo xác định.

---

## 3. KIỂM THỬ XÁC MINH TRIỂN KHAI (VERIFICATION & TESTS)
- **Tất cả các công cụ đã được đăng ký vào Tool Registry** qua `register_all_tools()`.
- **Tất cả các từ khóa và ngữ nghĩa tiếng Việt** đã được bổ sung vào `AGRONOMIC_TOOL_SYNONYMS` trong `search_service.py` để công cụ tìm kiếm BM25 tự động định tuyến chính xác.
- **Kết quả kiểm thử tự động**:
  - `tests/test_agent_orchestration_approval.py`: **9/9 PASSED**.
  - `tests/test_agent_capabilities_e2e.py`: **11/11 PASSED**.
  - **Tổng cộng**: **20/20 PASSED (100%)**.

