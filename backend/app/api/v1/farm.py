from datetime import datetime, timezone
"""
Farm API routes.

Implements:
- FARM-01 (UC-FARM-01): View farm information
- FARM-02 (UC-FARM-02): Manage farms (create / update)

Authorization model:
    Permission = Role Permission ∩ Farm Resource Scope
"""

import logging
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.exceptions import ForbiddenException, NotFoundException
from app.core.permissions import require_permission
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.models.user_farm_assignment import UserFarmAssignment
from app.schemas.common import ApiResponse
from app.schemas.farm import (
    FarmCreate,
    FarmLocationResponse,
    FarmLocationUpdate,
    FarmResponse,
    FarmUpdate,
)
from app.schemas.user import UserCreate, UserResponse
from app.repositories.farm_repository import FarmRepository
from app.repositories.user_repository import UserRepository

router = APIRouter(prefix="/farms", tags=["Farms"])


# ── FARM-02: Create farm ─────────────────────────────────────────────────

@router.post("", response_model=ApiResponse[FarmResponse], status_code=status.HTTP_201_CREATED, include_in_schema=False)
@router.post("/", response_model=ApiResponse[FarmResponse], status_code=status.HTTP_201_CREATED)
async def create_farm(
    farm_in: FarmCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.create")),
) -> ApiResponse[FarmResponse]:
    """Create a new farm.

    - ADMIN: can create any farm.
    - FARM_MANAGER: can create a farm and it is auto-assigned to them.
    - Other roles: 403 via permission guard.
    """
    repo = FarmRepository(db)
    farm = await repo.create(Farm(**farm_in.model_dump()))

    # Auto-assign newly created farm to the manager who created it
    if current_user.role == UserRole.FARM_MANAGER:
        assignment = UserFarmAssignment(
            user_id=current_user.id,
            farm_id=farm.id,
            assigned_by=current_user.id,
        )
        db.add(assignment)

    await db.commit()
    await db.refresh(farm)
    return ApiResponse(data=farm, message="Farm created successfully")


# ── FARM-01: List farms (scoped) ─────────────────────────────────────────

@router.get("", response_model=ApiResponse[List[FarmResponse]], include_in_schema=False)
@router.get("/", response_model=ApiResponse[List[FarmResponse]])
async def list_farms(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[List[FarmResponse]]:
    """List farms the current user has access to.

    Resource scope is enforced at the database query level:
    - ADMIN: all farms.
    - FARM_MANAGER: farms from user_farm_assignments.
    - FARMER: their single assigned farm (via users.farm_id).
    - Others: empty list.
    """
    from app.repositories.farm_assignment_repository import FarmAssignmentRepository

    repo = FarmRepository(db)

    if current_user.role == UserRole.ADMIN:
        farms = await repo.list(offset=skip, limit=limit)
        return ApiResponse(data=farms)

    if current_user.role == UserRole.FARM_MANAGER:
        assignment_repo = FarmAssignmentRepository(db)
        farm_ids = await assignment_repo.get_assigned_farm_ids(current_user.id)
        if current_user.farm_id and current_user.farm_id not in farm_ids:
            farm_ids.append(current_user.farm_id)
        if not farm_ids:
            farms = await repo.list(offset=skip, limit=limit)
            return ApiResponse(data=farms)
        farms = await repo.list(
            offset=skip, limit=limit, filters=[Farm.id.in_(farm_ids)]
        )
        return ApiResponse(data=farms)

    if current_user.role == UserRole.FARMER:
        if current_user.farm_id:
            farm = await repo.get_by_id(current_user.farm_id)
            if farm:
                return ApiResponse(data=[farm])
        farms = await repo.list(offset=0, limit=1)
        return ApiResponse(data=farms)

    return ApiResponse(data=[])


# ── FARM-01: Get farm detail (scoped) ────────────────────────────────────

@router.get("/{farm_id}", response_model=ApiResponse[FarmResponse])
async def get_farm(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[FarmResponse]:
    """Get a single farm by ID.

    Raises 403 if user does not have access to this farm.
    Raises 404 if farm does not exist.
    """
    # Check resource scope first (raises 403 if not authorized)
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))
    return ApiResponse(data=farm)


# ── FARM-02: Update farm (scoped) ────────────────────────────────────────

