"""
VietGAP Recording Forms models according to TCVN 11892-1:2026 (Annex C).
Includes:
- Table C.1: Assessment of soil/substrate, irrigation water, washing water, and products (6 leaf columns).
- Table C.2: Purchase or self-production of input materials (9 leaf columns).
- Table C.3: Production process and product sales (12 leaf columns + header metadata).
- Table C.4: Contaminated product tracking and recall (10 leaf columns).
Technical audit & provenance fields are kept separate from standard TCVN columns.
"""

from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class VietGAPC1Assessment(BaseModel):
    """
    TCVN 11892-1:2026 - BẢNG C.1:
    Biểu mẫu ghi chép các chỉ tiêu về đất/giá thể, nước tưới, nước phục vụ sơ chế và sản phẩm.
    Standard columns: 6 leaf columns.
    """

    __tablename__ = "vietgap_c1_assessments"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 1. Ngày đánh giá / phân tích (rowspan=2)
    evaluation_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
        comment="C1 Col 1: Ngày đánh giá / phân tích",
    )

    # Nhóm đối tượng chỉ tiêu (Đất/giá thể | Nước tưới / sơ chế | Sản phẩm)
    target_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="SOIL",
        comment="Phân loại: SOIL (Đất/giá thể), WATER (Nước tưới/sơ chế), PRODUCT (Sản phẩm)",
    )

    # 2. Chỉ tiêu (rowspan=2)
    indicator: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="C1 Col 2: Chỉ tiêu phân tích/đánh giá (ví dụ: Kim loại nặng Pb, As; Vi sinh vật)",
    )

    # 3 & 4. Kết quả phân tích (Header nhóm 2 cột)
    result_pass: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="C1 Col 3: Kết quả phân tích - Đạt (Đánh dấu X)",
    )
    result_fail: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="C1 Col 4: Kết quả phân tích - Không đạt (Đánh dấu X)",
    )

    # 5. Nguyên nhân và biện pháp khắc phục (rowspan=2)
    cause_and_corrective_action: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C1 Col 5: Nguyên nhân và biện pháp khắc phục nếu không đạt",
    )

    # 6. Ghi chú (rowspan=2)
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C1 Col 6: Ghi chú (Số hiệu phiếu phân tích, phòng thử nghiệm công nhận VILAS/LAS)",
    )

    # ── Provenance & Audit fields (Tách biệt khỏi cột chuẩn) ───────────
    source_entity: Mapped[str] = mapped_column(String(50), default="manual", nullable=False)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    evidence_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="VERIFIED", nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Relationships
    farm = relationship("Farm", lazy="noload")


class VietGAPC2InputMaterial(BaseModel):
    """
    TCVN 11892-1:2026 - BẢNG C.2:
    Biểu mẫu ghi chép mua hoặc tự sản xuất vật tư đầu vào.
    Standard columns: 9 leaf columns.
    """

    __tablename__ = "vietgap_c2_input_materials"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 1. Ngày mua/sản xuất (rowspan=2)
    purchase_or_production_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
        comment="C2 Col 1: Ngày mua hoặc ngày tự sản xuất",
    )

    # 2. Tên vật tư (rowspan=2)
    material_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="C2 Col 2: Tên vật tư (giống, phân bón, thuốc BVTV, giá thể...)",
    )

    # 3. Khối lượng/Số lượng (rowspan=2)
    quantity: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="C2 Col 3: Khối lượng hoặc số lượng kèm đơn vị (ví dụ: '500 kg', '20 bao')",
    )

    # 4. Tên, địa chỉ nơi mua (rowspan=2)
    supplier_name_address: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="C2 Col 4: Tên, địa chỉ cơ sở cung cấp vật tư",
    )

    # 5. Hạn sử dụng (rowspan=2)
    expiry_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        comment="C2 Col 5: Hạn sử dụng của vật tư",
    )

    # Nhóm Vật tư tự sản xuất (Header nhóm 4 cột con)
    # 6. Nguyên liệu sản xuất
    production_ingredients: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C2 Col 6: Nhóm tự sản xuất - Nguyên liệu sản xuất (phân chuồng, rơm rạ, phụ phẩm)",
    )

    # 7. Phương pháp xử lý
    processing_method: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C2 Col 7: Nhóm tự sản xuất - Phương pháp xử lý (ủ háo khí, ủ kỵ khí...)",
    )

    # 8. Hóa chất xử lý
    processing_chemicals: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C2 Col 8: Nhóm tự sản xuất - Hóa chất/chế phẩm sinh học xử lý (Trichoderma, EM...)",
    )

    # 9. Người thực hiện
    processor: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="C2 Col 9: Nhóm tự sản xuất - Họ tên người thực hiện sản xuất",
    )

    # ── Provenance & Audit fields ──────────────────────────────────────
    is_self_produced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_entity: Mapped[str] = mapped_column(String(50), default="manual", nullable=False)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    evidence_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="VERIFIED", nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Relationships
    farm = relationship("Farm", lazy="noload")


