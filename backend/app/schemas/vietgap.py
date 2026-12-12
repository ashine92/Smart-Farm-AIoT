"""
Pydantic schemas for VietGAP TCVN 11892-1:2026 Annex C Forms (C.1, C.2, C.3, C.4).
Strictly separates standard TCVN columns from internal technical provenance fields.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, Field


# ── FORM C.1 SCHEMAS ──────────────────────────────────────────────────────────

class C1RecordBase(BaseModel):
    evaluation_date: date = Field(..., description="C1 Col 1: Ngày đánh giá / phân tích")
    target_type: str = Field("SOIL", description="Đối tượng: SOIL (Đất/giá thể), WATER (Nước tưới/sơ chế), PRODUCT (Sản phẩm)")
    indicator: str = Field(..., description="C1 Col 2: Chỉ tiêu đánh giá / phân tích")
    result_pass: bool = Field(False, description="C1 Col 3: Kết quả - Đạt")
    result_fail: bool = Field(False, description="C1 Col 4: Kết quả - Không đạt")
    cause_and_corrective_action: Optional[str] = Field(None, description="C1 Col 5: Nguyên nhân và biện pháp khắc phục")
    notes: Optional[str] = Field(None, description="C1 Col 6: Ghi chú (Mã phiếu phân tích, phòng kiểm nghiệm)")


class C1RecordCreate(C1RecordBase):
    farm_id: Optional[uuid.UUID] = None
    evidence_ref: Optional[str] = None
    is_draft: bool = False
    verification_status: Optional[str] = None


class C1RecordResponse(C1RecordBase):
    id: uuid.UUID
    farm_id: uuid.UUID
    source_entity: str
    source_record_id: Optional[str] = None
    evidence_ref: Optional[str] = None
    verification_status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class C1TableProjection(BaseModel):
    title: str = "BẢNG C.1 — BIỂU MẪU GHI CHÉP CÁC CHỈ TIÊU VỀ ĐẤT/GIÁ THỂ, NƯỚC TƯỚI, NƯỚC PHỤC VỤ SƠ CHẾ VÀ SẢN PHẨM"
    standard_code: str = "TCVN 11892-1:2026 (Phụ lục C)"
    leaf_column_count: int = 6
    columns: List[str] = [
        "Ngày đánh giá",
        "Chỉ tiêu",
        "Kết quả phân tích - Đạt",
        "Kết quả phân tích - Không đạt",
        "Nguyên nhân và biện pháp khắc phục",
        "Ghi chú",
    ]
    footnotes: List[str] = [
        "Ghi chú: Đánh dấu (X) vào ô Đạt hoặc Không đạt tương ứng với kết quả phân tích phòng thử nghiệm.",
        "Ghi rõ số hiệu phiếu kết quả thử nghiệm/phân tích và tên tổ chức thử nghiệm được chỉ định tại cột Ghi chú.",
    ]
    rows: List[C1RecordResponse]
    total_records: int


# ── FORM C.2 SCHEMAS ──────────────────────────────────────────────────────────

class C2RecordBase(BaseModel):
    purchase_or_production_date: date = Field(..., description="C2 Col 1: Ngày mua hoặc ngày sản xuất")
    material_name: str = Field(..., description="C2 Col 2: Tên vật tư")
    quantity: str = Field(..., description="C2 Col 3: Khối lượng / Số lượng kèm đơn vị")
    supplier_name_address: Optional[str] = Field(None, description="C2 Col 4: Tên, địa chỉ nơi mua")
    expiry_date: Optional[date] = Field(None, description="C2 Col 5: Hạn sử dụng")
    production_ingredients: Optional[str] = Field(None, description="C2 Col 6: Nhóm tự sản xuất - Nguyên liệu sản xuất")
    processing_method: Optional[str] = Field(None, description="C2 Col 7: Nhóm tự sản xuất - Phương pháp xử lý")
    processing_chemicals: Optional[str] = Field(None, description="C2 Col 8: Nhóm tự sản xuất - Hóa chất xử lý")
    processor: Optional[str] = Field(None, description="C2 Col 9: Nhóm tự sản xuất - Người thực hiện")


class C2RecordCreate(C2RecordBase):
    farm_id: Optional[uuid.UUID] = None
    is_self_produced: bool = False
    evidence_ref: Optional[str] = None
    is_draft: bool = False
    verification_status: Optional[str] = None


class C2RecordResponse(C2RecordBase):
    id: uuid.UUID
    farm_id: uuid.UUID
    is_self_produced: bool
    source_entity: str
    source_record_id: Optional[str] = None
    evidence_ref: Optional[str] = None
    verification_status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class C2TableProjection(BaseModel):
    title: str = "BẢNG C.2 — BIỂU MẪU GHI CHÉP MUA HOẶC TỰ SẢN XUẤT VẬT TƯ ĐẦU VÀO"
    standard_code: str = "TCVN 11892-1:2026 (Phụ lục C)"
    leaf_column_count: int = 9
    columns: List[str] = [
        "Ngày mua/sản xuất",
        "Tên vật tư",
        "Khối lượng / Số lượng",
        "Tên, địa chỉ nơi mua",
        "Hạn sử dụng",
        "Vật tư tự sản xuất - Nguyên liệu sản xuất",
        "Vật tư tự sản xuất - Phương pháp xử lý",
        "Vật tư tự sản xuất - Hóa chất xử lý",
        "Vật tư tự sản xuất - Người thực hiện",
    ]
    footnotes: List[str] = [
        "Ghi chú: Áp dụng cho giống, phân bón, thuốc BVTV, giá thể và các chất hỗ trợ sản xuất khác.",
        "Đối với vật tư tự sản xuất (phân ủ hữu cơ, chế phẩm sinh học...), bắt buộc ghi rõ nguyên liệu, phương pháp và người phụ trách.",
    ]
    rows: List[C2RecordResponse]
    total_records: int


# ── FORM C.3 SCHEMAS ──────────────────────────────────────────────────────────

class C3RecordBase(BaseModel):
    activity_date: date = Field(..., description="C3 Col 1: Ngày thực hiện")
    fertilizer_name: Optional[str] = Field(None, description="C3 Col 2: Nhóm bón phân - Tên phân bón")
    fertilizer_quantity: Optional[str] = Field(None, description="C3 Col 3: Nhóm bón phân - Lượng bón")
    pesticide_name_and_active_ingredient: Optional[str] = Field(None, description="C3 Col 4: Nhóm thuốc BVTV - Tên thuốc và hoạt chất")
    pesticide_concentration_quantity: Optional[str] = Field(None, description="C3 Col 5: Nhóm thuốc BVTV - Nồng độ / Lượng dùng")
    pre_harvest_interval: Optional[int] = Field(None, description="C3 Col 6: Nhóm thuốc BVTV - Thời gian cách ly (ngày)")
    application_reason: Optional[str] = Field(None, description="C3 Col 7: Nhóm thuốc BVTV - Lý do sử dụng")
    harvest_quantity: Optional[float] = Field(None, description="C3 Col 8: Khối lượng thu hoạch (kg)")
    processing_location_method: Optional[str] = Field(None, description="C3 Col 9: Địa điểm và phương pháp sơ chế")
    product_dispatch_date: Optional[date] = Field(None, description="C3 Col 10: Ngày xuất hàng")
    buyer_name_address: Optional[str] = Field(None, description="C3 Col 11: Tên, địa chỉ nơi mua")
    sold_quantity: Optional[float] = Field(None, description="C3 Col 12: Khối lượng bán (kg)")


class C3RecordCreate(C3RecordBase):
    provenance: Optional[dict] = None  # Confirmed payload provenance, not certification.
    farm_id: Optional[uuid.UUID] = None
    batch_id: Optional[uuid.UUID] = None
    product_name_variety: str = "Dứa MD2"
    plot_reference: str = "Lô D01"
    area_m2: float = 10000.0
    planting_date: Optional[date] = None
    is_draft: bool = False
    verification_status: Optional[str] = None


class C3RecordResponse(C3RecordBase):
    id: uuid.UUID
    farm_id: uuid.UUID
    batch_id: Optional[uuid.UUID] = None
    product_name_variety: str
    plot_reference: str
    area_m2: float
    planting_date: Optional[date] = None
    source_entity: str
    source_record_id: Optional[str] = None
    verification_status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class C3HeaderInfo(BaseModel):
    product_name_variety: Optional[str] = None
    plot_reference: Optional[str] = None
    area_m2: Optional[float] = None
    area_ha: Optional[float] = None
    planting_date: Optional[date] = None


class C3TableProjection(BaseModel):
    title: str = "BẢNG C.3 — BIỂU MẪU GHI CHÉP VỀ QUÁ TRÌNH SẢN XUẤT VÀ TIÊU THỤ SẢN PHẨM"
    standard_code: str = "TCVN 11892-1:2026 (Phụ lục C)"
    leaf_column_count: int = 12
    header_info: C3HeaderInfo
    columns: List[str] = [
        "Ngày thực hiện",
        "Bón phân - Tên phân bón",
        "Bón phân - Lượng bón",
        "Thuốc BVTV - Tên thuốc và hoạt chất",
        "Thuốc BVTV - Nồng độ/Lượng dùng",
        "Thuốc BVTV - Thời gian cách ly (ngày)",
        "Thuốc BVTV - Lý do sử dụng",
        "Khối lượng thu hoạch (kg)",
        "Địa điểm và phương pháp sơ chế",
        "Ngày xuất hàng",
        "Tên, địa chỉ nơi mua",
        "Khối lượng bán (kg)",
    ]
    footnotes: List[str] = [
        "Ghi chú: Ghi chép đầy đủ các hoạt động bón phân, phòng trừ sâu bệnh, thu hoạch và xuất bán.",
        "Tuân thủ nghiêm ngặt thời gian cách ly (PHI) của thuốc bảo vệ thực vật trước khi thu hoạch.",
    ]
    rows: List[C3RecordResponse]
    total_records: int


# ── FORM C.4 SCHEMAS ──────────────────────────────────────────────────────────

class C4RecordBase(BaseModel):
    product_name: str = Field(..., description="C4 Col 1: Tên sản phẩm")
    plot_reference: str = Field(..., description="C4 Col 2: Mã lô/thửa")
    sale_date: date = Field(..., description="C4 Col 3: Ngày bán")
    sold_quantity_kg: float = Field(..., description="C4 Col 4: Khối lượng đã bán (kg)")
    contamination_detected_date: date = Field(..., description="C4 Col 5: Ngày phát hiện ô nhiễm")
    buyer_notification_date: Optional[date] = Field(None, description="C4 Col 6: Ngày thông báo cho người mua")
    recall_date: Optional[date] = Field(None, description="C4 Col 7: Ngày thu hồi")
    recalled_quantity_kg: Optional[float] = Field(None, description="C4 Col 8: Khối lượng thu hồi (kg)")
    investigation_results: Optional[str] = Field(None, description="C4 Col 9: Kết quả điều tra nguyên nhân")
    preventive_actions: Optional[str] = Field(None, description="C4 Col 10: Biện pháp khắc phục/phòng ngừa")


class C4RecordCreate(C4RecordBase):
    farm_id: Optional[uuid.UUID] = None
    batch_id: Optional[uuid.UUID] = None
    evidence_ref: Optional[str] = None
    is_draft: bool = False
    verification_status: Optional[str] = None


class C4RecordResponse(C4RecordBase):
    id: uuid.UUID
    farm_id: uuid.UUID
    batch_id: Optional[uuid.UUID] = None
    source_entity: str
    source_record_id: Optional[str] = None
    evidence_ref: Optional[str] = None
    verification_status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class C4TableProjection(BaseModel):
    title: str = "BẢNG C.4 — BIỂU MẪU GHI CHÉP THEO DÕI SẢN PHẨM THỰC PHẨM BỊ Ô NHIỄM"
    standard_code: str = "TCVN 11892-1:2026 (Phụ lục C)"
    leaf_column_count: int = 10
    columns: List[str] = [
        "Tên sản phẩm",
        "Mã lô/thửa",
        "Ngày bán",
        "Khối lượng đã bán (kg)",
        "Ngày phát hiện ô nhiễm",
        "Ngày thông báo cho người mua",
        "Ngày thu hồi",
        "Khối lượng thu hồi (kg)",
        "Kết quả điều tra nguyên nhân",
        "Biện pháp khắc phục/phòng ngừa",
    ]
    footnotes: List[str] = [
        "Ghi chú: Áp dụng khi phát hiện sản phẩm không đảm bảo an toàn thực phẩm.",
        "Phải lưu trữ đầy đủ hồ sơ thông báo khách hàng và chứng từ tiêu hủy / xử lý thu hồi.",
    ]
    rows: List[C4RecordResponse]
    total_records: int


# ── COMPLETENESS & DRAFT AUDIT ───────────────────────────────────────────────

class VietGAPCompletenessItem(BaseModel):
    form_code: str  # C1, C2, C3, C4
    form_name: str
    required_leaf_columns: int
    total_records: int
    missing_fields_count: int
    completeness_score: Optional[float]  # null when applicability is unknown
    status: str  # COMPLETE, INCOMPLETE, EMPTY
    recommendations: List[str]


class VietGAPCompletenessSummary(BaseModel):
    farm_id: uuid.UUID
    farm_name: str
    overall_compliance: Optional[float]
    assessment_scope: str = 'Existing record field completeness; not certification or legal compliance'
    forms: List[VietGAPCompletenessItem]

