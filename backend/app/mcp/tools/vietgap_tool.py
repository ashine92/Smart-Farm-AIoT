"""
VietGAP MCP Tool - Automation, retrieval, draft creation, and verification for TCVN 11892-1:2026 Annex C.
"""

from datetime import date, datetime
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

from app.core.database import get_session_context
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, RiskLevel, ToolInputSchema
from app.models.enums import UserRole
from app.schemas.vietgap import (
    C1RecordCreate,
    C2RecordCreate,
    C3RecordCreate,
    C4RecordCreate,
)
from app.services.vietgap_service import VietGAPFormService

logger = logging.getLogger(__name__)


def _get_target_farm_id(farm_id_arg: Optional[str]) -> uuid.UUID:
    """Retrieve and validate authorized farm_id from context."""
    ctx = current_tool_context.get()
    f_str = farm_id_arg or (str(ctx.active_farm_id) if ctx and ctx.active_farm_id else None)
    if not f_str or f_str == "00000000-0000-0000-0000-000000000000":
        if ctx and ctx.allowed_farm_ids:
            f_str = str(next(iter(ctx.allowed_farm_ids)))
    if not f_str:
        raise ValueError("farm_id is required for VietGAP operations")
    t_uuid = uuid.UUID(f_str)
    if ctx and ctx.allowed_farm_ids and t_uuid not in ctx.allowed_farm_ids:
        raise ValueError(f"FORBIDDEN_FARM_SCOPE: Not authorized for farm {f_str}")
    return t_uuid


# ── DRAFT TOKENS ──────────────────────────────────────────────────────────────
# A confirmation token is valid only if vietgap_create_draft issued it for a complete
# draft, and only for the same form, farm and user. Single use. Process-local, like
# the pending actions of app.core.action_confirmation that carry it to execution.
_DRAFT_TOKEN_TTL_S = 24 * 3600
_issued_drafts: Dict[str, Dict[str, Any]] = {}
_issued_lock = threading.Lock()


def _ctx_identity() -> tuple[Optional[str], Optional[str]]:
    ctx = current_tool_context.get()
    if not ctx:
        return None, None
    return (str(ctx.user_id) if getattr(ctx, "user_id", None) else None,
            str(ctx.conversation_id) if getattr(ctx, "conversation_id", None) else None)


def _issue_draft_token(token: str, form_code: str, farm_id: str) -> None:
    user_id, session_id = _ctx_identity()
    with _issued_lock:
        now = time.time()
        for key in [k for k, v in _issued_drafts.items() if v["expires_at"] < now]:
            _issued_drafts.pop(key, None)
        _issued_drafts[token] = {"form_code": form_code, "farm_id": farm_id, "user_id": user_id,
                                 "session_id": session_id, "expires_at": now + _DRAFT_TOKEN_TTL_S}


