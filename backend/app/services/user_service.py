"""
User management service – admin CRUD operations.
"""

from typing import Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AlreadyExistsException,
    NotFoundException,
    ValidationException,
)
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.repositories.farm_assignment_repository import FarmAssignmentRepository
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)

logger = get_logger(__name__)


class UserService:
    """Service for admin user-management operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.assignment_repo = FarmAssignmentRepository(db)

    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
    ) -> tuple[Sequence[User], int]:
        """Return a paginated, filtered list of users and total count."""
        offset = (page - 1) * page_size
        users = await self.user_repo.list_filtered(
            offset=offset,
            limit=page_size,
            search=search,
            role=role,
            is_active=is_active,
        )
        total = await self.user_repo.count_filtered(
            search=search,
            role=role,
            is_active=is_active,
        )
        return users, total

    async def get_user(self, user_id: str) -> User:
        """Get a user by ID, raising 404 if not found."""
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundException("User", user_id)
        return user

    async def create_user(self, data: UserCreate) -> User:
        """Create a new user account (admin action)."""
        # Check unique constraints
        existing = await self.user_repo.get_by_username(data.username)
        if existing:
            raise AlreadyExistsException("User", "username", data.username)

        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise AlreadyExistsException("User", "email", data.email)

        user = User(
            username=data.username,
            email=data.email,
            full_name=data.full_name,
            hashed_password=hash_password(data.password),
            role=data.role,
        )
        user = await self.user_repo.create(user)
        logger.info("User created by admin", username=user.username, role=user.role)
        return user

    async def create_farmer(self, farm_id: str, data: UserCreate) -> User:
        """Create a new farmer assigned to a specific farm."""
        # Check unique constraints
        existing = await self.user_repo.get_by_username(data.username)
        if existing:
            raise AlreadyExistsException("User", "username", data.username)

        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise AlreadyExistsException("User", "email", data.email)

        from uuid import UUID
        user = User(
            username=data.username,
            email=data.email,
            full_name=data.full_name,
            hashed_password=hash_password(data.password),
            role=UserRole.FARMER,
            farm_id=UUID(str(farm_id))
        )
        user = await self.user_repo.create(user)
        logger.info("Farmer created for farm", username=user.username, farm_id=str(farm_id))
        return user

    async def update_user(self, user_id: str, data: UserUpdate) -> User:
        """Update user profile fields (not role or status)."""
        user = await self.get_user(user_id)

        update_data: dict = data.model_dump(exclude_unset=True)

        # Check uniqueness for username/email if they are being changed
        if "username" in update_data and update_data["username"] != user.username:
            existing = await self.user_repo.get_by_username(update_data["username"])
            if existing:
                raise AlreadyExistsException("User", "username", update_data["username"])

        if "email" in update_data and update_data["email"] != user.email:
            existing = await self.user_repo.get_by_email(update_data["email"])
            if existing:
                raise AlreadyExistsException("User", "email", update_data["email"])

        if not update_data:
            return user

        user = await self.user_repo.update(user, update_data)
        logger.info("User updated by admin", user_id=str(user.id))
        return user

    async def update_status(self, user_id: str, data: UserStatusUpdate) -> User:
        """Activate or deactivate a user account."""
        user = await self.get_user(user_id)
        user = await self.user_repo.update(user, {"is_active": data.is_active})
        action = "activated" if data.is_active else "deactivated"
        logger.info(f"User {action} by admin", user_id=str(user.id))
        return user

    async def update_role(self, user_id: str, data: UserRoleUpdate) -> User:
        """Change a user's role."""
        user = await self.get_user(user_id)
        
        # Role transition logic: clear obsolete assignments
        if user.role == UserRole.FARM_MANAGER and data.role != UserRole.FARM_MANAGER:
            await self.assignment_repo.clear_assignments(user.id)
            logger.info("Cleared farm assignments for user due to role change", user_id=str(user.id))
            
        user = await self.user_repo.update(user, {"role": data.role})
        logger.info(
            "User role changed by admin",
            user_id=str(user.id),
            new_role=data.role.value,
        )
        return user

    async def get_farm_assignments(self, user_id: str) -> list:
        """Get farm IDs assigned to a user."""
        user = await self.get_user(user_id)
        return await self.assignment_repo.get_assigned_farm_ids(user.id)

    async def update_farm_assignments(self, user_id: str, farm_ids: list, admin_id: str) -> list:
        """Update a FARM_MANAGER's assigned farms."""
        user = await self.get_user(user_id)
        if user.role != UserRole.FARM_MANAGER:
            raise ValidationException("Only FARM_MANAGER users can be assigned multiple farms")
            
        from uuid import UUID
        admin_uuid = UUID(admin_id)
        farm_uuids = [UUID(str(fid)) for fid in farm_ids]
        
        await self.assignment_repo.set_assignments(user.id, farm_uuids, admin_uuid)
        logger.info("Updated farm assignments", user_id=str(user.id), count=len(farm_uuids))
        return farm_uuids
