import csv
import io
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.user import User
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.farm_log import FarmLog
from app.models.batch import FarmBatch
from app.schemas.report import ReportRequest, ReportFormat, ReportType

router = APIRouter(prefix="/reports", tags=["reports"])

def generate_csv(data: list[list[Any]], filename: str) -> Response:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerows(data)
    
    headers = {
        'Content-Disposition': f'attachment; filename="{filename}"'
    }
    return Response(content=output.getvalue(), media_type="text/csv", headers=headers)

def generate_pdf(data: list[list[Any]], title: str, filename: str) -> Response:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    
    elements = []
    elements.append(Paragraph(title, styles['Title']))
    elements.append(Spacer(1, 12))
    
    # Convert data to strings to avoid ReportLab errors
    str_data = [[str(cell) if cell is not None else "" for cell in row] for row in data]
    
    if str_data:
        t = Table(str_data)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(t)
    else:
        elements.append(Paragraph("No data available for the selected period.", styles['Normal']))
        
    doc.build(elements)
    
    headers = {
        'Content-Disposition': f'attachment; filename="{filename}"'
    }
    return Response(content=buffer.getvalue(), media_type="application/pdf", headers=headers)

@router.post("/export")
async def export_report(
    request: ReportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> Any:
    # Role check
    if current_user.role == UserRole.FARMER:
        raise HTTPException(status_code=403, detail="FARMER cannot export reports")
        
    # Farm scope check
    await require_farm_access(request.farm_id, current_user, db)
    
    # Get Farm details
    farm_result = await db.execute(select(Farm).filter(Farm.id == request.farm_id))
    farm = farm_result.scalars().first()
    if not farm:
        raise HTTPException(status_code=404, detail="Farm not found")

    data = []
    title = ""
    filename = ""

    if request.report_type == ReportType.CULTIVATION_ACTIVITY:
        title = f"Cultivation Activity Report - {farm.name}"
        filename = f"cultivation_activity_{farm.id}.{'csv' if request.format == ReportFormat.CSV else 'pdf'}"
        
        # Fetch logs
        logs_result = await db.execute(
            select(FarmLog)
            .filter(FarmLog.farm_id == request.farm_id)
            .filter(FarmLog.logged_at >= request.from_date)
            .filter(FarmLog.logged_at <= request.to_date)
            .order_by(FarmLog.logged_at)
        )
        logs = logs_result.scalars().all()
        
        data.append(["Date", "Activity Type", "Description", "User ID"])
        for log in logs:
            data.append([
                log.logged_at.strftime("%Y-%m-%d %H:%M:%S"),
                log.activity_type,
                log.description,
                str(log.user_id) if log.user_id else ""
            ])
            
    elif request.report_type == ReportType.FARM_OVERVIEW:
        title = f"Farm Overview Report - {farm.name}"
        filename = f"farm_overview_{farm.id}.{'csv' if request.format == ReportFormat.CSV else 'pdf'}"
        
        # Fetch batches
        batches_result = await db.execute(
            select(FarmBatch)
            .filter(FarmBatch.farm_id == request.farm_id)
            .filter(FarmBatch.created_at >= request.from_date)
            .filter(FarmBatch.created_at <= request.to_date)
        )
        batches = batches_result.scalars().all()
        
        data.append(["Batch Code", "Name", "Status", "Created At"])
        for batch in batches:
            data.append([
                batch.batch_code,
                batch.name,
                batch.status,
                batch.created_at.strftime("%Y-%m-%d %H:%M:%S")
            ])
            
    if request.format == ReportFormat.CSV:
        return generate_csv(data, filename)
    else:
        return generate_pdf(data, title, filename)
