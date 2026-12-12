"""
Authentication service handling user registration, login, password reset (OTP + token),
Google SSO OAuth, and token management.
"""

import asyncio
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import email.utils
import json
import re
import secrets
import smtplib
import time
from jose import JWTError, jwt
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException, status
import httpx
import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    AlreadyExistsException,
    UnauthorizedException,
)
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    decode_token,
)
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import TokenResponse, UserCreate, UserResponse
from app.services.notification_service import email_sandbox

logger = get_logger(__name__)
settings = get_settings()

# In-memory fallback store for OTP/reset tokens when Redis is unavailable (e.g. unit tests)
_MEMORY_RESET_STORE: Dict[str, Tuple[str, float]] = {}
RESET_TTL_SECONDS = 900  # 15 minutes


async def _set_reset_key(key: str, value: str, ttl: int = RESET_TTL_SECONDS) -> None:
    """Save a key-value pair in Redis (with in-memory fallback) with TTL."""
    _MEMORY_RESET_STORE[key] = (value, time.time() + ttl)
    try:
        client = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2.0)
        try:
            await client.setex(key, ttl, value)
        finally:
            await client.aclose()
    except Exception as exc:
        logger.debug("Redis unavailable for _set_reset_key, using memory store", key=key, error=str(exc))


async def _get_reset_key(key: str) -> Optional[str]:
    """Retrieve a value from Redis (or in-memory fallback if expired/unavailable)."""
    try:
        client = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2.0)
        try:
            val = await client.get(key)
            if val is not None:
                return val
        finally:
            await client.aclose()
    except Exception as exc:
        logger.debug("Redis unavailable for _get_reset_key, checking memory store", key=key, error=str(exc))

    entry = _MEMORY_RESET_STORE.get(key)
    if entry:
        val, expires_at = entry
        if time.time() <= expires_at:
            return val
        _MEMORY_RESET_STORE.pop(key, None)
    return None


async def _delete_reset_keys(*keys: str) -> None:
    """Delete one or more keys from Redis and memory store."""
    for k in keys:
        _MEMORY_RESET_STORE.pop(k, None)
    try:
        client = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2.0)
        try:
            if keys:
                await client.delete(*keys)
        finally:
            await client.aclose()
    except Exception as exc:
        logger.debug("Redis unavailable for _delete_reset_keys", error=str(exc))


