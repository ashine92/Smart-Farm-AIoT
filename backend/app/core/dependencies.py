"""
FastAPI dependency injection providers.
"""

from typing import Optional

from fastapi import Depends, Header, WebSocket
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_async_session
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_token
from app.models.user import User
from app.repositories.user_repository import UserRepository


async def get_db(
    session: AsyncSession = Depends(get_async_session),
) -> AsyncSession:
    """Provide a database session."""
    return session


def get_config() -> Settings:
    """Provide application settings."""
    return get_settings()


async def get_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Extract and validate the current user from the Authorization header.

    Raises:
        UnauthorizedException: If the token is missing, invalid, or the user
            does not exist.
    """
    if not authorization:
        raise UnauthorizedException("Authorization header is required")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise UnauthorizedException("Invalid authorization scheme. Use 'Bearer <token>'")

    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise UnauthorizedException("Invalid token type")
        user_id: Optional[str] = payload.get("sub")
        if user_id is None:
            raise UnauthorizedException("Token missing subject")
    except JWTError:
        raise UnauthorizedException("Invalid or expired token")

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise UnauthorizedException("User not found")
    if not user.is_active:
        raise UnauthorizedException("User account is deactivated")

    return user


async def get_current_active_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Require admin role (backward-compatible wrapper).

    New endpoints should prefer ``require_permission("user.manage")``
    from ``app.core.permissions`` instead.
    """
    from app.core.permissions import has_permission

    if not has_permission(current_user.role, "user.manage"):
        raise ForbiddenException("Admin role required")
    return current_user


async def get_ws_user(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """
    Extract user from WebSocket query parameter 'token'.
    Returns None if authentication fails (allows anonymous WS connections).
    """
    token = websocket.query_params.get("token")
    if not token:
        return None

    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            return None
    except JWTError:
        return None

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(user_id)
    return user


async def require_farm_access(farm_id: str | None, user: User, db: AsyncSession) -> None:
    """
    Enforce that the user has access to the specified farm.
    
    Raises:
        ForbiddenException: If the user does not have access.
    """
    from uuid import UUID
    from app.models.enums import UserRole
    from app.repositories.farm_assignment_repository import FarmAssignmentRepository

    if not farm_id:
        return

    if isinstance(farm_id, str):
        try:
            farm_id = UUID(farm_id)
        except ValueError:
            raise ForbiddenException("Invalid farm ID format")

    if user.role == UserRole.ADMIN:
        return  # Admin has access to all farms

    if user.role in (UserRole.FARM_MANAGER, UserRole.AGRICULTURAL_EXPERT):
        repo = FarmAssignmentRepository(db)
        assigned = await repo.get_assigned_farm_ids(user.id)
        if farm_id not in assigned and user.farm_id != farm_id:
            raise ForbiddenException("You do not have access to this farm")
        return

    if user.role == UserRole.FARMER:
        if user.farm_id != farm_id:
            raise ForbiddenException("You do not have access to this farm")
        return

    # Any other role
    raise ForbiddenException("Your role does not have farm access")
