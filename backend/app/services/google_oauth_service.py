"""
Google OAuth 2.0 Service for Gmail API & Google Drive MCP.
Handles Web Server OAuth 2.0 Flow, Token Encryption (AES-Fernet),
Token Refresh, Identity Discovery, and Scope Management.
"""

import base64
import hashlib
import json
import logging
import os
import secrets
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse
from uuid import UUID

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.user_google_connection import UserGoogleConnection

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_DRIVE_MCP_URL = "https://drivemcp.googleapis.com/mcp/v1"

# Official Scopes
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"

DEFAULT_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    GMAIL_SEND_SCOPE,
    DRIVE_READONLY_SCOPE,
    DRIVE_FILE_SCOPE,
]

_GOOGLE_STATE_CACHE: Dict[str, Dict[str, Any]] = {}


def _get_google_cache_file() -> Path:
    base_dir = Path(__file__).resolve().parent.parent.parent
    storage_dir = base_dir / "storage"
    if storage_dir.exists():
        return storage_dir / "google_oauth_cache.json"
    return Path(tempfile.gettempdir()) / "smartfarm_google_oauth_cache.json"


def _load_persisted_google_cache() -> Dict[str, Dict[str, Any]]:
    cache_file = _get_google_cache_file()
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as e:
            logger.debug(f"Could not read Google cache file: {e}")
    return {}


def _save_persisted_google_cache(cache: Dict[str, Dict[str, Any]]) -> None:
    cache_file = _get_google_cache_file()
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception as e:
        logger.debug(f"Could not save Google cache file: {e}")


def _cleanup_expired_google_states() -> None:
    now = time.time()
    disk_data = _load_persisted_google_cache()
    if disk_data:
        _GOOGLE_STATE_CACHE.update(disk_data)

    expired = [k for k, v in _GOOGLE_STATE_CACHE.items() if v.get("expires_at", 0) < now]
    for k in expired:
        _GOOGLE_STATE_CACHE.pop(k, None)

    _save_persisted_google_cache(_GOOGLE_STATE_CACHE)