def _build_password_reset_html(
    full_name: str,
    username: str,
    otp: str,
    reset_url: str,
) -> str:
    """Render a clean, professional HTML email for password reset OTP & direct reset link."""
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Mã xác thực đặt lại mật khẩu — SATY Smart Farm</title>
</head>
<body style="margin:0;padding:0;background-color:#0f172a;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#f8fafc;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#0f172a;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;background-color:#1e293b;border:1px solid #334155;border-radius:16px;overflow:hidden;box-shadow:0 20px 25px -5px rgba(0,0,0,0.4);">
          <!-- Header -->
          <tr>
            <td style="background:linear-gradient(135deg,#10b981,#3b82f6);padding:24px;text-align:center;">
              <h1 style="margin:0;font-size:20px;font-weight:700;color:#ffffff;letter-spacing:-0.3px;">
                🌱 SATY Smart Farm AIoT
              </h1>
              <p style="margin:4px 0 0;font-size:12px;color:rgba(255,255,255,0.9);">
                Yêu cầu khôi phục mật khẩu tài khoản
              </p>
            </td>
          </tr>
          <!-- Body -->
          <tr>
            <td style="padding:28px 24px;">
              <p style="margin:0 0 12px;font-size:14px;color:#e2e8f0;">
                Xin chào <strong>{full_name or username}</strong> (tài khoản: <code style="color:#34d399;">{username}</code>),
              </p>
              <p style="margin:0 0 20px;font-size:13px;line-height:1.6;color:#94a3b8;">
                Hệ thống vừa nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn. Vui lòng sử dụng mã xác thực OTP gồm 6 chữ số dưới đây:
              </p>

              <!-- OTP Box -->
              <div style="background-color:#0f172a;border:1px dashed #10b981;border-radius:12px;padding:18px;text-align:center;margin:0 0 22px;">
                <div style="font-size:11px;text-transform:uppercase;letter-spacing:1.5px;color:#94a3b8;margin-bottom:6px;">
                  Mã xác thực OTP (Hiệu lực 15 phút)
                </div>
                <div style="font-size:32px;font-weight:800;letter-spacing:8px;color:#34d399;font-family:'Courier New',monospace;">
                  {otp}
                </div>
              </div>

              <p style="margin:0 0 16px;font-size:13px;line-height:1.6;color:#94a3b8;text-align:center;">
                Hoặc bạn có thể nhấn trực tiếp vào nút bên dưới để mở trang đặt lại mật khẩu:
              </p>

              <!-- CTA Button -->
              <div style="text-align:center;margin:0 0 24px;">
                <a href="{reset_url}" style="display:inline-block;background-color:#10b981;color:#0f172a;font-weight:700;font-size:14px;text-decoration:none;padding:12px 28px;border-radius:10px;">
                  Đổi mật khẩu ngay
                </a>
              </div>

              <p style="margin:0;font-size:12px;line-height:1.5;color:#64748b;border-top:1px solid #334155;padding-top:16px;">
                Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email này. Tài khoản của bạn vẫn an toàn.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _send_smtp_email_sync(
    recipient_email: str,
    subject: str,
    html_body: str,
) -> None:
    """Send an HTML email over SMTP synchronously (called inside asyncio.to_thread)."""
    smtp_host = settings.smtp_host or "smtp.gmail.com"
    smtp_port = int(settings.smtp_port or 587)
    smtp_user = (settings.smtp_username or "").strip()
    smtp_pass = (settings.smtp_password or "").strip()
    from_email = (settings.smtp_from_email or smtp_user or "smartfarm@example.com").strip()

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = email.utils.formataddr(("SATY Smart Farm AIoT", from_email))
    msg["To"] = recipient_email
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    if not smtp_user or not smtp_pass:
        logger.warning("SMTP credentials not configured; email recorded in sandbox only", recipient=recipient_email)
        return

    from app.services.email_test_guard import reserve_email, finish_email
    receipt = reserve_email(recipient_email, subject, html_body)
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            refused = server.sendmail(from_email, [recipient_email], msg.as_string())
            if refused:
                raise RuntimeError("SMTP recipient refused")
        finish_email(receipt, "smtp_accepted")
    except Exception:
        finish_email(receipt, "failed")
        raise


