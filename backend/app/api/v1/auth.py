"""
Authentication API routes.
"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import (
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    RefreshTokenRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    VerifyResetOtpRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


@router.post("/register", response_model=ApiResponse[UserResponse], status_code=201)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[UserResponse]:
    """Register a new user account."""
    service = AuthService(db)
    user = await service.register(user_data)
    return ApiResponse(data=user, message="User registered successfully")


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(
    credentials: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TokenResponse]:
    """Authenticate and receive JWT tokens."""
    service = AuthService(db)
    tokens = await service.login(credentials.username, credentials.password)
    return ApiResponse(data=tokens, message="Login successful")


@router.post("/refresh", response_model=ApiResponse[TokenResponse])
async def refresh_token(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TokenResponse]:
    """Refresh access token using refresh token."""
    service = AuthService(db)
    tokens = await service.refresh_tokens(request.refresh_token)
    return ApiResponse(data=tokens, message="Token refreshed")


@router.get("/me", response_model=ApiResponse[UserResponse])
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
) -> ApiResponse[UserResponse]:
    """Get current user profile."""
    user_response = UserResponse.model_validate(current_user)
    return ApiResponse(data=user_response)


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Verify username + email match, generate 6-digit OTP and reset token in Redis (15m TTL),
    and dispatch HTML email via SMTP.
    """
    origin = request.headers.get("origin") or "http://localhost:3000"
    service = AuthService(db)
    return await service.forgot_password(
        username=body.username,
        email=body.email,
        frontend_origin=origin,
    )


@router.post("/verify-reset-otp")
async def verify_reset_otp(
    body: VerifyResetOtpRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Verify the 6-digit OTP and return the reset_token."""
    service = AuthService(db)
    return await service.verify_reset_otp(username=body.username, otp=body.otp)


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Reset password using reset_token (or username + otp)."""
    service = AuthService(db)
    return await service.reset_password(
        new_password=body.new_password,
        reset_token=body.reset_token,
        username=body.username,
        otp=body.otp,
    )


@router.post("/google-login", response_model=ApiResponse[TokenResponse])
async def google_login(
    body: GoogleLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TokenResponse]:
    """Authenticate with Google SSO ID Token / Access Token and return JWT tokens."""
    service = AuthService(db)
    tokens = await service.google_login(body.credential)
    return ApiResponse(data=tokens, message="Google login successful")


@router.get("/google-config")
async def get_google_oauth_config() -> Dict[str, Any]:
    """Return the configured public Google Client ID for frontend GIS initialization."""
    client_id = (settings.google_client_id or "").strip()
    return {
        "client_id": client_id,
        "enabled": bool(client_id),
    }
