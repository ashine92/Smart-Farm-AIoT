"""
Deterministic Pricing and Market Intelligence Service (WS-05).
Implements market data normalization, outlier filtering, stale price protection,
deterministic cost-plus/market-based price calculation, and approval workflows.
"""

import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pricing import (
    MarketPriceObservation,
    PriceApprovalAudit,
    PriceRecommendation,
)
from app.models.user import User
from app.schemas.pricing import (
    MarketObservationCreate,
    PriceApprovalRequest,
    PriceRecommendationCreate,
    PriceRollbackRequest,
)


class PricingService:
    """Service handling deterministic pricing intelligence and approvals."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -------------------------------------------------------------------------
    # Pure Domain Methods (Deterministic, testable in isolation)
    # -------------------------------------------------------------------------

    @staticmethod
    def normalize_unit_price(raw_price: float, unit: str, currency: str = "VND") -> float:
        """Normalize raw price to VND/kg."""
        price = float(raw_price)
        if currency.upper() == "USD":
            # Baseline exchange rate 1 USD = 25,400 VND for normalized comparisons
            price = price * 25400.0

        unit_lower = unit.lower().strip()
        if unit_lower == "tấn":
            return price / 1000.0
        elif unit_lower == "yến":
            return price / 10.0
        elif unit_lower in {"quả", "trái"}:
            # Trung bình dứa MD2 đạt 1.5 kg / quả
            return price / 1.5
        elif unit_lower == "kg":
            return price
        return price

    @classmethod
    def calculate_market_reference(
        cls,
        observations: List[MarketPriceObservation],
        variety: str = "MD2",
        grade: str = "Grade A",
        max_age_days: int = 30,
        now: Optional[datetime] = None,
    ) -> Tuple[float, List[MarketPriceObservation], List[str]]:
        """
        Filters observations, eliminates extreme outliers, rejects stale records,
        and computes a robust median market reference price in VND/kg.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        filtered = []
        discard_reasons = []

        for obs in observations:
            # Variety check
            if obs.variety.lower() != variety.lower():
                discard_reasons.append(f"Loại giống '{obs.variety}' không khớp '{variety}'")
                continue

            # Verification check
            if obs.verification_status.lower() == "rejected":
                discard_reasons.append(f"Observation {obs.id} đã bị đánh dấu reject")
                continue

            # Stale price protection
            pub_date = obs.published_at
            if pub_date.tzinfo is None:
                pub_date = pub_date.replace(tzinfo=timezone.utc)
            
            age_days = (now - pub_date).total_seconds() / 86400.0
            if age_days > max_age_days:
                discard_reasons.append(f"Dữ liệu nguồn {obs.source_id} đã cũ ({age_days:.1f} ngày > {max_age_days} ngày)")
                continue

            # Unit normalization
            norm_price = cls.normalize_unit_price(obs.price_typical, obs.unit, obs.currency)
            if norm_price <= 0:
                discard_reasons.append(f"Giá không hợp lệ: {norm_price} VND/kg")
                continue

            filtered.append((norm_price, obs))

        if not filtered:
            return 0.0, [], discard_reasons

        # Outlier detection based on median
        prices = sorted([item[0] for item in filtered])
        n = len(prices)
        if n % 2 == 1:
            median_price = prices[n // 2]
        else:
            median_price = (prices[n // 2 - 1] + prices[n // 2]) / 2.0

        valid_obs = []
        valid_prices = []
        for norm_price, obs in filtered:
            # Reject if < 0.3 * median or > 3.0 * median (extreme noise)
            if norm_price < 0.3 * median_price or norm_price > 3.0 * median_price:
                discard_reasons.append(f"Bỏ qua giá ngoại lai bất thường: {norm_price:,.0f} VND/kg (Trung vị: {median_price:,.0f})")
                continue
            valid_obs.append(obs)
            valid_prices.append(norm_price)

        if not valid_prices:
            return 0.0, [], discard_reasons

        # Clean weighted reference
        reference_price = sum(valid_prices) / len(valid_prices)
        return round(reference_price, 0), valid_obs, discard_reasons

    @classmethod
    def calculate_deterministic_price(
        cls,
        cost_floor: float,
        logistics_cost: float,
        min_margin_percent: float,
        market_reference_price: float,
        quality_multiplier: float = 1.0,
        strategy: str = "cost_plus",
        ceiling_price: Optional[float] = None,
        previous_price: Optional[float] = None,
        max_change_percent: float = 0.30,
    ) -> Tuple[float, float, str]:
        """
        Deterministic calculation of floor price, suggested selling price, and explanation.
        Guarantees: suggested_price >= floor_price = cost_floor + logistics_cost.
        """
        if cost_floor <= 0:
            raise ValueError("Chi phí sản xuất sàn (cost_floor) phải lớn hơn 0")
        if logistics_cost < 0:
            raise ValueError("Chi phí logistics không được âm")
        if min_margin_percent < 0:
            raise ValueError("Biên lợi nhuận tối thiểu không được âm")

        floor_price = round(cost_floor + logistics_cost, 0)
        cost_plus_price = (cost_floor + logistics_cost) * (1.0 + min_margin_percent)
        market_adjusted_price = market_reference_price * quality_multiplier

        if strategy == "cost_plus":
            raw_suggested = cost_plus_price
            strategy_desc = f"Cost-Plus (Giá thành {floor_price:,.0f} + Biên lợi nhuận {min_margin_percent*100:.1f}%)"
        elif strategy == "market_match":
            raw_suggested = max(cost_plus_price, market_adjusted_price)
            strategy_desc = f"Market-Match (Điều chỉnh theo thị trường {market_adjusted_price:,.0f} VND/kg)"
        elif strategy == "premium_margin":
            raw_suggested = max(cost_plus_price * 1.15, market_adjusted_price * 1.10)
            strategy_desc = f"Premium Margin (Thặng dư chất lượng cao dứa MD2 xuất khẩu)"
        else:
            raw_suggested = cost_plus_price
            strategy_desc = "Cost-Plus Mặc định"

        # Apply Floor Price Guarantee
        suggested = max(raw_suggested, floor_price)

        # Apply Optional Ceiling Price
        if ceiling_price is not None and ceiling_price > floor_price:
            suggested = min(suggested, ceiling_price)

        # Round to hundreds VND (e.g., 18,500 VND)
        suggested_price = round(suggested, -2)

        explanation = (
            f"Chiến lược: {strategy_desc}. "
            f"Giá sàn bảo toàn chi phí: {floor_price:,.0f} VND/kg. "
            f"Giá tham chiếu thị trường: {market_reference_price:,.0f} VND/kg (hệ số chất lượng: {quality_multiplier:.2f}). "
            f"Giá đề xuất sau chuẩn hóa: {suggested_price:,.0f} VND/kg."
        )

        if previous_price and previous_price > 0:
            diff_pct = (suggested_price - previous_price) / previous_price
            if abs(diff_pct) > max_change_percent:
                explanation += f" [CẢNH BÁO: Mức biến động {diff_pct*100:+.1f}% vượt ngưỡng {max_change_percent*100:.0f}% so với giá hiện tại ({previous_price:,.0f} VND/kg). Cần duyệt thủ công]."

        return floor_price, suggested_price, explanation

    # -------------------------------------------------------------------------
    # Database Transactional Methods
    # -------------------------------------------------------------------------

    async def ingest_observation(self, data: MarketObservationCreate) -> MarketPriceObservation:
        """Record a verified or curated market price observation."""
        obs = MarketPriceObservation(
            source_id=data.source_id,
            source_name=data.source_name,
            product=data.product,
            variety=data.variety,
            grade=data.grade,
            region=data.region,
            market_level=data.market_level,
            price_min=data.price_min,
            price_max=data.price_max,
            price_typical=data.price_typical,
            currency=data.currency,
            unit=data.unit,
            published_at=data.published_at,
            is_test_fixture=data.is_test_fixture,
            verification_status="verified",
        )
        self.db.add(obs)
        await self.db.flush()
        return obs

    async def list_observations(
        self,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        limit: int = 50,
    ) -> List[MarketPriceObservation]:
        """Query recent market price observations."""
        query = select(MarketPriceObservation).order_by(desc(MarketPriceObservation.published_at)).limit(limit)
        if variety:
            query = query.where(MarketPriceObservation.variety == variety)
        if grade:
            query = query.where(MarketPriceObservation.grade == grade)
        res = await self.db.execute(query)
        return list(res.scalars().all())

    async def generate_price_recommendation(
        self,
        user_id: Optional[uuid.UUID],
        req: PriceRecommendationCreate,
    ) -> PriceRecommendation:
        """Fetch market observations and produce a deterministic PriceRecommendation record."""
        # 1. Fetch recent observations
        obs_list = await self.list_observations(variety=req.variety, grade=req.grade, limit=100)
        
        # 2. Compute reference price
        ref_price, valid_obs, discards = self.calculate_market_reference(
            obs_list,
            variety=req.variety,
            grade=req.grade,
        )

        # 3. Check previous approved price
        prev_price = await self.get_active_price(req.farm_id, req.variety, req.grade)
        prev_amt = prev_price.approved_price if prev_price else None

        # 4. Deterministic computation
        floor_price, suggested_price, explanation = self.calculate_deterministic_price(
            cost_floor=req.cost_floor,
            logistics_cost=req.logistics_cost,
            min_margin_percent=req.min_margin_percent,
            market_reference_price=ref_price,
            quality_multiplier=req.quality_multiplier,
            strategy=req.strategy,
            ceiling_price=req.ceiling_price,
            previous_price=prev_amt,
        )

        rec = PriceRecommendation(
            farm_id=req.farm_id,
            variety=req.variety,
            grade=req.grade,
            cost_floor=req.cost_floor,
            logistics_cost=req.logistics_cost,
            min_margin_percent=req.min_margin_percent,
            market_reference_price=ref_price,
            strategy=req.strategy,
            floor_price=floor_price,
            ceiling_price=req.ceiling_price,
            suggested_price=suggested_price,
            status="pending",
            explanation=explanation,
            created_by_id=user_id,
        )
        self.db.add(rec)
        await self.db.flush()

        audit = PriceApprovalAudit(
            recommendation_id=rec.id,
            farm_id=rec.farm_id,
            action="created",
            new_price=rec.suggested_price,
            actor_id=user_id,
            notes="Tạo đề xuất giá tự động từ Deterministic Pricing Engine",
        )
        self.db.add(audit)
        await self.db.flush()

        return rec

    async def approve_recommendation(
        self,
        recommendation_id: uuid.UUID,
        user: User,
        approval_req: PriceApprovalRequest,
    ) -> PriceRecommendation:
        """Approve a price recommendation and activate the selling price."""
        query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
        res = await self.db.execute(query)
        rec = res.scalar_one_or_none()
        if not rec:
            raise ValueError("Không tìm thấy đề xuất giá")

        final_price = approval_req.approved_price or rec.suggested_price
        if final_price < rec.floor_price:
            raise ValueError(f"Giá duyệt ({final_price:,.0f}) không được thấp hơn giá sàn ({rec.floor_price:,.0f} VND/kg)")

        prev_active = await self.get_active_price(rec.farm_id, rec.variety, rec.grade)
        old_price = prev_active.approved_price if prev_active else None

        rec.status = "approved"
        rec.approved_price = final_price
        rec.approved_by_id = user.id
        rec.approval_note = approval_req.notes
        rec.effective_from = datetime.now(timezone.utc)

        audit = PriceApprovalAudit(
            recommendation_id=rec.id,
            farm_id=rec.farm_id,
            action="approved",
            previous_price=old_price,
            new_price=final_price,
            actor_id=user.id,
            notes=approval_req.notes or f"Phê duyệt giá bán {final_price:,.0f} VND/kg",
        )
        self.db.add(audit)
        await self.db.flush()
        return rec

    async def reject_recommendation(
        self,
        recommendation_id: uuid.UUID,
        user: User,
        notes: Optional[str] = None,
    ) -> PriceRecommendation:
        """Reject a price recommendation."""
        query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
        res = await self.db.execute(query)
        rec = res.scalar_one_or_none()
        if not rec:
            raise ValueError("Không tìm thấy đề xuất giá")

        rec.status = "rejected"
        rec.approval_note = notes

        audit = PriceApprovalAudit(
            recommendation_id=rec.id,
            farm_id=rec.farm_id,
            action="rejected",
            actor_id=user.id,
            notes=notes or "Từ chối đề xuất giá",
        )
        self.db.add(audit)
        await self.db.flush()
        return rec

    async def rollback_price(
        self,
        recommendation_id: uuid.UUID,
        user: User,
        rollback_req: PriceRollbackRequest,
    ) -> PriceRecommendation:
        """Rollback an approved price recommendation to previous price."""
        query = select(PriceRecommendation).where(PriceRecommendation.id == recommendation_id)
        res = await self.db.execute(query)
        rec = res.scalar_one_or_none()
        if not rec or rec.status != "approved":
            raise ValueError("Chỉ có thể thu hồi đề xuất giá đã được duyệt")

        curr_price = rec.approved_price
        rec.status = "rolled_back"

        # Find previous approved recommendation
        prev_query = (
            select(PriceRecommendation)
            .where(
                PriceRecommendation.farm_id == rec.farm_id,
                PriceRecommendation.variety == rec.variety,
                PriceRecommendation.grade == rec.grade,
                PriceRecommendation.status == "approved",
                PriceRecommendation.id != rec.id,
            )
            .order_by(desc(PriceRecommendation.effective_from))
            .limit(1)
        )
        prev_res = await self.db.execute(prev_query)
        prev_rec = prev_res.scalar_one_or_none()
        reverted_to = prev_rec.approved_price if prev_rec else None

        audit = PriceApprovalAudit(
            recommendation_id=rec.id,
            farm_id=rec.farm_id,
            action="rolled_back",
            previous_price=curr_price,
            new_price=reverted_to,
            actor_id=user.id,
            notes=rollback_req.notes or f"Thu hồi giá đã duyệt, khôi phục mức: {reverted_to}",
        )
        self.db.add(audit)
        await self.db.flush()
        return rec

    async def get_active_price(
        self,
        farm_id: uuid.UUID,
        variety: str = "MD2",
        grade: str = "Grade A",
    ) -> Optional[PriceRecommendation]:
        """Fetch current active approved selling price for given farm and pineapple grade."""
        query = (
            select(PriceRecommendation)
            .where(
                PriceRecommendation.farm_id == farm_id,
                PriceRecommendation.variety == variety,
                PriceRecommendation.grade == grade,
                PriceRecommendation.status == "approved",
            )
            .order_by(desc(PriceRecommendation.effective_from))
            .limit(1)
        )
        res = await self.db.execute(query)
        return res.scalar_one_or_none()