def issued_draft(token: Any, form_code: Optional[str] = None, farm_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The issued, unexpired draft bound to this token for the current user, else None."""
    with _issued_lock:
        entry = _issued_drafts.get(str(token or ""))
    if not entry or entry["expires_at"] < time.time():
        return None
    if form_code is not None and entry["form_code"] != str(form_code).upper().strip():
        return None
    if farm_id is not None and entry["farm_id"] != str(farm_id):
        return None
    user_id, _ = _ctx_identity()
    if entry["user_id"] != user_id:
        return None
    return entry


def has_outstanding_draft(user_id: Any, session_id: Any) -> bool:
    now = time.time()
    with _issued_lock:
        return any(v["user_id"] == str(user_id) and v["session_id"] == str(session_id) and v["expires_at"] >= now
                   for v in _issued_drafts.values())


def _consume_draft_token(token: str) -> None:
    with _issued_lock:
        _issued_drafts.pop(token, None)


# ── TOOL IMPLEMENTATIONS ──────────────────────────────────────────────────────

async def vietgap_get_form(
    form_code: str,
    farm_id: Optional[str] = None,
    plot_reference: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> MCPToolResult:
    """Retrieve a standard VietGAP Annex C form table (C1, C2, C3, C4) with exact TCVN structure."""
    try:
        t_farm_id = _get_target_farm_id(farm_id)
        code = form_code.upper().strip()

        st_d = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None
        en_d = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else None

        async with get_session_context() as db:
            if code == "C1":
                proj = await VietGAPFormService.get_c1(db, t_farm_id, start_date=st_d, end_date=en_d)
            elif code == "C2":
                proj = await VietGAPFormService.get_c2(db, t_farm_id, start_date=st_d, end_date=en_d)
            elif code == "C3":
                proj = await VietGAPFormService.get_c3(db, t_farm_id, plot_reference=plot_reference, start_date=st_d, end_date=en_d)
            elif code == "C4":
                proj = await VietGAPFormService.get_c4(db, t_farm_id, plot_reference=plot_reference, start_date=st_d, end_date=en_d)
            else:
                return MCPToolResult.error(f"Mã biểu mẫu không hợp lệ: '{form_code}'. Chỉ chấp nhận C1, C2, C3, C4.")

            return MCPToolResult.json_result(proj.model_dump(mode="json"))

    except Exception as e:
        logger.error(f"Error in vietgap_get_form: {e}")
        return MCPToolResult.error(str(e))


async def vietgap_create_draft(
    form_code: str,
    data: Dict[str, Any],
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """
    Extract natural language parameters, create a draft record,
    detect missing mandatory fields, and prepare confirmation token.
    """
    try:
        t_farm_id = _get_target_farm_id(farm_id)
        code = form_code.upper().strip()
        missing_fields = []

        draft_id = str(uuid.uuid4())
        conf_token = f"CONFIRM_VIETGAP_{code}_{draft_id[:8]}"

        if code == "C1":
            if not data.get("indicator"):
                missing_fields.append("indicator (Chỉ tiêu phân tích)")
            if not data.get("result_pass") and not data.get("result_fail"):
                missing_fields.append("result_pass hoặc result_fail (Kết quả Đạt hoặc Không đạt)")
            preview = {
                "evaluation_date": data.get("evaluation_date"),
                "target_type": data.get("target_type", "SOIL"),
                "indicator": data.get("indicator"),
                "result_pass": bool(data.get("result_pass", False)),
                "result_fail": bool(data.get("result_fail", False)),
                "cause_and_corrective_action": data.get("cause_and_corrective_action"),
                "notes": data.get("notes"),
            }
        elif code == "C2":
            if not data.get("material_name"):
                missing_fields.append("material_name (Tên vật tư)")
            if not data.get("quantity"):
                missing_fields.append("quantity (Khối lượng/số lượng)")
            is_self = bool(data.get("is_self_produced", False))
            if is_self and not data.get("production_ingredients"):
                missing_fields.append("production_ingredients (Nguyên liệu sản xuất)")
            if not is_self and not data.get("supplier_name_address"):
                missing_fields.append("supplier_name_address (Tên, địa chỉ nơi mua)")
            preview = {
                "purchase_or_production_date": data.get("purchase_or_production_date"),
                "material_name": data.get("material_name"),
                "quantity": data.get("quantity"),
                "supplier_name_address": data.get("supplier_name_address"),
                "expiry_date": data.get("expiry_date"),
                "is_self_produced": is_self,
                "production_ingredients": data.get("production_ingredients"),
                "processing_method": data.get("processing_method"),
                "processing_chemicals": data.get("processing_chemicals"),
                "processor": data.get("processor"),
            }
        elif code == "C3":
            if not data.get("plot_reference"):
                missing_fields.append("plot_reference (Mã lô/thửa, ví dụ: Lô D01)")
            has_act = (
                data.get("fertilizer_name")
                or data.get("pesticide_name_and_active_ingredient")
                or data.get("harvest_quantity")
                or data.get("sold_quantity")
            )
            if not has_act:
                missing_fields.append("Ít nhất một hoạt động: bón phân, BVTV, thu hoạch, hoặc bán hàng")
            preview = {
                "activity_date": data.get("activity_date"),
                "product_name_variety": data.get("product_name_variety"),
                "plot_reference": data.get("plot_reference"),
                "fertilizer_name": data.get("fertilizer_name"),
                "fertilizer_quantity": data.get("fertilizer_quantity"),
                "pesticide_name_and_active_ingredient": data.get("pesticide_name_and_active_ingredient"),
                "pesticide_concentration_quantity": data.get("pesticide_concentration_quantity"),
                "pre_harvest_interval": data.get("pre_harvest_interval"),
                "application_reason": data.get("application_reason"),
                "harvest_quantity": data.get("harvest_quantity"),
                "processing_location_method": data.get("processing_location_method"),
                "product_dispatch_date": data.get("product_dispatch_date"),
                "buyer_name_address": data.get("buyer_name_address"),
                "sold_quantity": data.get("sold_quantity"),
            }
        elif code == "C4":
            if not data.get("product_name"):
                missing_fields.append("product_name (Tên sản phẩm)")
            if not data.get("plot_reference"):
                missing_fields.append("plot_reference (Mã lô/thửa)")
            if not data.get("sold_quantity_kg"):
                missing_fields.append("sold_quantity_kg (Khối lượng đã bán)")
            preview = {
                "product_name": data.get("product_name", "Dứa quả tươi MD2"),
                "plot_reference": data.get("plot_reference"),
                "sale_date": data.get("sale_date"),
                "sold_quantity_kg": float(data.get("sold_quantity_kg", 0.0)),
                "contamination_detected_date": data.get("contamination_detected_date"),
                "buyer_notification_date": data.get("buyer_notification_date"),
                "recall_date": data.get("recall_date"),
                "recalled_quantity_kg": data.get("recalled_quantity_kg"),
                "investigation_results": data.get("investigation_results"),
                "preventive_actions": data.get("preventive_actions"),
            }
        else:
            return MCPToolResult.error(f"Mã biểu mẫu không hợp lệ: '{form_code}'")

        # Record dates are never invented (e.g. defaulted to today); they must come from the user.
        required_dates = {'C1': ['evaluation_date'], 'C2': ['purchase_or_production_date'],
                          'C3': ['activity_date', 'product_name_variety', 'area_m2'], 'C4': ['sale_date', 'contamination_detected_date']}
        missing_fields.extend(k for k in required_dates.get(code, []) if not data.get(k) and k not in missing_fields)

        if not missing_fields:
            _issue_draft_token(conf_token, code, str(t_farm_id))
        res_payload = {
            "status": "DRAFT_READY" if not missing_fields else "MISSING_FIELDS",
            "form_code": code,
            "farm_id": str(t_farm_id),
            "draft_id": draft_id,
            "preview": preview,
            "missing_fields": missing_fields,
            "confirmation_required": True,
            "confirmation_token": conf_token,
            "instructions": (
                "Vui lòng kiểm tra kỹ các trường dữ liệu trên. "
                f"Để ghi chính thức vào cơ sở dữ liệu, hãy gửi lệnh xác nhận kèm token '{conf_token}'."
                if not missing_fields
                else f"Cần bổ sung các trường còn thiếu sau trước khi ghi nhận: {', '.join(missing_fields)}"
            ),
        }
        return MCPToolResult.json_result(res_payload)

    except Exception as e:
        logger.error(f"Error in vietgap_create_draft: {e}")
        return MCPToolResult.error(str(e))


async def vietgap_confirm_record(
    form_code: str,
    draft_data: Dict[str, Any],
    confirmation_token: str,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Commit verified draft into the database with provenance."""
    try:
        t_farm_id = _get_target_farm_id(farm_id)
        code = form_code.upper().strip()

        if not issued_draft(confirmation_token, code, str(t_farm_id)):
            return MCPToolResult.error(f"Mã xác nhận (confirmation token) không hợp lệ cho biểu mẫu {code}.")

        ctx = current_tool_context.get()
        user_id = ctx.user_id if ctx else None

        async with get_session_context() as db:
            if code == "C1":
                dto = C1RecordCreate(
                    evaluation_date=datetime.strptime(draft_data["evaluation_date"], "%Y-%m-%d").date() if isinstance(draft_data.get("evaluation_date"), str) else draft_data["evaluation_date"],
                    target_type=draft_data.get("target_type", "SOIL"),
                    indicator=draft_data["indicator"],
                    result_pass=bool(draft_data.get("result_pass", False)),
                    result_fail=bool(draft_data.get("result_fail", False)),
                    cause_and_corrective_action=draft_data.get("cause_and_corrective_action"),
                    notes=draft_data.get("notes"),
                    evidence_ref=draft_data.get("evidence_ref"),
                )
                rec = await VietGAPFormService.create_c1(db, t_farm_id, dto, user_id=user_id)
            elif code == "C2":
                p_date = datetime.strptime(draft_data["purchase_or_production_date"], "%Y-%m-%d").date() if isinstance(draft_data.get("purchase_or_production_date"), str) else draft_data["purchase_or_production_date"]
                exp_date = datetime.strptime(draft_data["expiry_date"], "%Y-%m-%d").date() if draft_data.get("expiry_date") else None
                dto = C2RecordCreate(
                    purchase_or_production_date=p_date,
                    material_name=draft_data["material_name"],
                    quantity=draft_data["quantity"],
                    supplier_name_address=draft_data.get("supplier_name_address"),
                    expiry_date=exp_date,
                    is_self_produced=bool(draft_data.get("is_self_produced", False)),
                    production_ingredients=draft_data.get("production_ingredients"),
                    processing_method=draft_data.get("processing_method"),
                    processing_chemicals=draft_data.get("processing_chemicals"),
                    processor=draft_data.get("processor"),
                    evidence_ref=draft_data.get("evidence_ref"),
                )
                rec = await VietGAPFormService.create_c2(db, t_farm_id, dto, user_id=user_id)
            elif code == "C3":
                act_date = datetime.strptime(draft_data["activity_date"], "%Y-%m-%d").date() if isinstance(draft_data.get("activity_date"), str) else draft_data["activity_date"]
                disp_date = datetime.strptime(draft_data["product_dispatch_date"], "%Y-%m-%d").date() if draft_data.get("product_dispatch_date") else None
                plant_date = datetime.strptime(draft_data["planting_date"], "%Y-%m-%d").date() if draft_data.get("planting_date") else None
                dto = C3RecordCreate(
                    activity_date=act_date,
                    product_name_variety=draft_data.get("product_name_variety"),
                    plot_reference=draft_data.get("plot_reference"),
                    area_m2=float(draft_data["area_m2"]),
                    planting_date=plant_date,
                    fertilizer_name=draft_data.get("fertilizer_name"),
                    fertilizer_quantity=draft_data.get("fertilizer_quantity"),
                    pesticide_name_and_active_ingredient=draft_data.get("pesticide_name_and_active_ingredient"),
                    pesticide_concentration_quantity=draft_data.get("pesticide_concentration_quantity"),
                    pre_harvest_interval=int(draft_data["pre_harvest_interval"]) if draft_data.get("pre_harvest_interval") else None,
                    application_reason=draft_data.get("application_reason"),
                    harvest_quantity=float(draft_data["harvest_quantity"]) if draft_data.get("harvest_quantity") else None,
                    processing_location_method=draft_data.get("processing_location_method"),
                    product_dispatch_date=disp_date,
                    buyer_name_address=draft_data.get("buyer_name_address"),
                    sold_quantity=float(draft_data["sold_quantity"]) if draft_data.get("sold_quantity") else None,
                    batch_id=draft_data.get("batch_id"),
                )
                rec = await VietGAPFormService.create_c3(db, t_farm_id, dto, user_id=user_id)
            elif code == "C4":
                s_date = datetime.strptime(draft_data["sale_date"], "%Y-%m-%d").date() if isinstance(draft_data.get("sale_date"), str) else draft_data["sale_date"]
                c_date = datetime.strptime(draft_data["contamination_detected_date"], "%Y-%m-%d").date() if isinstance(draft_data.get("contamination_detected_date"), str) else draft_data["contamination_detected_date"]
                b_date = datetime.strptime(draft_data["buyer_notification_date"], "%Y-%m-%d").date() if draft_data.get("buyer_notification_date") else None
                r_date = datetime.strptime(draft_data["recall_date"], "%Y-%m-%d").date() if draft_data.get("recall_date") else None
                dto = C4RecordCreate(
                    product_name=draft_data["product_name"],
                    plot_reference=draft_data["plot_reference"],
                    sale_date=s_date,
                    sold_quantity_kg=float(draft_data["sold_quantity_kg"]),
                    contamination_detected_date=c_date,
                    buyer_notification_date=b_date,
                    recall_date=r_date,
                    recalled_quantity_kg=float(draft_data["recalled_quantity_kg"]) if draft_data.get("recalled_quantity_kg") else None,
                    investigation_results=draft_data.get("investigation_results"),
                    preventive_actions=draft_data.get("preventive_actions"),
                    evidence_ref=draft_data.get("evidence_ref"),
                )
                rec = await VietGAPFormService.create_c4(db, t_farm_id, dto, user_id=user_id)
            else:
                return MCPToolResult.error(f"Mã biểu mẫu không hợp lệ: '{form_code}'")

            _consume_draft_token(confirmation_token)
            return MCPToolResult.json_result({
                "status": "SAVED",
                "message": f"Bản ghi đã được lưu thành công vào Bảng {code} (TCVN 11892-1:2026).",
                "record": rec.model_dump(mode="json"),
            })

    except Exception as e:
        logger.error(f"Error in vietgap_confirm_record: {e}")
        return MCPToolResult.error(str(e))


async def vietgap_check_completeness(farm_id: Optional[str] = None) -> MCPToolResult:
    """Audit overall completeness score and missing required fields across C1 to C4."""
    try:
        t_farm_id = _get_target_farm_id(farm_id)
        async with get_session_context() as db:
            summary = await VietGAPFormService.check_completeness(db, t_farm_id)
            return MCPToolResult.json_result(summary.model_dump(mode="json"))

    except Exception as e:
        logger.error(f"Error in vietgap_check_completeness: {e}")
        return MCPToolResult.error(str(e))


# ── REGISTRATION ─────────────────────────────────────────────────────────────

def register_vietgap_tools() -> None:
    """Register VietGAP Annex C tools into MCP Tool Registry."""
    tool_registry.register(
        name="vietgap.get_form",
        description=(
            "Lấy bảng dữ liệu biểu mẫu VietGAP theo TCVN 11892-1:2026 Phụ lục C (gồm C1, C2, C3, hoặc C4) "
            "với đầy đủ cấu trúc cột chuẩn, tiêu đề nhóm hai tầng, thông tin đầu bảng và chú thích."
        ),
        handler=vietgap_get_form,
        input_schema=ToolInputSchema(
            type="object",
            properties={
                "form_code": {
                    "type": "string",
                    "description": "Mã biểu mẫu VietGAP cần lấy: 'C1', 'C2', 'C3', hoặc 'C4'",
                    "enum": ["C1", "C2", "C3", "C4"],
                },
                "farm_id": {
                    "type": "string",
                    "description": "UUID của nông trại (tùy chọn, tự động lấy theo context)",
                },
                "plot_reference": {
                    "type": "string",
                    "description": "Mã lô/thửa để lọc dữ liệu (áp dụng cho C3, C4, ví dụ: 'Lô D01')",
                },
                "start_date": {
                    "type": "string",
                    "description": "Lọc từ ngày (YYYY-MM-DD)",
                },
                "end_date": {
                    "type": "string",
                    "description": "Lọc đến ngày (YYYY-MM-DD)",
                },
            },
            required=["form_code"],
        ),
        required_permission="vietgap.view",
        aliases=["vietgap.view_form", "vietgap.read"],
        additional_search_text="xem biểu mẫu nhật ký vietgap phụ lục c1 làm đất c2 giống c3 phân bón thuốc c4 thu hoạch",
        tags=["vietgap", "form", "journal"],
        pin=True,
    )

    tool_registry.register(
        name="vietgap.create_draft",
        description=(
            "Trích xuất thông tin người dùng yêu cầu, kiểm tra dữ liệu bắt buộc theo TCVN 11892-1:2026, "
            "tạo bản ghi nháp (draft) cho biểu mẫu C1, C2, C3, hoặc C4 và trả về confirmation token để người dùng xác nhận. "
            "Chỉ dùng khi người dùng yêu cầu lập/ghi hồ sơ VietGAP; không dùng cho điều khiển hoặc kiểm tra máy bơm."
        ),
        handler=vietgap_create_draft,
        input_schema=ToolInputSchema(
            type="object",
            properties={
                "form_code": {
                    "type": "string",
                    "description": "Mã biểu mẫu: 'C1', 'C2', 'C3', hoặc 'C4'",
                    "enum": ["C1", "C2", "C3", "C4"],
                },
                "data": {
                    "type": "object",
                    "description": "Dữ liệu bản ghi cần nhập (các trường tương ứng với biểu mẫu TCVN)",
                },
                "farm_id": {
                    "type": "string",
                    "description": "UUID của nông trại",
                },
            },
            required=["form_code", "data"],
        ),
        required_permission="vietgap.create",
        risk_level=RiskLevel.L1,
        aliases=["vietgap.draft_record"],
    )

    tool_registry.register(
        name="vietgap.confirm_record",
        description=(
            "Ghi chính thức một bản nháp VietGAP đã tạo bằng vietgap.create_draft (cần confirmation token của bản nháp đó) sau khi người dùng phê duyệt bản ghi. "
            "Không dùng cho xác nhận lệnh bơm/thiết bị hay câu hỏi bơm đã chạy chưa."
        ),
        handler=vietgap_confirm_record,
        input_schema=ToolInputSchema(
            type="object",
            properties={
                "form_code": {
                    "type": "string",
                    "description": "Mã biểu mẫu: 'C1', 'C2', 'C3', hoặc 'C4'",
                    "enum": ["C1", "C2", "C3", "C4"],
                },
                "draft_data": {
                    "type": "object",
                    "description": "Dữ liệu bản ghi đã được người dùng xem và đồng ý",
                },
                "confirmation_token": {
                    "type": "string",
                    "description": "Mã token xác nhận được sinh ra từ bước vietgap.create_draft",
                },
                "farm_id": {
                    "type": "string",
                    "description": "UUID của nông trại",
                },
            },
            required=["form_code", "draft_data", "confirmation_token"],
        ),
        required_permission="vietgap.create",
        risk_level=RiskLevel.L2,
        requires_confirmation=True,
        side_effect=True,
        aliases=["vietgap.save_record"],
        additional_search_text="xác nhận lưu bản ghi nhật ký vietgap chính thức vào cơ sở dữ liệu sổ tay phụ lục",
        tags=["vietgap", "confirm", "journal"],
    )

    tool_registry.register(
        name="vietgap.check_completeness",
        description=(
            "Kiểm tra mức độ đầy đủ của hồ sơ VietGAP trên toàn bộ 4 biểu mẫu C.1, C.2, C.3, C.4 theo TCVN 11892-1:2026."
        ),
        handler=vietgap_check_completeness,
        input_schema=ToolInputSchema(
            type="object",
            properties={
                "farm_id": {
                    "type": "string",
                    "description": "UUID của nông trại",
                },
            },
        ),
        required_permission="vietgap.view",
        aliases=["vietgap.audit_compliance"],
        additional_search_text="kiểm tra độ đầy đủ tuân thủ hồ sơ vietgap tcvn 11892 audit compliance",
        tags=["vietgap", "audit", "compliance"],
    )

