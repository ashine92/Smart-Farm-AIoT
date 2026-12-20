"""
Farm MCP Tools.
Implements:
- farm.list: List farms accessible to current user
- farm.get: Retrieve farm details by ID
- farm_location_get: Get GPS coordinates of a farm
- farm_location_update: Update GPS coordinates of a farm
Architecture: MCP Tool Handler -> FarmRepository/Service -> PostgreSQL
"""

import logging
import math
import uuid
from typing import Any, Dict, List, Optional

from app.core.database import get_session_context
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema, RiskLevel
from app.models.enums import UserRole
from app.models.farm import Farm
from app.repositories.farm_repository import FarmRepository
from app.repositories.farm_assignment_repository import FarmAssignmentRepository

logger = logging.getLogger(__name__)


def _get_context_user_scope() -> Dict[str, Any]:
    ctx = current_tool_context.get()
    if not ctx:
        raise ValueError("Security Error: Missing ToolExecutionContext")
    return {
        "user_id": ctx.user_id,
        "user_role": ctx.user_role,
        "permissions": ctx.permissions or set(),
        "raw_allowed_farm_ids": ctx.allowed_farm_ids,
        "allowed_farm_ids": ctx.allowed_farm_ids or set(),
        "active_farm_id": ctx.active_farm_id,
    }


async def list_farms(limit: int = 50, offset: int = 0) -> MCPToolResult:
    """List farms accessible to the current user."""
    try:
        scope = _get_context_user_scope()
    except ValueError as e:
        return MCPToolResult.error(str(e))

    user_role = scope["user_role"]
    is_admin = user_role == UserRole.ADMIN or user_role == "ADMIN"
    if not is_admin and scope["permissions"] and "farm.view" not in scope["permissions"]:
        return MCPToolResult.error("Quyền truy cập bị từ chối: Bạn không có quyền xem danh sách trang trại.")

    safe_limit = max(0, int(limit)) if isinstance(limit, (int, float)) and not isinstance(limit, bool) else 50
    safe_offset = max(0, int(offset)) if isinstance(offset, (int, float)) and not isinstance(offset, bool) else 0
    if safe_limit == 0:
        return MCPToolResult.json_result([])

    async with get_session_context() as session:
        repo = FarmRepository(session)
        user_id = scope["user_id"]

        if is_admin:
            farms = await repo.list(offset=safe_offset, limit=safe_limit)
        elif user_role == UserRole.FARM_MANAGER or user_role == "FARM_MANAGER":
            if scope["raw_allowed_farm_ids"] is not None:
                allowed_ids = list(scope["allowed_farm_ids"])
            else:
                assignment_repo = FarmAssignmentRepository(session)
                allowed_ids = list(await assignment_repo.get_assigned_farm_ids(user_id))
                if scope["active_farm_id"] and scope["active_farm_id"] not in allowed_ids:
                    allowed_ids.append(scope["active_farm_id"])
            if allowed_ids:
                farms = await repo.list(offset=safe_offset, limit=safe_limit, filters=[Farm.id.in_(allowed_ids)])
            else:
                farms = []
        else:
            # Farmer / other scoped roles
            allowed_ids = list(scope["allowed_farm_ids"])
            if allowed_ids:
                farms = await repo.list(offset=safe_offset, limit=safe_limit, filters=[Farm.id.in_(allowed_ids)])
            else:
                farms = []

        seen_ids = set()
        result = []
        for f in farms:
            fid = str(f.id)
            if fid in seen_ids:
                continue
            seen_ids.add(fid)
            result.append(
                {
                    "id": fid,
                    "name": f.name,
                    "location": f.location,
                    "area_m2": f.area_m2,
                    "crop_type": f.crop_type,
                    "latitude": f.latitude,
                    "longitude": f.longitude,
                    "description": f.description,
                }
            )
            if len(result) >= safe_limit:
                break
        return MCPToolResult.json_result(result)


async def get_farm(farm_id: Optional[str] = None) -> MCPToolResult:
    """Get details of a specific farm."""
    try:
        scope = _get_context_user_scope()
    except ValueError as e:
        return MCPToolResult.error(str(e))

    from app.agents.farm_lookup import valid_farm_id
    # An absent target may use the selected farm, never an arbitrary allowed farm.
    absent = farm_id is None or str(farm_id).strip() in ("", "<farm_id>", "null")
    target_id_str = (str(scope["active_farm_id"]) if scope["active_farm_id"] else None) if absent else farm_id
    if not target_id_str:
        return MCPToolResult.error("Vui lòng cung cấp farm_id hoặc chọn nông trại đang truy cập.")
    normalized = valid_farm_id(target_id_str)
    if not normalized:
        return MCPToolResult.error("Định dạng farm_id không hợp lệ.")
    f_uuid = uuid.UUID(normalized)

    # Scope authorization check
    if scope["user_role"] != "ADMIN" and scope["user_role"] != UserRole.ADMIN:
        if f_uuid not in scope["allowed_farm_ids"]:
            return MCPToolResult.error(f"Bạn không có quyền truy cập dữ liệu của nông trại {target_id_str}.")

    async with get_session_context() as session:
        repo = FarmRepository(session)
        farm = await repo.get_by_id(f_uuid)
        if not farm:
            return MCPToolResult.error(f"Không tìm thấy nông trại với ID: {target_id_str}")

        is_configured = farm.latitude is not None and farm.longitude is not None
        return MCPToolResult.json_result({
            "id": str(farm.id),
            "name": farm.name,
            "location": farm.location,
            "area_m2": farm.area_m2,
            "crop_type": farm.crop_type,
            "latitude": farm.latitude,
            "longitude": farm.longitude,
            "coordinates": {
                "latitude": farm.latitude,
                "longitude": farm.longitude,
            } if is_configured else None,
            "location_configured": is_configured,
            "description": farm.description,
            "device_count": len(farm.devices) if farm.devices else 0,
        })


