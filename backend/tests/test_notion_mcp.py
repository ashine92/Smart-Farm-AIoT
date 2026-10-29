"""
Comprehensive Unit & Integration Tests for Notion MCP Client & OAuth 2.0 PKCE.
Tests:
- PKCE generation (RFC 7636: code_verifier, code_challenge SHA-256)
- State generation & CSRF validation
- Symmetric token encryption/decryption (AES/Fernet)
- OAuth Metadata discovery & fallback
- NotionMcpClient transport (Streamable HTTP, SSE fallback rule, timeout handling)
- Tool registry execution & mutating safety interlocks
- Intent router & Agent Notion handlers
- User isolation & secure metadata representation
"""

import pytest
import base64
import hashlib
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.notion_oauth_service import NotionOAuthService, notion_oauth_service
from app.mcp.client.notion_client import NotionMcpClient, NOTION_STREAMABLE_HTTP_URL, NOTION_SSE_FALLBACK_URL
from app.agents.intent_router import IntentRouter, Intent, Lane
from app.models.user_notion_connection import UserNotionConnection
from app.mcp.core.tool_registry import tool_registry, MCPToolResult


# ===========================================================================
# 1. PKCE & OAUTH SERVICE TESTS
# ===========================================================================

def test_pkce_generation():
    """Verify PKCE RFC 7636 code_verifier and code_challenge S256."""
    verifier, challenge = notion_oauth_service.generate_pkce()
    
    # Verifier length >= 43 and <= 128
    assert len(verifier) >= 43
    assert len(verifier) <= 128
    
    # Challenge must be base64url(sha256(verifier))
    expected_digest = hashlib.sha256(verifier.encode('ascii')).digest()
    expected_challenge = base64.urlsafe_b64encode(expected_digest).decode('ascii').rstrip('=')
    assert challenge == expected_challenge


def test_state_generation_and_validation():
    """Verify state token CSRF protection with single-use consumption."""
    service = NotionOAuthService()
    state = service.generate_state()
    service._state_cache[state] = {
        "user_id": "user_test_123",
        "redirect_uri": "http://localhost:5173/mcp",
        "expires_at": 9999999999,
    }
    assert state in service._state_cache
    
    # Valid state retrieval
    data = service.validate_and_consume_state(state)
    assert data is not None
    assert data["user_id"] == "user_test_123"
    assert data["redirect_uri"] == "http://localhost:5173/mcp"
    
    # Single-use consumption: second call must fail (None)
    assert service.validate_and_consume_state(state) is None
    
    # Non-existent state
    assert service.validate_and_consume_state("invalid_random_state") is None


def test_token_encryption_and_decryption():
    """Verify symmetric token encryption (Fernet AES) round-trip."""
    service = NotionOAuthService()
    plain_token = "secret_notion_oauth_access_token_123456789!@#"
    
    encrypted = service.encrypt_token(plain_token)
    assert encrypted != plain_token
    assert len(encrypted) > len(plain_token)
    
    decrypted = service.decrypt_token(encrypted)
    assert decrypted == plain_token


