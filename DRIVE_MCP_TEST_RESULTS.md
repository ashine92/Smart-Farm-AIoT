# GOOGLE DRIVE MCP SERVER TEST RESULTS

**Test Scope:** Google Drive Official Hosted MCP Server (`https://drivemcp.googleapis.com/mcp/v1`)  
**MCP Client:** `GoogleDriveMcpClient` via Streamable HTTP (RFC 2026-07-28)  
**Execution Environment:** Docker Container `smartfarm-backend`  
**Date of Audit:** 2026-11-06  
**Auditor:** Principal AI Agent Engineer & MCP QA Specialist  

---

## 1. Danh mục & Phân loại Công cụ Google Drive MCP (Inventory)

Hệ thống Smart Farm tích hợp trọn bộ **8 công cụ chính thức** từ tài liệu Google Workspace Drive MCP:

| Stt | Tool ID / Name | Remote Name | Phân loại | Tác động ghi (Mutating) | Chốt an toàn (2-step confirmation) | Trạng thái kiểm thử |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| 1 | `gdrive-search-files` | `search_files` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 2 | `gdrive-read-file-content` | `read_file_content` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 3 | `gdrive-download-file-content` | `download_file_content` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 4 | `gdrive-get-file-metadata` | `get_file_metadata` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 5 | `gdrive-get-file-permissions` | `get_file_permissions` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 6 | `gdrive-list-recent-files` | `list_recent_files` | `READ_ONLY` | ❌ Không | ❌ Không | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 7 | `gdrive-create-file` | `create_file` | `WRITE` | ⚠️ Có | ✅ **Bắt buộc** | ⏸️ **BLOCKED** *(Credentials Expired)* |
| 8 | `gdrive-copy-file` | `copy_file` | `WRITE` | ⚠️ Có | ✅ **Bắt buộc** | ⏸️ **BLOCKED** *(Credentials Expired)* |

---

## 2. Ma trận Kiểm thử Thực tế (Execution Test Matrix)

### Test Case DRIVE-01: Probing Tầng Mạng & TLS Handshake
- **Mục tiêu:** Kiểm tra khả năng phân giải DNS và bắt tay TLS tới `https://drivemcp.googleapis.com/mcp/v1`.
- **Đầu vào:** HTTP GET request từ backend container.
- **Kết quả:** Trả về `HTTP 405 Method Not Allowed`.
- **Nhận định:** ✅ **PASS**. Máy chủ Google Drive MCP đang hoạt động, chấp nhận các phương thức POST theo đặc tả Streamable HTTP JSON-RPC của MCP.

### Test Case DRIVE-02: Xác thực với Token Hiện có trong Cơ sở Dữ liệu
- **Mục tiêu:** Kiểm tra quyền truy cập của kết nối `nguyenatm0902@gmail.com` trong bảng `user_google_connections`.
- **Thực thi:** Gọi `GoogleOAuthService.get_valid_token(user_id, service="drive")`.
- **Phản hồi:**
  ```text
  Google refresh token rejected: 400 - {
    "error": "invalid_grant",
    "error_description": "Token has been expired or revoked."
  }
  ```
- **Nhận định:** 🛑 **FAIL / BLOCKED**. Phiên OAuth của người dùng đã hết hạn hoặc bị thu hồi trên Google Account. Backend tự động cập nhật `drive_status = "EXPIRED"` và ghi nhận `last_error` minh bạch.

### Test Case DRIVE-03: Xử lý Lỗi Developer Preview (Negative Test - HTTP 403)
- **Mục tiêu:** Xác minh hệ thống phát hiện chính xác rào cản Developer Preview Program của Google Cloud.
- **Mã nguồn kiểm tra:** [`backend/app/mcp/client/google_drive_client.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/mcp/client/google_drive_client.py#L307-L330)
- **Kết quả kiểm thử tự động:** `test_google_drive_mcp_developer_preview_403_classification` trong [`tests/test_google_workspace.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/tests/test_google_workspace.py) trả về ✅ **PASS**.
- **Hành vi xử lý:** Phân loại đúng lỗi `PermissionError`, hiển thị đường dẫn đăng ký Early Access: `https://developers.google.com/workspace/preview` thay vì báo lỗi mạng chung chung.

