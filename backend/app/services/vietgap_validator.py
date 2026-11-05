"""
VietGAP Contextual Validation Engine (TCVN 11892-1:2026 Annex C).
Defines field requirement levels:
- REQUIRED: Always mandatory for the standard form.
- CONDITIONAL: Mandatory when specific trigger conditions are met.
- OPTIONAL: Non-mandatory, informative.
- NOT_APPLICABLE: Must be empty/omitted given the current context.
- RECOMMENDED: Recommended for audit readiness but not blocking.

Provides formal validators for C.1, C.2, C.3, and C.4 supporting both:
1. 'Save Draft' mode (is_final=False): only validates basic format and integrity.
2. 'Submit/Finalize' mode (is_final=True): strictly enforces required and conditional rules.
"""

from datetime import date
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class RequirementLevel(str, Enum):
    REQUIRED = "REQUIRED"
    CONDITIONAL = "CONDITIONAL"
    OPTIONAL = "OPTIONAL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    RECOMMENDED = "RECOMMENDED"


class FieldValidationRule(BaseModel):
    field_key: str
    form_code: str  # C1, C2, C3, C4
    field_name_vi: str
    requirement_level: RequirementLevel
    trigger_condition: Optional[str] = None
    standard_clause: str
    explanation: str


class ValidationErrorDetail(BaseModel):
    field: str
    requirement: RequirementLevel
    standard_clause: str
    message: str
    trigger_condition: Optional[str] = None


class ValidationResult(BaseModel):
    is_valid: bool
    status: str  # DRAFT, FINALIZED, INVALID
    errors: List[ValidationErrorDetail] = []
    warnings: List[str] = []