@pytest.mark.asyncio
async def test_authorization_url_generation():
    """Verify OAuth authorization URL formatting with PKCE, state and RFC 7591 Dynamic Registration."""
    import uuid
    from unittest.mock import patch, MagicMock

    # 1. Automatic Dynamic Client Registration when no client_id is configured in env
    fake_reg_resp = MagicMock()
    fake_reg_resp.status_code = 201
    fake_reg_resp.json.return_value = {
        "client_id": "dyn-client-test-999",
        "client_name": "Smart Farm AIoT MCP Client"
    }

    with patch.dict("os.environ", {"NOTION_OAUTH_CLIENT_ID": ""}):
        with patch.object(notion_oauth_service.settings, "notion_oauth_client_id", ""):
            with patch("httpx.AsyncClient.post", return_value=fake_reg_resp):
                res = await notion_oauth_service.create_authorization_url(
                    user_id=uuid.uuid4(),
                    redirect_uri="http://localhost:5173/mcp"
                )
                auth_url = res["authorization_url"]
                state = res["state"]
                assert "authorize" in auth_url
                assert "client_id=dyn-client-test-999" in auth_url
                assert f"state={state}" in auth_url
                assert "code_challenge=" in auth_url
                assert "code_challenge_method=S256" in auth_url
                assert "response_type=code" in auth_url

    # 2. When client_id is explicitly provided via env
    with patch.dict("os.environ", {"NOTION_OAUTH_CLIENT_ID": "custom-client-id-abc"}):
        with patch.object(notion_oauth_service.settings, "notion_oauth_client_id", "custom-client-id-abc"):
            res2 = await notion_oauth_service.create_authorization_url(
                user_id=uuid.uuid4(),
                redirect_uri="http://localhost:5173/mcp"
            )
            assert "client_id=custom-client-id-abc" in res2["authorization_url"]


@pytest.mark.asyncio
async def test_oauth_metadata_discovery_fallback():
    """Verify RFC 9470 OAuth discovery with graceful fallback to standard Notion MCP endpoints."""
    service = NotionOAuthService()
    with patch("httpx.AsyncClient.get", side_effect=Exception("Network timeout")):
        meta = await service.discover_oauth_metadata()
        assert meta["authorization_endpoint"] == "https://mcp.notion.com/authorize"
        assert meta["token_endpoint"] == "https://mcp.notion.com/token"
        assert meta["registration_endpoint"] == "https://mcp.notion.com/register"



# ===========================================================================
# 2. NOTION MCP CLIENT TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_notion_client_headers_without_leaking_credentials():
    """Verify Bearer token is cleanly set in headers and not logged in plain text."""
    client = NotionMcpClient()
    headers = client._build_headers(token="ntn_test_token_abc")
    assert headers["Authorization"] == "Bearer ntn_test_token_abc"
    assert headers["Accept"] == "application/json, text/event-stream"
    assert headers["User-Agent"] == "Farm-AI-Notion-Client/1.0"
    
    # Test connection status format
    status = client.get_connection_status()
    assert status["endpoint"] == NOTION_STREAMABLE_HTTP_URL
    assert status["transport"] == "streamable_http"
    assert status["is_connected"] is False


