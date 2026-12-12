"""
API router for standardized report exports, 23-report catalog previews, and periodic report scheduling.
Preserves existing export capabilities while adding full catalog metadata and automated scheduler execution.
"""

from typing import Any, List, Optional
import uuid
import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.user import User
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.report_schedule import ReportSchedule, ReportScheduleExecution
from app.schemas.report import ReportRequest, ReportFormat, ReportType
from app.schemas.report_catalog import (
    ReportDefinitionOut,
    ReportGenerateIn,
    ReportPreviewOut,
    ReportScheduleIn,
    ReportScheduleUpdateIn,
    ReportScheduleOut,
    ReportScheduleExecutionOut,
)
from app.services.report_service import ReportService
from app.services.report_catalog_service import ReportCatalogService

router = APIRouter(prefix="/reports", tags=["reports"])
report_service = ReportService()
catalog_service = ReportCatalogService()


@router.get('/download/{filename}')
async def download_chat_report(filename: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from app.services.chat_report_artifacts import load_owned_report
    from fastapi.responses import FileResponse
    try: path,meta=load_owned_report(filename,current_user.id)
    except PermissionError:raise HTTPException(status_code=403,detail='Không có quyền xem báo cáo này.') from None
    except (OSError,ValueError,KeyError):raise HTTPException(status_code=404,detail='Báo cáo không tồn tại hoặc không còn hợp lệ.') from None
    await require_farm_access(uuid.UUID(meta['farm_id']),current_user,db)
    return FileResponse(path,media_type='application/pdf' if path.suffix == '.pdf' else 'text/markdown; charset=utf-8',filename=filename)


# ── EXISTING REPORT EXPORT (PDF, EXCEL, CSV) ─────────────────────────────────

@router.post("/export")
async def export_report(
    request: ReportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Exports standardized farm report in PDF, Excel, or CSV format."""
    # Role check: Farmers cannot export administrative reports
    if current_user.role == UserRole.FARMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vai trò nông dân không có quyền xuất báo cáo quản trị; yêu cầu FARM_MANAGER, AGRICULTURAL_EXPERT, hoặc ADMIN.",
        )

    # Tenant farm scope check
    await require_farm_access(request.farm_id, current_user, db)

    # Get Farm details
    farm_result = await db.execute(select(Farm).filter(Farm.id == request.farm_id))
    farm = farm_result.scalars().first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy nông trại")

    # Aggregate unified report data
    report_data = await report_service.get_report_data(
        db=db,
        farm=farm,
        report_type=request.report_type,
        from_date=request.from_date,
        to_date=request.to_date,
        batch_id=request.batch_id,
        zone_id=request.zone_id,
    )

    # ASCII-safe filename for HTTP Content-Disposition header
    raw_name = farm.name or "farm"
    ascii_slug = unicodedata.normalize("NFKD", raw_name).encode("ascii", "ignore").decode("ascii")
    clean_farm_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", ascii_slug).strip("_").lower() or "farm"
    base_filename = f"{report_data.template_id.lower()}_{clean_farm_slug}_{str(farm.id)[:8]}"

    # Render format
    if request.format in (ReportFormat.EXCEL, ReportFormat.XLSX):
        xlsx_bytes = report_service.render_excel(report_data)
        filename = f"{base_filename}.xlsx"
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        }
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=headers,
        )

    elif request.format == ReportFormat.CSV:
        csv_text = report_service.render_csv(report_data)
        filename = f"{base_filename}.csv"
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        }
        return Response(
            content=csv_text.encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers=headers,
        )

    else:
        # Default PDF
        pdf_bytes = report_service.render_pdf(report_data)
        filename = f"{base_filename}.pdf"
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        }
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers=headers,
        )


# ── 23-REPORT CATALOG REGISTRY & PREVIEW ────────────────────────────────────

@router.get("/catalog", response_model=List[ReportDefinitionOut])
async def get_report_catalog(
    current_user: User = Depends(get_current_user),
):
    """
    Trả về danh mục đầy đủ gồm đúng 23 mẫu báo cáo chia thành 6 nhóm:
    Tổng quan (2), Sản xuất (6), Tài chính (6), Môi trường - IoT (4), Camera AI (2), Truy xuất nguồn gốc (3).
    """
    catalog = catalog_service.get_catalog()
    return catalog


@router.post("/generate", response_model=ReportPreviewOut)
async def generate_report_preview(
    payload: ReportGenerateIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Tổng hợp dữ liệu và tạo bản xem trước (preview) cho mẫu báo cáo được chọn.
    Sử dụng dữ liệu thật từ database; đối với các module chưa có, trả về DATA_PENDING rõ ràng.
    """
    await require_farm_access(payload.farm_id, current_user, db)

    definition = catalog_service.get_report_definition(payload.report_code)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mẫu báo cáo {payload.report_code} không tồn tại trong hệ thống.",
        )

    # Financial reports access control
    if definition["category"] == "FINANCIAL" and current_user.role not in (UserRole.ADMIN, UserRole.FARM_MANAGER):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Báo cáo tài chính yêu cầu quyền Quản trị viên (Admin) hoặc Quản lý trang trại.",
        )

    data = await catalog_service.generate_report_data(
        db=db,
        farm_id=payload.farm_id,
        report_code=payload.report_code,
        from_date=payload.from_date,
        to_date=payload.to_date,
        zone_id=payload.zone_id,
        batch_id=payload.batch_id,
    )
    return data


