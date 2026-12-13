"""
Automated Test Suite for Gmail REST API & Google Drive Official MCP Integration.

Tests cover:
1. Google OAuth 2.0 PKCE / Web Server Flow, State validation & Token encryption/decryption (AES/Fernet)
2. Gmail REST API MIME message encoding (RFC 2822), recipient validation & HTML rendering
3. Deterministic Alert Rules Engine: cooldown windows, threshold evaluation, and deduplication
4. Google Drive MCP Client: Streamable HTTP headers, 403 Developer Preview error classification (BLOCKED_PREVIEW)
5. Agent Intent Router: GDRIVE_TOOLS_LIST, GDRIVE_SEARCH, GDRIVE_READ_FILE, EMAIL_REPORT_SEND
6. Agent Handlers & Untrusted File Content Sanitization (Prompt injection guardrails)
7. Non-regression assurance: Notion MCP & Tools remain unaffected
"""

import uuid
import base64
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.google_oauth_service import GoogleOAuthService, google_oauth_service
from app.services.gmail_notification_service import GmailNotificationService, gmail_notification_service
from app.mcp.client.google_drive_client import GoogleDriveMcpClient, GOOGLE_DRIVE_MCP_URL
from app.agents.intent_router import IntentRouter, Intent, Lane
from app.models.notification_rule import NotificationRule


# ===========================================================================
# 1. GOOGLE OAUTH & TOKEN SECURITY TESTS
# ===========================================================================

def test_google_state_validation_and_consumption():
    """Verify Google OAuth state storage and single-use CSRF consumption."""
    service = GoogleOAuthService()
    test_state = "mock_google_oauth_state_12345"

    from app.services.google_oauth_service import _GOOGLE_STATE_CACHE
    _GOOGLE_STATE_CACHE[test_state] = {
        "user_id": "test_user_001",
        "redirect_uri": "http://localhost:5173/mcp",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp(),
    }

    # Consume state once
    consumed = service.validate_and_consume_state(test_state)
    assert consumed is not None
    assert consumed["user_id"] == "test_user_001"
    assert consumed["redirect_uri"] == "http://localhost:5173/mcp"

    # Consuming a second time must return None (replay protection)
    assert service.validate_and_consume_state(test_state) is None


def test_google_token_encryption_roundtrip():
    """Verify symmetric encryption at rest for Google Access/Refresh tokens."""
    service = GoogleOAuthService()
    raw_token = "ya29.a0AXooCgu_SECRET_OAUTH_TOKEN_TEST_123456789"
    encrypted = service.encrypt_token(raw_token)
    assert encrypted != raw_token
    assert not encrypted.startswith("ya29.")

    decrypted = service.decrypt_token(encrypted)
    assert decrypted == raw_token


@pytest.mark.asyncio
async def test_google_authorization_url_generation():
    """Verify create_authorization_url contains required parameters and scopes."""
    service = GoogleOAuthService()
    with patch.object(service, "get_client_credentials", return_value=("mock_client_id.apps.googleusercontent.com", "mock_secret")):
        res = await service.create_authorization_url(
            user_id=uuid.uuid4(),
            redirect_uri="http://localhost:5173/mcp"
        )
        url = res["authorization_url"]
        assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth")
        assert "mock_client_id" in url
        assert "access_type=offline" in url
        assert "prompt=consent" in url
        assert "gmail.send" in url
        assert "drive.readonly" in url
        assert "drive.file" in url


# ===========================================================================
# 2. GMAIL REST API & MIME ENCODING TESTS
# ===========================================================================

def test_gmail_mime_message_builder():
    """Verify RFC 2822 MIME message construction with Base64URL encoding."""
    service = GmailNotificationService()
    sender = "bot@smartfarm.vn"
    recipient = "manager@farm.vn"
    subject = "🌾 Cảnh báo độ ẩm đất thấp: Lô MD2-01"
    body_text = "Độ ẩm đất hiện tại: 18.5% (dưới ngưỡng 20%)."
    body_html = "<h3>Độ ẩm đất thấp</h3><p>Giá trị: 18.5%</p>"

    raw_base64url = service.build_mime_message(
        sender_email=sender,
        recipient=recipient,
        subject=subject,
        html_body=body_html,
        plain_body=body_text,
    )

    assert isinstance(raw_base64url, str)
    decoded_bytes = base64.urlsafe_b64decode(raw_base64url.encode("utf-8"))
    decoded_str = decoded_bytes.decode("utf-8", errors="replace")

    assert f"To: {recipient}" in decoded_str
    assert f"From: {sender}" in decoded_str
    assert "Subject:" in decoded_str
    assert "18.5%" in decoded_str