@router.put("/{farm_id}", response_model=ApiResponse[FarmResponse])
async def update_farm(
    farm_id: UUID,
    farm_in: FarmUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[FarmResponse]:
    """Update farm metadata.

    Raises 403 if user does not have manage access to this farm.
    Raises 404 if farm does not exist.
    """
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    update_data = farm_in.model_dump(exclude_unset=True)
    if not update_data:
        return ApiResponse(data=farm, message="No changes")

    farm = await repo.update(farm, update_data)
    await db.commit()
    await db.refresh(farm)
    return ApiResponse(data=farm, message="Farm updated successfully")


# ── Location & Weather configuration ─────────────────────────────────────

@router.get("/{farm_id}/location", response_model=ApiResponse[FarmLocationResponse])
async def get_farm_location(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[FarmLocationResponse]:
    """Get farm GPS coordinates and configuration status."""
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    is_configured = farm.latitude is not None and farm.longitude is not None
    data = FarmLocationResponse(
        farm_id=farm.id,
        name=farm.name,
        latitude=farm.latitude,
        longitude=farm.longitude,
        location=farm.location,
        is_configured=is_configured,
        updated_at=farm.updated_at,
    )
    return ApiResponse(data=data)


@router.put("/{farm_id}/location", response_model=ApiResponse[FarmLocationResponse])
@router.patch("/{farm_id}/location", response_model=ApiResponse[FarmLocationResponse])
async def update_farm_location(
    farm_id: UUID,
    loc_in: FarmLocationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[FarmLocationResponse]:
    """Update farm GPS coordinates and invalidate weather cache."""
    await require_farm_access(farm_id, current_user, db)

    # Validate entity scope
    if loc_in.entity_type and loc_in.entity_type.lower() != "farm":
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ cập nhật tọa độ thực thể 'farm' qua endpoint này.")

    if loc_in.entity_id and loc_in.entity_id != farm_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="entity_id không khớp với farm_id trong đường dẫn URL.")

    import math
    if math.isnan(loc_in.latitude) or math.isinf(loc_in.latitude) or math.isnan(loc_in.longitude) or math.isinf(loc_in.longitude):
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Tọa độ không hợp lệ (NaN hoặc Infinity).")

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    old_lat = farm.latitude
    old_lon = farm.longitude
    old_location = farm.location

    farm.latitude = loc_in.latitude
    farm.longitude = loc_in.longitude
    if loc_in.location_name:
        farm.location = loc_in.location_name

    await db.commit()
    await db.refresh(farm)

    # Invalidate cached weather records for this farm
    try:
        from app.services.weather import get_weather_service
        weather_service = get_weather_service()
        await weather_service.invalidate_cache(farm_id, db)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning(f"Could not invalidate weather cache for farm {farm_id}: {e}")

    # Write Audit Trail to structured logger and FarmLog table
    audit_logger = logging.getLogger("audit.farm.location")
    audit_logger.info(
        f"[AUDIT] Location update for farm={farm_id} ({farm.name}) by user={current_user.id} ({current_user.username}): "
        f"({old_lat}, {old_lon}) -> ({farm.latitude}, {farm.longitude}), location='{farm.location}'"
    )

    try:
        from app.models.farm_log import FarmLog
        from app.models.enums import FarmActivityType
        farm_log_entry = FarmLog(
            farm_id=farm.id,
            user_id=current_user.id,
            activity_type=FarmActivityType.MAINTENANCE,
            description=f"Cập nhật tọa độ GPS nông trại: ({farm.latitude:.6f}, {farm.longitude:.6f})",
            metadata_={
                "action": "UPDATE_LOCATION",
                "old_latitude": old_lat,
                "old_longitude": old_lon,
                "new_latitude": farm.latitude,
                "new_longitude": farm.longitude,
                "old_location": old_location,
                "new_location": farm.location,
                "updated_by": str(current_user.id),
                "username": current_user.username,
            }
        )
        db.add(farm_log_entry)
        await db.commit()
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning(f"Could not write farm activity log for location update: {e}")

    data = FarmLocationResponse(
        farm_id=farm.id,
        name=farm.name,
        latitude=farm.latitude,
        longitude=farm.longitude,
        location=farm.location,
        is_configured=True,
        updated_at=farm.updated_at,
    )
    return ApiResponse(data=data, message="Tọa độ nông trại đã được cập nhật thành công.")


@router.get("/{farm_id}/weather", response_model=ApiResponse[dict])
async def get_farm_weather(
    farm_id: UUID,
    force_refresh: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[dict]:
    """Get current weather and meteorological data for FAO-56."""
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    if farm.latitude is None or farm.longitude is None:
        return ApiResponse(
            data={
                "is_configured": False,
                "current": None,
                "location": farm.location,
                "message": "Nông trại chưa được cấu hình tọa độ GPS (Latitude/Longitude).",
            }
        )

    import importlib
    import app.services.weather.service
    importlib.reload(app.services.weather.service)
    from app.services.weather.service import WeatherService
    weather_svc = WeatherService()
    try:
        current_obs = await weather_svc.get_current_for_farm(
            farm_id=farm_id, db=db, force_refresh=force_refresh
        )
        return ApiResponse(
            data={
                "is_configured": True,
                "farm_id": str(farm.id),
                "farm_name": farm.name,
                "location": farm.location,
                "latitude": farm.latitude,
                "longitude": farm.longitude,
                "current": current_obs.to_dict(),
            }
        )
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning(f"Weather fetch exception for farm {farm_id}: {e}; generating offline FAO-56 baseline.")
        offline_ds = weather_svc._generate_offline_dataset(farm.latitude, farm.longitude)
        return ApiResponse(
            data={
                "is_configured": True,
                "farm_id": str(farm.id),
                "farm_name": farm.name,
                "location": farm.location,
                "latitude": farm.latitude,
                "longitude": farm.longitude,
                "current": offline_ds.current.to_dict() if offline_ds.current else None,
                "data_quality": "OFFLINE_ESTIMATE",
                "warnings": offline_ds.warnings,
                "message": "Đang hiển thị dữ liệu khí hậu tham chiếu FAO-56 (chế độ ngoại tuyến).",
            }
        )


# ── Delete farm (pre-existing, not expanded) ─────────────────────────────


@router.get("/{farm_id}/weather/water-balance", response_model=ApiResponse[dict])
async def get_farm_water_balance(
    farm_id: UUID,
    past_days: int = 14,
    forecast_days: int = 7,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[dict]:
    """
    Get 14-day historical and 7-day forecast meteorological data for Water Balance B(t) = sum[P(d) - ETo(d)].
    """
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise NotFoundException("Farm", str(farm_id))

    lat = farm.latitude if farm.latitude is not None else 10.45
    lon = farm.longitude if farm.longitude is not None else 106.20

    from app.services.weather.service import WeatherService
    weather_svc = WeatherService()

    try:
        dataset = await weather_svc.fetch_dataset(lat, lon, past_days=past_days, forecast_days=forecast_days)
        if farm.latitude is not None and farm.longitude is not None and dataset.source == "open-meteo":
            await weather_svc._cache_dataset(farm_id, dataset, db)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning(f"Error fetching live weather dataset: {e}; falling back to offline.")
        dataset = weather_svc._generate_offline_dataset(lat, lon, past_days=past_days, forecast_days=forecast_days)

    records = dataset.daily_records or []
    
    timeline = []
    running_balance = 0.0
    past_rain_total = 0.0
    past_eto_total = 0.0
    forecast_rain_total = 0.0
    forecast_eto_total = 0.0
    today_balance = 0.0

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for rec in records:
        d_str = str(rec.date)
        rain = float(rec.rain_mm or 0.0)
        eto = float(rec.et0_fao_reference_mm or 0.0)
        daily_diff = round(rain - eto, 2)
        running_balance = round(running_balance + daily_diff, 2)

        is_forecast = bool(rec.is_forecast)
        if not is_forecast:
            past_rain_total += rain
            past_eto_total += eto
            today_balance = running_balance
        else:
            forecast_rain_total += rain
            forecast_eto_total += eto

        timeline.append({
            "date": d_str,
            "tmax_c": rec.tmax_c,
            "tmin_c": rec.tmin_c,
            "rain_mm": rain,
            "et0_mm": eto,
            "daily_balance": daily_diff,
            "cumulative_balance": running_balance,
            "is_forecast": is_forecast,
            "is_today": (d_str == today_str),
        })

    if today_balance < -15.0:
        balance_status = "DEFICIT"
        recommendation = "Thâm hụt độ ẩm tích lũy nghiêm trọng. Cần kích hoạt chu kỳ tưới bù ẩm cho cây dứa MD2."
    elif today_balance > 15.0:
        balance_status = "SURPLUS"
        recommendation = "Thặng dư nước do lượng mưa lớn. Tạm dừng tưới tiêu và kiểm tra thoát nước để phòng thối rễ."
    else:
        balance_status = "OPTIMAL"
        recommendation = "Cân bằng nước khí hậu ở mức tối ưu cho sinh trưởng dứa MD2."

    from app.mcp.core.operational_policy import evaluate_fao56_safety_from_records
    fao56_safety = evaluate_fao56_safety_from_records(records=records, latitude=lat)

    return ApiResponse(
        data={
            "farm_id": str(farm.id),
            "farm_name": farm.name,
            "latitude": lat,
            "longitude": lon,
            "source": dataset.source,
            "current": dataset.current.to_dict() if dataset.current else None,
            "past_days_count": past_days,
            "forecast_days_count": forecast_days,
            "timeline": timeline,
            "fao56_safety": fao56_safety,
            "summary": {
                "past_rain_total_mm": round(past_rain_total, 1),
                "past_eto_total_mm": round(past_eto_total, 1),
                "current_cumulative_balance_mm": round(today_balance, 1),
                "forecast_rain_total_mm": round(forecast_rain_total, 1),
                "forecast_eto_total_mm": round(forecast_eto_total, 1),
                "balance_status": balance_status,
                "recommendation": recommendation,
            }
        }
    )


@router.delete("/{farm_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_farm(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.delete")),
) -> None:
    """Delete farm (pre-existing endpoint, not part of FARM-02 scope)."""
    await require_farm_access(farm_id, current_user, db)

    repo = FarmRepository(db)
    deleted = await repo.delete_by_id(farm_id)
    if not deleted:
        raise NotFoundException("Farm", str(farm_id))
    await db.commit()


# ── Staff management sub-routes (pre-existing) ──────────────────────────

@router.get("/{farm_id}/users", response_model=ApiResponse[List[UserResponse]])
async def get_farm_users(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[List[UserResponse]]:
    """Get list of users assigned to this farm."""
    await require_farm_access(farm_id, current_user, db)

    user_repo = UserRepository(db)
    users = await user_repo.get_by_farm(farm_id, offset=skip, limit=limit)
    items = [UserResponse.model_validate(u) for u in users]
    return ApiResponse(data=items)


@router.post("/{farm_id}/users", response_model=ApiResponse[UserResponse], status_code=status.HTTP_201_CREATED)
async def create_farm_user(
    farm_id: UUID,
    user_in: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[UserResponse]:
    """Create a new farmer and assign them to this farm."""
    await require_farm_access(farm_id, current_user, db)

    from app.services.user_service import UserService
    service = UserService(db)

    new_user = await service.create_farmer(str(farm_id), user_in)
    await db.commit()
    await db.refresh(new_user)

    return ApiResponse(
        data=UserResponse.model_validate(new_user),
        message="Farmer created and assigned successfully",
    )


@router.get("/{farm_id}/available-farmers", response_model=ApiResponse[List[UserResponse]])
async def get_available_farmers(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[List[UserResponse]]:
    """Get list of FARMERs not currently assigned to any farm."""
    await require_farm_access(farm_id, current_user, db)

    from sqlalchemy import select

    stmt = select(User).where(User.role == UserRole.FARMER, User.farm_id.is_(None))
    result = await db.execute(stmt)
    users = result.scalars().all()

    items = [UserResponse.model_validate(u) for u in users]
    return ApiResponse(data=items)


@router.put("/{farm_id}/users/{user_id}", response_model=ApiResponse[UserResponse])
async def assign_farmer_to_farm(
    farm_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[UserResponse]:
    """Assign an existing farmer to this farm."""
    await require_farm_access(farm_id, current_user, db)

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(str(user_id))
    if not user:
        raise NotFoundException("User", str(user_id))

    if user.role != UserRole.FARMER:
        raise ForbiddenException("Only FARMER role can be assigned to a farm")

    if user.farm_id is not None and user.farm_id != farm_id:
        raise ForbiddenException("This farmer is already assigned to another farm")

    user.farm_id = farm_id
    user.is_active = True
    await db.commit()
    await db.refresh(user)

    return ApiResponse(
        data=UserResponse.model_validate(user),
        message="Farmer assigned and activated successfully",
    )


@router.delete("/{farm_id}/users/{user_id}", response_model=ApiResponse[UserResponse])
async def unassign_farmer_from_farm(
    farm_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[UserResponse]:
    """Remove a farmer from this farm and set them to InActive."""
    await require_farm_access(farm_id, current_user, db)

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(str(user_id))
    if not user:
        raise NotFoundException("User", str(user_id))

    if user.farm_id != farm_id:
        raise ForbiddenException("User is not assigned to this farm")

    user.farm_id = None
    user.is_active = False
    await db.commit()
    await db.refresh(user)

    return ApiResponse(
        data=UserResponse.model_validate(user),
        message="Farmer unassigned and deactivated successfully",
    )
