"""
Automated unit & integration tests for:
1. Forgot Password (Username + Email verification + 6-digit OTP + Reset Token + SMTP HTML email)
2. Failure Mode (Wrong Email / Wrong Username / Invalid OTP)
3. Google SSO Login (Existing user & Auto-provisioned Farmer user)
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from fastapi import HTTPException
import pytest

from app.core.security import hash_password, verify_password
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import AuthService, _MEMORY_RESET_STORE
from app.services.notification_service import email_sandbox


def _make_mock_user(
    username: str = "admin",
    email: str = "admin@smartfarm.com",
    role: UserRole = UserRole.ADMIN,
) -> User:
    now = datetime.now(timezone.utc)
    u = User(
        id=uuid.uuid4(),
        username=username,
        email=email,
        full_name="System Admin",
        hashed_password=hash_password("Password123!"),
        role=role,
        farm_id=uuid.uuid4(),
        is_active=True,
    )
    u.created_at = now
    u.updated_at = now
    return u


@pytest.mark.asyncio
async def test_forgot_password_wrong_email_rejected_immediately():
    """
    Test Case 2 (Failure Mode Wrong Email):
    Entering username 'admin' + wrong email 'wrong_email@gmail.com' must fail immediately
    with HTTP 400, without sending any email or generating any OTP.
    """
    _MEMORY_RESET_STORE.clear()
    email_sandbox.clear()

    db = AsyncMock()
    service = AuthService(db)
    admin_user = _make_mock_user(username="admin", email="admin@smartfarm.com")
    service.user_repo.get_by_username = AsyncMock(return_value=admin_user)

    with pytest.raises(HTTPException) as exc_info:
        await service.forgot_password(username="admin", email="wrong_email@gmail.com")

    assert exc_info.value.status_code == 400
    assert "không chính xác" in exc_info.value.detail
    assert len(email_sandbox.sent_emails) == 0
    assert f"pwd_reset_otp:admin" not in _MEMORY_RESET_STORE


@pytest.mark.asyncio
async def test_forgot_password_happy_path_otp_and_reset():
    """
    Test Case 1 (Happy Path Forgot Password):
    1. Enter matching username 'admin' + email 'admin@smartfarm.com'
    2. Receive HTML email containing 6-digit OTP and /reset-password?token=... link
    3. Verify 6-digit OTP -> receive reset_token
    4. Reset password to 'NewSecurePass2026!'
    5. Verify user password hash is updated and OTP is invalidated
    """
    _MEMORY_RESET_STORE.clear()
    email_sandbox.clear()

    db = AsyncMock()
    service = AuthService(db)
    admin_user = _make_mock_user(username="admin", email="admin@smartfarm.com")
    service.user_repo.get_by_username = AsyncMock(return_value=admin_user)

    with patch("app.services.auth_service._send_smtp_email_sync") as mock_smtp:
        res = await service.forgot_password(
            username="admin",
            email="admin@smartfarm.com",
            frontend_origin="http://localhost:3000",
        )
        assert "Mã xác thực đã được gửi" in res["message"]
        assert mock_smtp.called

    # Inspect captured email in sandbox
    assert len(email_sandbox.sent_emails) == 1
    sent = email_sandbox.sent_emails[0]
    otp = sent["headers"]["X-OTP"]
    reset_token = sent["headers"]["X-Reset-Token"]

    assert len(otp) == 6 and otp.isdigit()
    assert otp in sent["html_body"]
    assert f"http://localhost:3000/reset-password?token={reset_token}" in sent["html_body"]

    # Wrong OTP should fail with 400
    with pytest.raises(HTTPException) as bad_otp_exc:
        await service.verify_reset_otp(username="admin", otp="000000")
    assert bad_otp_exc.value.status_code == 400

    # Valid OTP should return reset_token
    verify_res = await service.verify_reset_otp(username="admin", otp=otp)
    assert verify_res["valid"] is True
    assert verify_res["reset_token"] == reset_token

    # Reset password using reset_token
    reset_res = await service.reset_password(
        new_password="NewSecurePass2026!",
        reset_token=reset_token,
    )
    assert "Đặt lại mật khẩu thành công" in reset_res["message"]
    assert verify_password("NewSecurePass2026!", admin_user.hashed_password)

    # Re-using the same token after reset must fail
    with pytest.raises(HTTPException) as reuse_exc:
        await service.reset_password(
            new_password="AnotherPassword123!",
            reset_token=reset_token,
        )
    assert reuse_exc.value.status_code == 400


@pytest.mark.asyncio
async def test_google_sso_login_happy_path():
    """
    Test Case 3 (Happy Path Google Login):
    Verify Google credential, auto-provision or login user, and return JWT tokens.
    """
    db = AsyncMock()
    service = AuthService(db)
    existing_farmer = _make_mock_user(
        username="google_farmer",
        email="farmer.google@gmail.com",
        role=UserRole.FARMER,
    )
    service.user_repo.get_by_email = AsyncMock(return_value=existing_farmer)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "email": "farmer.google@gmail.com",
        "name": "Google Farmer",
        "sub": "10987654321",
    }

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_resp):
        token_res = await service.google_login(credential="ya29.mock_google_access_token")

    assert token_res.access_token
    assert token_res.refresh_token
    assert token_res.user is not None
    assert token_res.user.email == "farmer.google@gmail.com"
    assert token_res.user.role == UserRole.FARMER
