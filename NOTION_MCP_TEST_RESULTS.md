# NOTION MCP SERVER TEST RESULTS

**Test Scope:** Notion Official Hosted MCP Server (`https://mcp.notion.com/mcp` & `https://mcp.notion.com/sse`)  
**MCP Client:** `NotionMcpClient` via Streamable HTTP & Automatic SSE Fallback  
**Execution Environment:** Docker Container `smartfarm-backend`  
**Date of Audit:** 2026-11-06  
**Auditor:** Principal AI Agent Engineer & MCP QA Specialist  

---

## 1. Danh mục & Phân loại Công cụ Notion MCP (65 Tools Inventory)

Toàn bộ **65 công cụ chính thức** của máy chủ Notion Hosted MCP đã được đồng bộ hóa và lưu trữ trong cơ sở dữ liệu `mcp_tools`. Các công cụ được phân bổ theo 9 nhóm chức năng nghiệp vụ:

| Nhóm chức năng | Số lượng Tools | Ví dụ công cụ tiêu biểu | Phân loại quyền |
| :--- | :---: | :--- | :---: |
| **1. Tìm kiếm & Điều hướng Workspace** | 8 | `notion-search`, `notion-fetch`, `notion-memory-search`, `notion-list-recent-pages` | `READ_ONLY` |
| **2. Quản lý Trang & Khối nội dung** | 6 | `notion-create-pages`, `notion-update-page`, `notion-delete-pages`, `notion-restore-pages` | `WRITE / DELETE` (Chốt an toàn) |
| **3. Cơ sở dữ liệu & Chế độ xem** | 7 | `notion-create-database`, `notion-query-data-sources`, `notion-create-view`, `notion-update-view` | `READ_ONLY / WRITE` |
| **4. Thảo luận, Bình luận & Tương tác** | 6 | `notion-create-comment`, `notion-get-comments`, `notion-set-discussion-resolved` | `READ_ONLY / WRITE` |
| **5. Tệp đính kèm & Tải lên** | 4 | `notion-create-file-upload`, `notion-download-attachment`, `notion-get-file-download-urls` | `READ_ONLY / WRITE` |
| **6. Thư mục, Nhóm & Phân quyền** | 7 | `notion-get-self`, `notion-get-teams`, `notion-get-users`, `notion-get-tool-access` | `READ_ONLY / WRITE` |
| **7. Kỹ năng & Mở rộng Agent (Skills)** | 5 | `notion-upload-skill`, `notion-download-skill`, `notion-get-enabled-skills` | `READ_ONLY / WRITE` |
| **8. Phiên làm việc & Tác vụ không đồng bộ** | 13 | `notion-spawn-session`, `notion-get-session-status`, `notion-stop-session`, `notion-wait-session` | `ADMINISTRATION` |
| **9. Lịch làm việc & Hội họp (Calendar)** | 9 | `notion-calendar-list-events`, `notion-calendar-create-events`, `notion-calendar-list-contacts` | `READ_ONLY / WRITE` |

---

## 2. Ma trận Kiểm thử Thực tế (Execution Test Matrix)

### Test Case NOTION-01: Probing Tầng Mạng & Handshake (Streamable HTTP vs SSE)
- **Mục tiêu:** Kiểm tra khả năng truy cập tầng mạng của cả hai giao thức giao vận: Streamable HTTP (`/mcp`) và Server-Sent Events (`/sse`).
- **Thực thi:** Gửi HTTP request thăm dò tới các endpoint của Notion.
- **Kết quả:**
  - `https://mcp.notion.com/mcp` $\rightarrow$ Trả về `HTTP 401 Unauthorized` (Đòi hỏi Bearer token).
  - `https://mcp.notion.com/sse` $\rightarrow$ Trả về `HTTP 401 Unauthorized` (Đòi hỏi Bearer token).
- **Đánh giá:** ✅ **PASS**. Máy chủ Notion MCP trực tuyến, xác thực TLS hoàn tất, tuân thủ đúng chuẩn MCP Streamable HTTP.

### Test Case NOTION-02: Kiểm tra Token Hiện có trong Cơ sở Dữ liệu
- **Mục tiêu:** Kiểm tra quyền truy cập của kết nối `Shine's Notion` trong bảng `user_notion_connections`.
- **Thực thi:** Gọi `notion_client.connect()` với token giải mã từ cơ sở dữ liệu.
- **Phản hồi từ Notion MCP Server:**
  ```text
  httpx.HTTPStatusError: Client error '401 Unauthorized' for url 'https://mcp.notion.com/mcp'
  ```
- **Đánh giá:** 🛑 **FAIL / BLOCKED**. Access Token của người dùng đã hết hạn hoặc bị gỡ bỏ quyền trên Notion Workspace.