class VietGAPValidator:
    """Contextual Validator for TCVN 11892-1:2026 Annex C Forms."""

    # ── FORM C.1 RULES ────────────────────────────────────────────────────────
    C1_RULES = [
        FieldValidationRule(
            field_key="evaluation_date",
            form_code="C1",
            field_name_vi="Ngày đánh giá / phân tích",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.1 & Phụ lục C.1",
            explanation="Bắt buộc ghi nhận thời điểm lấy mẫu hoặc phân tích chỉ tiêu để đối chiếu hiệu lực kiểm nghiệm."
        ),
        FieldValidationRule(
            field_key="indicator",
            form_code="C1",
            field_name_vi="Chỉ tiêu phân tích",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1 & Phụ lục C.1",
            explanation="Bắt buộc nêu rõ chỉ tiêu đánh giá (ví dụ: Kim loại nặng Pb, As, Cd; Vi sinh vật E. coli, Salmonella)."
        ),
        FieldValidationRule(
            field_key="result",
            form_code="C1",
            field_name_vi="Kết quả phân tích (Đạt / Không đạt)",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Phụ lục C.1",
            explanation="Phải đánh dấu chính xác một trong hai kết quả: Đạt (result_pass) hoặc Không đạt (result_fail)."
        ),
        FieldValidationRule(
            field_key="cause_and_corrective_action",
            form_code="C1",
            field_name_vi="Nguyên nhân và biện pháp khắc phục",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi kết quả phân tích là Không đạt (result_fail == True)",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1, 5.2.5.1 & Phụ lục C.1",
            explanation="Nếu chỉ tiêu không đạt ngưỡng an toàn, cơ sở bắt buộc phải điều tra nguyên nhân và có biện pháp xử lý khắc phục kịp thời."
        ),
        FieldValidationRule(
            field_key="notes",
            form_code="C1",
            field_name_vi="Ghi chú (Số phiếu phân tích / Phòng LAS)",
            requirement_level=RequirementLevel.RECOMMENDED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.1",
            explanation="Khuyến nghị ghi rõ số hiệu phiếu kết quả phân tích và tên phòng thử nghiệm đạt chuẩn VILAS/LAS để phục vụ thẩm tra."
        ),
    ]

    # ── FORM C.2 RULES ────────────────────────────────────────────────────────
    C2_RULES = [
        FieldValidationRule(
            field_key="purchase_or_production_date",
            form_code="C2",
            field_name_vi="Ngày mua / sản xuất",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2 & Phụ lục C.2",
            explanation="Bắt buộc ghi nhận thời gian nhập kho hoặc tự phối trộn sản xuất vật tư."
        ),
        FieldValidationRule(
            field_key="material_name",
            form_code="C2",
            field_name_vi="Tên vật tư đầu vào",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2 & Phụ lục C.2",
            explanation="Tên cụ thể của giống, phân bón, thuốc BVTV, giá thể hoặc hóa chất hỗ trợ."
        ),
        FieldValidationRule(
            field_key="quantity",
            form_code="C2",
            field_name_vi="Khối lượng / Số lượng",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2 & Phụ lục C.2",
            explanation="Số lượng kèm đơn vị đo lường (kg, bao, lít...) để phục vụ cân bằng vật tư."
        ),
        FieldValidationRule(
            field_key="supplier_name_address",
            form_code="C2",
            field_name_vi="Tên, địa chỉ nơi mua",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi vật tư mua từ bên ngoài (is_self_produced == False)",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2, 5.1.4.3 & Phụ lục C.2",
            explanation="Đối với vật tư thương mại, bắt buộc ghi rõ cơ sở cung ứng hợp pháp để phục vụ truy xuất nguồn gốc."
        ),
        FieldValidationRule(
            field_key="production_ingredients",
            form_code="C2",
            field_name_vi="Nguyên liệu sản xuất",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi vật tư tự sản xuất tại trang trại (is_self_produced == True)",
            standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1 & Phụ lục C.2",
            explanation="Đối với phân ủ/chế phẩm tự sản xuất, bắt buộc ghi rõ thành phần nguyên liệu (phân chuồng đã qua xử lý nhiệt, rơm rạ, phụ phẩm)."
        ),
        FieldValidationRule(
            field_key="processing_method",
            form_code="C2",
            field_name_vi="Phương pháp xử lý",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi vật tư tự sản xuất tại trang trại (is_self_produced == True)",
            standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1 & Phụ lục C.2",
            explanation="Bắt buộc mô tả phương pháp ủ (ủ háo khí đảo trộn, ủ kỵ khí, lên men sinh học) đảm bảo tiêu diệt mầm bệnh."
        ),
        FieldValidationRule(
            field_key="processor",
            form_code="C2",
            field_name_vi="Người thực hiện sản xuất",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi vật tư tự sản xuất tại trang trại (is_self_produced == True)",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2 & Phụ lục C.2",
            explanation="Bắt buộc quy trách nhiệm cá nhân thực hiện quy trình tự phối chế/ủ."
        ),
    ]

    # ── FORM C.3 RULES ────────────────────────────────────────────────────────
    C3_RULES = [
        FieldValidationRule(
            field_key="activity_date",
            form_code="C3",
            field_name_vi="Ngày thực hiện",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.1 & Phụ lục C.3",
            explanation="Bắt buộc ghi nhận ngày thao tác kỹ thuật, chăm sóc, thu hoạch hoặc xuất bán."
        ),
        FieldValidationRule(
            field_key="fertilizer_info",
            form_code="C3",
            field_name_vi="Thông tin bón phân (Tên phân & Lượng bón)",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi có hoạt động bón phân",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2 & Phụ lục C.3",
            explanation="Nếu ghi nhận bón phân, phải có đầy đủ tên loại phân bón và khối lượng bón cụ thể."
        ),
        FieldValidationRule(
            field_key="pesticide_info",
            form_code="C3",
            field_name_vi="Thông tin thuốc BVTV (Tên thuốc, Hoạt chất, Lượng dùng, PHI, Lý do)",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi có hoạt động sử dụng thuốc bảo vệ thực vật",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2, 5.1.4.1 & Phụ lục C.3",
            explanation="Bắt buộc ghi tên thương phẩm kèm hoạt chất, liều lượng pha/phun, thời gian cách ly (PHI) và đối tượng dịch hại cần phòng trừ."
        ),
        FieldValidationRule(
            field_key="harvest_info",
            form_code="C3",
            field_name_vi="Khối lượng thu hoạch",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi có hoạt động thu hoạch sản phẩm",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2 & Phụ lục C.3",
            explanation="Phải ghi sản lượng thu hoạch theo kg để làm căn cứ cân bằng khối lượng."
        ),
        FieldValidationRule(
            field_key="sale_info",
            form_code="C3",
            field_name_vi="Thông tin tiêu thụ (Ngày xuất, Nơi mua, Khối lượng bán)",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi có hoạt động xuất hàng / bán sản phẩm",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2, 5.1.4.3 & Phụ lục C.3",
            explanation="Bắt buộc ghi rõ ngày xuất kho, đơn vị thu mua và khối lượng bán để đảm bảo truy xuất nguồn gốc hai chiều."
        ),
    ]

    # ── FORM C.4 RULES ────────────────────────────────────────────────────────
    C4_RULES = [
        FieldValidationRule(
            field_key="contamination_core",
            form_code="C4",
            field_name_vi="Thông tin lô hàng bị ô nhiễm (Tên sản phẩm, Mã lô, Ngày bán, Khối lượng bán, Ngày phát hiện)",
            requirement_level=RequirementLevel.REQUIRED,
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1, 5.1.4.3 & Phụ lục C.4",
            explanation="Bắt buộc ghi nhận đầy đủ định danh lô hàng, số lượng xuất và thời điểm phát hiện nguy cơ ô nhiễm."
        ),
        FieldValidationRule(
            field_key="buyer_notification_date",
            form_code="C4",
            field_name_vi="Ngày thông báo cho người mua",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi sản phẩm ô nhiễm đã được bán hoặc giao cho khách hàng (sold_quantity_kg > 0)",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1 & Phụ lục C.4",
            explanation="Cơ sở sản xuất phải khẩn cấp thông báo bằng văn bản hoặc điện thoại cho bên mua ngay khi nhận diện ô nhiễm."
        ),
        FieldValidationRule(
            field_key="recall_info",
            form_code="C4",
            field_name_vi="Thông tin thu hồi (Ngày thu hồi & Khối lượng thu hồi)",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi tiến hành quy trình triệu hồi / thu hồi sản phẩm",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1 & Phụ lục C.4",
            explanation="Bắt buộc ghi nhận ngày bắt đầu thu hồi và tổng khối lượng sản phẩm đã cô lập thu hồi thành công."
        ),
        FieldValidationRule(
            field_key="investigation_and_prevention",
            form_code="C4",
            field_name_vi="Kết quả điều tra và biện pháp khắc phục / phòng ngừa",
            requirement_level=RequirementLevel.CONDITIONAL,
            trigger_condition="Khi hoàn tất hồ sơ sự cố (Finalize/Close)",
            standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1 & Phụ lục C.4",
            explanation="Hồ sơ chính thức phải kết luận rõ nguyên nhân gốc rễ (Root Cause) và các hành động cải tiến tránh tái diễn."
        ),
    ]

    # ── VALIDATION METHODS ────────────────────────────────────────────────────

    @classmethod
    def validate_c1(cls, data: Dict[str, Any], is_final: bool = False) -> ValidationResult:
        """Validate Form C.1 Record."""
        errors: List[ValidationErrorDetail] = []
        warnings: List[str] = []

        # 1. Basic checks (always required)
        if not data.get("evaluation_date"):
            errors.append(ValidationErrorDetail(
                field="evaluation_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.3.1",
                message="Ngày đánh giá/phân tích không được để trống."
            ))
        if not data.get("indicator") or not str(data.get("indicator")).strip():
            errors.append(ValidationErrorDetail(
                field="indicator",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1",
                message="Chỉ tiêu phân tích không được để trống."
            ))

        result_pass = bool(data.get("result_pass"))
        result_fail = bool(data.get("result_fail"))

        if not result_pass and not result_fail:
            if is_final:
                errors.append(ValidationErrorDetail(
                    field="result",
                    requirement=RequirementLevel.REQUIRED,
                    standard_clause="TCVN 11892-1:2026 Phụ lục C.1",
                    message="Phải chọn một trong hai kết quả: 'Đạt' hoặc 'Không đạt'."
                ))
            else:
                warnings.append("Chưa đánh dấu kết quả phân tích (Đạt hoặc Không đạt).")
        elif result_pass and result_fail:
            errors.append(ValidationErrorDetail(
                field="result",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Phụ lục C.1",
                message="Không thể chọn đồng thời cả 'Đạt' và 'Không đạt'."
            ))

        # 2. Contextual Conditional check on result_fail
        if result_fail:
            corrective = data.get("cause_and_corrective_action")
            if is_final and (not corrective or not str(corrective).strip()):
                errors.append(ValidationErrorDetail(
                    field="cause_and_corrective_action",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Kết quả phân tích Không đạt (result_fail == True)",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                    message="Khi kết quả không đạt, bắt buộc phải ghi rõ nguyên nhân và biện pháp khắc phục trước khi lưu chính thức."
                ))
            elif not corrective:
                warnings.append("Kết quả không đạt cần bổ sung nguyên nhân và biện pháp xử lý.")

        # 3. Recommended audit note
        if not data.get("notes") or not str(data.get("notes")).strip():
            warnings.append("Khuyến nghị ghi rõ số hiệu phiếu phân tích và tên phòng LAS/VILAS tại cột Ghi chú.")

        status = "FINALIZED" if (is_final and len(errors) == 0) else ("DRAFT" if len(errors) == 0 else "INVALID")
        return ValidationResult(is_valid=(len(errors) == 0), status=status, errors=errors, warnings=warnings)

    @classmethod
    def validate_c2(cls, data: Dict[str, Any], is_final: bool = False) -> ValidationResult:
        """Validate Form C.2 Record."""
        errors: List[ValidationErrorDetail] = []
        warnings: List[str] = []

        # 1. Base mandatory fields
        if not data.get("purchase_or_production_date"):
            errors.append(ValidationErrorDetail(
                field="purchase_or_production_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                message="Ngày mua hoặc ngày tự sản xuất không được để trống."
            ))
        if not data.get("material_name") or not str(data.get("material_name")).strip():
            errors.append(ValidationErrorDetail(
                field="material_name",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                message="Tên vật tư đầu vào không được để trống."
            ))
        if not data.get("quantity") or not str(data.get("quantity")).strip():
            errors.append(ValidationErrorDetail(
                field="quantity",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2",
                message="Khối lượng hoặc số lượng vật tư không được để trống."
            ))

        is_self_produced = bool(data.get("is_self_produced"))

        # 2. Contextual split: External purchase vs Self-produced
        if not is_self_produced:
            # Purchased outside -> Supplier required in Final mode
            supplier = data.get("supplier_name_address")
            if is_final and (not supplier or not str(supplier).strip()):
                errors.append(ValidationErrorDetail(
                    field="supplier_name_address",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Vật tư mua từ bên ngoài (is_self_produced == False)",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2 & 5.1.4.3",
                    message="Bắt buộc ghi rõ tên và địa chỉ cơ sở cung ứng đối với vật tư mua ngoài."
                ))
            elif not supplier:
                warnings.append("Vật tư mua ngoài chưa ghi nhận tên và địa chỉ nhà cung cấp.")
        else:
            # Self-produced -> Ingredients, Processing method, Processor required
            ingredients = data.get("production_ingredients")
            method = data.get("processing_method")
            processor = data.get("processor")

            if is_final:
                if not ingredients or not str(ingredients).strip():
                    errors.append(ValidationErrorDetail(
                        field="production_ingredients",
                        requirement=RequirementLevel.CONDITIONAL,
                        trigger_condition="Vật tư tự sản xuất (is_self_produced == True)",
                        standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1",
                        message="Bắt buộc khai báo nguyên liệu thành phần đối với vật tư tự ủ/tự sản xuất."
                    ))
                if not method or not str(method).strip():
                    errors.append(ValidationErrorDetail(
                        field="processing_method",
                        requirement=RequirementLevel.CONDITIONAL,
                        trigger_condition="Vật tư tự sản xuất (is_self_produced == True)",
                        standard_clause="TCVN 11892-1:2026 Điều 5.2.5.1",
                        message="Bắt buộc mô tả phương pháp xử lý/ủ đối với vật tư tự sản xuất."
                    ))
                if not processor or not str(processor).strip():
                    errors.append(ValidationErrorDetail(
                        field="processor",
                        requirement=RequirementLevel.CONDITIONAL,
                        trigger_condition="Vật tư tự sản xuất (is_self_produced == True)",
                        standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                        message="Bắt buộc ghi tên người thực hiện sản xuất vật tư."
                    ))
            else:
                if not ingredients or not method or not processor:
                    warnings.append("Vật tư tự sản xuất cần điền đầy đủ: nguyên liệu, phương pháp và người thực hiện.")

        status = "FINALIZED" if (is_final and len(errors) == 0) else ("DRAFT" if len(errors) == 0 else "INVALID")
        return ValidationResult(is_valid=(len(errors) == 0), status=status, errors=errors, warnings=warnings)

    @classmethod
    def validate_c3(cls, data: Dict[str, Any], is_final: bool = False) -> ValidationResult:
        """Validate Form C.3 Record."""
        errors: List[ValidationErrorDetail] = []
        warnings: List[str] = []

        if not data.get("activity_date"):
            errors.append(ValidationErrorDetail(
                field="activity_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.3.1",
                message="Ngày thực hiện hoạt động không được để trống."
            ))

        has_fert = bool(data.get("fertilizer_name") or data.get("fertilizer_quantity"))
        has_pest = bool(data.get("pesticide_name_and_active_ingredient") or data.get("pesticide_concentration_quantity") or (data.get("pre_harvest_interval") is not None))
        has_harv = data.get("harvest_quantity") is not None and float(data.get("harvest_quantity") or 0) > 0
        has_sale = bool(data.get("buyer_name_address") or (data.get("sold_quantity") is not None and float(data.get("sold_quantity") or 0) > 0) or data.get("product_dispatch_date"))

        if not (has_fert or has_pest or has_harv or has_sale):
            if is_final:
                errors.append(ValidationErrorDetail(
                    field="activity_content",
                    requirement=RequirementLevel.REQUIRED,
                    standard_clause="TCVN 11892-1:2026 Phụ lục C.3",
                    message="Bản ghi phải chứa ít nhất một hoạt động: Bón phân, Sử dụng thuốc BVTV, Thu hoạch, hoặc Bán hàng."
                ))
            else:
                warnings.append("Chưa có nội dung hoạt động canh tác cụ thể nào được nhập.")

        # Fertilization conditional checks
        if has_fert and is_final:
            if not data.get("fertilizer_name") or not str(data.get("fertilizer_name")).strip():
                errors.append(ValidationErrorDetail(
                    field="fertilizer_name",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Có hoạt động bón phân",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                    message="Bón phân bắt buộc phải có Tên phân bón."
                ))
            if not data.get("fertilizer_quantity") or not str(data.get("fertilizer_quantity")).strip():
                errors.append(ValidationErrorDetail(
                    field="fertilizer_quantity",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Có hoạt động bón phân",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                    message="Bón phân bắt buộc phải có Lượng bón cụ thể."
                ))

        # Pesticide conditional checks
        if has_pest and is_final:
            if not data.get("pesticide_name_and_active_ingredient"):
                errors.append(ValidationErrorDetail(
                    field="pesticide_name_and_active_ingredient",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Sử dụng thuốc BVTV",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                    message="Thuốc BVTV bắt buộc phải có Tên thương phẩm và Hoạt chất."
                ))
            if not data.get("pesticide_concentration_quantity"):
                errors.append(ValidationErrorDetail(
                    field="pesticide_concentration_quantity",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Sử dụng thuốc BVTV",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.3.2",
                    message="Thuốc BVTV bắt buộc phải có Nồng độ / Liều lượng sử dụng."
                ))
            if data.get("pre_harvest_interval") is None:
                errors.append(ValidationErrorDetail(
                    field="pre_harvest_interval",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Sử dụng thuốc BVTV",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                    message="Thuốc BVTV bắt buộc phải ghi rõ Thời gian cách ly (PHI theo ngày)."
                ))

        # Sales conditional checks
        if has_sale and is_final:
            if not data.get("buyer_name_address"):
                errors.append(ValidationErrorDetail(
                    field="buyer_name_address",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Xuất bán sản phẩm",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.3",
                    message="Xuất bán bắt buộc phải có Tên, địa chỉ bên mua/khách hàng."
                ))
            if data.get("sold_quantity") is None or float(data.get("sold_quantity") or 0) <= 0:
                errors.append(ValidationErrorDetail(
                    field="sold_quantity",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Xuất bán sản phẩm",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2",
                    message="Xuất bán bắt buộc phải có Khối lượng bán > 0 kg."
                ))

        status = "FINALIZED" if (is_final and len(errors) == 0) else ("DRAFT" if len(errors) == 0 else "INVALID")
        return ValidationResult(is_valid=(len(errors) == 0), status=status, errors=errors, warnings=warnings)

    @classmethod
    def validate_c4(cls, data: Dict[str, Any], is_final: bool = False) -> ValidationResult:
        """Validate Form C.4 Record."""
        errors: List[ValidationErrorDetail] = []
        warnings: List[str] = []

        # Core required fields
        if not data.get("product_name") or not str(data.get("product_name")).strip():
            errors.append(ValidationErrorDetail(
                field="product_name",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                message="Tên sản phẩm không được để trống."
            ))
        if not data.get("plot_reference") or not str(data.get("plot_reference")).strip():
            errors.append(ValidationErrorDetail(
                field="plot_reference",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.3",
                message="Mã lô/thửa xuất xứ không được để trống."
            ))
        if not data.get("sale_date"):
            errors.append(ValidationErrorDetail(
                field="sale_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2",
                message="Ngày bán sản phẩm không được để trống."
            ))
        if data.get("sold_quantity_kg") is None or float(data.get("sold_quantity_kg") or 0) <= 0:
            errors.append(ValidationErrorDetail(
                field="sold_quantity_kg",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2",
                message="Khối lượng đã bán phải lớn hơn 0 kg."
            ))
        if not data.get("contamination_detected_date"):
            errors.append(ValidationErrorDetail(
                field="contamination_detected_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                message="Ngày phát hiện ô nhiễm không được để trống."
            ))

        # Date consistency check
        sale_d = data.get("sale_date")
        det_d = data.get("contamination_detected_date")
        if sale_d and det_d and det_d < sale_d:
            errors.append(ValidationErrorDetail(
                field="contamination_detected_date",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                message="Ngày phát hiện ô nhiễm không thể trước ngày xuất bán sản phẩm."
            ))

        # Conditional buyer notification
        sold_qty = float(data.get("sold_quantity_kg") or 0)
        buyer_notif = data.get("buyer_notification_date")
        if sold_qty > 0 and is_final and not buyer_notif:
            errors.append(ValidationErrorDetail(
                field="buyer_notification_date",
                requirement=RequirementLevel.CONDITIONAL,
                trigger_condition="Sản phẩm đã phân phối ra thị trường (sold_quantity_kg > 0)",
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                message="Bắt buộc phải ghi nhận ngày thông báo cho người mua khi lô hàng bị ô nhiễm đã xuất bán."
            ))

        # Recall quantity checks
        recall_qty = float(data.get("recalled_quantity_kg") or 0)
        if recall_qty > sold_qty:
            errors.append(ValidationErrorDetail(
                field="recalled_quantity_kg",
                requirement=RequirementLevel.REQUIRED,
                standard_clause="TCVN 11892-1:2026 Điều 5.1.4.2",
                message="Khối lượng thu hồi không thể vượt quá khối lượng đã bán."
            ))

        # Closed status checks
        if is_final:
            if not data.get("investigation_results") or not str(data.get("investigation_results")).strip():
                errors.append(ValidationErrorDetail(
                    field="investigation_results",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Khi hoàn tất/đóng hồ sơ sự cố ô nhiễm",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                    message="Bắt buộc phải kết luận kết quả điều tra nguyên nhân gây ô nhiễm."
                ))
            if not data.get("preventive_actions") or not str(data.get("preventive_actions")).strip():
                errors.append(ValidationErrorDetail(
                    field="preventive_actions",
                    requirement=RequirementLevel.CONDITIONAL,
                    trigger_condition="Khi hoàn tất/đóng hồ sơ sự cố ô nhiễm",
                    standard_clause="TCVN 11892-1:2026 Điều 5.1.4.1",
                    message="Bắt buộc phải lập biện pháp khắc phục và hành động phòng ngừa tái diễn."
                ))

        status = "FINALIZED" if (is_final and len(errors) == 0) else ("DRAFT" if len(errors) == 0 else "INVALID")
        return ValidationResult(is_valid=(len(errors) == 0), status=status, errors=errors, warnings=warnings)

