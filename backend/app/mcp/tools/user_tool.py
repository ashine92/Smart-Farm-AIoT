"""
User & Staff Administration MCP Tools.
Implements:
- user.list: List users and staff with pagination and role filters
- user.get: Retrieve user profile details by ID
- user.deactivate: Soft-deactivate a user account (Requires explicit confirmation, protects self & last admin)
Architecture: MCP Tool Handler -> UserService -> UserRepository -> PostgreSQL
"""

import logging
import uuid
from typing import Any, Dict, List, Optional

from app.core.database import get_session_context
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema, RiskLevel
from app.models.enums import UserRole
from app.schemas.user import UserStatusUpdate
from app.services.user_service import UserService

logger = logging.getLogger(__name__)


def _enforce_admin_manage_permission() -> Dict[str, Any]:
    ctx = current_tool_context.get()
    if not ctx:
        raise ValueError("Security Error: Missing ToolExecutionContext")
    if "user.manage" not in ctx.permissions and ctx.user_role != "ADMIN" and ctx.user_role != UserRole.ADMIN:
        raise PermissionError("Quyền truy cập bị từ chối: Cần quyền 'user.manage' để quản lý người dùng.")
    return {
        "user_id": str(ctx.user_id),
        "user_role": str(ctx.user_role),
    }


async def list_users(
    search: Optional[str] = None,
    role: Optional[str] = None,
    role_filter: Optional[str] = None,
    is_active: Optional[bool] = None,
    page: int = 1,
    page_size: int = 20,
    limit: Optional[int] = None,
    **kwargs: Any,
) -> MCPToolResult:
    """List users in the system with search and filtering."""
    try:
        _enforce_admin_manage_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    if role and role_filter and role.upper()!=role_filter.upper():return MCPToolResult.error('AMBIGUOUS_ROLE_FILTER')
    role=role_filter if role_filter is not None else role
    effective_page_size = max(1,min(100,int(limit) if limit is not None else int(page_size or 20)))

    async with get_session_context() as session:
        service = UserService(session)
        user_role_enum = None
        if role:
            try:
                user_role_enum = UserRole(role.upper())
            except ValueError:
                return MCPToolResult.error('INVALID_ROLE: Vai trò tài khoản không hợp lệ; chưa truy vấn.')

        users, total = await service.list_users(
            page=page,
            page_size=effective_page_size,
            search=search,
            role=user_role_enum,
            is_active=is_active,
        )

        result_data = {
            "applied_filters": {"search":search,"role":role.upper() if role else None,"is_active":is_active},
            "total": total,
            "page": page,
            "page_size": effective_page_size,
            "users": [
                {
                    "id": str(u.id),
                    "username": u.username,
                    "email": u.email,
                    "full_name": u.full_name,
                    "role": u.role.value if hasattr(u.role, "value") else str(u.role),
                    "is_active": u.is_active,
                    "farm_id": str(u.farm_id) if u.farm_id else None,
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                }
                for u in users
            ],
        }
        return MCPToolResult.json_result(result_data)


async def get_user(user_id: Optional[str] = None, username: Optional[str] = None, target_user_id: Optional[str] = None) -> MCPToolResult:
    """Get profile details of a specific user."""
    try:
        _enforce_admin_manage_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    if user_id and target_user_id and user_id!=target_user_id:return MCPToolResult.error('AMBIGUOUS_USER_TARGET')
    user_id=target_user_id or user_id
    if user_id:
        try: user_id=str(uuid.UUID(user_id))
        except (ValueError,TypeError): return MCPToolResult.error('INVALID_ENTITY_ID: UUID tài khoản không hợp lệ; hãy tra username thật.')
    elif not username:
        return MCPToolResult.json_result({'status':'clarification_required','message':'Cần username hoặc UUID tài khoản.'})
    async with get_session_context() as session:
        service = UserService(session)
        if not user_id:
            from sqlalchemy import select
            from app.models.user import User
            user=(await session.execute(select(User).where(User.username==username))).scalar_one_or_none()
            if user is None: return MCPToolResult.error('USER_NOT_FOUND: Không tìm thấy username này.')
        else:
            try:user = await service.get_user(uuid.UUID(user_id))
            except Exception:
                return MCPToolResult.error('USER_LOOKUP_FAILED: Không lấy được tài khoản đích; chưa thay bằng tài khoản khác.')
        if username and user.username!=username:
            return MCPToolResult.error('USER_TARGET_MISMATCH: UUID và username không cùng tài khoản; chưa thay bằng tài khoản khác.')

        return MCPToolResult.json_result({
            "id": str(user.id),
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value if hasattr(user.role, "value") else str(user.role),
            "is_active": user.is_active,
            "farm_id": str(user.farm_id) if user.farm_id else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        })


