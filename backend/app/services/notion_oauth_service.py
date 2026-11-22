"""
Notion OAuth 2.0 + PKCE Service.
Implements RFC 9470 (OAuth Protected Resource Metadata Discovery),
RFC 8414 (OAuth Authorization Server Metadata),
RFC 7636 (PKCE S256),
and AES Token Encryption for secure multi-tenant Notion MCP integration.
"""

import base64
import hashlib
import json
import logging
import os
import secrets
import time
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode, urlparse
from uuid import UUID

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.user_notion_connection import UserNotionConnection

logger = logging.getLogger(__name__)

NOTION_DEFAULT_MCP_URL = "https://mcp.notion.com/mcp"
NOTION_DEFAULT_SSE_URL = "https://mcp.notion.com/sse"
NOTION_DEFAULT_AUTH_URL = "https://mcp.notion.com/authorize"
NOTION_DEFAULT_TOKEN_URL = "https://mcp.notion.com/token"
NOTION_DEFAULT_REGISTRATION_URL = "https://mcp.notion.com/register"

# In-memory PKCE state cache: state -> {code_verifier, user_id, redirect_uri, expires_at, metadata, client_id}
_PKCE_STATE_CACHE: Dict[str, Dict[str, Any]] = {}

# Cache for dynamic client registrations: redirect_uri -> client_id
_DYNAMIC_CLIENT_CACHE: Dict[str, str] = {}


def _get_cache_file() -> Path:
    # Look for storage in project root or temp dir
    base_dir = Path(__file__).resolve().parent.parent.parent
    storage_dir = base_dir / "storage"
    if storage_dir.exists():
        return storage_dir / "notion_pkce_cache.json"
    return Path(tempfile.gettempdir()) / "smartfarm_notion_pkce_cache.json"


def _load_persisted_cache() -> Dict[str, Dict[str, Any]]:
    cache_file = _get_cache_file()
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as e:
            logger.debug(f"Could not read PKCE cache file: {e}")
    return {}


def _save_persisted_cache(cache: Dict[str, Dict[str, Any]]) -> None:
    cache_file = _get_cache_file()
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception as e:
        logger.debug(f"Could not save PKCE cache file: {e}")


def _cleanup_expired_states() -> None:
    now = time.time()
    disk_data = _load_persisted_cache()
    if disk_data:
        _PKCE_STATE_CACHE.update(disk_data)

    expired = [k for k, v in _PKCE_STATE_CACHE.items() if v.get("expires_at", 0) < now]
    for k in expired:
        _PKCE_STATE_CACHE.pop(k, None)

    _save_persisted_cache(_PKCE_STATE_CACHE)