class VietGAPC3ProductionSales(BaseModel):
    """
    TCVN 11892-1:2026 - BẢNG C.3:
    Biểu mẫu ghi chép về quá trình sản xuất và tiêu thụ sản phẩm.
    Header metadata: Sản phẩm & giống, Mã lô/thửa, Diện tích, Ngày gieo/trồng.
    Standard columns: 12 leaf columns.
    """

    __tablename__ = "vietgap_c3_production_sales"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ── Thông tin đầu bảng (Header Info) ────────────────────────────────
    product_name_variety: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="Dứa MD2",
        comment="Header: Tên sản phẩm và giống",
    )
    plot_reference: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Header: Mã lô/thửa/vườn hoặc đơn vị sản xuất",
    )
    area_m2: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=10000.0,
        comment="Header: Diện tích (m² hoặc quy đổi ra ha)",
    )
    planting_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        comment="Header: Ngày gieo/trồng",
    )

    # ── 12 Cột dữ liệu chuẩn theo TCVN 11892-1:2026 ───────────────────
    # 1. Ngày thực hiện (rowspan=2)
    activity_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
        comment="C3 Col 1: Ngày thực hiện",
    )

    # Nhóm Bón phân (Header nhóm 2 cột con)
    # 2. Tên phân bón
    fertilizer_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="C3 Col 2: Nhóm Bón phân - Tên phân bón (NPK, hữu cơ vi sinh...)",
    )
    # 3. Khối lượng/Lượng bón (kg)
    fertilizer_quantity: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="C3 Col 3: Nhóm Bón phân - Khối lượng/Lượng bón",
    )

    # Nhóm Sử dụng thuốc BVTV (Header nhóm 4 cột con)
    # 4. Tên thuốc và hoạt chất
    pesticide_name_and_active_ingredient: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="C3 Col 4: Nhóm Thuốc BVTV - Tên thuốc thương phẩm và tên hoạt chất",
    )
    # 5. Nồng độ/Lượng dùng
    pesticide_concentration_quantity: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="C3 Col 5: Nhóm Thuốc BVTV - Nồng độ hoặc liều lượng sử dụng",
    )
    # 6. Thời gian cách ly (ngày)
    pre_harvest_interval: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="C3 Col 6: Nhóm Thuốc BVTV - Thời gian cách ly (PHI) theo ngày",
    )
    # 7. Lý do sử dụng
    application_reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C3 Col 7: Nhóm Thuốc BVTV - Lý do sử dụng (đối tượng dịch hại phòng trừ)",
    )

    # 8. Khối lượng thu hoạch (kg) (rowspan=2)
    harvest_quantity: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="C3 Col 8: Khối lượng thu hoạch (kg)",
    )

    # 9. Địa điểm và phương pháp sơ chế (rowspan=2)
    processing_location_method: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C3 Col 9: Địa điểm và phương pháp sơ chế (phân loại, làm sạch, đóng gói)",
    )

    # 10. Ngày xuất hàng (rowspan=2)
    product_dispatch_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        comment="C3 Col 10: Ngày xuất hàng khỏi đơn vị",
    )

    # 11. Tên, địa chỉ nơi mua (rowspan=2)
    buyer_name_address: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="C3 Col 11: Tên, địa chỉ cơ sở thu mua / khách hàng",
    )

    # 12. Khối lượng bán (kg) (rowspan=2)
    sold_quantity: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="C3 Col 12: Khối lượng sản phẩm đã bán (kg)",
    )

    # ── Provenance & Audit fields ──────────────────────────────────────
    source_entity: Mapped[str] = mapped_column(String(50), default="manual", nullable=False)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="VERIFIED", nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Relationships
    farm = relationship("Farm", lazy="noload")
    batch = relationship("FarmBatch", lazy="noload")


class VietGAPC4Contamination(BaseModel):
    """
    TCVN 11892-1:2026 - BẢNG C.4:
    Biểu mẫu ghi chép theo dõi sản phẩm thực phẩm bị ô nhiễm.
    Standard columns: 10 leaf columns.
    """

    __tablename__ = "vietgap_c4_contaminations"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farm_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # 1. Tên sản phẩm
    product_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="C4 Col 1: Tên sản phẩm bị phát hiện ô nhiễm",
    )

    # 2. Mã lô/thửa
    plot_reference: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="C4 Col 2: Mã lô/thửa hoặc đơn vị sản xuất liên quan",
    )

    # 3. Ngày bán
    sale_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="C4 Col 3: Ngày đã xuất bán lô hàng",
    )

    # 4. Khối lượng đã bán (kg)
    sold_quantity_kg: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        comment="C4 Col 4: Khối lượng sản phẩm đã bán (kg)",
    )

    # 5. Ngày phát hiện ô nhiễm
    contamination_detected_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
        comment="C4 Col 5: Ngày phát hiện hoặc nhận được cảnh báo ô nhiễm",
    )

    # 6. Ngày thông báo cho người mua
    buyer_notification_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        comment="C4 Col 6: Ngày thực hiện thông báo cho bên mua/khách hàng",
    )

    # 7. Ngày thu hồi
    recall_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        comment="C4 Col 7: Ngày bắt đầu tiến hành thu hồi sản phẩm",
    )

    # 8. Khối lượng thu hồi (kg)
    recalled_quantity_kg: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="C4 Col 8: Khối lượng sản phẩm thu hồi được (kg)",
    )

    # 9. Kết quả điều tra nguyên nhân
    investigation_results: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C4 Col 9: Kết quả điều tra nguyên nhân gây ô nhiễm",
    )

    # 10. Biện pháp khắc phục/phòng ngừa
    preventive_actions: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="C4 Col 10: Biện pháp khắc phục và hành động phòng ngừa tái diễn",
    )

    # ── Provenance & Audit fields ──────────────────────────────────────
    source_entity: Mapped[str] = mapped_column(String(50), default="manual", nullable=False)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    evidence_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="VERIFIED", nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Relationships
    farm = relationship("Farm", lazy="noload")
    batch = relationship("FarmBatch", lazy="noload")

