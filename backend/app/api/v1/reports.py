"""
API router for standardized report exports (WS-02).
Supports R01 (Environmental Analytics), R02 (Farm Operations), and R03 (Product Traceability)
in PDF, Excel (.xlsx), and CSV formats with full Vietnamese Unicode preservation.
"""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.user import User
from app.models.enums import UserRole
from app.models.farm import Farm
from app.schemas.report import ReportRequest, ReportFormat, ReportType
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])
report_service = ReportService()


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
            detail="FARMER role cannot export reports; requires FARM_MANAGER, AGRICULTURAL_EXPERT, or ADMIN.",
        )

    # Tenant farm scope check
    await require_farm_access(request.farm_id, current_user, db)

    # Get Farm details
    farm_result = await db.execute(select(Farm).filter(Farm.id == request.farm_id))
    farm = farm_result.scalars().first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found")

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

    import unicodedata
    import re

    # ASCII-safe filename for HTTP Content-Disposition header (avoids Latin-1 encoding errors)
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
