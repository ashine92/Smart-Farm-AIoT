"""
API Router for VietGAP Recording Forms (TCVN 11892-1:2026 Annex C).
Provides REST endpoints for C.1, C.2, C.3, C.4, Completeness auditing, and PDF/Excel export.
"""

from datetime import date
from typing import Any, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.vietgap import (
    C1RecordCreate,
    C1RecordResponse,
    C1TableProjection,
    C2RecordCreate,
    C2RecordResponse,
    C2TableProjection,
    C3RecordCreate,
    C3RecordResponse,
    C3TableProjection,
    C4RecordCreate,
    C4RecordResponse,
    C4TableProjection,
    VietGAPCompletenessSummary,
)
from app.services.vietgap_service import VietGAPFormService

router = APIRouter(prefix="/vietgap", tags=["VietGAP Annex C Forms"])


# ── FORM C.1 ENDPOINTS ────────────────────────────────────────────────────────

@router.get("/c1", response_model=ApiResponse[C1TableProjection])
async def get_c1_form(
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    target_type: Optional[str] = Query(None, description="Lọc theo đối tượng (SOIL, WATER, PRODUCT)"),
    start_date: Optional[date] = Query(None, description="Ngày bắt đầu"),
    end_date: Optional[date] = Query(None, description="Ngày kết thúc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C1TableProjection]:
    """Lấy dữ liệu Bảng C.1 - Biểu mẫu ghi chép chỉ tiêu đất, nước, sản phẩm."""
    await require_farm_access(farm_id, current_user, db)
    projection = await VietGAPFormService.get_c1(
        db, farm_id, target_type=target_type, start_date=start_date, end_date=end_date
    )
    return ApiResponse(data=projection)


@router.post("/c1", response_model=ApiResponse[C1RecordResponse], status_code=status.HTTP_201_CREATED)
async def create_c1_record(
    record_in: C1RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C1RecordResponse]:
    """Thêm bản ghi mới vào Bảng C.1."""
    await require_farm_access(farm_id, current_user, db)
    created = await VietGAPFormService.create_c1(db, farm_id, record_in, user_id=current_user.id)
    return ApiResponse(data=created)


@router.put("/c1/{record_id}", response_model=ApiResponse[C1RecordResponse])
async def update_c1_record(
    record_id: uuid.UUID,
    record_in: C1RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C1RecordResponse]:
    """Cập nhật bản ghi Bảng C.1."""
    await require_farm_access(farm_id, current_user, db)
    updated = await VietGAPFormService.update_c1(db, farm_id, record_id, record_in, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.1 cần cập nhật.")
    return ApiResponse(data=updated)


@router.delete("/c1/{record_id}", response_model=ApiResponse[dict])
async def delete_c1_record(
    record_id: uuid.UUID,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Xóa bản ghi Bảng C.1."""
    await require_farm_access(farm_id, current_user, db)
    success = await VietGAPFormService.delete_c1(db, farm_id, record_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.1 cần xóa.")
    return ApiResponse(data={"deleted": True, "id": str(record_id)})


# ── FORM C.2 ENDPOINTS ────────────────────────────────────────────────────────

@router.get("/c2", response_model=ApiResponse[C2TableProjection])
async def get_c2_form(
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    is_self_produced: Optional[bool] = Query(None, description="Lọc theo vật tư tự sản xuất"),
    start_date: Optional[date] = Query(None, description="Ngày bắt đầu"),
    end_date: Optional[date] = Query(None, description="Ngày kết thúc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C2TableProjection]:
    """Lấy dữ liệu Bảng C.2 - Biểu mẫu mua hoặc tự sản xuất vật tư đầu vào."""
    await require_farm_access(farm_id, current_user, db)
    projection = await VietGAPFormService.get_c2(
        db, farm_id, is_self_produced=is_self_produced, start_date=start_date, end_date=end_date
    )
    return ApiResponse(data=projection)


@router.post("/c2", response_model=ApiResponse[C2RecordResponse], status_code=status.HTTP_201_CREATED)
async def create_c2_record(
    record_in: C2RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C2RecordResponse]:
    """Thêm bản ghi mới vào Bảng C.2."""
    await require_farm_access(farm_id, current_user, db)
    created = await VietGAPFormService.create_c2(db, farm_id, record_in, user_id=current_user.id)
    return ApiResponse(data=created)


@router.put("/c2/{record_id}", response_model=ApiResponse[C2RecordResponse])
async def update_c2_record(
    record_id: uuid.UUID,
    record_in: C2RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C2RecordResponse]:
    """Cập nhật bản ghi Bảng C.2."""
    await require_farm_access(farm_id, current_user, db)
    updated = await VietGAPFormService.update_c2(db, farm_id, record_id, record_in, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.2 cần cập nhật.")
    return ApiResponse(data=updated)


@router.delete("/c2/{record_id}", response_model=ApiResponse[dict])
async def delete_c2_record(
    record_id: uuid.UUID,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Xóa bản ghi Bảng C.2."""
    await require_farm_access(farm_id, current_user, db)
    success = await VietGAPFormService.delete_c2(db, farm_id, record_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.2 cần xóa.")
    return ApiResponse(data={"deleted": True, "id": str(record_id)})


# ── FORM C.3 ENDPOINTS ────────────────────────────────────────────────────────

@router.get("/c3", response_model=ApiResponse[C3TableProjection])
async def get_c3_form(
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    batch_id: Optional[uuid.UUID] = Query(None, description="ID mùa vụ / lô sản xuất"),
    plot_reference: Optional[str] = Query(None, description="Mã lô/thửa (ví dụ: Lô D01)"),
    start_date: Optional[date] = Query(None, description="Ngày bắt đầu"),
    end_date: Optional[date] = Query(None, description="Ngày kết thúc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C3TableProjection]:
    """Lấy dữ liệu Bảng C.3 - Biểu mẫu quá trình sản xuất và tiêu thụ sản phẩm."""
    await require_farm_access(farm_id, current_user, db)
    projection = await VietGAPFormService.get_c3(
        db, farm_id, batch_id=batch_id, plot_reference=plot_reference, start_date=start_date, end_date=end_date
    )
    return ApiResponse(data=projection)


@router.post("/c3", response_model=ApiResponse[C3RecordResponse], status_code=status.HTTP_201_CREATED)
async def create_c3_record(
    record_in: C3RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C3RecordResponse]:
    """Thêm bản ghi mới vào Bảng C.3."""
    await require_farm_access(farm_id, current_user, db)
    created = await VietGAPFormService.create_c3(db, farm_id, record_in, user_id=current_user.id)
    return ApiResponse(data=created)


@router.put("/c3/{record_id}", response_model=ApiResponse[C3RecordResponse])
async def update_c3_record(
    record_id: uuid.UUID,
    record_in: C3RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C3RecordResponse]:
    """Cập nhật bản ghi Bảng C.3."""
    await require_farm_access(farm_id, current_user, db)
    updated = await VietGAPFormService.update_c3(db, farm_id, record_id, record_in, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.3 cần cập nhật.")
    return ApiResponse(data=updated)


@router.delete("/c3/{record_id}", response_model=ApiResponse[dict])
async def delete_c3_record(
    record_id: uuid.UUID,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Xóa bản ghi Bảng C.3."""
    await require_farm_access(farm_id, current_user, db)
    success = await VietGAPFormService.delete_c3(db, farm_id, record_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.3 cần xóa.")
    return ApiResponse(data={"deleted": True, "id": str(record_id)})


# ── FORM C.4 ENDPOINTS ────────────────────────────────────────────────────────

@router.get("/c4", response_model=ApiResponse[C4TableProjection])
async def get_c4_form(
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    plot_reference: Optional[str] = Query(None, description="Mã lô/thửa"),
    start_date: Optional[date] = Query(None, description="Ngày bắt đầu"),
    end_date: Optional[date] = Query(None, description="Ngày kết thúc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C4TableProjection]:
    """Lấy dữ liệu Bảng C.4 - Biểu mẫu theo dõi sản phẩm thực phẩm bị ô nhiễm."""
    await require_farm_access(farm_id, current_user, db)
    projection = await VietGAPFormService.get_c4(
        db, farm_id, plot_reference=plot_reference, start_date=start_date, end_date=end_date
    )
    return ApiResponse(data=projection)


@router.post("/c4", response_model=ApiResponse[C4RecordResponse], status_code=status.HTTP_201_CREATED)
async def create_c4_record(
    record_in: C4RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C4RecordResponse]:
    """Thêm bản ghi mới vào Bảng C.4."""
    await require_farm_access(farm_id, current_user, db)
    created = await VietGAPFormService.create_c4(db, farm_id, record_in, user_id=current_user.id)
    return ApiResponse(data=created)


@router.put("/c4/{record_id}", response_model=ApiResponse[C4RecordResponse])
async def update_c4_record(
    record_id: uuid.UUID,
    record_in: C4RecordCreate,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[C4RecordResponse]:
    """Cập nhật bản ghi Bảng C.4."""
    await require_farm_access(farm_id, current_user, db)
    updated = await VietGAPFormService.update_c4(db, farm_id, record_id, record_in, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.4 cần cập nhật.")
    return ApiResponse(data=updated)


@router.delete("/c4/{record_id}", response_model=ApiResponse[dict])
async def delete_c4_record(
    record_id: uuid.UUID,
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Xóa bản ghi Bảng C.4."""
    await require_farm_access(farm_id, current_user, db)
    success = await VietGAPFormService.delete_c4(db, farm_id, record_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi C.4 cần xóa.")
    return ApiResponse(data={"deleted": True, "id": str(record_id)})


# ── VALIDATION RULES & DRY-RUN ENDPOINT ──────────────────────────────────────

@router.post("/validate/{form_code}", response_model=ApiResponse[dict])
async def validate_form_data(
    form_code: str,
    payload: dict,
    is_final: bool = Query(True, description="Chế độ kiểm tra: True = Finalize, False = Draft"),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Kiểm tra tính hợp lệ theo TCVN 11892-1:2026 trước khi lưu."""
    from app.services.vietgap_validator import VietGAPValidator
    code = form_code.upper()
    if code == "C1":
        val_res = VietGAPValidator.validate_c1(payload, is_final=is_final)
    elif code == "C2":
        val_res = VietGAPValidator.validate_c2(payload, is_final=is_final)
    elif code == "C3":
        val_res = VietGAPValidator.validate_c3(payload, is_final=is_final)
    elif code == "C4":
        val_res = VietGAPValidator.validate_c4(payload, is_final=is_final)
    else:
        raise HTTPException(status_code=400, detail="Mã biểu mẫu không hợp lệ. Chỉ chấp nhận C1, C2, C3, C4.")

    return ApiResponse(data=val_res.model_dump())


# ── AUDIT & COMPLETENESS ──────────────────────────────────────────────────────

@router.get("/completeness", response_model=ApiResponse[VietGAPCompletenessSummary])
async def get_completeness(
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[VietGAPCompletenessSummary]:
    """Kiểm tra độ đầy đủ và tuân thủ của cả 4 biểu mẫu VietGAP Phụ lục C."""
    await require_farm_access(farm_id, current_user, db)
    summary = await VietGAPFormService.check_completeness(db, farm_id)
    return ApiResponse(data=summary)


# ── EXPORT ENDPOINTS (PDF & EXCEL) ───────────────────────────────────────────

@router.get("/export/pdf")
async def export_form_pdf(
    form_code: str = Query(..., description="Mã biểu mẫu: C1, C2, C3, hoặc C4"),
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    batch_id: Optional[uuid.UUID] = Query(None, description="ID lô/vụ nếu xuất C.3"),
    plot_reference: Optional[str] = Query(None, description="Mã lô/thửa"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Xuất biểu mẫu VietGAP chuẩn TCVN 11892-1:2026 định dạng PDF (A4 ngang, font tiếng Việt, lặp header)."""
    await require_farm_access(farm_id, current_user, db)
    code = form_code.upper()

    if code == "C1":
        projection = await VietGAPFormService.get_c1(db, farm_id)
    elif code == "C2":
        projection = await VietGAPFormService.get_c2(db, farm_id)
    elif code == "C3":
        projection = await VietGAPFormService.get_c3(db, farm_id, batch_id=batch_id, plot_reference=plot_reference)
    elif code == "C4":
        projection = await VietGAPFormService.get_c4(db, farm_id, plot_reference=plot_reference)
    else:
        raise HTTPException(status_code=400, detail="Mã biểu mẫu không hợp lệ. Chỉ chấp nhận C1, C2, C3, C4.")

    pdf_bytes = VietGAPFormService.export_pdf(code, projection)
    filename = f"VietGAP_{code}_{date.today().strftime('%Y%m%d')}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/excel")
async def export_form_excel(
    form_code: str = Query(..., description="Mã biểu mẫu: C1, C2, C3, hoặc C4"),
    farm_id: uuid.UUID = Query(..., description="ID nông trại"),
    batch_id: Optional[uuid.UUID] = Query(None, description="ID lô/vụ nếu xuất C.3"),
    plot_reference: Optional[str] = Query(None, description="Mã lô/thửa"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Xuất biểu mẫu VietGAP chuẩn TCVN 11892-1:2026 định dạng Excel .xlsx (merged headers, ô gộp chuẩn)."""
    await require_farm_access(farm_id, current_user, db)
    code = form_code.upper()

    if code == "C1":
        projection = await VietGAPFormService.get_c1(db, farm_id)
    elif code == "C2":
        projection = await VietGAPFormService.get_c2(db, farm_id)
    elif code == "C3":
        projection = await VietGAPFormService.get_c3(db, farm_id, batch_id=batch_id, plot_reference=plot_reference)
    elif code == "C4":
        projection = await VietGAPFormService.get_c4(db, farm_id, plot_reference=plot_reference)
    else:
        raise HTTPException(status_code=400, detail="Mã biểu mẫu không hợp lệ. Chỉ chấp nhận C1, C2, C3, C4.")

    xlsx_bytes = VietGAPFormService.export_excel(code, projection)
    filename = f"VietGAP_{code}_{date.today().strftime('%Y%m%d')}.xlsx"

    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

