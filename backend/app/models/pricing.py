"""
Pricing and Market Intelligence Models (WS-05).
Implements the 5 distinct price types:
1. Market observation (raw / curated feed)
2. Reference price (normalized market baseline)
3. Recommended price (deterministic pricing engine output)
4. Approved selling price (human-in-the-loop farm manager approval)
5. Published selling price (active commercial price)
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class MarketPriceObservation(BaseModel):
    """Raw or curated market price observation collected from agricultural feeds."""

    __tablename__ = "market_price_observations"

    source_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product: Mapped[str] = mapped_column(String(100), default="pineapple", index=True, nullable=False)
    variety: Mapped[str] = mapped_column(String(50), default="MD2", index=True, nullable=False)
    grade: Mapped[str] = mapped_column(String(50), default="Grade A", nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False)
    market_level: Mapped[str] = mapped_column(String(50), default="farmgate", nullable=False)  # farmgate, wholesale, retail
    
    price_min: Mapped[float] = mapped_column(Float, nullable=False)
    price_max: Mapped[float] = mapped_column(Float, nullable=False)
    price_typical: Mapped[float] = mapped_column(Float, nullable=False)
    
    currency: Mapped[str] = mapped_column(String(10), default="VND", nullable=False)
    unit: Mapped[str] = mapped_column(String(20), default="kg", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(50), default="verified", nullable=False)  # verified, unverified, rejected
    
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        Index("ix_mkt_variety_grade", "variety", "grade"),
        Index("ix_mkt_published_at", "published_at"),
    )


class PriceRecommendation(BaseModel):
    """Deterministic price recommendation produced by the Pricing Service."""

    __tablename__ = "price_recommendations"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    variety: Mapped[str] = mapped_column(String(50), default="MD2", index=True, nullable=False)
    grade: Mapped[str] = mapped_column(String(50), default="Grade A", nullable=False)
    
    # Cost & Strategy Inputs
    cost_floor: Mapped[float] = mapped_column(Float, nullable=False)  # Chi phí sản xuất (VND/kg)
    logistics_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # Vận chuyển (VND/kg)
    min_margin_percent: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)  # 15%
    market_reference_price: Mapped[float] = mapped_column(Float, nullable=False)  # Giá tham chiếu thị trường
    strategy: Mapped[str] = mapped_column(String(50), default="cost_plus", nullable=False)  # cost_plus, market_match, premium_margin
    
    # Deterministic Engine Outputs
    floor_price: Mapped[float] = mapped_column(Float, nullable=False)  # Giá sàn bất khả xâm phạm
    ceiling_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    suggested_price: Mapped[float] = mapped_column(Float, nullable=False)  # Giá đề xuất
    
    # Workflow State
    status: Mapped[str] = mapped_column(String(50), default="pending", index=True, nullable=False)  # pending, approved, rejected, rolled_back
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Approvals & Auditing
    created_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    approval_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    effective_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    audits = relationship(
        "PriceApprovalAudit",
        back_populates="recommendation",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PriceApprovalAudit(BaseModel):
    """Audit log tracking price recommendation state changes, approvals, and rollbacks."""

    __tablename__ = "price_approval_audits"

    recommendation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_recommendations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)  # created, approved, rejected, rolled_back
    previous_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    new_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    recommendation = relationship("PriceRecommendation", back_populates="audits")