async def get_farm_location(farm_id: Optional[str] = None) -> MCPToolResult:
    """Get farm GPS coordinates and configuration status."""
    try:
        scope = _get_context_user_scope()
    except ValueError as e:
        return MCPToolResult.error(str(e))

    target_id_str = farm_id or (str(scope["active_farm_id"]) if scope["active_farm_id"] else None)
    if not target_id_str and scope["allowed_farm_ids"]:
        target_id_str = str(next(iter(scope["allowed_farm_ids"])))

    if not target_id_str:
        return MCPToolResult.error("Vui lòng cung cấp farm_id để lấy tọa độ vị trí.")

    try:
        f_uuid = uuid.UUID(target_id_str)
    except ValueError:
        return MCPToolResult.error("Định dạng farm_id không hợp lệ.")

    if scope["user_role"] != "ADMIN" and scope["user_role"] != UserRole.ADMIN:
        if scope["allowed_farm_ids"] and f_uuid not in scope["allowed_farm_ids"]:
            return MCPToolResult.error(f"Bạn không có quyền truy cập nông trại {target_id_str}.")

    async with get_session_context() as session:
        repo = FarmRepository(session)
        farm = await repo.get_by_id(f_uuid)
        if not farm:
            return MCPToolResult.error(f"Không tìm thấy nông trại ID: {target_id_str}")

        is_configured = farm.latitude is not None and farm.longitude is not None
        return MCPToolResult.json_result({
            "farm_id": str(farm.id),
            "name": farm.name,
            "latitude": farm.latitude,
            "longitude": farm.longitude,
            "location": farm.location,
            "is_configured": is_configured,
            "updated_at": farm.updated_at.isoformat() if farm.updated_at else None,
        })


async def update_farm_location(
    latitude: float,
    longitude: float,
    farm_id: Optional[str] = None,
    location_name: Optional[str] = None,
    reason: Optional[str] = None,
) -> MCPToolResult:
    """Update farm GPS coordinates and invalidate weather cache (Requires Confirmation)."""
    try:
        scope = _get_context_user_scope()
    except ValueError as e:
        return MCPToolResult.error(str(e))

    # RBAC permission check
    ctx = current_tool_context.get()
    if ctx and "farm.manage" not in ctx.permissions and ctx.user_role != "ADMIN" and ctx.user_role != UserRole.ADMIN:
        return MCPToolResult.error("Quyền truy cập bị từ chối: Cần quyền 'farm.manage' để thay đổi tọa độ nông trại.")

    from app.core.action_confirmation import has_execution_grant
    from app.mcp.core.operational_policy import public_error
    if not has_execution_grant('farm_location_update', dict(latitude=latitude, longitude=longitude, farm_id=farm_id, location_name=location_name, reason=reason)):
        return public_error('APPROVAL_REQUIRED')

    # Numeric validation
    try:
        lat_f = float(latitude)
        lon_f = float(longitude)
    except (ValueError, TypeError):
        return MCPToolResult.error("Lỗi xác thực: Tọa độ latitude/longitude phải là số thực hợp lệ.")

    if math.isnan(lat_f) or math.isinf(lat_f) or math.isnan(lon_f) or math.isinf(lon_f):
        return MCPToolResult.error("Lỗi xác thực: Tọa độ latitude/longitude không hợp lệ (NaN hoặc Infinity).")

    if not (-90.0 <= lat_f <= 90.0):
        return MCPToolResult.error(f"Lỗi xác thực: Vĩ độ (Latitude) phải nằm trong khoảng [-90.0, 90.0]. Giá trị nhận được: {lat_f}")

    if not (-180.0 <= lon_f <= 180.0):
        return MCPToolResult.error(f"Lỗi xác thực: Kinh độ (Longitude) phải nằm trong khoảng [-180.0, 180.0]. Giá trị nhận được: {lon_f}")

    target_id_str = farm_id or (str(scope["active_farm_id"]) if scope["active_farm_id"] else None)
    if not target_id_str and scope["allowed_farm_ids"]:
        target_id_str = str(next(iter(scope["allowed_farm_ids"])))

    if not target_id_str:
        return MCPToolResult.error("Vui lòng cung cấp farm_id để cập nhật tọa độ vị trí.")

    try:
        f_uuid = uuid.UUID(target_id_str)
    except ValueError:
        return MCPToolResult.error("Định dạng farm_id không hợp lệ.")

    # Tenant isolation check
    if scope["user_role"] != "ADMIN" and scope["user_role"] != UserRole.ADMIN:
        if scope["allowed_farm_ids"] and f_uuid not in scope["allowed_farm_ids"]:
            return MCPToolResult.error(f"Lỗi phân quyền: Bạn không có quyền quản lý nông trại {target_id_str}.")

    async with get_session_context() as session:
        repo = FarmRepository(session)
        farm = await repo.get_by_id(f_uuid)
        if not farm:
            return MCPToolResult.error(f"Không tìm thấy nông trại với ID: {target_id_str}")

        old_lat = farm.latitude
        old_lon = farm.longitude
        old_loc = farm.location

        farm.latitude = lat_f
        farm.longitude = lon_f
        if location_name:
            farm.location = location_name

        await session.commit()
        await session.refresh(farm)

        # Invalidate weather cache
        try:
            from app.services.weather import get_weather_service
            weather_service = get_weather_service()
            await weather_service.invalidate_cache(f_uuid, session)
        except Exception as e:
            logger.warning(f"Could not invalidate weather cache: {e}")

        logger.info(
            f"[AUDIT] MCP Tool farm_location_update: farm={f_uuid} by user={scope['user_id']}: "
            f"({old_lat}, {old_lon}) -> ({lat_f}, {lon_f})"
        )

        return MCPToolResult.json_result({
            "status": "success",
            "message": f"Tọa độ nông trại '{farm.name}' đã được lưu thành công: ({lat_f:.6f}, {lon_f:.6f}).",
            "farm_id": str(farm.id),
            "name": farm.name,
            "latitude": farm.latitude,
            "longitude": farm.longitude,
            "location": farm.location,
            "database_verified": farm.latitude == lat_f and farm.longitude == lon_f,
            "cache_invalidated": True,
            "updated_at": farm.updated_at.isoformat() if farm.updated_at else None,
        })


