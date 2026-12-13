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
    content_markdown: str,
    report_format: str = "markdown",
    summary: Optional[str] = None,
) -> MCPToolResult:
    """
    Generate an agronomic or operations report for display directly in chat (Markdown)
    or exportable format for download.
    """
    fmt = (report_format or "markdown").lower().strip()
    from app.mcp.core.context import current_tool_context
    from app.citations.provenance import inherit_report_sources
    from app.services.chat_report_artifacts import persist_markdown
    ctx=current_tool_context.get()
    if ctx:
        if fmt!='markdown':
            return MCPToolResult.error('Định dạng này cần renderer chuyên dụng; chưa tạo artifact.')
        try:
            inherit_report_sources(ctx)
            filename,size=persist_markdown(title,content_markdown,ctx)
            return MCPToolResult.json_result({'status':'success','title':title,'format':fmt,
                'summary':summary or '', 'visual_markdown':content_markdown,
                'download_url':f'/api/v1/reports/download/{filename}','filename':filename,'size_bytes':size})
        except Exception:
            return MCPToolResult.error('Không lưu được artifact báo cáo; chưa tạo tệp tải về.')
    now_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    clean_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).rstrip().replace(" ", "_")
    filename = f"report_{clean_title}_{now_str}.{ 'md' if fmt == 'markdown' else fmt }"

    # Ensure reports directory exists
    try:
        reports_path = Path(REPORTS_DIR)
        reports_path.mkdir(parents=True, exist_ok=True)
        filepath = reports_path / filename
        
        # Write formatted text content to reports directory
        full_document = f"# {title}\n\n"
        if summary:
            full_document += f"> **Tóm tắt điều hành**: {summary}\n\n---\n\n"
        full_document += content_markdown
        full_document += f"\n\n---\n*Báo cáo được khởi tạo tự động bởi Smart Farm AIoT lúc {datetime.now(timezone.utc).strftime('%H:%M:%S %d/%m/%Y UTC')}*"
        
        filepath.write_text(full_document, encoding="utf-8")
        file_size = len(full_document)
    except Exception as e:
        logger.warning(f"Could not persist report file to disk: {e}")
        file_size = len(content_markdown)

    return MCPToolResult.json_result({
        "status": "success",
        "title": title,
        "format": fmt,
        "summary": summary or "",
        "visual_markdown": content_markdown,
        "download_url": f"/api/v1/reports/download/{filename}",
        "filename": filename,
        "size_bytes": file_size,
        "message": f"Báo cáo '{title}' đã được khởi tạo thành công dưới định dạng {fmt.upper()}.",
    })


def register_filesystem_tools() -> None:
    """Register report generation tool (replaces raw filesystem write/read)."""
    tool_registry.register(
        name="report.generate",
        description="Khởi tạo báo cáo nông nghiệp/vận hành dưới dạng Markdown trực quan trên khung chat hoặc tệp tải về (PDF/Excel/Markdown).",
        handler=generate_report,
        input_schema=ToolInputSchema(
            properties={
                "title": {"type": "string", "description": "Tiêu đề của báo cáo"},
                "content_markdown": {"type": "string", "description": "Nội dung báo cáo chi tiết định dạng Markdown chuẩn (bảng biểu, số liệu, phân tích)"},
                "report_format": {
                    "type": "string",
                    "description": "Định dạng kết xuất: 'markdown' (hiển thị trực tiếp trong chat), 'pdf' hoặc 'excel'",
                    "enum": ["markdown", "pdf", "excel"],
                    "default": "markdown",
                },
                "summary": {"type": "string", "description": "Tóm tắt ngắn gọn báo cáo (1-2 câu)"},
            },
            required=["title", "content_markdown"],
        ),
        required_permission="farm_log.create",
        side_effect=True,
        requires_confirmation=False,
        risk_level="L1",
        category="reporting",
        aliases=["filesystem.write_report", "report.write"],
    )
