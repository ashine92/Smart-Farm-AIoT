# EXTERNAL MCP CONNECTION AUDIT REPORT: GOOGLE DRIVE & NOTION

**Smart Farm AIoT System — Principal MCP Integration & OAuth Security Audit**  
**Audit Date:** 2026-11-06  
**Auditor:** Principal AI Agent Engineer & MCP Protocol Specialist  
**MCP Protocol Version:** Streamable HTTP (RFC 2026-07-28) & Legacy SSE Fallback  

---

## 1. Executive Summary

Hệ thống Smart Farm AIoT tích hợp hai máy chủ ngoại vi chính thức qua giao thức Model Context Protocol (MCP):
1. **Google Drive Official Hosted MCP Server**: `https://drivemcp.googleapis.com/mcp/v1`
2. **Notion Official Hosted MCP Server**: `https://mcp.notion.com/mcp` (dự phòng SSE: `https://mcp.notion.com/sse`)

Báo cáo này kiểm toán toàn diện tính sẵn sàng của hạ tầng mạng, luồng bắt tay khởi tạo MCP (Handshake & Initialization), cơ chế xác thực OAuth 2.0 PKCE, lưu trữ khóa bảo mật đối xứng và khả năng xử lý lỗi/hồi phục (Error Recovery) khi credentials hết hạn.

> [!IMPORTANT]
> **Nguyên tắc Kiểm toán:** Phân định rạch ròi 6 cấp độ trạng thái kết nối. Endpoint trả về HTTP 200/405 không đồng nghĩa với việc kết nối MCP hoạt động.
> 1. **Transport Connected**: Tầng mạng TCP/TLS và HTTP streamable kết nối thành công.
> 2. **MCP Initialized**: Bắt tay JSON-RPC `initialize` thành công.
> 3. **Authentication Valid**: OAuth Access Token còn hiệu lực, không bị thu hồi hoặc hết hạn.
> 4. **Tools Discovered**: Giao thức `tools/list` phát hiện và đồng bộ danh mục tools vào hệ thống.
> 5. **Tool Executed**: Công cụ được kích hoạt và trả về kết quả an toàn (với chốt an toàn xác thực 2 bước cho các mutating tools).
> 6. **Resource Accessible**: Thực thể dữ liệu (file Drive, trang Notion) đã được chia sẻ quyền truy cập cho ứng dụng.

---

## 2. Bảng Tổng hợp Trạng thái Kết nối Thực tế

| Tiêu chí | Google Drive MCP Server | Notion MCP Server | Ghi chú kỹ thuật |
| :--- | :--- | :--- | :--- |
| **Endpoint URL** | `https://drivemcp.googleapis.com/mcp/v1` | `https://mcp.notion.com/mcp` | Hosted chính thức của Google & Notion |
| **Giao thức MCP** | Streamable HTTP | Streamable HTTP (SSE fallback) | Chuẩn MCP 2026-07-28 |
| **Transport Connected** | ✅ **REACHABLE** (HTTP 405 on GET probe) | ✅ **REACHABLE** (HTTP 401 on unauth probe) | Cổng mạng mở, chứng chỉ SSL hợp lệ |
| **MCP Initialized** | ⚠️ **BLOCKED (401/403)** | ⚠️ **BLOCKED (401)** | Cần token xác thực hợp lệ để hoàn tất handshake |
| **Phương thức Xác thực** | OAuth 2.0 Web Server Flow | OAuth 2.0 Authorization Code + PKCE (S256) | Hỗ trợ thêm Notion Internal Integration Token |
| **Lưu trữ Token** | PostgreSQL `user_google_connections` | PostgreSQL `user_notion_connections` | Mã hóa đối xứng AES-Fernet tại tầng DB |
| **Trạng thái Credentials Hiện tại** | 🛑 **EXPIRED** (`invalid_grant: expired or revoked`) | 🛑 **EXPIRED** (`HTTP 401 Unauthorized`) | Phiên đăng nhập người dùng đã hết hạn |
| **Số lượng Tools Khả dụng** | **8 công cụ** (đã seed và phân loại) | **65 công cụ** (đồng bộ từ máy chủ chính thức) | Đã được chuẩn hóa schema và Việt hóa UI |
| **Trạng thái Hoạt động** | ⏸️ **BLOCKED (Credentials Expired)** | ⏸️ **BLOCKED (Credentials Expired)** | Cần người dùng liên kết lại tại trang Quản lý MCP |

---

## 3. Kiến trúc Vận chuyển & Giao thức MCP (Transport Architecture)

### 3.1. Google Drive MCP Server
- **URL Endpoint**: `https://drivemcp.googleapis.com/mcp/v1`
- **MCP Client Transport**: `streamable_http_client` (thư viện `mcp.client.streamable_http`).
- **Headers bắt buộc**:
  ```http
  Authorization: Bearer <oauth_access_token>
  Accept: application/json, text/event-stream
  MCP-Protocol-Version: 2026-07-28
  User-Agent: SmartFarm-GoogleDriveMCP/1.0
  ```
- **Developer Preview Gating**: Google Workspace Drive MCP hiện thuộc chương trình *Developer Preview Program*. Dự án Google Cloud phải được cấp quyền Early Access và OAuth Client phải được gán cờ `"Use this client for an AI-powered agent"`. Khi chưa kích hoạt, máy chủ trả về mã lỗi `HTTP 403 Forbidden`.