class AuthService:
    """Service for authentication operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)

    def _issue_tokens(self, user: User, session_exp: Optional[int] = None, include_user: bool = False) -> TokenResponse:
        session_exp = session_exp or int(time.time()) + settings.jwt_session_expire_minutes * 60
        if session_exp <= time.time():
            raise UnauthorizedException("Login session expired; please sign in again")
        access = create_access_token({"sub": str(user.id), "role": user.role, "session_exp": session_exp})
        refresh = create_refresh_token({"sub": str(user.id), "session_exp": session_exp})
        return TokenResponse(
            access_token=access, refresh_token=refresh,
            expires_in=max(0, int(jwt.get_unverified_claims(access)["exp"]) - int(time.time())),
            session_expires_at=session_exp,
            user=UserResponse.model_validate(user) if include_user else None,
        )

    async def register(self, user_data: UserCreate) -> UserResponse:
        """Register a new user."""
        existing_user = await self.user_repo.get_by_username(user_data.username)
        if existing_user:
            raise AlreadyExistsException("User", "username", user_data.username)

        existing_email = await self.user_repo.get_by_email(user_data.email)
        if existing_email:
            raise AlreadyExistsException("User", "email", user_data.email)

        farm = Farm(
            name=user_data.farm_name or "SATY Smart Farm",
            location=user_data.farm_location or "Việt Nam",
        )
        self.db.add(farm)
        await self.db.flush()

        user = User(
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            hashed_password=hash_password(user_data.password),
            role=user_data.role,
            farm_id=farm.id,
        )
        user = await self.user_repo.create(user)
        logger.info("User registered", username=user.username)
        return UserResponse.model_validate(user)

    async def login(self, username: str, password: str) -> TokenResponse:
        """Authenticate user and return tokens."""
        if "@" in username:
            user = await self.user_repo.get_by_email(username)
        else:
            user = await self.user_repo.get_by_username(username)

        if not user:
            raise UnauthorizedException("Invalid email/username or password")

        if not verify_password(password, user.hashed_password):
            raise UnauthorizedException("Invalid email/username or password")

        if not user.is_active:
            raise UnauthorizedException("Account is deactivated")

        logger.info("User logged in", username=user.username)
        return self._issue_tokens(user, include_user=True)

    async def refresh_tokens(self, refresh_token_str: str) -> TokenResponse:
        """Refresh access token using a valid refresh token."""
        try:
            payload = decode_token(refresh_token_str)
        except JWTError:
            raise UnauthorizedException("Invalid or expired refresh token")
        user_id = payload.get("sub") if payload.get("type") == "refresh" else None
        if not user_id:
            raise UnauthorizedException("Invalid refresh token")

        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise UnauthorizedException("User not found")
        if not user.is_active:
            raise UnauthorizedException("Account is deactivated")

        return self._issue_tokens(user, session_exp=payload["session_exp"])

    # ── Forgot Password (Username + Email + 6-digit OTP + Reset Token) ────

    async def forgot_password(
        self,
        username: str,
        email: str,
        frontend_origin: str = "http://localhost:3000",
    ) -> Dict[str, Any]:
        """
        Verify matching (username, email), generate 6-digit OTP & reset_token,
        persist in Redis with 15m TTL, and send HTML email via SMTP.
        """
        clean_username = username.strip()
        clean_email = email.strip().lower()

        user = await self.user_repo.get_by_username(clean_username)
        if not user:
            # Case-insensitive fallback lookup
            res = await self.db.execute(
                select(User).where(func.lower(User.username) == clean_username.lower())
            )
            user = res.scalars().first()

        if not user or not user.email or user.email.strip().lower() != clean_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tên tài khoản hoặc email không chính xác, vui lòng kiểm tra lại.",
            )

        otp = f"{secrets.randbelow(900000) + 100000:06d}"
        reset_token = secrets.token_urlsafe(32)

        otp_key = f"pwd_reset_otp:{user.username.lower()}"
        token_key = f"pwd_reset_token:{reset_token}"

        await _set_reset_key(
            otp_key,
            json.dumps({"otp": otp, "token": reset_token, "username": user.username}),
            ttl=RESET_TTL_SECONDS,
        )
        await _set_reset_key(token_key, user.username, ttl=RESET_TTL_SECONDS)

        base_url = frontend_origin.rstrip("/") or "http://localhost:3000"
        reset_url = f"{base_url}/reset-password?token={reset_token}"
        subject = f"[SATY Smart Farm] Mã xác thực OTP khôi phục mật khẩu: {otp}"
        html_body = _build_password_reset_html(
            full_name=user.full_name,
            username=user.username,
            otp=otp,
            reset_url=reset_url,
        )

        # Record in sandbox for testing & audit observability
        email_sandbox.record(
            delivery_id=f"pwd_reset_{secrets.token_hex(6)}",
            recipient=user.email,
            subject=subject,
            html_body=html_body,
            headers={"X-OTP": otp, "X-Reset-Token": reset_token, "X-Username": user.username},
        )

        # Send via SMTP in background thread
        try:
            await asyncio.to_thread(_send_smtp_email_sync, user.email, subject, html_body)
            logger.info("Password reset OTP email dispatched via SMTP", username=user.username, email=user.email)
        except Exception as smtp_err:
            logger.warning(
                "SMTP send encountered an error (OTP still valid in Redis/sandbox)",
                username=user.username,
                email=user.email,
                error=str(smtp_err),
            )

        return {
            "message": "Mã xác thực đã được gửi tới email của bạn.",
        }

    async def verify_reset_otp(self, username: str, otp: str) -> Dict[str, Any]:
        """Verify 6-digit OTP in Redis and return the associated reset_token."""
        clean_username = username.strip().lower()
        clean_otp = otp.strip()

        otp_key = f"pwd_reset_otp:{clean_username}"
        raw = await _get_reset_key(otp_key)
        if not raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mã xác thực OTP không tồn tại hoặc đã hết hạn (15 phút).",
            )

        try:
            payload = json.loads(raw)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Dữ liệu xác thực OTP không hợp lệ.",
            )

        stored_otp = str(payload.get("otp", ""))
        reset_token = str(payload.get("token", ""))

        if not stored_otp or not secrets.compare_digest(stored_otp, clean_otp):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mã xác thực OTP không chính xác, vui lòng kiểm tra lại.",
            )

        return {
            "valid": True,
            "reset_token": reset_token,
            "message": "Xác thực mã OTP thành công.",
        }

    async def reset_password(
        self,
        new_password: str,
        reset_token: Optional[str] = None,
        username: Optional[str] = None,
        otp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Reset user password using either reset_token (from email link / step 2)
        or (username + otp) directly.
        """
        target_username: Optional[str] = None
        effective_token: Optional[str] = reset_token.strip() if reset_token else None

        if effective_token:
            token_key = f"pwd_reset_token:{effective_token}"
            target_username = await _get_reset_key(token_key)
            if not target_username:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Phiên đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.",
                )
        elif username and otp:
            verified = await self.verify_reset_otp(username=username, otp=otp)
            effective_token = verified["reset_token"]
            target_username = username.strip()
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vui lòng cung cấp mã OTP hoặc token đặt lại mật khẩu.",
            )

        user = await self.user_repo.get_by_username(target_username)
        if not user:
            res = await self.db.execute(
                select(User).where(func.lower(User.username) == target_username.lower())
            )
            user = res.scalars().first()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy tài khoản người dùng.",
            )

        user.hashed_password = hash_password(new_password)
        await self.db.flush()
        await self.db.commit()

        # Invalidate OTP & token immediately after single use
        keys_to_delete = [f"pwd_reset_otp:{user.username.lower()}"]
        if effective_token:
            keys_to_delete.append(f"pwd_reset_token:{effective_token}")
        await _delete_reset_keys(*keys_to_delete)

        logger.info("User password reset successfully", username=user.username)
        return {
            "message": "Đặt lại mật khẩu thành công. Vui lòng đăng nhập lại.",
        }

    # ── Google SSO Login ──────────────────────────────────────────────────

    async def google_login(self, credential: str) -> TokenResponse:
        """
        Verify Google ID Token (or OAuth2 Access Token) against Google APIs,
        find or auto-provision the user account, and issue JWT tokens.
        """
        token_str = credential.strip()
        google_payload: Dict[str, Any] = {}

        async with httpx.AsyncClient(timeout=10.0) as client:
            if token_str.count(".") == 2:
                # Standard Google ID Token (JWT)
                resp = await client.get(
                    "https://oauth2.googleapis.com/tokeninfo",
                    params={"id_token": token_str},
                )
            else:
                # OAuth2 Access Token fallback (from useGoogleLogin implicit flow)
                resp = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {token_str}"},
                )

            if resp.status_code != 200:
                logger.warning("Google token verification failed", status_code=resp.status_code, body=resp.text)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Xác thực Google không hợp lệ hoặc phiên đã hết hạn.",
                )

            google_payload = resp.json()

        # Verify audience if ID token and google_client_id is configured
        configured_client_id = (settings.google_client_id or "").strip()
        token_aud = google_payload.get("aud")
        if configured_client_id and token_aud and token_aud != configured_client_id:
            logger.warning("Google token audience mismatch", expected=configured_client_id, got=token_aud)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token Google không thuộc ứng dụng này (Client ID mismatch).",
            )

        email = (google_payload.get("email") or "").strip().lower()
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài khoản Google không cung cấp địa chỉ email hợp lệ.",
            )

        full_name = (google_payload.get("name") or email.split("@")[0]).strip()

        # Check existing user by email (case-insensitive)
        user = await self.user_repo.get_by_email(email)
        if not user:
            res = await self.db.execute(
                select(User).where(func.lower(User.email) == email)
            )
            user = res.scalars().first()

        if user:
            if not user.is_active:
                raise UnauthorizedException("Tài khoản của bạn đã bị vô hiệu hóa.")
        else:
            # New Google accounts use the same base role as standard registration.
            farm_res = await self.db.execute(select(Farm).order_by(Farm.created_at.asc()).limit(1))
            default_farm = farm_res.scalars().first()
            if not default_farm:
                default_farm = Farm(name="SATY Smart Farm", location="Việt Nam")
                self.db.add(default_farm)
                await self.db.flush()

            base_username = re.sub(r"[^a-zA-Z0-9_]", "", email.split("@")[0].lower())[:35]
            if len(base_username) < 3:
                base_username = f"user_{base_username}"
            candidate_username = base_username
            if await self.user_repo.get_by_username(candidate_username):
                candidate_username = f"{base_username}_{secrets.token_hex(2)}"

            user = User(
                username=candidate_username,
                email=email,
                full_name=full_name[:100],
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                role=UserRole.FARMER,
                farm_id=default_farm.id,
                is_active=True,
            )
            user = await self.user_repo.create(user)
            await self.db.commit()
            logger.info("Auto-provisioned Google SSO user", username=user.username, email=user.email, role=user.role)

        logger.info("User logged in via Google SSO", username=user.username, email=user.email)
        return self._issue_tokens(user, include_user=True)