async def deactivate_user(user_id: str, reason: Optional[str] = None) -> MCPToolResult:
    """Deactivate a user account (Soft-delete only, protected by HITL)."""
    try:
        caller = _enforce_admin_manage_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    # Safety Invariant 1: Cannot deactivate yourself
    if str(caller["user_id"]) == str(user_id):
        return MCPToolResult.error("Lỗi an toàn: Quản trị viên không thể tự vô hiệu hóa tài khoản của chính mình.")

    async with get_session_context() as session:
        service = UserService(session)
        try:
            target_user = await service.get_user(user_id)
        except Exception:
            return MCPToolResult.error(f"Không tìm thấy người dùng ID '{user_id}'.")

        # Safety Invariant 2: Cannot deactivate the last admin
        if target_user.role == UserRole.ADMIN or str(target_user.role) == "ADMIN":
            active_admins, total_admins = await service.list_users(role=UserRole.ADMIN, is_active=True)
            if total_admins <= 1:
                return MCPToolResult.error("Lỗi an toàn tối thượng: Không thể vô hiệu hóa tài khoản Quản trị viên cuối cùng của hệ thống.")

        # Perform soft deactivation
        updated = await service.update_status(user_id, UserStatusUpdate(is_active=False))
        await session.commit()

        logger.warning(
            f"[UserTool] User {user_id} deactivated by admin {caller['user_id']}. "
            f"Reason: {reason or 'Yêu cầu quản trị'}"
        )

        return MCPToolResult.json_result({
            "status": "success",
            "message": f"Tài khoản '{updated.username}' ({updated.email}) đã được vô hiệu hóa an toàn.",
            "user_id": str(updated.id),
            "is_active": updated.is_active,
            "reason": reason or "Vô hiệu hóa tài khoản theo yêu cầu quản trị viên.",
        })


def register_user_tools() -> None:
    """Register User Administration tools into the MCP registry."""
    tool_registry.register(
        name="user.list",
        operation_kind="user_list",
        description="Liệt kê danh sách tài khoản người dùng, nhân sự hoặc nông dân trong hệ thống.",
        handler=list_users,
        input_schema=ToolInputSchema(
            properties={
                "search": {"type": "string", "description": "Từ khóa tìm kiếm theo tên, username, email"},
                "role_filter": {"type": "string", "enum":["ADMIN","FARM_MANAGER","FARMER","AGRICULTURAL_EXPERT"], "description": "Bộ lọc vai trò tài khoản đích; không đổi vai trò người gọi."},
                "is_active": {"type": "boolean", "description": "Lọc theo trạng thái hoạt động (true/false)"},
                "page": {"type": "integer", "description": "Số trang (mặc định 1)"},
                "page_size": {"type": "integer", "description": "Số lượng bản ghi mỗi trang (mặc định 20)"},
                "limit": {"type": "integer", "description": "Giới hạn số lượng bản ghi trả về (tương đương page_size)"},
            },
            required=[],
        ),
        required_permission="user.manage",
        category="user",
        additional_search_text="danh sách người dùng tài khoản nhân sự user list users staff",
        tags=["user", "administration", "staff"],
    )

    tool_registry.register(
        name="user.get",
        operation_kind="user_detail",
        description="Xem chi tiết đúng tài khoản ứng dụng theo username chính xác hoặc user_id thật; khác với danh sách và tài khoản Notion.",
        handler=get_user,
        input_schema=ToolInputSchema(
            properties={
                "target_user_id": {"type": "string", "format":"uuid", "x-entity-collection":"users", "description": "UUID tài khoản đích cần tra cứu; không phải identity người gọi."},
                "username": {"type":"string","description":"Username chính xác trong ứng dụng, dùng nếu chưa biết UUID."},
            },
            required=[],
        ),
        required_permission="user.manage",
        category="user",
        additional_search_text="chi tiết người dùng thông tin tài khoản get user user detail",
        tags=["user", "profile"],
    )
