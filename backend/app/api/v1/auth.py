"""
Authentication API routes.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import (
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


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