def register_farm_tools() -> None:
    """Register Farm & Plot tools into the global MCP registry."""
    tool_registry.register(
        name="farm.list",
        operation_kind='farm_lookup',
        description="Liệt kê danh sách các trang trại mà người dùng hiện tại có quyền truy cập.",
        handler=list_farms,
        input_schema=ToolInputSchema(
            properties={
                "limit": {"type": "integer", "description": "Số lượng bản ghi tối đa (mặc định 50)", "default": 50},
                "offset": {"type": "integer", "description": "Vị trí bắt đầu (phân trang)", "default": 0},
            },
            required=[],
        ),
        required_permission="farm.view",
        category="farm",
        additional_search_text="danh sách trang trại nông trại cơ sở sản xuất farm list farms",
        tags=["farm", "management", "location"],
    )

    tool_registry.register(
        name="farm.get",
        operation_kind="farm_profile",
        description="Lấy thông tin chi tiết của một trang trại (diện tích, tọa độ, mô tả).",
        handler=get_farm,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của trang trại (tùy chọn nếu đã chọn farm)"},
            },
            required=[],
        ),
        required_permission="farm.view",
        category="farm",
        aliases=["farm_location_get", "farm.get_location"],
        additional_search_text="chi tiết trang trại thông tin nông trại diện tích địa chỉ farm profile area address detail get farm vị trí tọa độ gps coordinates",
        tags=["farm", "management", "gis", "location"],
    )

    tool_registry.register(
        name="farm_location_update",
        operation_kind="farm_location_update",
        description="Cập nhật tọa độ GPS (vĩ độ, kinh độ) cho trang trại và làm mới cache thời tiết. Yêu cầu phê duyệt xác nhận.",
        handler=update_farm_location,
        input_schema=ToolInputSchema(
            properties={
                "latitude": {"type": "number", "description": "Vĩ độ WGS84 trong khoảng [-90.0, 90.0]"},
                "longitude": {"type": "number", "description": "Kinh độ WGS84 trong khoảng [-180.0, 180.0]"},
                "farm_id": {"type": "string", "description": "UUID của trang trại (tùy chọn nếu đã chọn farm)"},
                "location_name": {"type": "string", "description": "Địa chỉ/địa danh mới, chỉ dùng nếu người dùng yêu cầu đổi địa chỉ rõ ràng. Không điền lý do cập nhật hoặc tên trang trại vào đây."},
                "reason": {"type": "string", "description": "Lý do cập nhật tọa độ"},
            },
            required=["latitude", "longitude"],
        ),
        required_permission="farm.manage",
        side_effect=True,
        requires_confirmation=True,
        risk_level=RiskLevel.L2,
        category="farm",
        aliases=["farm.update_location"],
        additional_search_text="cập nhật tọa độ vị trí nông trại đổi gps chuyển vị trí latitude longitude farm location update",
        tags=["farm", "gis", "location", "weather", "coordinates"],
    )

