"""
User Management API routes.

All endpoints require authentication + ``user.manage`` permission.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.core.permissions import require_permission
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedResponse
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
    UserFarmAssignmentRequest,
    UserFarmAssignmentResponse,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["User Management"])


@router.get(
    "",
    response_model=PaginatedResponse[UserResponse],
    summary="List users",
)
async def list_users(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by username, email, or name"),
    role: Optional[UserRole] = Query(None, description="Filter by role"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> PaginatedResponse[UserResponse]:
    """List all users with pagination, search, and filtering."""
    service = UserService(db)
    users, total = await service.list_users(
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        is_active=is_active,
    )
    items = [UserResponse.model_validate(u) for u in users]
    return PaginatedResponse.create(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{user_id}",
    response_model=ApiResponse[UserResponse],
    summary="Get user details",
)
async def get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserResponse]:
    """Get a single user by ID."""
    service = UserService(db)
    user = await service.get_user(user_id)
    return ApiResponse(data=UserResponse.model_validate(user))


@router.post(
    "",
    response_model=ApiResponse[UserResponse],
    status_code=201,
    summary="Create user",
)
async def create_user(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserResponse]:
    """Create a new user account (admin action)."""
    service = UserService(db)
    user = await service.create_user(user_data)
    return ApiResponse(
        data=UserResponse.model_validate(user),
        message="User created successfully",
    )


@router.patch(
    "/{user_id}",
    response_model=ApiResponse[UserResponse],
    summary="Update user",
)
async def update_user(
    user_id: str,
    user_data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserResponse]:
    """Update user profile information."""
    service = UserService(db)
    user = await service.update_user(user_id, user_data)
    return ApiResponse(
        data=UserResponse.model_validate(user),
        message="User updated successfully",
    )


@router.patch(
    "/{user_id}/status",
    response_model=ApiResponse[UserResponse],
    summary="Activate/Deactivate user",
)
async def update_user_status(
    user_id: str,
    status_data: UserStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserResponse]:
    """Activate or deactivate a user account."""
    service = UserService(db)
    user = await service.update_status(user_id, status_data)
    action = "activated" if status_data.is_active else "deactivated"
    return ApiResponse(
        data=UserResponse.model_validate(user),
        message=f"User {action} successfully",
    )


@router.patch(
    "/{user_id}/role",
    response_model=ApiResponse[UserResponse],
    summary="Change user role",
)
async def update_user_role(
    user_id: str,
    role_data: UserRoleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserResponse]:
    """Change a user's role (USR-02)."""
    service = UserService(db)
    user = await service.update_role(user_id, role_data)
    return ApiResponse(
        data=UserResponse.model_validate(user),
        message=f"User role changed to {role_data.role.value}",
    )


@router.get(
    "/{user_id}/farms",
    response_model=ApiResponse[UserFarmAssignmentResponse],
    summary="Get user's assigned farms",
)
async def get_user_farms(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserFarmAssignmentResponse]:
    """Get the list of farm IDs assigned to a FARM_MANAGER."""
    service = UserService(db)
    farm_ids = await service.get_farm_assignments(user_id)
    return ApiResponse(
        data=UserFarmAssignmentResponse(user_id=user_id, farm_ids=farm_ids)
    )


@router.put(
    "/{user_id}/farms",
    response_model=ApiResponse[UserFarmAssignmentResponse],
    summary="Update user's assigned farms",
)
async def update_user_farms(
    user_id: str,
    assignment_data: UserFarmAssignmentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("user.manage")),
) -> ApiResponse[UserFarmAssignmentResponse]:
    """Assign multiple farms to a FARM_MANAGER."""
    service = UserService(db)
    farm_ids = await service.update_farm_assignments(
        user_id, assignment_data.farm_ids, str(current_user.id)
    )
    return ApiResponse(
        data=UserFarmAssignmentResponse(user_id=user_id, farm_ids=farm_ids),
        message="Farm assignments updated successfully",
    )
