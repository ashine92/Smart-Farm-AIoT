"""
Farm Analytics API endpoints.
Provides deterministic data analytics, sensor statistics, irrigation events,
anomaly detection, and AI insights.
"""

from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.analytics import (
    AIInsightRequest,
    AIInsightResponse,
    AnalyticsDetailResponse,
    AnalyticsOverviewResponse,
    AnomalyItem,
    CorrelationItem,
    IrrigationEventItem,
)
from app.services.analytics_service import (
    calculate_correlations,
    calculate_metric_stats,
    detect_anomalies,
    extract_irrigation_events,
    generate_structured_ai_insights,
)
from app.services.telemetry_service import get_hardware_history
from app.api.v1.irrigation import get_dashboard_recommendation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["Farm Analytics"])


async def _resolve_farm_items(
    db: AsyncSession,
    farm_id: Optional[UUID],
    from_dt: datetime,
    to_dt: datetime,
    limit: int = 1000,
) -> Tuple[List[Dict[str, Any]], Optional[Farm]]:
    """Retrieve telemetry items from ThingsBoard hardware history or local db fallback."""
    farm = None
    if farm_id:
        farm_res = await db.execute(select(Farm).where(Farm.id == farm_id))
        farm = farm_res.scalar_one_or_none()

    hw_data = await get_hardware_history(db, from_dt, to_dt, limit, farm_id)
    items = hw_data.get("items", [])
    return items, farm