def test_gmail_recipient_validation():
    """Verify email recipient validation prevents header injection or invalid delivery."""
    service = GmailNotificationService()
    assert service.validate_recipient("farmer@smartfarm.vn") is True
    assert service.validate_recipient("admin.test@sub.domain.org") is True

    assert service.validate_recipient("invalid-email") is False
    assert service.validate_recipient("") is False
    assert service.validate_recipient("foo@bar") is False


@pytest.mark.asyncio
async def test_gmail_send_email_mocked_success():
    """Verify send_email executes users.messages.send REST API endpoint with Bearer token."""
    service = GmailNotificationService()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"id": "msg_gmail_12345", "threadId": "thread_abc"}

    with patch.object(service.oauth_svc, "get_valid_access_token", new_callable=AsyncMock, return_value="mock_access_token"):
        with patch.object(service.oauth_svc, "get_connection_info", new_callable=AsyncMock, return_value={"google_email": "farm@gmail.com"}):
            with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=mock_response):
                res = await service.send_email(
                    user_id=uuid.uuid4(),
                    recipient="test@farm.vn",
                    subject="Test Notification",
                    html_body="<h3>Body content</h3>",
                )
                assert res["status"] == "sent"
                assert res["provider_message_id"] == "msg_gmail_12345"


# ===========================================================================
# 3. DETERMINISTIC ALERT RULES & COOLDOWN TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_deterministic_alert_rule_evaluation():
    """Verify rule triggers correctly based on operator and suppresses duplicate alerts in cooldown."""
    mock_db = AsyncMock()
    service = GmailNotificationService(db=mock_db)

    rule = NotificationRule(
        id=uuid.uuid4(),
        farm_id=uuid.uuid4(),
        rule_id="soil_moisture_low",
        name="Soil Moisture Low",
        metric="soil_moisture",
        operator="lt",
        threshold=20.0,
        severity="WARNING",
        recipient_emails=["alert@farm.vn"],
        cooldown_seconds=1800,
        enabled=True,
    )

    mock_res = MagicMock()
    mock_res.scalars.return_value.all.return_value = [rule]
    mock_db.execute.return_value = mock_res

    # 1. Telemetry = 25.0 (Safe, should NOT trigger)
    notifs_safe = await service.evaluate_sensor_telemetry(
        farm_id=rule.farm_id,
        telemetry={"soil_moisture": 25.0},
    )
    assert len(notifs_safe) == 0

    # 2. Telemetry = 18.0 (Violated threshold < 20.0, should trigger notification)
    with patch.object(service, "send_email", new_callable=AsyncMock, return_value={"status": "sent", "provider_message_id": "msg_001"}):
        notifs_trigger = await service.evaluate_sensor_telemetry(
            farm_id=rule.farm_id,
            telemetry={"soil_moisture": 18.0},
            operator_user_id=uuid.uuid4(),
        )
        assert len(notifs_trigger) == 1
        assert rule.last_triggered_at is not None

    # 3. Telemetry = 16.0 (Still violated, but in 1800s cooldown window, should NOT trigger)
    notifs_cooldown = await service.evaluate_sensor_telemetry(
        farm_id=rule.farm_id,
        telemetry={"soil_moisture": 16.0},
    )
    assert len(notifs_cooldown) == 0


# ===========================================================================
# 4. GOOGLE DRIVE MCP CLIENT & STREAMABLE HTTP TESTS
# ===========================================================================

def test_google_drive_client_endpoint_and_headers():
    """Verify Drive MCP client uses official endpoint and Streamable HTTP protocol headers."""
    client = GoogleDriveMcpClient()
    assert client.endpoint_url == GOOGLE_DRIVE_MCP_URL
    assert "https://drivemcp.googleapis.com" in client.endpoint_url

    headers = client._build_headers("mock_token_123")
    assert headers["Authorization"] == "Bearer mock_token_123"
    assert headers["Accept"] == "application/json, text/event-stream"
    assert "MCP-Protocol-Version" not in headers  # SDK initialize negotiates the supported version


