"""
Authentication service handling user registration, login, and token management.
"""

from datetime import timedelta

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
    verify_refresh_token,
)
from app.models.user import User
from app.models.farm import Farm
from app.repositories.user_repository import UserRepository
from app.schemas.user import TokenResponse, UserCreate, UserResponse

logger = get_logger(__name__)
settings = get_settings()


class AuthService:
    """Service for authentication operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)

    async def register(self, user_data: UserCreate) -> UserResponse:
        """Register a new user."""
        existing_user = await self.user_repo.get_by_username(user_data.username)
        if existing_user:
            raise AlreadyExistsException("User", "username", user_data.username)

        existing_email = await self.user_repo.get_by_email(user_data.email)
        if existing_email:
            raise AlreadyExistsException("User", "email", user_data.email)

        farm = Farm(
            name=user_data.farm_name,
            location=user_data.farm_location,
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

        access_token = create_access_token(
            data={"sub": str(user.id), "role": user.role}
        )
        refresh_token = create_refresh_token(
            data={"sub": str(user.id)}
        )

        logger.info("User logged in", username=user.username)
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.jwt_access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )

    async def refresh_tokens(self, refresh_token_str: str) -> TokenResponse:
        """Refresh access token using a valid refresh token."""
        user_id = verify_refresh_token(refresh_token_str)
        if not user_id:
            raise UnauthorizedException("Invalid refresh token")

        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise UnauthorizedException("User not found")
        if not user.is_active:
            raise UnauthorizedException("Account is deactivated")

        access_token = create_access_token(
            data={"sub": str(user.id), "role": user.role}
        )
        new_refresh_token = create_refresh_token(
            data={"sub": str(user.id)}
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_token,
            expires_in=settings.jwt_access_token_expire_minutes * 60,
        )