class GoogleOAuthService:
    """Manages Google OAuth 2.0 authentication, tokens, and multi-tenant security."""

    def __init__(self, db: Optional[AsyncSession] = None):
        self.db = db
        self.settings = get_settings()
        self._fernet = self._init_fernet()

    def _init_fernet(self) -> Fernet:
        raw_key = getattr(self.settings, "secret_key", "smartfarm-default-secret-key-32b")
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).digest()
        urlsafe_key = base64.urlsafe_b64encode(key_hash)
        return Fernet(urlsafe_key)

    def encrypt_token(self, token: str) -> str:
        if not token:
            return ""
        return self._fernet.encrypt(token.encode("utf-8")).decode("utf-8")

    def decrypt_token(self, encrypted_token: str) -> str:
        if not encrypted_token:
            return ""
        return self._fernet.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")

    def get_client_credentials(self) -> Tuple[str, str]:
        """Get Google Client ID and Client Secret from config or environment."""
        client_id = (
            getattr(self.settings, "google_client_id", None)
            or os.getenv("GOOGLE_CLIENT_ID")
            or ""
        ).strip()
        client_secret = (
            getattr(self.settings, "google_client_secret", None)
            or os.getenv("GOOGLE_CLIENT_SECRET")
            or ""
        ).strip()
        return client_id, client_secret

    @classmethod
    def validate_and_consume_state(cls, state: str) -> Optional[Dict[str, Any]]:
        _cleanup_expired_google_states()
        data = _GOOGLE_STATE_CACHE.pop(state, None)
        if not data:
            disk_data = _load_persisted_google_cache()
            data = disk_data.pop(state, None)
            if data:
                _save_persisted_google_cache(disk_data)
        else:
            _save_persisted_google_cache(_GOOGLE_STATE_CACHE)
        return data

    async def create_authorization_url(
        self,
        user_id: UUID,
        redirect_uri: str,
        requested_scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Generate Google OAuth 2.0 authorization URL with offline access and CSRF protection.
        """
        client_id, client_secret = self.get_client_credentials()
        if not client_id:
            raise ValueError(
                "Chưa cấu hình GOOGLE_CLIENT_ID trong hệ thống (.env). "
                "Vui lòng cấu hình OAuth Client trong Google Cloud Console trước khi kết nối."
            )

        _cleanup_expired_google_states()
        state = secrets.token_hex(24)
        scopes = requested_scopes or DEFAULT_SCOPES

        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes),
            "access_type": "offline",  # Crucial for receiving Refresh Token
            "prompt": "consent",        # Forces consent screen to ensure Refresh Token is provided
            "state": state,
            "include_granted_scopes": "true",
        }

        auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

        state_record = {
            "user_id": str(user_id),
            "redirect_uri": redirect_uri,
            "scopes": scopes,
            "expires_at": time.time() + 600,
        }
        _GOOGLE_STATE_CACHE[state] = state_record
        _save_persisted_google_cache(_GOOGLE_STATE_CACHE)

        return {
            "authorization_url": auth_url,
            "state": state,
            "client_id": client_id,
            "scopes": scopes,
            "expires_in": 600,
        }

    async def handle_callback_and_exchange(
        self,
        code: str,
        state: str,
        user_id: UUID,
    ) -> UserGoogleConnection:
        """
        Exchange authorization code for tokens, fetch user identity, and save encrypted credentials.
        """
        state_data = self.validate_and_consume_state(state)
        if not state_data:
            raise ValueError("Phiên xác thực Google OAuth không hợp lệ hoặc đã hết hạn (CSRF state mismatch).")

        if state_data["user_id"] != str(user_id):
            raise ValueError("Xác thực thất bại: state token không khớp với người dùng đang đăng nhập.")

        redirect_uri = state_data["redirect_uri"]
        client_id, client_secret = self.get_client_credentials()
        if not client_id or not client_secret:
            raise ValueError("Thiếu GOOGLE_CLIENT_ID hoặc GOOGLE_CLIENT_SECRET để hoàn tất trao đổi token.")

        payload = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "FarmAI-GoogleWorkspace/1.0",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=payload, headers=headers)
            if resp.status_code != 200:
                err_text = resp.text
                logger.error(f"Google token exchange failed ({resp.status_code}): {err_text}")
                raise ValueError(f"Không thể đổi token với Google: {resp.status_code} - {err_text}")
            token_data = resp.json()

        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in", 3600)
        granted_scope_str = token_data.get("scope", "")
        granted_scopes = granted_scope_str.split(" ") if granted_scope_str else []

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=expires_in)

        # Fetch Google User Identity
        google_email = None
        google_name = None
        google_picture = None
        google_user_id = None
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                ui_resp = await client.get(
                    GOOGLE_USERINFO_URL,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                if ui_resp.status_code == 200:
                    ui_data = ui_resp.json()
                    google_email = ui_data.get("email")
                    google_name = ui_data.get("name")
                    google_picture = ui_data.get("picture")
                    google_user_id = ui_data.get("sub")
        except Exception as e:
            logger.warning(f"Could not fetch Google userinfo: {e}")

        has_gmail = GMAIL_SEND_SCOPE in granted_scopes
        has_drive = (DRIVE_READONLY_SCOPE in granted_scopes) or (DRIVE_FILE_SCOPE in granted_scopes)

        # Upsert database record
        stmt = select(UserGoogleConnection).where(UserGoogleConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()

        if not conn:
            conn = UserGoogleConnection(
                user_id=user_id,
                encrypted_access_token=self.encrypt_token(access_token),
                encrypted_refresh_token=self.encrypt_token(refresh_token) if refresh_token else None,
                token_expires_at=expires_at,
                google_email=google_email,
                google_user_id=google_user_id,
                google_name=google_name,
                google_picture=google_picture,
                granted_scopes=granted_scopes,
                has_gmail_send=has_gmail,
                has_drive_access=has_drive,
                gmail_status="CONNECTED" if has_gmail else "DISCONNECTED",
                drive_status="CONNECTED" if has_drive else "DISCONNECTED",
                drive_endpoint_url=GOOGLE_DRIVE_MCP_URL,
                transport="streamable_http",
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
            if google_email:
                conn.google_email = google_email
            if google_name:
                conn.google_name = google_name
            if google_picture:
                conn.google_picture = google_picture
            if google_user_id:
                conn.google_user_id = google_user_id
            # Accumulate scopes rather than overwriting
            existing_scopes = set(conn.granted_scopes or [])
            existing_scopes.update(granted_scopes)
            conn.granted_scopes = list(existing_scopes)

            conn.has_gmail_send = conn.has_gmail_send or has_gmail
            conn.has_drive_access = conn.has_drive_access or has_drive

            if has_gmail:
                conn.gmail_status = "CONNECTED"
            if has_drive and conn.drive_status not in ("BLOCKED_PREVIEW", "ERROR"):
                conn.drive_status = "CONNECTED"
            conn.last_connected_at = now
            conn.last_checked_at = now
            conn.last_error = None
            self.db.add(conn)

        await self.db.commit()
        await self.db.refresh(conn)
        return conn

    async def get_valid_access_token(self, user_id: UUID, service: str = "gmail") -> Optional[str]:
        """
        Retrieve valid Google access token for user, automatically refreshing via refresh_token if expired.
        """
        if self.db is None:
            from app.core.database import get_session_context
            async with get_session_context() as session:
                self.db = session
                return await self.get_valid_access_token(user_id, service=service)

        stmt = select(UserGoogleConnection).where(UserGoogleConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if not conn or not conn.encrypted_access_token:
            return None

        # Check permission scope
        if service == "gmail" and not conn.has_gmail_send:
            return None
        if service == "drive" and not conn.has_drive_access:
            return None

        now = datetime.now(timezone.utc)
        # Refresh if expires in less than 60 seconds
        if conn.token_expires_at and conn.token_expires_at <= now + timedelta(seconds=60):
            if conn.encrypted_refresh_token:
                try:
                    return await self.refresh_access_token(conn)
                except Exception as e:
                    logger.error(f"Failed to refresh Google token for user {user_id}: {e}")
                    if service == "gmail":
                        conn.gmail_status = "EXPIRED"
                    if service == "drive":
                        conn.drive_status = "EXPIRED"
                    conn.last_error = f"Token refresh error: {str(e)}"
                    self.db.add(conn)
                    await self.db.commit()
                    return None
            else:
                if service == "gmail":
                    conn.gmail_status = "EXPIRED"
                if service == "drive":
                    conn.drive_status = "EXPIRED"
                self.db.add(conn)
                await self.db.commit()
                return None

        return self.decrypt_token(conn.encrypted_access_token)

    async def get_valid_token(self, user_id: UUID, service: str = "drive") -> Optional[str]:
        """Convenience alias for get_valid_access_token used by MCP agent handlers."""
        return await self.get_valid_access_token(user_id, service=service)

    async def get_any_valid_token(self, service: str = "drive") -> Optional[str]:
        """Retrieve any valid access token across all connected users for background sync/health-checks."""
        if self.db is None:
            from app.core.database import get_session_context
            async with get_session_context() as session:
                self.db = session
                return await self.get_any_valid_token(service=service)

        stmt = select(UserGoogleConnection).order_by(UserGoogleConnection.updated_at.desc())
        result = await self.db.execute(stmt)
        connections = result.scalars().all()
        for conn in connections:
            token = await self.get_valid_access_token(conn.user_id, service=service)
            if token:
                return token
        return None

    async def refresh_access_token(self, conn: UserGoogleConnection) -> str:
        """Execute refresh_token exchange with Google OAuth token endpoint."""
        if not conn.encrypted_refresh_token:
            raise ValueError("Không có refresh token để làm mới phiên Google.")

        refresh_token = self.decrypt_token(conn.encrypted_refresh_token)
        client_id, client_secret = self.get_client_credentials()
        if not client_id or not client_secret:
            raise ValueError("Thiếu GOOGLE_CLIENT_ID hoặc GOOGLE_CLIENT_SECRET để refresh token.")

        payload = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=payload)
            if resp.status_code != 200:
                raise ValueError(f"Google refresh token rejected: {resp.status_code} - {resp.text}")
            data = resp.json()

        new_access = data.get("access_token")
        if not new_access:
            raise ValueError("Google refresh response không chứa access_token mới.")

        conn.encrypted_access_token = self.encrypt_token(new_access)
        expires_in = data.get("expires_in", 3600)
        conn.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        conn.last_checked_at = datetime.now(timezone.utc)
        conn.last_error = None

        self.db.add(conn)
        await self.db.commit()
        await self.db.refresh(conn)
        return new_access

    async def get_connection_info(self, user_id: UUID) -> Optional[Dict[str, Any]]:
        """Return safe, non-sensitive connection and health metadata for the frontend."""
        stmt = select(UserGoogleConnection).where(UserGoogleConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if not conn:
            return None

        # Count Drive tools in McpTool table
        from app.models.mcp_tool import McpTool
        from sqlalchemy import func
        drive_tools_count = 0
        try:
            stmt_t = select(func.count(McpTool.id)).where(McpTool.server_id == "google_drive")
            res_t = await self.db.execute(stmt_t)
            drive_tools_count = res_t.scalar_one_or_none() or 0
        except Exception:
            pass

        now = datetime.now(timezone.utc)
        has_refresh_token = bool(conn.encrypted_refresh_token)
        is_expired = False
        expires_in_seconds = None
        expiry_description = "Đang hoạt động (Tự động làm mới qua Refresh Token)"

        if conn.token_expires_at:
            delta = (conn.token_expires_at - now).total_seconds()
            expires_in_seconds = max(0, int(delta))
            if delta <= 0:
                is_expired = True
                expiry_description = "Access token hết hạn"
            else:
                expiry_description = f"Token còn hiệu lực: {int(delta // 60)} phút (Auto-Refresh)"

        gmail_healthy = conn.has_gmail_send and (not is_expired or has_refresh_token) and conn.gmail_status != "EXPIRED"
        drive_healthy = conn.has_drive_access and (not is_expired or has_refresh_token) and conn.drive_status != "EXPIRED"

        return {
            "provider": "google",
            "connected": gmail_healthy or drive_healthy,
            "google_email": conn.google_email,
            "google_name": conn.google_name,
            "google_picture": conn.google_picture,
            "has_gmail_send": conn.has_gmail_send,
            "has_drive_access": conn.has_drive_access,
            "gmail_status": "CONNECTED" if gmail_healthy else conn.gmail_status,
            "drive_status": "CONNECTED" if drive_healthy else conn.drive_status,
            "drive_endpoint_url": conn.drive_endpoint_url,
            "transport": conn.transport,
            "granted_scopes": conn.granted_scopes,
            "has_refresh_token": has_refresh_token,
            "auto_refresh_enabled": True,
            "token_expires_at": conn.token_expires_at.isoformat() if conn.token_expires_at else None,
            "expires_in_seconds": expires_in_seconds,
            "expiry_description": expiry_description,
            "drive_tools_count": drive_tools_count,
            "last_connected_at": conn.last_connected_at.isoformat() if conn.last_connected_at else None,
            "last_checked_at": conn.last_checked_at.isoformat() if conn.last_checked_at else None,
            "last_error": conn.last_error,
        }

    async def update_drive_status(self, user_id: UUID, status: str, error: Optional[str] = None) -> None:
        """Update Drive MCP connection state (e.g. BLOCKED_PREVIEW, CONNECTED, ERROR)."""
        stmt = select(UserGoogleConnection).where(UserGoogleConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if conn:
            conn.drive_status = status
            conn.last_checked_at = datetime.now(timezone.utc)
            conn.last_error = error
            self.db.add(conn)
            await self.db.commit()

    async def disconnect(self, user_id: UUID) -> bool:
        """Revoke and remove Google connection credentials."""
        stmt = select(UserGoogleConnection).where(UserGoogleConnection.user_id == user_id)
        result = await self.db.execute(stmt)
        conn = result.scalar_one_or_none()
        if conn:
            # Optionally revoke token with Google
            try:
                token = self.decrypt_token(conn.encrypted_access_token)
                if token:
                    async with httpx.AsyncClient(timeout=5.0) as client:
                        await client.post(f"https://oauth2.googleapis.com/revoke?token={token}")
            except Exception as e:
                logger.debug(f"Failed to revoke token with Google: {e}")

            await self.db.delete(conn)
            await self.db.commit()
            return True
        return False


# Singleton instance for direct service operations
google_oauth_service = GoogleOAuthService()