@router.get("/overview", response_model=ApiResponse[AnalyticsOverviewResponse])
async def get_analytics_overview(
    farm_id: Optional[UUID] = Query(None),
    from_: Optional[datetime] = Query(None, alias="from"),
    to_: Optional[datetime] = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[AnalyticsOverviewResponse]:
    """Retrieve high-level KPI stats, data status, pump summary, and anomaly count."""
    target_farm_id = farm_id or current_user.farm_id
    if target_farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(target_farm_id, current_user, db)

    now = datetime.now(timezone.utc)
    to_dt = to_ or now
    from_dt = from_ or (to_dt - timedelta(days=7))
    if from_dt >= to_dt:
        raise HTTPException(status_code=422, detail="from must be earlier than to")

    items, farm = await _resolve_farm_items(db, target_farm_id, from_dt, to_dt, limit=1000)

    # Compute metric stats
    metrics_to_calc = [
        "temperature",
        "humidity",
        "soil_moisture",
        "soil_temperature",
        "ph",
        "ec",
        "npk_n",
        "npk_p",
        "npk_k",
        "light",
    ]

    metrics_stats = {}
    for m in metrics_to_calc:
        vals = [it.get(m) for it in items]
        metrics_stats[m] = calculate_metric_stats(vals, m)

    # Extract pump summary
    _, pump_summary = extract_irrigation_events(items)

    # Detect anomalies
    anomalies = detect_anomalies(items)

    # FAO-56 summary if farm exists
    fao_summary = None
    if target_farm_id:
        try:
            rec_res = await get_dashboard_recommendation(target_farm_id, db, current_user)
            if rec_res and rec_res.data:
                fao_summary = rec_res.data.model_dump()
        except Exception as e:
            logger.debug(f"Could not load FAO-56 summary for overview: {e}")

    # Compute data quality %
    total_expected = len(items) * len(metrics_to_calc)
    total_valid = sum(s.valid_count for s in metrics_stats.values())
    quality_pct = round((total_valid / total_expected * 100.0) if total_expected > 0 else 0.0, 1)

    resp = AnalyticsOverviewResponse(
        farm_id=str(target_farm_id) if target_farm_id else None,
        farm_name=farm.name if farm else "Tất cả trang trại",
        time_range={"from": from_dt.isoformat(), "to": to_dt.isoformat()},
        total_data_points=len(items),
        metrics=metrics_stats,
        pump_summary=pump_summary,
        anomaly_count=len(anomalies),
        fao56_summary=fao_summary,
        data_quality_pct=quality_pct,
    )
    return ApiResponse(data=resp)


@router.get("/detail", response_model=ApiResponse[AnalyticsDetailResponse])
async def get_analytics_detail(
    farm_id: Optional[UUID] = Query(None),
    from_: Optional[datetime] = Query(None, alias="from"),
    to_: Optional[datetime] = Query(None, alias="to"),
    limit: int = Query(500, ge=10, le=2000),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[AnalyticsDetailResponse]:
    """Retrieve full analytics detail including time-series, statistics, correlations, irrigation events, and anomalies."""
    target_farm_id = farm_id or current_user.farm_id
    if target_farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(target_farm_id, current_user, db)

    now = datetime.now(timezone.utc)
    to_dt = to_ or now
    from_dt = from_ or (to_dt - timedelta(days=7))
    if from_dt >= to_dt:
        raise HTTPException(status_code=422, detail="from must be earlier than to")

    items, _ = await _resolve_farm_items(db, target_farm_id, from_dt, to_dt, limit=limit)

    metrics_to_calc = [
        "temperature",
        "humidity",
        "soil_moisture",
        "soil_temperature",
        "ph",
        "ec",
        "npk_n",
        "npk_p",
        "npk_k",
        "light",
    ]
    metrics_stats = {m: calculate_metric_stats([it.get(m) for it in items], m) for m in metrics_to_calc}

    correlations = calculate_correlations(items)
    irrigation_events, _ = extract_irrigation_events(items)
    anomalies = detect_anomalies(items)

    notes = [
        f"Thu thập {len(items)} bản ghi telemetry trong kỳ khảo sát.",
        f"Phát hiện {len(anomalies)} cảnh báo bất thường/vi phạm ngưỡng vật lý và nông học.",
        f"Ghi nhận {len(irrigation_events)} sự kiện vận hành máy bơm.",
    ]

    resp = AnalyticsDetailResponse(
        farm_id=str(target_farm_id) if target_farm_id else None,
        time_range={"from": from_dt.isoformat(), "to": to_dt.isoformat()},
        items=items,
        metrics_stats=metrics_stats,
        correlations=correlations,
        irrigation_events=irrigation_events,
        anomalies=anomalies,
        summary_notes=notes,
    )
    return ApiResponse(data=resp)


@router.post("/ai-insights", response_model=ApiResponse[AIInsightResponse])
async def get_ai_insights(
    req: AIInsightRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[AIInsightResponse]:
    """Generate structured, deterministic AI briefing based on verified telemetry & FAO-56 outputs."""
    target_farm_id = req.farm_id or current_user.farm_id
    if target_farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(target_farm_id, current_user, db)

    now = datetime.now(timezone.utc)
    to_dt = req.to_ or now
    from_dt = req.from_ or (to_dt - timedelta(days=7))

    items, _ = await _resolve_farm_items(db, target_farm_id, from_dt, to_dt, limit=500)

    metrics_to_calc = ["temperature", "humidity", "soil_moisture", "soil_temperature", "ph", "ec"]
    metrics_stats = {m: calculate_metric_stats([it.get(m) for it in items], m) for m in metrics_to_calc}
    _, pump_summary = extract_irrigation_events(items)
    anomalies = detect_anomalies(items)

    # Optional FAO-56 data
    fao_data = None
    if target_farm_id:
        try:
            rec_res = await get_dashboard_recommendation(target_farm_id, db, current_user)
            if rec_res and rec_res.data:
                fao_data = rec_res.data.model_dump()
        except Exception:
            pass

    time_label = f"{from_dt.strftime('%d/%m/%Y')} – {to_dt.strftime('%d/%m/%Y')}"
    briefing = generate_structured_ai_insights(
        metrics_stats=metrics_stats,
        irrigation_summary=pump_summary,
        anomalies=anomalies,
        fao56_data=fao_data,
        time_label=time_label,
    )

    resp = AIInsightResponse(
        farm_id=str(target_farm_id) if target_farm_id else None,
        generated_at=now.isoformat(),
        time_range={"from": from_dt.isoformat(), "to": to_dt.isoformat()},
        environment_summary=briefing["environment_summary"],
        notable_trends=briefing["notable_trends"],
        anomalies_detected=briefing["anomalies_detected"],
        irrigation_evaluation=briefing["irrigation_evaluation"],
        action_recommendations=briefing["action_recommendations"],
        evidence_and_data_sources=briefing["evidence_and_data_sources"],
        limitations_and_missing_data=briefing["limitations_and_missing_data"],
    )
    return ApiResponse(data=resp)
