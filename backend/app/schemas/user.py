"""
User schemas for request/response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class UserBase(BaseModel):
    """Base user fields."""

    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=100)


class UserCreate(UserBase):
    """Schema for creating a new user (admin action or registration)."""

    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = Field(default=UserRole.FARMER)
    farm_name: Optional[str] = Field(default="SATY Smart Farm", max_length=150)
    farm_location: Optional[str] = Field(default="Việt Nam", max_length=255)


class UserUpdate(BaseModel):
    """Schema for updating a user."""

    username: Optional[str] = Field(None, min_length=3, max_length=50)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=1, max_length=100)


class UserStatusUpdate(BaseModel):
    """Schema for activating/deactivating a user."""

    is_active: bool


class UserRoleUpdate(BaseModel):
    """Schema for changing a user's role."""

    role: UserRole


class UserFarmAssignmentRequest(BaseModel):
    """Schema for assigning multiple farms to a FARM_MANAGER."""
    
    farm_ids: list[UUID]


class UserFarmAssignmentResponse(BaseModel):
    """Schema for returning assigned farms."""
    
    user_id: UUID
    farm_ids: list[UUID]


class UserResponse(UserBase):
    """Schema for user response (no sensitive data)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: Optional[UUID] = None
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None


class LoginRequest(BaseModel):
    """Schema for login request."""

    username: str
    password: str


class TokenResponse(BaseModel):
    """Schema for JWT token response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    session_expires_at: Optional[int] = None  # Absolute Unix timestamp, preserved on refresh
    user: Optional[UserResponse] = None


class RefreshTokenRequest(BaseModel):
    """Schema for token refresh request."""

    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    """Schema for forgot password request (Username + Email verification)."""

    username: str = Field(..., min_length=1, max_length=100)
    email: EmailStr


class VerifyResetOtpRequest(BaseModel):
    """Schema for verifying 6-digit password reset OTP."""

    username: str = Field(..., min_length=1, max_length=100)
    otp: str = Field(..., min_length=6, max_length=6)


class ResetPasswordRequest(BaseModel):
    """Schema for resetting password with reset_token or OTP."""

    reset_token: Optional[str] = None
    username: Optional[str] = None
    otp: Optional[str] = None
    new_password: str = Field(..., min_length=6, max_length=128)


class GoogleLoginRequest(BaseModel):
    """Schema for Google SSO Login."""

    credential: str = Field(..., min_length=10)