### Test Case DRIVE-04: Chốt An toàn cho Thao tác Ghi Dữ liệu (Safety Confirmation Challenge)
- **Mục tiêu:** Đảm bảo các công cụ làm thay đổi dữ liệu (`create_file`, `copy_file`) không được tự ý thực thi.
- **Mã nguồn kiểm tra:** [`backend/app/mcp/core/tool_registry.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/mcp/core/tool_registry.py#L442-L455)
- **Kết quả:** Khi context thiếu cờ `is_confirmed = True`, hệ thống tạo `pending_action_id` và trả về thông báo:
  > *"Thao tác ghi Google Drive 'create_file' có thể tạo hoặc sửa đổi tài liệu. Bạn có chắc chắn muốn xác nhận thực thi không?"*
- **Đánh giá:** ✅ **PASS**.

### Test Case DRIVE-05: Lọc Dữ liệu Độc hại & Chống Tấn công Tiêm mã (Prompt Injection Neutralization)
- **Mục tiêu:** Kiểm tra cơ chế làm sạch nội dung file được đọc từ Google Drive trước khi chuyển cho LLM.
- **Mã nguồn kiểm tra:** [`backend/app/agents/handlers.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/agents/handlers.py#L1123-L1135)
- **Hành vi:**
  - Tự động bóc tách các thẻ `<script>`, `</script>`.
  - Vô hiệu hóa các khối mã tiêm chỉ thị hệ thống (````system` -> ````text`, ````prompt` -> ````text`).
  - Cắt ngắn văn bản vượt quá 3.000 ký tự để chống tràn ngữ cảnh (Denial of Wallet / Context Flooding).
- **Đánh giá:** ✅ **PASS**.

---

## 3. Tích hợp trong Tab Trợ lý AI (Agent Intent Routing & Responses)

Đã kiểm thử thực tế với 3 mẫu câu hỏi tự nhiên:

### Kịch bản 1: Tìm kiếm tài liệu
- **Câu hỏi:** *"Tìm tài liệu có tên quy trình tưới dứa MD2 trong Google Drive."*
- **Intent Router:** `Intent.GDRIVE_SEARCH` (Phân giải chính xác).
- **Thực thi Handler:** Nhận biết token hết hạn $\rightarrow$ Trả về phản hồi trung thực:
  > *"❌ Lỗi tìm kiếm Google Drive: Không thể kết nối Google Drive MCP: thiếu OAuth Access Token."*
- **Đánh giá:** ✅ **PASS** (Không tự bịa kết quả).

### Kịch bản 2: Đọc nội dung tài liệu theo File ID
- **Câu hỏi:** *"Đọc nội dung tài liệu file_doc_12345 trên Google Drive và tóm tắt."*
- **Intent Router:** `Intent.GDRIVE_READ_FILE` (Phân giải chính xác `file_id = 'file_doc_12345'`).
- **Thực thi Handler:** Nhận biết kết nối chưa sẵn sàng $\rightarrow$ Thông báo người dùng cấp quyền tại Quản lý MCP.
- **Đánh giá:** ✅ **PASS**.

### Kịch bản 3: Tra cứu tài liệu kết hợp từ khóa quy chuẩn
- **Câu hỏi:** *"Tài liệu nào liên quan đến VietGAP trên Google Drive?"*
- **Intent Router:** `Intent.GDRIVE_SEARCH` (Ưu tiên đúng nguồn Drive trước khi xét RAG nội bộ).
- **Đánh giá:** ✅ **PASS**.

---

## 4. Báo cáo Phạm vi Quyền hạn (OAuth Scopes Audit)

Dự án hiện yêu cầu các scope Google OAuth sau:
1. `https://www.googleapis.com/auth/drive.readonly`: Đọc danh sách file, metadata và xuất nội dung văn bản.
2. `https://www.googleapis.com/auth/drive.file`: Tạo mới hoặc sửa đổi các file do chính ứng dụng tạo ra.
3. `https://www.googleapis.com/auth/userinfo.email`: Nhận diện địa chỉ hòm thư kết nối.
4. `https://www.googleapis.com/auth/userinfo.profile`: Đọc ảnh đại diện và tên người dùng.
5. `openid`: Chuẩn xác thực OpenID Connect.
6. `https://www.googleapis.com/auth/gmail.send`: Gửi cảnh báo thời tiết và báo cáo khẩn cấp qua Gmail API.

**Trạng thái kích hoạt:** Tài khoản Google hiện tại cần được người dùng đăng nhập lại qua màn hình Quản lý MCP để cấp lại Refresh Token mới.