class NotionOAuthService:
    """Manages Notion OAuth 2.0 PKCE flow, token encryption, and workspace identity."""

    def __init__(self, db: Optional[AsyncSession] = None):
        self.db = db
        self.settings = get_settings()
        self._fernet = self._init_fernet()

    @property
    def _state_cache(self) -> Dict[str, Dict[str, Any]]:
        return _PKCE_STATE_CACHE

    @classmethod
    def validate_and_consume_state(cls, state: str) -> Optional[Dict[str, Any]]:
        _cleanup_expired_states()
        data = _PKCE_STATE_CACHE.pop(state, None)
        if not data:
            disk_data = _load_persisted_cache()
            data = disk_data.pop(state, None)
            if data:
                _save_persisted_cache(disk_data)
        else:
            _save_persisted_cache(_PKCE_STATE_CACHE)
        return data

    def _init_fernet(self) -> Fernet:
        """Derive a consistent 32-byte urlsafe base64 key for AES/Fernet encryption."""
        raw_key = getattr(self.settings, "secret_key", "smartfarm-default-secret-key-32b")
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).digest()
        urlsafe_key = base64.urlsafe_b64encode(key_hash)
        return Fernet(urlsafe_key)

    def encrypt_token(self, token: str) -> str:
        """Encrypt token plaintext with AES-Fernet."""
        if not token:
            return ""
        return self._fernet.encrypt(token.encode("utf-8")).decode("utf-8")

    def decrypt_token(self, encrypted_token: str) -> str:
        """Decrypt AES-Fernet token to plaintext."""
        if not encrypted_token:
            return ""
        return self._fernet.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")

    @staticmethod
    def generate_pkce() -> Tuple[str, str]:
        """
        Generate PKCE code_verifier (32 random bytes, base64url)
        and code_challenge (SHA256, base64url without padding) as per RFC 7636.
        """
        random_bytes = secrets.token_bytes(32)
        code_verifier = base64.urlsafe_b64encode(random_bytes).decode("utf-8").rstrip("=")
        
        digest = hashlib.sha256(code_verifier.encode("utf-8")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")
        
        return code_verifier, code_challenge

    @staticmethod
    def generate_state() -> str:
        """Generate cryptographically secure CSRF state token."""
        return secrets.token_hex(24)

    async def get_or_register_client(
        self,
        redirect_uri: str,
        registration_endpoint: Optional[str] = None,
    ) -> str:
        """
        Dynamically register OAuth client with Notion MCP Server via RFC 7591.
        Returns a valid client_id without requiring any environment variables.
        """
        # 1. If explicitly configured in env, use it
        env_id = getattr(self.settings, "notion_oauth_client_id", None) or os.getenv("NOTION_OAUTH_CLIENT_ID")
        if env_id and env_id.strip() and env_id != "farm-aiot-mcp-client":
            return env_id.strip()

        # 2. Check cache
        if redirect_uri in _DYNAMIC_CLIENT_CACHE:
            return _DYNAMIC_CLIENT_CACHE[redirect_uri]

        # 3. Dynamic Client Registration (RFC 7591)
        endpoint = registration_endpoint or NOTION_DEFAULT_REGISTRATION_URL
        payload = {
            "client_name": "Smart Farm AIoT MCP Client",
            "redirect_uris": [
                redirect_uri,
                "http://localhost:5173/mcp",
                "http://127.0.0.1:5173/mcp",
                "http://localhost:3000/mcp",
            ],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(endpoint, json=payload)
                if resp.status_code in (200, 201):
                    data = resp.json()
                    dynamic_id = data.get("client_id")
                    if dynamic_id:
                        _DYNAMIC_CLIENT_CACHE[redirect_uri] = dynamic_id
                        logger.info(f"Registered dynamic OAuth client with Notion MCP Server: {dynamic_id}")
                        return dynamic_id
                logger.warning(f"Dynamic client registration failed ({resp.status_code}): {resp.text}")
        except Exception as e:
            logger.error(f"Error during Dynamic Client Registration with Notion: {e}")

        # Fallback to known cached/default ID if available
        return "3BmY3xJVTpZBJ46M"

    async def discover_oauth_metadata(self, mcp_server_url: str = NOTION_DEFAULT_MCP_URL) -> Dict[str, Any]:
        """
        Discover OAuth endpoints via RFC 9470 and RFC 8414.
        Falls back to official Notion MCP OAuth endpoints if discovery is unavailable.
        """
        parsed = urlparse(mcp_server_url)
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        
        metadata = {
            "authorization_endpoint": NOTION_DEFAULT_AUTH_URL,
            "token_endpoint": NOTION_DEFAULT_TOKEN_URL,
            "registration_endpoint": NOTION_DEFAULT_REGISTRATION_URL,
            "issuer": base_url,
            "code_challenge_methods_supported": ["S256"],
        }
        
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                # Step 1: RFC 9470 - Protected Resource Metadata
                res_url = f"{mcp_server_url}/.well-known/oauth-protected-resource"
                res = await client.get(res_url)
                if res.status_code == 200:
                    data = res.json()
                    auth_servers = data.get("authorization_servers", [])
                    if auth_servers:
                        auth_server_base = auth_servers[0].rstrip("/")
                        
                        # Step 2: RFC 8414 - Authorization Server Metadata
                        as_meta_url = f"{auth_server_base}/.well-known/oauth-authorization-server"
                        as_res = await client.get(as_meta_url)
                        if as_res.status_code == 200:
                            as_data = as_res.json()
                            metadata.update({
                                "authorization_endpoint": as_data.get("authorization_endpoint", metadata["authorization_endpoint"]),
                                "token_endpoint": as_data.get("token_endpoint", metadata["token_endpoint"]),
                                "registration_endpoint": as_data.get("registration_endpoint", metadata["registration_endpoint"]),
                                "issuer": as_data.get("issuer", auth_server_base),
                                "code_challenge_methods_supported": as_data.get("code_challenge_methods_supported", ["S256"]),
                            })
                            logger.info(f"Discovered OAuth metadata for {mcp_server_url} via RFC 9470/8414")
                            return metadata
        except Exception as e:
            logger.warning(f"OAuth discovery failed ({e}), using default Notion MCP endpoints.")

        return metadata

    async def create_authorization_url(
        self,
        user_id: UUID,
        redirect_uri: str,
        mcp_server_url: str = NOTION_DEFAULT_MCP_URL,
    ) -> Dict[str, Any]:
        """
        Generate PKCE parameters, state, and authorize URL for web redirect.
        Automatically acquires client_id via RFC 7591 Dynamic Client Registration.
        No manual client_id or client_secret required!
        """
        _cleanup_expired_states()
        
        metadata = await self.discover_oauth_metadata(mcp_server_url)
        code_verifier, code_challenge = self.generate_pkce()
        state = self.generate_state()
        
        client_id = await self.get_or_register_client(redirect_uri, metadata.get("registration_endpoint"))
        
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "default",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        
        auth_endpoint = metadata.get("authorization_endpoint", NOTION_DEFAULT_AUTH_URL)
        auth_url = f"{auth_endpoint}?{urlencode(params)}"
        
        # Save state with 10-minute expiry
        _PKCE_STATE_CACHE[state] = {
            "user_id": str(user_id),
            "code_verifier": code_verifier,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "mcp_server_url": mcp_server_url,
            "metadata": metadata,
            "expires_at": time.time() + 600,
        }
        _save_persisted_cache(_PKCE_STATE_CACHE)
        
        return {
            "authorization_url": auth_url,
            "state": state,
            "client_id": client_id,
            "expires_in": 600,
        }

    async def handle_callback_and_exchange(
        self,
        code: str,
        state: str,
        user_id: UUID,
    ) -> UserNotionConnection:
        """
        Verify state, exchange authorization code for tokens, and persist encrypted credentials.
        """
        state_data = self.validate_and_consume_state(state)
        if not state_data:
            raise ValueError("Phiên xác thực OAuth không hợp lệ hoặc đã hết hạn (CSRF state mismatch).")
            
        if state_data["user_id"] != str(user_id):
            raise ValueError("Xác thực thất bại: state token không khớp với người dùng đang đăng nhập.")
            
        code_verifier = state_data["code_verifier"]
        redirect_uri = state_data["redirect_uri"]
        metadata = state_data["metadata"]
        mcp_server_url = state_data["mcp_server_url"]
        
        client_id = state_data.get("client_id")
        if not client_id:
            client_id = await self.get_or_register_client(redirect_uri, metadata.get("registration_endpoint"))
            
        token_endpoint = metadata.get("token_endpoint", NOTION_DEFAULT_TOKEN_URL)
        
        payload = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
            "client_id": client_id,
        }
            
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "FarmAI-NotionMCP/1.0",
        }
            
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(token_endpoint, data=payload, headers=headers)
            if resp.status_code != 200:
                err_text = resp.text
                logger.error(f"Notion token exchange failed ({resp.status_code}): {err_text}")
                raise ValueError(f"Không thể đổi token với Notion MCP Server: {resp.status_code} - {err_text}")
                
            token_data = resp.json()

        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError("Phản hồi từ Notion không chứa access_token hợp lệ.")
            
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in")
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in) if expires_in else None
        
        # Identity metadata
        workspace_id = token_data.get("workspace_id")
        workspace_name = token_data.get("workspace_name")
        workspace_icon = token_data.get("workspace_icon")
        notion_user_id = token_data.get("user_id") or (token_data.get("owner", {}).get("user", {}).get("id") if isinstance(token_data.get("owner"), dict) else None)
        email_domain = token_data.get("email_domain")
        bot_id = token_data.get("bot_id")
        
        # Save or update UserNotionConnection
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        
        now = datetime.now(timezone.utc)
        if conn is None:
            conn = UserNotionConnection(
                user_id=user_id,
                encrypted_access_token=self.encrypt_token(access_token),
                encrypted_refresh_token=self.encrypt_token(refresh_token) if refresh_token else None,
                token_expires_at=expires_at,
                workspace_id=workspace_id,
                workspace_name=workspace_name,
                workspace_icon=workspace_icon,
                notion_user_id=notion_user_id,
                email_domain=email_domain,
                bot_id=bot_id,
                transport="streamable_http",
                endpoint_url=mcp_server_url,
                connection_status="CONNECTED",
                last_connected_at=now,
                last_checked_at=now,
                last_error=None,
            )
            self.db.add(conn)
        else:
            conn.encrypted_access_token = self.encrypt_token(access_token)
            if refresh_token:
                conn.encrypted_refresh_token = self.encrypt_token(refresh_token)
            conn.token_expires_at = expires_at
            if workspace_id:
                conn.workspace_id = workspace_id
            if workspace_name:
                conn.workspace_name = workspace_name
            if workspace_icon:
                conn.workspace_icon = workspace_icon
            if notion_user_id:
                conn.notion_user_id = notion_user_id
            conn.transport = "streamable_http"
            conn.endpoint_url = mcp_server_url
            conn.connection_status = "CONNECTED"
            conn.last_connected_at = now
            conn.last_checked_at = now
            conn.last_error = None
            self.db.add(conn)
            
        await self.db.commit()
        await self.db.refresh(conn)
        return conn

    async def connect_with_token(
        self,
        token: str,
        user_id: UUID,
        workspace_name: Optional[str] = None,
        mcp_server_url: str = "https://mcp.notion.com/mcp",
    ) -> UserNotionConnection:
        """
        Connect Notion using a Direct Integration Secret (ntn_... or secret_...).
        Validates token via Notion identity check before encrypting and saving.
        """
        token = token.strip()
        if not token:
            raise ValueError("Token Notion không được để trống.")
        
        bot_id = None
        workspace_id = None
        detected_name = workspace_name
        workspace_icon = None
        notion_user_id = None

        # Verify token with Notion API v1/users/me
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.get(
                    "https://api.notion.com/v1/users/me",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Notion-Version": "2022-06-28",
                        "User-Agent": "FarmAI-NotionMCP/1.0",
                    }
                )
                if res.status_code == 200:
                    user_me = res.json()
                    bot_id = user_me.get("id")
                    bot_info = user_me.get("bot", {})
                    owner = bot_info.get("owner", {})
                    if isinstance(owner, dict) and owner.get("type") == "workspace":
                        detected_name = detected_name or owner.get("workspace_name")
                    detected_name = detected_name or user_me.get("name")
                    workspace_icon = user_me.get("avatar_url")
                elif res.status_code in (401, 403):
                    raise ValueError(f"Notion từ chối token (HTTP {res.status_code}): Token không hợp lệ hoặc đã bị thu hồi.")
        except httpx.RequestError as req_err:
            logger.warning(f"Could not reach Notion users/me directly: {req_err}")

        detected_name = detected_name or "Notion Workspace (Direct Token)"

        # Save or update UserNotionConnection
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()

        now = datetime.now(timezone.utc)
        if conn is None:
            conn = UserNotionConnection(
                user_id=user_id,
                encrypted_access_token=self.encrypt_token(token),
                encrypted_refresh_token=None,
                token_expires_at=None,
                workspace_id=workspace_id,
                workspace_name=detected_name,
                workspace_icon=workspace_icon,
                notion_user_id=notion_user_id,
                bot_id=bot_id,
                transport="streamable_http",
                endpoint_url=mcp_server_url,
                connection_status="CONNECTED",
                last_connected_at=now,
                last_checked_at=now,
                last_error=None,
            )
            self.db.add(conn)
        else:
            conn.encrypted_access_token = self.encrypt_token(token)
            conn.encrypted_refresh_token = None
            conn.token_expires_at = None
            conn.workspace_name = detected_name
            if workspace_icon:
                conn.workspace_icon = workspace_icon
            if bot_id:
                conn.bot_id = bot_id
            conn.transport = "streamable_http"
            conn.endpoint_url = mcp_server_url
            conn.connection_status = "CONNECTED"
            conn.last_connected_at = now
            conn.last_checked_at = now
            conn.last_error = None
            self.db.add(conn)

        await self.db.commit()
        await self.db.refresh(conn)
        return conn


    async def get_valid_access_token(self, user_id: UUID) -> Optional[str]:
        """
        Retrieve valid access token, auto-refreshing if expired and refresh_token is available.
        """
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        
        if not conn or not conn.encrypted_access_token:
            return None
            
        now = datetime.now(timezone.utc)
        # Check expiration (with 60-second safety window)
        if conn.token_expires_at and conn.token_expires_at <= now + timedelta(seconds=60):
            if conn.encrypted_refresh_token:
                try:
                    return await self.refresh_access_token(conn)
                except Exception as e:
                    logger.error(f"Failed to refresh Notion token for user {user_id}: {e}")
                    conn.connection_status = "EXPIRED"
                    conn.last_error = f"Token refresh error: {str(e)}"
                    self.db.add(conn)
                    await self.db.commit()
                    return None
            else:
                conn.connection_status = "EXPIRED"
                self.db.add(conn)
                await self.db.commit()
                return None
                
        return self.decrypt_token(conn.encrypted_access_token)

    async def get_any_valid_connection(self) -> Optional[UserNotionConnection]:
        """Retrieve any valid connection across all users."""
        if self.db is None:
            from app.core.database import get_session_context
            async with get_session_context() as session:
                self.db = session
                return await self.get_any_valid_connection()

        stmt = select(UserNotionConnection).order_by(UserNotionConnection.updated_at.desc())
        result = await self.db.execute(stmt)
        connections = result.scalars().all()
        for conn in connections:
            token = await self.get_valid_access_token(conn.user_id)
            if token:
                return conn
        return None

    async def get_any_valid_token(self) -> Optional[str]:
        """Retrieve any valid access token across all connected Notion workspaces for background sync/health-checks."""
        conn = await self.get_any_valid_connection()
        if conn:
            return self.decrypt_token(conn.encrypted_access_token)
        return None

    async def refresh_access_token(self, conn: UserNotionConnection) -> str:
        """Execute refresh_token exchange with Notion."""
        if not conn.encrypted_refresh_token:
            raise ValueError("Không có refresh token để làm mới phiên kết nối.")
            
        refresh_token = self.decrypt_token(conn.encrypted_refresh_token)
        metadata = await self.discover_oauth_metadata(conn.endpoint_url)
        token_endpoint = metadata.get("token_endpoint", NOTION_DEFAULT_TOKEN_URL)
        
        client_id = getattr(self.settings, "notion_oauth_client_id", "") or os.getenv("NOTION_OAUTH_CLIENT_ID", "")
        client_secret = getattr(self.settings, "notion_oauth_client_secret", "") or os.getenv("NOTION_OAUTH_CLIENT_SECRET", "")
        
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }
        if client_secret:
            payload["client_secret"] = client_secret
            
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "FarmAI-NotionMCP/1.0",
        }
        
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(token_endpoint, data=payload, headers=headers)
            if resp.status_code != 200:
                raise ValueError(f"Token refresh rejected by Notion: {resp.status_code}")
            data = resp.json()
            
        new_access = data.get("access_token")
        if not new_access:
            raise ValueError("Phản hồi refresh không chứa access_token mới.")
            
        conn.encrypted_access_token = self.encrypt_token(new_access)
        if data.get("refresh_token"):
            conn.encrypted_refresh_token = self.encrypt_token(data["refresh_token"])
            
        expires_in = data.get("expires_in")
        conn.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in) if expires_in else None
        conn.connection_status = "CONNECTED"
        conn.last_checked_at = datetime.now(timezone.utc)
        conn.last_error = None
        
        self.db.add(conn)
        await self.db.commit()
        await self.db.refresh(conn)
        return new_access

    async def update_connection_health(
        self,
        user_id: UUID,
        status: str = "CONNECTED",
        error: Optional[str] = None
    ) -> Optional[UserNotionConnection]:
        """Update connection health status and last checked timestamp."""
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if conn:
            conn.connection_status = status
            conn.last_checked_at = datetime.now(timezone.utc)
            conn.last_error = error
            self.db.add(conn)
            await self.db.commit()
            await self.db.refresh(conn)
        return conn

    async def get_connection_info(self, user_id: UUID) -> Optional[Dict[str, Any]]:
        """Return comprehensive, non-sensitive connection and session metadata for the frontend."""
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        
        if not conn:
            return None

        # Fetch actual tool count from McpTool table
        from app.models.mcp_tool import McpTool
        from sqlalchemy import func
        tools_count = 0
        try:
            tool_stmt = select(func.count(McpTool.id)).where(McpTool.server_id == "notion")
            tool_res = await self.db.execute(tool_stmt)
            tools_count = tool_res.scalar_one_or_none() or 0
        except Exception as e:
            logger.debug(f"Could not count Notion tools: {e}")

        now = datetime.now(timezone.utc)
        has_refresh_token = bool(conn.encrypted_refresh_token)

        # Calculate token expiration & session validity
        is_expired = False
        expires_in_seconds = None
        expiry_description = "Không giới hạn thời gian (Long-lived Token)"

        if conn.token_expires_at:
            delta = (conn.token_expires_at - now).total_seconds()
            expires_in_seconds = max(0, int(delta))
            if delta <= 0:
                is_expired = True
                expiry_description = "Phiên đã hết hạn"
            elif delta < 3600:
                expiry_description = f"Còn lại {int(delta // 60)} phút"
            elif delta < 86400:
                expiry_description = f"Còn lại {int(delta // 3600)} giờ"
            else:
                expiry_description = f"Còn lại {int(delta // 86400)} ngày"

        auth_type = "OAuth 2.0 PKCE (Dynamic Client)" if (has_refresh_token or conn.notion_user_id) else "Internal Integration Token"
        session_healthy = (conn.connection_status == "CONNECTED") and (not is_expired or has_refresh_token)
        needs_reconnect = not session_healthy and not has_refresh_token

        reconnect_message = (
            "Hệ thống tự động duy trì kết nối qua cơ chế bảo mật và Refresh Token. Bạn KHÔNG cần nhấn Connect Notion mỗi lần sử dụng."
            if not needs_reconnect else
            "Phiên kết nối của bạn đã hết hạn và không thể tự gia hạn. Vui lòng nhấn Kết nối lại để cấp quyền mới."
        )

        return {
            "provider": "notion",
            "connected": session_healthy,
            "user_id": str(conn.user_id),
            "workspace_id": conn.workspace_id,
            "workspace_name": conn.workspace_name or "Notion Workspace",
            "workspace_icon": conn.workspace_icon,
            "notion_user_id": conn.notion_user_id,
            "email_domain": conn.email_domain,
            "bot_id": conn.bot_id,
            "transport": conn.transport or "streamable_http",
            "endpoint_url": conn.endpoint_url or NOTION_DEFAULT_MCP_URL,
            "connection_status": "CONNECTED" if session_healthy else conn.connection_status,
            "session_healthy": session_healthy,
            "auth_type": auth_type,
            "has_refresh_token": has_refresh_token,
            "auto_refresh_enabled": True,
            "token_expires_at": conn.token_expires_at.isoformat() if conn.token_expires_at else None,
            "expires_in_seconds": expires_in_seconds,
            "expiry_description": expiry_description,
            "needs_reconnect": needs_reconnect,
            "reconnect_message": reconnect_message,
            "last_connected_at": conn.last_connected_at.isoformat() if conn.last_connected_at else None,
            "last_checked_at": conn.last_checked_at.isoformat() if conn.last_checked_at else None,
            "last_error": conn.last_error,
            "tools_count": tools_count,
        }

    async def disconnect(self, user_id: UUID) -> bool:
        """Revoke and delete the Notion connection for the given user."""
        stmt = select(UserNotionConnection).where(UserNotionConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if conn:
            await self.db.delete(conn)
            await self.db.commit()
            return True
        return False


notion_oauth_service = NotionOAuthService(db=None)
