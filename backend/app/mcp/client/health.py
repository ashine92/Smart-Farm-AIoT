"""Read-only MCP discovery diagnostics. Never report discovery as a tool-call grant."""
def classify_mcp_failure(error):
    text=str(error).lower()
    if '401' in text:
        return 'AUTHENTICATION_REQUIRED','OAuth không hợp lệ hoặc hết hạn; hãy kết nối lại Google Drive.'
    if '403' in text or isinstance(error,PermissionError):
        return 'AUTHORIZATION_DENIED','Google từ chối quyền. Kiểm tra OAuth scopes, API đã bật và chính sách quản trị; không suy ra bắt buộc Developer Preview.'
    if any(x in text for x in ('unsupported query','invalid params','protocol','404','405')):
        return 'PROTOCOL_OR_SCHEMA_ERROR','Endpoint/giao thức hoặc schema không tương thích; discovery chưa thành công.'
    if 'timeout' in text or isinstance(error,TimeoutError):
        return 'SERVICE_TIMEOUT','Hết thời gian chờ discovery từ dịch vụ MCP.'
    if any(x in text for x in ('tls','ssl','connect','dns')):
        return 'NETWORK_ERROR','Chưa kết nối được mạng/TLS tới MCP.'
    return 'DISCOVERY_FAILED','Không lấy được danh mục tools; kiểm tra cấu hình và trạng thái dịch vụ.'
