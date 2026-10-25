"""
Pricing and Market Intelligence Pydantic Schemas (WS-05).
"""

import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class MarketObservationCreate(BaseModel):
    source_id: str = Field(..., max_length=100)
    source_name: str = Field(..., max_length=255)
    product: str = Field("pineapple", max_length=100)
    variety: str = Field("MD2", max_length=50)
    grade: str = Field("Grade A", max_length=50)
    region: str = Field(..., max_length=100)
    market_level: str = Field("farmgate", max_length=50)  # farmgate, wholesale, retail
    price_min: float = Field(..., gt=0)
    price_max: float = Field(..., gt=0)
    price_typical: float = Field(..., gt=0)
    currency: str = Field("VND", max_length=10)
    unit: str = Field("kg", max_length=20)
    published_at: datetime
    is_test_fixture: bool = False

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        if v.upper() not in {"VND", "USD"}:
            raise ValueError("Chỉ hỗ trợ đơn vị tiền tệ VND (hoặc quy đổi USD)")
        return v.upper()

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, v: str) -> str:
        if v.lower() not in {"kg", "tấn", "yến", "quả", "trái"}:
            raise ValueError("Đơn vị đo lường không hợp lệ (hỗ trợ: kg, tấn, yến, quả)")
        return v.lower()


class MarketObservationOut(BaseModel):
    id: uuid.UUID
    source_id: str
    source_name: str
    product: str
    variety: str
    grade: str
    region: str
    market_level: str
    price_min: float
    price_max: float
    price_typical: float
    currency: str
    unit: str
    verification_status: str
    published_at: datetime
    fetched_at: datetime
    is_test_fixture: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PriceRecommendationCreate(BaseModel):
    farm_id: uuid.UUID
    variety: str = Field("MD2", max_length=50)
    grade: str = Field("Grade A", max_length=50)
    cost_floor: float = Field(..., gt=0, description="Chi phí sản xuất tối thiểu trên mỗi kg (VND/kg)")
    logistics_cost: float = Field(0.0, ge=0, description="Chi phí vận chuyển/logistics (VND/kg)")
    min_margin_percent: float = Field(0.15, ge=0, le=2.0, description="Biên lợi nhuận tối thiểu (0.15 = 15%)")
    strategy: str = Field("cost_plus", description="Chiến lược định giá: cost_plus, market_match, premium_margin")
    quality_multiplier: float = Field(1.0, gt=0, le=3.0, description="Hệ số chất lượng quả (0.8 - 1.5)")
    ceiling_price: Optional[float] = Field(None, gt=0, description="Giá trần tùy chọn (VND/kg)")


class PriceApprovalAuditOut(BaseModel):
    id: uuid.UUID
    action: str
    previous_price: Optional[float] = None
    new_price: Optional[float] = None
    actor_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class PriceRecommendationOut(BaseModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    variety: str
    grade: str
    cost_floor: float
    logistics_cost: float
    min_margin_percent: float
    market_reference_price: float
    strategy: str
    floor_price: float
    ceiling_price: Optional[float]
    suggested_price: float
    status: str
    explanation: str
    created_by_id: Optional[uuid.UUID]
    approved_by_id: Optional[uuid.UUID]
    approved_price: Optional[float]
    approval_note: Optional[str]
    effective_from: Optional[datetime]
    created_at: datetime
    audits: List[PriceApprovalAuditOut] = []

    class Config:
        from_attributes = True


class PriceApprovalRequest(BaseModel):
    approved_price: Optional[float] = Field(None, gt=0, description="Giá duyệt bán (để trống nếu duyệt theo giá đề xuất)")
    notes: Optional[str] = Field(None, description="Ghi chú phê duyệt của Quản lý trang trại")


class PriceRollbackRequest(BaseModel):
    notes: Optional[str] = Field(None, description="Lý do thu hồi / khôi phục giá trước đó")


class ActiveSellingPriceOut(BaseModel):
    farm_id: uuid.UUID
    variety: str
    grade: str
    active_price: float
    effective_from: Optional[datetime]
    approved_by_id: Optional[uuid.UUID]
    source_recommendation_id: uuid.UUID