### 3.2. Notion MCP Server
- **Primary Transport**: Streamable HTTP (`https://mcp.notion.com/mcp`).
- **Fallback Transport**: Server-Sent Events (SSE) (`https://mcp.notion.com/sse`).
- **Quy tắc chuyển đổi Fallback an toàn (SSE Fallback Interlock)**:
  - Hệ thống chỉ chuyển sang SSE khi xảy ra sự cố mạng, ngắt kết nối đường truyền (Connection Error/Timeout) ở tầng giao vận Streamable HTTP.
  - **TUYỆT ĐỐI KHÔNG** fallback sang SSE khi gặp lỗi xác thực `HTTP 401 Unauthorized` hoặc `HTTP 403 Forbidden`. Việc fallback khi token sai/hết hạn sẽ gây lãng phí tài nguyên và làm sai lệch mã lỗi của người dùng. Quy tắc này đã được kiểm thử và bảo đảm bởi bài test `test_notion_client_no_sse_fallback_on_401_403`.

---

## 4. Quản lý Xác thực & Bảo mật OAuth (Authentication & Credential Isolation)

### 4.1. Mã hóa Dữ liệu Nhạy cảm (At-Rest Encryption)
- Toàn bộ Access Token và Refresh Token của Google và Notion **không bao giờ được lưu dưới dạng văn bản thuần (plaintext)**.
- Hệ thống sử dụng khóa bí mật đối xứng chuẩn Fernet (AES-128-CBC với HMAC-SHA256) được cấu hình qua biến môi trường `SECRET_KEY` / `NOTION_TOKEN_ENCRYPTION_KEY`.
- Các hàm `encrypt_token()` và `decrypt_token()` được kiểm thử round-trip chặt chẽ:
  - Token đã mã hóa có độ dài lớn hơn và định dạng base64url khác biệt hoàn toàn với chuỗi gốc.
  - Khi xuất log kiểm toán hoặc telemetry trace, token được tự động che dấu (ví dụ: `ya29.a...0207` hoặc `9cf96e...lfym`).

### 4.2. Phân lập Ngữ cảnh Người dùng (Per-User Data Isolation)
- Cả Google Drive và Notion đều liên kết dữ liệu theo từng cá nhân thông qua khóa ngoại `user_id: UUID` trỏ đến bảng `users`.
- Khi AI Agent thực thi công cụ hoặc tra cứu tài liệu:
  1. Agent trích xuất `user_id` từ `current_tool_context`.
  2. Truy vấn kết nối tương ứng của chính người dùng đó.
  3. Giải mã token trong bộ nhớ tạm thời của request và tự động hủy sau khi kết thúc phiên gọi.
  4. Ngăn chặn tuyệt đối việc người dùng A đọc dữ liệu hoặc tài liệu riêng tư của người dùng B.

### 4.3. Quản lý Vòng đời Token (Token Lifecycle & Refresh Flow)
```
User Request
   │
   ▼
Check token_expires_at <= now() + 60s
   │
   ├─► False (Còn hạn) ──► Giải mã Access Token ──► Gọi MCP Tool
   │
   └─► True (Sắp/Đã hết hạn)
         │
         ├─► Có Refresh Token ──► Gửi yêu cầu Refresh lên OAuth Token Endpoint
         │                         │
         │                         ├─► Thành công: Cập nhật encrypted_access_token & hạn mới
         │                         │
         │                         └─► Thất bại (400 invalid_grant):
         │                               Đánh dấu trạng thái = EXPIRED
         │                               Lưu log lỗi vào last_error
         │                               Thông báo hướng dẫn Re-connect
         │
         └─► Không có Refresh Token ──► Đánh dấu EXPIRED ──► Báo lỗi Re-connect
```

---

## 5. Kết quả Kiểm thử Thâm nhập Tầng Mạng Thực tế (Live Probe Evidence)

Kiểm thử trực tiếp từ container `smartfarm-backend` ra Internet:

```text
=== 1. PROBING GOOGLE DRIVE MCP ENDPOINT ===
Endpoint: https://drivemcp.googleapis.com/mcp/v1
HTTP Response: 405 Method Not Allowed (POST streamable handshake expected)
Transport: Connected (TLS Handshake PASS)

=== 2. PROBING NOTION MCP STREAMABLE HTTP ENDPOINT ===
Endpoint: https://mcp.notion.com/mcp
HTTP Response: 401 Unauthorized (Bearer token required)
Transport: Connected (TLS Handshake PASS)

=== 3. PROBING NOTION MCP SSE ENDPOINT ===
Endpoint: https://mcp.notion.com/sse
HTTP Response: 401 Unauthorized (Bearer token required)
Transport: Connected (TLS Handshake PASS)

=== 4. TESTING ACTIVE DATABASE CREDENTIALS ===
User ID: c57c7f92-fee7-4185-86f1-dc8d47bf0186
- Google Drive Status: EXPIRED
  Error: Google refresh token rejected: 400 - {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
- Notion Status: EXPIRED
  Error: Client error '401 Unauthorized' for url 'https://mcp.notion.com/mcp'
```

---

## 6. Kết luận & Khuyến nghị Kỹ thuật

1. **Về mặt Hạ tầng Giao vận**: Cả hai MCP client (Google Drive và Notion) đã được xây dựng hoàn chỉnh theo đúng chuẩn Model Context Protocol (Streamable HTTP, JSON-RPC, SSE fallback, safety challenge).
2. **Về mặt Tương thích Dữ liệu**: Danh mục công cụ (8 tools của Drive và 65 tools của Notion) đã được nạp đầy đủ trong cơ sở dữ liệu `mcp_tools`, sẵn sàng cho Agent phân giải khi kết nối được kích hoạt.
3. **Về mặt Vận hành Thực tế**: Hiện tại cả 2 kết nối đang ở trạng thái `EXPIRED` do token của người dùng kiểm thử đã hết hạn. Hệ thống hoạt động an toàn và chính xác khi từ chối thực thi dữ liệu giả lập, đưa ra thông báo rõ ràng cho người dùng yêu cầu tái kết nối tại tab **Quản lý MCP** trên giao diện Web.