# ── PERIODIC REPORT SCHEDULING (PHASE 6) ────────────────────────────────────

@router.get("/schedules", response_model=List[ReportScheduleOut])
async def list_report_schedules(
    farm_id: uuid.UUID = Query(..., description="Target Farm ID"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lấy danh sách các lịch gửi báo cáo tự động cho nông trại."""
    await require_farm_access(farm_id, current_user, db)

    stmt = select(ReportSchedule).where(ReportSchedule.farm_id == farm_id).order_by(ReportSchedule.created_at.desc())
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.post("/schedules", response_model=ReportScheduleOut, status_code=status.HTTP_201_CREATED)
async def create_report_schedule(
    payload: ReportScheduleIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Tạo lịch gửi báo cáo định kỳ. Yêu cầu quyền ADMIN hoặc FARM_MANAGER."""
    if current_user.role not in (UserRole.ADMIN, UserRole.FARM_MANAGER):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên và Quản lý nông trại mới được tạo lịch gửi báo cáo định kỳ.",
        )

    await require_farm_access(payload.farm_id, current_user, db)

    # Validate report code exists in catalog
    definition = catalog_service.get_report_definition(payload.report_code)
    if not definition:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã báo cáo {payload.report_code} không hợp lệ.",
        )

    schedule = ReportSchedule(
        report_code=payload.report_code,
        report_name=payload.report_name or definition["name"],
        farm_id=payload.farm_id,
        data_period=payload.data_period,
        frequency=payload.frequency,
        channels=payload.channels,
        recipient_ids=payload.recipient_ids,
        status="ACTIVE",
        cron_expression=payload.cron_expression,
        created_by_id=current_user.id,
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return schedule


@router.put("/schedules/{schedule_id}", response_model=ReportScheduleOut)
async def update_report_schedule(
    schedule_id: uuid.UUID,
    payload: ReportScheduleUpdateIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cập nhật trạng thái (ACTIVE/PAUSED), tần suất hoặc danh sách người nhận của lịch gửi."""
    if current_user.role not in (UserRole.ADMIN, UserRole.FARM_MANAGER):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền cập nhật lịch gửi.")

    stmt = select(ReportSchedule).where(ReportSchedule.id == schedule_id)
    schedule = (await db.execute(stmt)).scalars().first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lịch gửi báo cáo.")

    await require_farm_access(schedule.farm_id, current_user, db)

    if payload.status:
        schedule.status = payload.status
    if payload.frequency:
        schedule.frequency = payload.frequency
    if payload.data_period:
        schedule.data_period = payload.data_period
    if payload.channels is not None:
        schedule.channels = payload.channels
    if payload.recipient_ids is not None:
        schedule.recipient_ids = payload.recipient_ids

    await db.commit()
    await db.refresh(schedule)
    return schedule


@router.delete("/schedules/{schedule_id}")
async def delete_report_schedule(
    schedule_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Xóa một lịch gửi báo cáo."""
    if current_user.role not in (UserRole.ADMIN, UserRole.FARM_MANAGER):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền xóa lịch gửi.")

    stmt = select(ReportSchedule).where(ReportSchedule.id == schedule_id)
    schedule = (await db.execute(stmt)).scalars().first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lịch gửi báo cáo.")

    await require_farm_access(schedule.farm_id, current_user, db)
    await db.delete(schedule)
    await db.commit()
    return {"message": "Đã xóa lịch gửi báo cáo thành công"}


@router.post("/schedules/{schedule_id}/run-now", response_model=ReportScheduleExecutionOut)
async def run_schedule_now(
    schedule_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Kích hoạt chạy ngay một lịch gửi báo cáo định kỳ (Manual Run)."""
    if current_user.role not in (UserRole.ADMIN, UserRole.FARM_MANAGER):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền thực thi lịch gửi.")

    stmt = select(ReportSchedule).where(ReportSchedule.id == schedule_id)
    schedule = (await db.execute(stmt)).scalars().first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lịch gửi báo cáo.")

    await require_farm_access(schedule.farm_id, current_user, db)
    execution = await catalog_service.execute_schedule(db, schedule_id)
    return execution


@router.get("/schedules/{schedule_id}/executions", response_model=List[ReportScheduleExecutionOut])
async def get_schedule_executions(
    schedule_id: uuid.UUID,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Xem lịch sử thực thi và trạng thái phát hành của một lịch gửi báo cáo."""
    stmt = select(ReportSchedule).where(ReportSchedule.id == schedule_id)
    schedule = (await db.execute(stmt)).scalars().first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lịch gửi báo cáo.")

    await require_farm_access(schedule.farm_id, current_user, db)

    exec_stmt = (
        select(ReportScheduleExecution)
        .where(ReportScheduleExecution.schedule_id == schedule_id)
        .order_by(ReportScheduleExecution.executed_at.desc())
        .limit(limit)
    )
    res = await db.execute(exec_stmt)
    return list(res.scalars().all())
