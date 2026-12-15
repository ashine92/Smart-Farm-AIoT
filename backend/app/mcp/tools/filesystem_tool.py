"""
Report & Document Generation MCP Tool.
Replaces raw filesystem access with structured report generation for UI/chat display and download.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
from pathlib import Path
import re
from typing import Any, List, Optional, Tuple
from uuid import UUID

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


def _normalize_format(report_format: Optional[str]) -> Optional[str]:
    fmt = (report_format or "markdown").lower().strip()
    if fmt in ("markdown", "md"):
        return "markdown"
    if fmt == "pdf":
        return "pdf"
    if fmt in ("excel", "xlsx"):
        return "excel"
    return None


def _parse_iso_dt(val: Optional[str], fallback: datetime) -> datetime:
    if not val or not isinstance(val, str):
        return fallback
    cleaned = val.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return fallback


def _report_data_to_markdown(report_data: Any, summary: Optional[str] = None) -> str:
    parts: List[str] = []
    if summary:
        parts.append(f"> **Tóm tắt điều hành:** {summary}")
    if getattr(report_data, "metadata_sections", None):
        meta_lines = [f"- **{k}:** {v}" for k, v in report_data.metadata_sections]
        parts.append("\n".join(meta_lines))
    if getattr(report_data, "summary_kpis", None):
        kpi_lines = ["| Chỉ tiêu tổng hợp | Giá trị |", "| --- | --- |"]
        for k, v in report_data.summary_kpis:
            kpi_lines.append(f"| {str(k).replace('|', '/')} | {str(v).replace('|', '/')} |")
        parts.append("\n".join(kpi_lines))
    headers = list(getattr(report_data, "headers", None) or [])
    rows = list(getattr(report_data, "rows", None) or [])
    if headers:
        tbl = [
            "| " + " | ".join(str(h).replace("|", "/") for h in headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ]
        for r in rows[:50]:
            padded = list(r) + [""] * max(0, len(headers) - len(r))
            tbl.append("| " + " | ".join(str(c if c is not None else "N/A").replace("|", "/").replace("\n", " ") for c in padded[:len(headers)]) + " |")
        parts.append("\n".join(tbl))
    return "\n\n".join(parts)


async def _resolve_farm_meta(eff_farm_id: Optional[str]) -> Tuple[str, str]:
    if not eff_farm_id:
        return "Nông trại đang chọn", "Chưa cập nhật"
    try:
        import app.core.database as db_mod
        from sqlalchemy import select
        from app.models.farm import Farm

        async with db_mod.get_session_context() as db:
            farm = (await db.execute(select(Farm).where(Farm.id == UUID(str(eff_farm_id))))).scalars().first()
            if farm is not None:
                return str(farm.name or eff_farm_id), str(getattr(farm, "location", None) or "Chưa cập nhật")
    except Exception as exc:
        logger.debug("Farm metadata lookup fallback for report: %s", exc)
    return f"Trang trại {str(eff_farm_id)[:8]}", "Chưa cập nhật"


def _markdown_to_report_data(
    title: str,
    content_markdown: str,
    summary: Optional[str],
    farm_name: str,
    farm_location: str,
    dt_from: datetime,
    dt_to: datetime,
) -> Any:
    from app.services.report_service import ReportData

    lines = [ln.strip() for ln in (content_markdown or "").splitlines()]
    headers: List[str] = []
    rows: List[List[str]] = []

    # Extract first GitHub-Flavored Markdown table if present
    table_lines = [ln for ln in lines if ln.startswith("|") and ln.endswith("|") and ln.count("|") >= 2]
    if len(table_lines) >= 2:
        raw_header = [c.strip(" *`") for c in table_lines[0].strip("|").split("|")]
        sep_candidates = [c.strip() for c in table_lines[1].strip("|").split("|")]
        is_sep = all(bool(re.fullmatch(r":?-{2,}:?", c)) for c in sep_candidates if c)
        start_idx = 2 if is_sep else 1
        if any(raw_header):
            headers = [h or f"Cột {i+1}" for i, h in enumerate(raw_header)]
            for t_ln in table_lines[start_idx:]:
                cells = [re.sub(r"\*\*(.*?)\*\*", r"\1", c.strip()) for c in t_ln.strip("|").split("|")]
                if all(bool(re.fullmatch(r":?-{2,}:?", c)) for c in cells if c):
                    continue
                padded = (cells + [""] * len(headers))[:len(headers)]
                rows.append(padded)

    # Also capture non-table bullet / key-value lines so no grounded prose is lost
    prose_rows: List[List[str]] = []
    current_section = "Nội dung báo cáo"
    for ln in lines:
        if not ln or (ln.startswith("|") and ln.endswith("|")):
            continue
        if ln.startswith("#"):
            current_section = ln.lstrip("#").strip(" *") or current_section
            continue
        cleaned = re.sub(r"^[-*•>]\s*", "", ln)
        cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned).strip()
        if not cleaned or set(cleaned) <= {"-", "_"}:
            continue
        if ":" in cleaned:
            k_part, v_part = cleaned.split(":", 1)
            if 1 <= len(k_part.strip()) <= 60 and v_part.strip():
                prose_rows.append([current_section, k_part.strip(), v_part.strip()])
                continue
        prose_rows.append([current_section, "Ghi nhận", cleaned])

    if not headers or not rows:
        headers = ["Hạng mục", "Chỉ tiêu", "Nội dung ghi nhận"]
        rows = prose_rows or [["Tổng hợp", "Nội dung", "Không có số đo trong kỳ"]]
    elif prose_rows and len(headers) >= 2:
        # Preserve narrative sections below table rows if compatible, or attach in metadata
        pass

    metadata_sections: List[Tuple[str, str]] = [
        ("Tên trang trại", farm_name),
        ("Địa điểm vùng trồng", farm_location),
        ("Khung thời gian", f"{dt_from.strftime('%d/%m/%Y')} — {dt_to.strftime('%d/%m/%Y')}"),
    ]
    if summary:
        metadata_sections.append(("Tóm tắt điều hành", summary))
    for sec, k_lbl, v_lbl in prose_rows[:8]:
        if k_lbl != "Ghi nhận":
            metadata_sections.append((k_lbl, v_lbl[:180]))

    return ReportData(
        report_title=title,
        template_id="R_CHAT_EXPORT",
        farm_name=farm_name,
        farm_location=farm_location,
        from_date=dt_from,
        to_date=dt_to,
        metadata_sections=metadata_sections,
        headers=headers,
        rows=rows,
        summary_kpis=[],
    )


async def _load_db_report_data(
    eff_farm_id: str,
    title: str,
    dt_from: datetime,
    dt_to: datetime,
    report_type_str: Optional[str] = None,
) -> Any:
    import app.core.database as db_mod
    from sqlalchemy import select
    from app.models.farm import Farm
    from app.schemas.report import ReportType
    from app.services.report_service import ReportService

    rtype = ReportType.ENVIRONMENTAL_ANALYTICS
    if report_type_str:
        try:
            rtype = ReportType(report_type_str)
        except ValueError:
            rtype = ReportType.ENVIRONMENTAL_ANALYTICS

    async with db_mod.get_session_context() as db:
        farm = (await db.execute(select(Farm).where(Farm.id == UUID(str(eff_farm_id))))).scalars().first()
        if farm is None:
            raise LookupError("FARM_NOT_FOUND")
        svc = ReportService()
        report_data = await svc.get_report_data(
            db=db,
            farm=farm,
            report_type=rtype,
            from_date=dt_from,
            to_date=dt_to,
        )
        if title and title.strip():
            report_data.report_title = title.strip()
        return report_data


async def generate_report(
    title: str,
    content_markdown: Optional[str] = None,
    report_format: str = "markdown",
    summary: Optional[str] = None,
    farm_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    report_type: Optional[str] = None,
) -> MCPToolResult:
    """
    Generate an agronomic or operations report for display directly in chat (Markdown)
    or exportable PDF / Excel (.xlsx) artifact for authenticated download.
    """
    fmt = _normalize_format(report_format)
    if fmt is None:
        return MCPToolResult.error("Định dạng báo cáo không hợp lệ. Chỉ hỗ trợ 'markdown', 'pdf' hoặc 'excel'.")

    from app.mcp.core.context import current_tool_context
    from app.citations.provenance import inherit_report_sources
    from app.services.chat_report_artifacts import (
        persist_excel,
        persist_markdown,
        persist_pdf,
        previous_calendar_month,
        report_dir,
    )
    from app.services.report_service import ReportService

    ctx = current_tool_context.get()
    has_markdown = bool(content_markdown and content_markdown.strip())
    has_window = bool(from_date or to_date)

    if ctx and getattr(ctx, "user_id", None):
        eff_farm_id: Optional[str] = None
        if farm_id and str(farm_id).strip():
            try:
                f_uuid = UUID(str(farm_id).strip())
            except ValueError:
                return MCPToolResult.error("Mã trang trại (farm_id) không đúng định dạng UUID.")
            allowed = getattr(ctx, "allowed_farm_ids", None)
            if allowed and f_uuid not in allowed:
                return MCPToolResult.error("Bạn không có quyền xuất báo cáo cho trang trại ngoài phạm vi phân quyền.")
            eff_farm_id = str(f_uuid)
        elif getattr(ctx, "active_farm_id", None):
            eff_farm_id = str(ctx.active_farm_id)
        else:
            allowed = getattr(ctx, "allowed_farm_ids", None) or set()
            if len(allowed) == 1:
                eff_farm_id = str(next(iter(allowed)))

        if not eff_farm_id:
            return MCPToolResult.error("Chưa xác định được trang trại đích để tạo báo cáo. Vui lòng chọn trang trại trước.")

        if not getattr(ctx, "request_id", None):
            ctx.request_id = f"req_{hashlib.sha256(f'{ctx.user_id}:{title}:{datetime.now(timezone.utc).isoformat()}'.encode()).hexdigest()[:16]}"

        try:
            inherit_report_sources(ctx)

            if fmt == "markdown":
                if has_markdown:
                    md_payload = (
                        f"> **Tóm tắt điều hành**: {summary}\n\n{content_markdown}"
                        if summary
                        else content_markdown
                    )
                else:
                    cal = previous_calendar_month() if has_window else None
                    now_utc = datetime.now(timezone.utc)
                    dt_from = _parse_iso_dt(from_date or (cal["from_date"] if cal else None), now_utc - timedelta(hours=24))
                    dt_to = _parse_iso_dt(to_date or (cal["to_date"] if cal else None), now_utc)
                    rep_data = await _load_db_report_data(eff_farm_id, title, dt_from, dt_to, report_type)
                    md_payload = _report_data_to_markdown(rep_data, summary)

                filename, size = persist_markdown(title, md_payload, ctx, farm_id_override=eff_farm_id)
                return MCPToolResult.json_result({
                    "status": "success",
                    "title": title,
                    "format": "markdown",
                    "summary": summary or "",
                    "visual_markdown": md_payload,
                    "download_url": f"/api/v1/reports/download/{filename}",
                    "filename": filename,
                    "size_bytes": size,
                    "farm_id": eff_farm_id,
                    "message": f"Báo cáo '{title}' đã được khởi tạo thành công dưới định dạng MARKDOWN.",
                })

            # PDF or Excel export
            now_utc = datetime.now(timezone.utc)
            if has_window or not has_markdown:
                perms = set(getattr(ctx, "permissions", None) or set())
                if perms and "farm.view" not in perms and "farm_log.create" not in perms:
                    return MCPToolResult.error("Tài khoản không có quyền truy xuất dữ liệu trang trại để xuất báo cáo.")
                cal = previous_calendar_month()
                eff_from_str = from_date or cal["from_date"]
                eff_to_str = to_date or cal["to_date"]
                dt_from = _parse_iso_dt(eff_from_str, now_utc - timedelta(days=30))
                dt_to = _parse_iso_dt(eff_to_str, now_utc)
                window_meta = {"from_date": eff_from_str, "to_date": eff_to_str}
                report_data = await _load_db_report_data(eff_farm_id, title, dt_from, dt_to, report_type)
                visual_md = content_markdown if has_markdown else _report_data_to_markdown(report_data, summary)
            else:
                farm_name, farm_location = await _resolve_farm_meta(eff_farm_id)
                dt_from = _parse_iso_dt(from_date, now_utc)
                dt_to = _parse_iso_dt(to_date, now_utc)
                window_meta = {
                    "from_date": from_date or dt_from.isoformat(),
                    "to_date": to_date or dt_to.isoformat(),
                    "content_sha256": hashlib.sha256(content_markdown.encode("utf-8")).hexdigest(),
                }
                report_data = _markdown_to_report_data(
                    title=title,
                    content_markdown=content_markdown,
                    summary=summary,
                    farm_name=farm_name,
                    farm_location=farm_location,
                    dt_from=dt_from,
                    dt_to=dt_to,
                )
                visual_md = content_markdown

            svc = ReportService()
            if fmt == "pdf":
                binary_bytes = svc.render_pdf(report_data)
                filename, size = persist_pdf(title, binary_bytes, ctx, window_meta, farm_id_override=eff_farm_id)
            else:
                binary_bytes = svc.render_excel(report_data)
                filename, size = persist_excel(title, binary_bytes, ctx, window_meta, farm_id_override=eff_farm_id)

            return MCPToolResult.json_result({
                "status": "success",
                "title": title,
                "format": fmt,
                "summary": summary or "",
                "visual_markdown": visual_md,
                "download_url": f"/api/v1/reports/download/{filename}",
                "filename": filename,
                "size_bytes": size,
                "farm_id": eff_farm_id,
                "message": f"Báo cáo '{title}' đã được khởi tạo thành công dưới định dạng {fmt.upper()}.",
            })
        except LookupError:
            return MCPToolResult.error("Không tìm thấy hồ sơ trang trại trong cơ sở dữ liệu để xuất báo cáo.")
        except Exception as exc:
            logger.error("Failed to generate %s report artifact: %s", fmt, exc, exc_info=True)
            return MCPToolResult.error("Không lưu được artifact báo cáo; chưa tạo tệp tải về.")

    # Stateless / no-context fallback (direct script or isolated tool invocation)
    if not has_markdown and fmt == "markdown":
        return MCPToolResult.error("Thiếu nội dung content_markdown để khởi tạo báo cáo.")

    now_utc = datetime.now(timezone.utc)
    now_str = now_utc.strftime("%Y%m%d_%H%M%S")
    clean_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).rstrip().replace(" ", "_") or "report"
    ext = "md" if fmt == "markdown" else ("xlsx" if fmt == "excel" else "pdf")
    filename = f"report_{clean_title}_{now_str}.{ext}"
    reports_path = report_dir()
    reports_path.mkdir(parents=True, exist_ok=True)
    filepath = reports_path / filename

    try:
        if fmt == "markdown":
            full_document = f"# {title}\n\n"
            if summary:
                full_document += f"> **Tóm tắt điều hành**: {summary}\n\n---\n\n"
            full_document += content_markdown or ""
            full_document += f"\n\n---\n*Báo cáo được khởi tạo tự động bởi Smart Farm AIoT lúc {now_utc.strftime('%H:%M:%S %d/%m/%Y UTC')}*"
            filepath.write_text(full_document, encoding="utf-8")
            file_size = len(full_document.encode("utf-8"))
            visual_md = content_markdown or ""
        else:
            rep_data = _markdown_to_report_data(
                title=title,
                content_markdown=content_markdown or "",
                summary=summary,
                farm_name="Smart Farm AIoT",
                farm_location="Việt Nam",
                dt_from=now_utc,
                dt_to=now_utc,
            )
            svc = ReportService()
            raw_bytes = svc.render_pdf(rep_data) if fmt == "pdf" else svc.render_excel(rep_data)
            filepath.write_bytes(raw_bytes)
            file_size = len(raw_bytes)
            visual_md = content_markdown or _report_data_to_markdown(rep_data, summary)
    except Exception as e:
        logger.warning("Could not persist stateless report file to disk: %s", e)
        return MCPToolResult.error("Không lưu được tệp báo cáo xuống ổ đĩa.")

    return MCPToolResult.json_result({
        "status": "success",
        "title": title,
        "format": fmt,
        "summary": summary or "",
        "visual_markdown": visual_md,
        "download_url": f"/api/v1/reports/download/{filename}",
        "filename": filename,
        "size_bytes": file_size,
        "message": f"Báo cáo '{title}' đã được khởi tạo thành công dưới định dạng {fmt.upper()}.",
    })


def register_filesystem_tools() -> None:
    """Register report generation tool (replaces raw filesystem write/read)."""
    tool_registry.register(
        name="report.generate",
        description=(
            "Khởi tạo báo cáo nông nghiệp/vận hành dưới dạng Markdown trực quan trên khung chat "
            "hoặc xuất tệp tải về chuẩn PDF / Excel (.xlsx) từ dữ liệu thực đã thu thập."
        ),
        handler=generate_report,
        input_schema=ToolInputSchema(
            properties={
                "title": {"type": "string", "description": "Tiêu đề của báo cáo"},
                "content_markdown": {
                    "type": "string",
                    "description": "Nội dung báo cáo định dạng Markdown chuẩn (bảng biểu, số liệu thực tế; có thể bỏ trống khi xuất PDF/Excel theo kỳ từ CSDL)",
                },
                "report_format": {
                    "type": "string",
                    "description": "Định dạng kết xuất: 'markdown' (hiển thị trực tiếp & tải .md), 'pdf' hoặc 'excel'",
                    "enum": ["markdown", "pdf", "excel"],
                    "default": "markdown",
                },
                "summary": {"type": "string", "description": "Tóm tắt ngắn gọn báo cáo (1-2 câu)"},
                "farm_id": {"type": "string", "description": "UUID nông trại (hệ thống tự động gắn từ ngữ cảnh phiên)"},
                "from_date": {"type": "string", "description": "Mốc bắt đầu kỳ báo cáo ISO-8601 (tùy chọn)"},
                "to_date": {"type": "string", "description": "Mốc kết thúc kỳ báo cáo ISO-8601 (tùy chọn)"},
                "report_type": {
                    "type": "string",
                    "description": "Loại mẫu báo cáo tổng hợp CSDL (mặc định ENVIRONMENTAL_ANALYTICS)",
                    "enum": ["ENVIRONMENTAL_ANALYTICS", "FARM_OVERVIEW", "FARM_OPERATIONS", "CULTIVATION_ACTIVITY", "PRODUCT_TRACEABILITY"],
                },
            },
            required=["title"],
        ),
        required_permission="farm_log.create",
        side_effect=True,
        requires_confirmation=False,
        risk_level="L1",
        category="reporting",
        operation_kind="report_create",
        tags=["report", "export", "pdf", "excel", "markdown", "analytics"],
        additional_search_text="xuất báo cáo tạo báo cáo tải file pdf excel xlsx markdown tổng hợp vận hành nông trại tháng tuần ngày",
        aliases=["filesystem.write_report", "report.write"],
    )
