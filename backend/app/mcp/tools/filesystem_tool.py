"""
Report & Document Generation MCP Tool.
Replaces raw filesystem access with structured report generation for UI/chat display and download.
"""

from datetime import datetime, timezone
import logging
import os
from pathlib import Path
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

REPORTS_DIR = os.getenv("REPORTS_DIR", "./reports")


async def generate_report(
    title: str,
    content_markdown: str = '',
    report_format: str = "markdown",
    summary: Optional[str] = None,
    farm_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> MCPToolResult:
    """
    Generate an agronomic or operations report for display directly in chat (Markdown)
    or exportable format for download.
    """
    from app.mcp.core.context import current_tool_context
    from app.services.chat_report_artifacts import persist_markdown
    ctx=current_tool_context.get()
    if ctx and farm_id:
        from uuid import UUID
        try:target=UUID(farm_id)
        except (ValueError,TypeError):return MCPToolResult.error('INVALID_FARM_ID')
        if target not in (ctx.allowed_farm_ids or set()):return MCPToolResult.error('FORBIDDEN_FARM_SCOPE')
        ctx=ctx.model_copy(update={'active_farm_id':target})
    if not ctx or not ctx.active_farm_id:return MCPToolResult.error('REPORT_CONTEXT_REQUIRED: Cần trang trại và request được xác thực.')
    fmt=(report_format or 'markdown').lower().strip()
    if fmt == 'pdf':
        if not {'farm.view','telemetry.view','alarm.view'} <= set(ctx.permissions or set()):
            return MCPToolResult.error('FORBIDDEN_PERMISSION: Báo cáo môi trường cần quyền farm, telemetry và cảnh báo.')
        if not from_date or not to_date:
            return MCPToolResult.error('REPORT_PERIOD_REQUIRED: Cần khoảng thời gian báo cáo được xác minh.')
        try:
            from sqlalchemy import select
            from app.core.database import get_session_context
            from app.models.farm import Farm
            from app.services.report_service import ReportService
            from app.schemas.report import ReportType
            from app.services.chat_report_artifacts import persist_pdf
            from uuid import UUID
            service = ReportService()
            async with get_session_context() as db:
                farm = (await db.execute(select(Farm).where(Farm.id == UUID(str(ctx.active_farm_id))))).scalars().first()
                if farm is None: return MCPToolResult.error('REPORT_FARM_NOT_FOUND')
                start, end = datetime.fromisoformat(from_date), datetime.fromisoformat(to_date)
                if start > end or not start.tzinfo or not end.tzinfo: return MCPToolResult.error('INVALID_REPORT_PERIOD')
                report = await service.get_report_data(db, farm, ReportType.ENVIRONMENTAL_ANALYTICS, start, end)
            import asyncio
            pdf = await asyncio.to_thread(service.render_pdf, report)
            from app.citations.provenance import inherit_report_sources, record_source
            inherit_report_sources(ctx)
            filename, size = persist_pdf(title, pdf, ctx, {'from_date':from_date,'to_date':to_date})
            record_source('artifact','Báo cáo PDF môi trường',state='derived',
                          url='/api/v1/reports/download/'+filename, scope={'farm_id':str(ctx.active_farm_id)},
                          limitations=['Dữ liệu thiếu trong kỳ không được suy diễn thành quan trắc.'])
            return MCPToolResult.json_result({'status':'success','title':title,'format':'pdf',
                'template':'ENVIRONMENTAL_ANALYTICS','farm_id':str(ctx.active_farm_id),
                'from_date':from_date,'to_date':to_date,'filename':filename,'size_bytes':size,
                'download_url':'/api/v1/reports/download/'+filename})
        except Exception:
            logger.exception('PDF export failed')
            return MCPToolResult.error('REPORT_PDF_FAILED: Chưa tạo được PDF; chưa có tệp để tải.')
    if fmt!='markdown':return MCPToolResult.error('REPORT_FORMAT_UNSUPPORTED')
    if not content_markdown.strip():return MCPToolResult.error('REPORT_CONTENT_REQUIRED')
    try:
        from app.citations.provenance import inherit_report_sources
        inherited_sources=inherit_report_sources(ctx)
        filename,file_size=persist_markdown(title,content_markdown,ctx)
    except Exception:
        logger.exception('Could not persist chat report artifact')
        return MCPToolResult.error('REPORT_PERSISTENCE_FAILED: Chưa lưu được báo cáo; chưa có tệp để tải.')
    return MCPToolResult.json_result({'status':'success','title':title,'format':'markdown',
        'farm_id':str(ctx.active_farm_id),'visual_markdown':content_markdown,
        'download_url':'/api/v1/reports/download/'+filename,'filename':filename,'size_bytes':file_size})



def register_filesystem_tools() -> None:
    """Register report generation tool (replaces raw filesystem write/read)."""
    tool_registry.register(
        name="report.generate",
        operation_kind="report_create",
        description="Tạo artifact báo cáo Markdown hoặc xuất PDF môi trường từ DB bằng dịch vụ báo cáo hiện có. PDF cần kỳ from_date/to_date, không cần nội dung model. Trả link tải file thật có quyền truy cập; không dùng thời tiết thay cảm biến.",
        handler=generate_report,
        input_schema=ToolInputSchema(
            properties={
                "farm_id":{"type":"string","description":"Farm đích được backend giải quyết và kiểm tra quyền."},
                "title": {"type": "string", "description": "Tiêu đề của báo cáo"},
                "content_markdown": {"type": "string", "description": "Nội dung báo cáo chi tiết định dạng Markdown chuẩn (bảng biểu, số liệu, phân tích)"},
                "report_format": {
                    "type": "string",
                    "description": "Định dạng kết xuất Markdown, hiển thị trong chat và tải file .md thật.",
                    "enum": ["markdown", "pdf"],
                    "default": "markdown",
                },
                "summary": {"type": "string", "description": "Tóm tắt ngắn gọn báo cáo (1-2 câu)"},
                "from_date": {"type":"string","description":"Mốc bắt đầu kỳ báo cáo có múi giờ, ISO8601"},
                "to_date": {"type":"string","description":"Mốc kết thúc kỳ báo cáo có múi giờ, ISO8601"},
            },
            required=["title"],
        ),
        required_permission="farm_log.create",
        side_effect=True,
        requires_confirmation=False,
        risk_level="L1",
        category="reporting",
        aliases=["filesystem.write_report", "report.write"],
    )