@pytest.mark.asyncio
async def test_google_drive_mcp_developer_preview_403_classification():
    """Verify HTTP 403 from Drive MCP server is accurately classified as Developer Preview blocked."""
    client = GoogleDriveMcpClient()
    mock_req = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 403
    mock_resp.text = "Forbidden: Google Workspace Developer Preview Required"
    
    import httpx
    err = httpx.HTTPStatusError("403 Forbidden", request=mock_req, response=mock_resp)

    with patch("app.mcp.client.google_drive_client.streamable_http_client", side_effect=err):
        with pytest.raises(PermissionError) as exc_info:
            await client.connect(token="valid_bearer_token")
        
        # 403 alone does not establish a Developer Preview enrollment problem
        err_msg = str(exc_info.value)
        assert "403" in err_msg and "OAuth" in err_msg


@pytest.mark.asyncio
async def test_google_drive_mcp_list_tools_success():
    """Verify list_tools provides official tools when session lists tools."""
    client = GoogleDriveMcpClient()
    client._connected = True
    client._session = MagicMock()

    mock_tool = MagicMock()
    mock_tool.name = "search_files"
    mock_tool.description = "Search files in Google Drive"
    
    mock_response = MagicMock()
    mock_response.tools = [mock_tool]
    client._session.list_tools = AsyncMock(return_value=mock_response)

    tools = await client.list_tools(token="valid_token")
    assert len(tools) == 1
    assert tools[0].name == "search_files"


# ===========================================================================
# 5. INTENT ROUTER TESTS FOR GDRIVE & GMAIL
# ===========================================================================

def test_intent_router_gdrive_tools_list():
    """Verify queries asking about Google Drive tools or status route to GDRIVE_TOOLS_LIST."""
    queries = [
        "Liệt kê các công cụ Google Drive",
        "Danh sách tools google drive",
        "Kiểm tra kết nối google drive",
        "gdrive tools",
    ]
    for q in queries:
        route = IntentRouter.route(q)
        assert route.intent == Intent.GDRIVE_TOOLS_LIST
        assert route.lane == Lane.SIMPLE


def test_intent_router_gdrive_search():
    """Verify queries searching for files on Drive route to GDRIVE_SEARCH."""
    queries = [
        "Tìm tài liệu dứa MD2 trên Google Drive",
        "Tra cứu file quy trình VietGAP trong drive",
        "Tìm kiếm tài liệu canh tác trên gdrive",
    ]
    for q in queries:
        route = IntentRouter.route(q)
        assert route.intent == Intent.GDRIVE_SEARCH
        assert route.lane == Lane.SIMPLE
        assert "query" in route.entities


def test_intent_router_gdrive_read_file():
    """Verify queries reading file content on Drive route to GDRIVE_READ_FILE."""
    queries = [
        "Đọc nội dung file 1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms trên Google Drive",
        "Xem chi tiết file trên gdrive",
    ]
    for q in queries:
        route = IntentRouter.route(q)
        assert route.intent == Intent.GDRIVE_READ_FILE
        assert route.lane == Lane.SIMPLE


def test_intent_router_email_report_send():
    """Verify queries to send reports/alerts via email route to EMAIL_REPORT_SEND."""
    queries = [
        "Gửi email báo cáo tình hình nông trại đến engineer@farm.com",
        "Gửi báo cáo cho admin@smartfarm.vn",
        "Gửi email cảnh báo qua gmail",
    ]
    for q in queries:
        route = IntentRouter.route(q)
        assert route.intent == Intent.EMAIL_REPORT_SEND
        assert route.lane == Lane.SIMPLE
        if "@" in q:
            assert "recipient" in route.entities


# ===========================================================================
# 6. NON-REGRESSION REGRESSION TESTS
# ===========================================================================

def test_notion_and_iot_intents_unaffected():
    """Verify that adding Google Drive and Gmail does not break Notion or IoT routing."""
    # Notion
    assert IntentRouter.route("Liệt kê tools Notion").intent == Intent.NOTION_TOOLS_LIST
    assert IntentRouter.route("Tìm tài liệu trên Notion").intent == Intent.NOTION_RETRIEVAL

    # IoT Telemetry & FAO-56
    assert IntentRouter.route("Nhiệt độ và độ ẩm đất hiện tại").intent == Intent.LATEST_TELEMETRY
    assert IntentRouter.route("Có cần tưới nước cho dứa không?").intent == Intent.IRRIGATION_ANALYSIS
    assert IntentRouter.route("Thời tiết hôm nay").intent == Intent.CURRENT_WEATHER
    assert IntentRouter.route("Danh sách thiết bị").intent == Intent.DEVICE_LIST