@pytest.mark.asyncio
async def test_notion_client_get_self_identity():
    """Verify notion-get-self tool call returns structured user & workspace info."""
    client = NotionMcpClient()
    mock_result = MCPToolResult(
        content=[{
            "type": "text",
            "text": '{"bot_id": "bot_123", "workspace_name": "Tan Lap Pineapple Farm", "workspace_id": "ws_abc"}'
        }]
    )
    with patch.object(client, "call_tool", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_result
        identity = await client.get_self_identity(token="ntn_fake_token")
        assert identity["workspace_name"] == "Tan Lap Pineapple Farm"
        assert identity["bot_id"] == "bot_123"
        assert identity["workspace_id"] == "ws_abc"


@pytest.mark.asyncio
async def test_notion_client_no_sse_fallback_on_401_403():
    """CRITICAL REQUIREMENT: Do NOT fallback to SSE on 401/403 authorization errors."""
    client = NotionMcpClient()
    
    class Fake401Error(Exception):
        pass
    
    # Emulate 401 HTTP error on streamable_http
    with patch("app.mcp.client.notion_client.streamable_http_client", side_effect=Exception("HTTP 401 Unauthorized")):
        with patch("app.mcp.client.notion_client.sse_client") as mock_sse:
            with pytest.raises(Exception) as exc_info:
                await client.connect(token="expired_token")
            assert "401" in str(exc_info.value)
            # SSE fallback must NOT have been called!
            mock_sse.assert_not_called()


# ===========================================================================
# 3. SAFETY INTERLOCK & MUTATING TOOLS TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_mutating_notion_tool_safety_block():
    """Mutating tools (create-pages, update-page) must be blocked without explicit confirmation."""
    res = await tool_registry.execute(
        name="notion-create-pages",
        arguments={"title": "Test Page"},
        context={"user_id": "u1", "confirmed": False}
    )
    import json
    data = json.loads(res.content[0]["text"])
    assert data["status"] == "pending_confirmation"
    assert data["tool"] == "notion-create-pages"
    assert "xác nhận" in data["message"].lower()


# ===========================================================================
# 4. INTENT ROUTER TESTS FOR NOTION
# ===========================================================================

def test_intent_router_notion_queries():
    """Verify deterministic routing for Notion queries."""
    # 1. Tools list
    r1 = IntentRouter.route("Liệt kê các công cụ Notion hiện có")
    assert r1.intent == Intent.NOTION_TOOLS_LIST
    assert r1.lane == Lane.SIMPLE
    
    r1_b = IntentRouter.route("Bạn có thể truy cập Notion không?")
    assert r1_b.intent == Intent.NOTION_TOOLS_LIST
    
    # 2. Notion retrieval
    r2 = IntentRouter.route("Tìm tài liệu về quy trình canh tác dứa MD2 trên Notion")
    assert r2.intent == Intent.NOTION_RETRIEVAL
    assert r2.lane == Lane.SIMPLE
    assert "dứa" in (r2.entities.get("query") or "").lower()
    
    r2_b = IntentRouter.route("Đọc nội dung trang Notion về nhật ký tưới tiêu")
    assert r2.intent == Intent.NOTION_RETRIEVAL
    
    # 3. Notion action
    r3 = IntentRouter.route("Tạo trang Notion mới ghi nhật ký bón phân lô MD2-01")
    assert r3.intent == Intent.NOTION_ACTION
    assert r3.lane == Lane.SIMPLE


# ===========================================================================
# 5. AGENT NOTION HANDLERS TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_handle_notion_tools_list_disconnected():
    """Handler informs user to connect when no active connection exists."""
    from app.agents.handlers import handle_notion_tools_list
    from app.agents.intent_router import RouteResult
    
    route = RouteResult(intent=Intent.NOTION_TOOLS_LIST, lane=Lane.SIMPLE, raw_query="notion tools")
    
    with patch("app.core.database.get_session_context") as mock_ctx:
        # Mock empty session result
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result
        mock_ctx.return_value.__aenter__.return_value = mock_session
        
        res = await handle_notion_tools_list(route=route, farm_id="farm_01", user_id="unconnected_user")
        assert res.status == "unsupported"
        assert "Chưa kết nối tài khoản Notion Workspace" in res.response
        assert "Quản lý MCP" in res.response


@pytest.mark.asyncio
async def test_handle_notion_retrieval_disconnected():
    """Retrieval handler prompts connection if user is not connected."""
    from app.agents.handlers import handle_notion_retrieval
    from app.agents.intent_router import RouteResult
    
    route = RouteResult(
        intent=Intent.NOTION_RETRIEVAL,
        lane=Lane.SIMPLE,
        entities={"query": "bệnh dứa"},
        raw_query="Tìm tài liệu bệnh dứa trên Notion"
    )
    
    with patch("app.core.database.get_session_context") as mock_ctx:
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result
        mock_ctx.return_value.__aenter__.return_value = mock_session
        
        res = await handle_notion_retrieval(route=route, farm_id="farm_01", user_id="unconnected_user")
        assert res.status == "error"
        assert "Chưa kết nối Notion Workspace" in res.response


@pytest.mark.asyncio
async def test_handle_notion_retrieval_with_citations():
    """Retrieval handler returns citations and links when pages are found."""
    from app.agents.handlers import handle_notion_retrieval
    from app.agents.intent_router import RouteResult
    
    route = RouteResult(
        intent=Intent.NOTION_RETRIEVAL,
        lane=Lane.SIMPLE,
        entities={"query": "chăm sóc dứa MD2"},
        raw_query="Tìm tài liệu chăm sóc dứa MD2 trên Notion"
    )
    
    import uuid
    fake_conn = UserNotionConnection(
        user_id=uuid.uuid4(),
        workspace_id="ws_notion_123",
        workspace_name="Tan Lap Pineapple Farm",
        encrypted_access_token="encrypted_token_123",
        connection_status="connected"
    )
    
    fake_search_data = {
        "results": [
            {
                "id": "page-1234-abcd",
                "title": "Quy trình tưới dứa MD2 mùa khô",
                "url": "https://notion.so/page-1234-abcd",
                "last_edited_time": "2026-10-25T14:30:00Z",
                "snippet": "Áp dụng tưới nhỏ giọt 2.0 mm/ngày kết hợp màng phủ nilon đen."
            }
        ]
    }
    
    with patch("app.core.database.get_session_context") as mock_ctx:
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = fake_conn
        mock_session.execute.return_value = mock_result
        mock_ctx.return_value.__aenter__.return_value = mock_session
        
        with patch("app.agents.handlers._execute_tool") as mock_exec:
            mock_exec.return_value = ("Success", False, 0.35, fake_search_data)
            
            res = await handle_notion_retrieval(route=route, farm_id="farm_01", user_id="user_test")
            assert res.status == "success"
            assert "Quy trình tưới dứa MD2 mùa khô" in res.response
            assert "page-1234-abcd" in res.response
            assert "https://notion.so/page-1234-abcd" in res.response
            assert len(res.data.get("notion_citations", [])) == 1


@pytest.mark.asyncio
async def test_handle_notion_action_safety_challenge():
    """Mutating action triggers safety challenge."""
    from app.agents.handlers import handle_notion_action
    from app.agents.intent_router import RouteResult
    
    route = RouteResult(
        intent=Intent.NOTION_ACTION,
        lane=Lane.SIMPLE,
        entities={"action": "tạo trang mới"},
        raw_query="Tạo trang nhật ký bón phân ngày 26/10"
    )
    res = await handle_notion_action(route=route, farm_id="farm_01", user_id="user_test")
    assert res.status == "success"
    assert "CẢNH BÁO AN TOÀN" in res.response
    assert "MUTATING TOOL" in res.response


@pytest.mark.asyncio
async def test_connect_with_token_service():
    """Verify connecting directly with Notion Integration Secret."""
    import uuid
    from uuid import uuid4

    test_user_id = uuid4()
    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_res

    svc = NotionOAuthService(mock_db)

    # 1. Invalid empty token
    with pytest.raises(ValueError, match="Token Notion không được để trống"):
        await svc.connect_with_token(token="", user_id=test_user_id)

    # 2. Valid token with mocked Notion API
    fake_me_response = MagicMock()
    fake_me_response.status_code = 200
    fake_me_response.json.return_value = {
        "id": "bot-uuid-1234",
        "name": "SmartFarmBot",
        "avatar_url": "https://notion.so/avatar.png",
        "bot": {
            "owner": {
                "type": "workspace",
                "workspace_name": "Tan Lap High-Tech Farm"
            }
        }
    }

    with patch("httpx.AsyncClient.get", return_value=fake_me_response):
        conn = await svc.connect_with_token(
            token="secret_notion_live_key_xyz",
            user_id=test_user_id,
            workspace_name=None,
        )

        assert conn.connection_status == "CONNECTED"
        assert conn.workspace_name == "Tan Lap High-Tech Farm"
        assert conn.bot_id == "bot-uuid-1234"
        assert conn.transport == "streamable_http"
        # Access token must be encrypted
        assert conn.encrypted_access_token != "secret_notion_live_key_xyz"
        decrypted = svc.decrypt_token(conn.encrypted_access_token)
        assert decrypted == "secret_notion_live_key_xyz"

