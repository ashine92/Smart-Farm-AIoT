"""
Market Intelligence and Deterministic Pricing API (WS-05).
Implements market observation ingestion, deterministic price recommendation,
and multi-tenant approval workflows with audit logging.
"""

import uuid
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.enums import UserRole
from app.models.pricing import PriceRecommendation
from app.models.user import User
from app.schemas.pricing import (
    ActiveSellingPriceOut,
    MarketObservationCreate,
    MarketObservationOut,
    PriceApprovalRequest,
    PriceRecommendationCreate,
    PriceRecommendationOut,
    PriceRollbackRequest,
)
from app.services.pricing_service import PricingService

router = APIRouter(prefix="/pricing", tags=["pricing-intelligence"])


# -----------------------------------------------------------------------------
# Market Observations (Feed Ingestion & Queries)
# -----------------------------------------------------------------------------

@router.post("/observations", response_model=MarketObservationOut, status_code=status.HTTP_201_CREATED)
async def create_market_observation(
    data: MarketObservationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Record a verified market price observation."""
    service = PricingService(db)
    obs = await service.ingest_observation(data)
    await db.commit()
    await db.refresh(obs)
    return obs


@router.get("/observations", response_model=List[MarketObservationOut])
async def list_market_observations(
    variety: Optional[str] = Query(None, description="Lọc theo giống dứa (MD2, Queen)"),
    grade: Optional[str] = Query(None, description="Lọc theo phẩm cấp (Grade A, Grade B)"),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List recent market price observations."""
    service = PricingService(db)
    return await service.list_observations(variety=variety, grade=grade, limit=limit)


# -----------------------------------------------------------------------------
# Deterministic Price Recommendations & Approvals
# -----------------------------------------------------------------------------

@router.post("/recommendations", response_model=PriceRecommendationOut, status_code=status.HTTP_201_CREATED)
async def generate_recommendation(
    data: PriceRecommendationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """
    Generate a deterministic price recommendation for a farm and pineapple grade.
    Enforces floor price guarantee = cost_floor + logistics_cost.
    """
    await require_farm_access(data.farm_id, current_user, db)
    service = PricingService(db)
    try:
        rec = await service.generate_price_recommendation(current_user.id, data)
        await db.commit()
        await db.refresh(rec)
        return rec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/recommendations", response_model=List[PriceRecommendationOut])
async def list_recommendations(
    farm_id: uuid.UUID,
    variety: Optional[str] = None,
    grade: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List price recommendations for a specific farm with tenant isolation."""
    await require_farm_access(farm_id, current_user, db)
    query = (
        select(PriceRecommendation)
        .options(selectinload(PriceRecommendation.audits))
        .where(PriceRecommendation.farm_id == farm_id)
        .order_by(PriceRecommendation.created_at.desc())
    )
    if variety:
        query = query.where(PriceRecommendation.variety == variety)
    if grade:
        query = query.where(PriceRecommendation.grade == grade)
    res = await db.execute(query)
    return list(res.scalars().all())


@router.post("/recommendations/{recommendation_id}/approve", response_model=PriceRecommendationOut)
async def approve_price_recommendation(
    recommendation_id: uuid.UUID,
    approval_req: PriceApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """
    Approve a price recommendation into an official selling price.
    Restricted to FARM_ADMIN, FARM_MANAGER, or SYSTEM_ADMIN.
    """
    allowed_roles = {UserRole.ADMIN, UserRole.FARM_MANAGER}
    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản lý trang trại hoặc Quản trị viên mới có quyền duyệt giá bán",
        )

    # Tenant check
    query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
    res = await db.execute(query)
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề xuất giá")
    
    await require_farm_access(rec.farm_id, current_user, db)

    service = PricingService(db)
    try:
        approved_rec = await service.approve_recommendation(recommendation_id, current_user, approval_req)
        await db.commit()
        await db.refresh(approved_rec)
        return approved_rec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/recommendations/{recommendation_id}/reject", response_model=PriceRecommendationOut)
async def reject_price_recommendation(
    recommendation_id: uuid.UUID,
    approval_req: PriceApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Reject a price recommendation."""
    allowed_roles = {UserRole.ADMIN, UserRole.FARM_MANAGER}
    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản lý trang trại hoặc Quản trị viên mới có quyền từ chối đề xuất giá",
        )

    query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
    res = await db.execute(query)
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề xuất giá")

    await require_farm_access(rec.farm_id, current_user, db)

    service = PricingService(db)
    try:
        rejected_rec = await service.reject_recommendation(recommendation_id, current_user, approval_req.notes)
        await db.commit()
        await db.refresh(rejected_rec)
        return rejected_rec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/recommendations/{recommendation_id}/rollback", response_model=PriceRecommendationOut)
async def rollback_price_recommendation(
    recommendation_id: uuid.UUID,
    rollback_req: PriceRollbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Rollback an approved selling price to the previous approved price."""
    allowed_roles = {UserRole.ADMIN, UserRole.FARM_MANAGER}
    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản lý trang trại hoặc Quản trị viên mới có quyền thu hồi giá",
        )

    query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
    res = await db.execute(query)
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề xuất giá")

    await require_farm_access(rec.farm_id, current_user, db)

    service = PricingService(db)
    try:
        rolled_back = await service.rollback_price(recommendation_id, current_user, rollback_req)
        await db.commit()
        await db.refresh(rolled_back)
        return rolled_back
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/active", response_model=ActiveSellingPriceOut)
async def get_active_selling_price(
    farm_id: uuid.UUID,
    variety: str = "MD2",
    grade: str = "Grade A",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Fetch current active commercial selling price for farm and variety."""
    await require_farm_access(farm_id, current_user, db)
    service = PricingService(db)
    active = await service.get_active_price(farm_id, variety, grade)
    if not active or not active.approved_price:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chưa có giá bán chính thức được duyệt cho giống {variety} ({grade})",
        )
    return ActiveSellingPriceOut(
        farm_id=farm_id,
        variety=variety,
        grade=grade,
        active_price=active.approved_price,
        effective_from=active.effective_from,
        approved_by_id=active.approved_by_id,
        source_recommendation_id=active.id,
    )