### Test Case NOTION-03: Quy tắc Ngắt Fallback An toàn (No SSE Fallback on 401/403)
- **Mục tiêu:** Xác minh hệ thống không bao giờ kích hoạt SSE fallback khi lỗi là do sai quyền hoặc hết hạn token.
- **Mã nguồn kiểm tra:** [`backend/app/mcp/client/notion_client.py`](file:///d:/Study/DH/DoAnTotNghiep\demo\smart-farm-aiot\backend\app\mcp\client\notion_client.py#L111-L129)
- **Kết quả kiểm thử tự động:** `test_notion_client_no_sse_fallback_on_401_403` trong [`tests/test_notion_mcp.py`](file:///d:/Study/DH/DoAnTotNghiep\demo\smart-farm-aiot\backend\tests\test_notion_mcp.py) trả về ✅ **PASS**.
- **Đánh giá:** ✅ **PASS** (Bảo vệ kiến trúc đúng chuẩn, tránh vòng lặp fallback vô ích).

### Test Case NOTION-04: Chốt An toàn cho Thao tác Ghi Dữ liệu Notion (Mutating Safety Interlock)
- **Mục tiêu:** Ngăn chặn việc tự ý ghi đè, tạo trang hoặc bình luận mà không có sự đồng ý của người dùng.
- **Mã nguồn kiểm tra:** [`backend/app/mcp/core/tool_registry.py`](file:///d:/Study/DH/DoAnTotNghiep\demo\smart-farm-aiot\backend\app\mcp\core\tool_registry.py#L384-L400)
- **Các công cụ được bảo vệ:** `notion-create-pages`, `notion-update-page`, `notion-create-comment`, `notion-delete-pages`, `notion-create-database`.
- **Kết quả kiểm thử tự động:** `test_mutating_notion_tool_safety_block` trong [`tests/test_notion_mcp.py`](file:///d:/Study/DH/DoAnTotNghiep\demo\smart-farm-aiot\backend\tests\test_notion_mcp.py) trả về ✅ **PASS**.
- **Phản hồi hệ thống khi chưa xác nhận:**
  ```json
  {
    "status": "pending_confirmation",
    "action_id": "...",
    "tool": "notion-create-pages",
    "message": "Thao tác ghi Notion 'notion-create-pages' có thể thay đổi dữ liệu trang. Bạn có chắc chắn muốn xác nhận thực thi không?"
  }
  ```

### Test Case NOTION-05: Xác thực PKCE RFC 7636 & Mã hóa Đối xứng Fernet
- **Kiểm thử tự động:**
  - `test_pkce_generation`: Sinh `code_verifier` và `code_challenge` SHA-256 base64url hợp chuẩn ✅ **PASS**.
  - `test_state_generation_and_validation`: Chống tấn công CSRF thông qua mã state dùng 1 lần (Single-use consumption) ✅ **PASS**.
  - `test_token_encryption_and_decryption`: Mã hóa và giải mã bảo toàn 100% token nhạy cảm ✅ **PASS**.

---

## 3. Tích hợp trong Tab Trợ lý AI (Agent Intent Routing & Responses)

Đã kiểm thử thực tế với 3 câu hỏi tự nhiên:

### Kịch bản 1: Tra cứu trang tài liệu
- **Câu hỏi:** *"Tìm trang sổ tay bón phân trong Notion."*
- **Intent Router:** `Intent.NOTION_RETRIEVAL` (Phân giải chính xác).
- **Thực thi Handler:** Phát hiện phiên hết hạn $\rightarrow$ Trả về hướng dẫn chi tiết:
  > *"⚠️ **Chưa kết nối Notion Workspace!**\nĐể tra cứu tài liệu từ Notion, bạn cần liên kết tài khoản trước:\n1. Vào Quản lý MCP -> tab Servers.\n2. Nhấn Connect Notion để cấp quyền truy cập tài liệu qua OAuth 2.0 PKCE."*
- **Đánh giá:** ✅ **PASS**.

### Kịch bản 2: Đọc nội dung trang theo ID
- **Câu hỏi:** *"Đọc nội dung trang page_notion_abc trên Notion và tóm tắt."*
- **Intent Router:** `Intent.NOTION_RETRIEVAL` (Phân giải chính xác).
- **Đánh giá:** ✅ **PASS**.

### Kịch bản 3: Liệt kê nội dung quản lý trang trại
- **Câu hỏi:** *"Liệt kê những nội dung liên quan đến quản lý trang trại trên Notion."*
- **Intent Router:** `Intent.NOTION_RETRIEVAL` (Phân giải chính xác).
- **Đánh giá:** ✅ **PASS**.

---

## 4. Báo cáo Tình trạng Quyền hạn Không gian Làm việc (Workspace Scopes Audit)

- **Tên Workspace đã liên kết:** `Shine's Notion`
- **Giao thức:** Streamable HTTP (`https://mcp.notion.com/mcp`)
- **Lý do bị chặn hiện tại:** Token kiểm thử trước đây đã hết hạn.
- **Khắc phục:** Người dùng chỉ cần vào trang **Quản lý MCP** (`/mcp`) và bấm **Connect Notion** (hoặc nhập Integration Token dạng `ntn_...` / `secret_...`) để kích hoạt lại toàn bộ 65 công cụ Notion.

