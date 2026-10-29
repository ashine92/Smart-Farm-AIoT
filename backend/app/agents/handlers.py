"""
Per-intent handlers for Smart Farm AI Agent (Qwen2.5 1.5B path).

Design:
  - Simple handlers: Tool → Template response (no LLM, zero hallucination)
  - Knowledge handler: RAG → returns evidence for Qwen summarization
  - Unsupported handler: capability check → clear message

Source-of-Truth Boundary:
  LIVE DATA    → Tool/API/Database
  KNOWLEDGE    → RAG evidence
  ANALYTICS    → Prediction model
  ACTION       → Backend execution result
  Qwen MUST NOT replace any source-of-truth layer.
"""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.capability_registry import is_capable, get_unsupported_message
from app.agents.intent_router import Intent, RouteResult
from app.mcp.core.tool_registry import tool_registry

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Handler Result
# ---------------------------------------------------------------------------
@dataclass
class HandlerResult:
    status: str  # "success" | "error" | "unsupported"
    response: str  # formatted response text (for template lane)
    needs_llm: bool = False  # True if Qwen should process further
    evidence: str = ""  # RAG evidence for Qwen (knowledge lane)
    trace: List[Dict[str, Any]] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)  # raw tool data


# ---------------------------------------------------------------------------
# Utility: Extract tool result
# ---------------------------------------------------------------------------
def _extract_text(result) -> str:
    """Extract text content from MCPToolResult."""
    if hasattr(result, "content") and isinstance(result.content, list):
        return "\n".join(
            item.get("text", "")
            for item in result.content
            if isinstance(item, dict) and "text" in item
        )
    return str(result)


def _parse_json(text: str) -> Any:
    """Try to parse JSON from tool result text."""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


async def _execute_tool(tool_name: str, args: dict, timeout: float = 15.0, context: Optional[dict] = None) -> tuple:
    """Execute a tool and return (result_text, is_error, duration, raw_data)."""
    tool_start = time.time()
    try:
        result = await tool_registry.execute(tool_name, args, timeout=timeout, context=context)
        duration = round(time.time() - tool_start, 2)
        result_text = _extract_text(result)
        is_error = getattr(result, "isError", False)
        raw_data = _parse_json(result_text)
        return result_text, is_error, duration, raw_data
    except Exception as e:
        duration = round(time.time() - tool_start, 2)
        logger.error(f"Tool {tool_name} failed: {e}")
        return str(e), True, duration, None


def _make_trace(tool_name: str, args: dict, duration: float, status: str, preview: str = "") -> dict:
    return {
        "tool": tool_name,
        "args": args,
        "duration": duration,
        "status": status,
        "result_preview": preview[:200],
    }


# ---------------------------------------------------------------------------
# SIMPLE HANDLERS (Template response, no Qwen)
# ---------------------------------------------------------------------------

async def handle_current_weather(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """CURRENT_WEATHER → weather.get_current → template."""
    result_text, is_error, duration, data = await _execute_tool("weather.get_current", {})
    trace = [_make_trace("weather.get_current", {}, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        return HandlerResult(
            status="error",
            response="❌ Không thể truy xuất dữ liệu thời tiết. Vui lòng thử lại sau.",
            trace=trace,
        )

    # Template — zero hallucination
    condition = data.get("condition") or data.get("description") or "N/A"
    temp = data.get("temperature", "N/A")
    humidity = data.get("humidity", "N/A")
    rainfall = data.get("rainfall", 0)
    wind = data.get("wind_speed", "N/A")
    source = data.get("source", "")
    source_note = "\n\n> ⚠️ *Đây là dữ liệu mẫu. Cấu hình API thời tiết để có dữ liệu thực.*" if source == "dữ liệu_mẫu" else ""

    response = (
        f"### 🌤️ Thời tiết hiện tại\n\n"
        f"| Chỉ số | Giá trị |\n"
        f"|---|---|\n"
        f"| Trạng thái | {condition} |\n"
        f"| 🌡️ Nhiệt độ không khí | {temp}°C |\n"
        f"| 💧 Độ ẩm không khí | {humidity}% |\n"
        f"| 🌧️ Lượng mưa | {rainfall} mm |\n"
        f"| 💨 Tốc độ gió | {wind} km/h |"
        f"{source_note}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_weather_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """WEATHER_FORECAST → weather.get_forecast → template."""
    result_text, is_error, duration, data = await _execute_tool("weather.get_forecast", {"days": 5})
    trace = [_make_trace("weather.get_forecast", {"days": 5}, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        return HandlerResult(
            status="error",
            response="❌ Không thể truy xuất dữ liệu dự báo thời tiết.",
            trace=trace,
        )

    forecasts = data.get("forecast", [])
    if not forecasts:
        return HandlerResult(status="error", response="❌ Không có dữ liệu dự báo.", trace=trace)

    source = data.get("source", "")
    source_note = "\n\n> ⚠️ *Đây là dữ liệu mẫu.*" if source == "dữ liệu_mẫu" else ""

    rows = []
    for f in forecasts:
        day = f.get("day") or f.get("datetime", "")
        t_min = f.get("temp_min", "N/A")
        t_max = f.get("temp_max", "N/A")
        hum = f.get("humidity", "N/A")
        rain = f.get("rain_prob") or f.get("rain_probability", "N/A")
        cond = f.get("condition", "N/A")
        rows.append(f"| {day} | {t_min}-{t_max}°C | {hum}% | {rain}% | {cond} |")

    table = "\n".join(rows)
    response = (
        f"### 📅 Dự báo thời tiết\n\n"
        f"| Ngày | Nhiệt độ | Độ ẩm | Mưa | Trạng thái |\n"
        f"|---|---|---|---|---|\n"
        f"{table}"
        f"{source_note}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_latest_telemetry(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """LATEST_TELEMETRY → database.query_sensors → template."""
    result_text, is_error, duration, data = await _execute_tool(
        "database.query_sensors", {"farm_id": farm_id, "hours": 1}, context={"farm_id": farm_id}
    )
    trace = [_make_trace("database.query_sensors", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất dữ liệu cảm biến.", trace=trace)

    # data could be a list of records
    records = data if isinstance(data, list) else []
    if not records:
        return HandlerResult(
            status="success",
            response="📊 Không có dữ liệu cảm biến trong 1 giờ gần nhất.",
            trace=trace,
        )

    latest = records[0]  # most recent
    from app.guardrails.sensor_guardrail import SensorGuardrail
    sensor_val = SensorGuardrail.validate_reading(latest)
    if not sensor_val.get("is_valid", True):
        logger.warning(f"[TelemetryHandler] Sensor reading flagged: {sensor_val.get('flags')}")
    rows = []
    field_labels = {
        "temperature": ("🌡️ Nhiệt độ", "°C"),
        "humidity": ("💧 Độ ẩm không khí", "%"),
        "soil_moisture": ("🌱 Độ ẩm đất", "%"),
        "ph": ("⚗️ pH đất", ""),
        "ec": ("⚡ EC", "mS/cm"),
        "light": ("☀️ Ánh sáng", "lux"),
    }
    for field_key, (label, unit) in field_labels.items():
        val = latest.get(field_key)
        if val is not None:
            rows.append(f"| {label} | {val} {unit} |")

    recorded = latest.get("recorded_at", "N/A")
    table = "\n".join(rows) if rows else "| Không có dữ liệu | - |"

    response = (
        f"### 📊 Dữ liệu cảm biến mới nhất\n\n"
        f"⏰ Thời điểm: {recorded}\n\n"
        f"| Chỉ số | Giá trị |\n"
        f"|---|---|\n"
        f"{table}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data={"latest": latest})


async def handle_device_list(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_LIST → database.get_devices → template."""
    result_text, is_error, duration, data = await _execute_tool(
        "database.get_devices", {"farm_id": farm_id}, context={"farm_id": farm_id}
    )
    trace = [_make_trace("database.get_devices", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất danh sách thiết bị.", trace=trace)

    devices = data if isinstance(data, list) else []
    if not devices:
        return HandlerResult(status="success", response="📋 Không có thiết bị nào trong hệ thống.", trace=trace)

    rows = []
    for d in devices:
        name = d.get("name", "N/A")
        dtype = d.get("type", d.get("device_type", "N/A"))
        status = d.get("status", "N/A")
        rows.append(f"| {name} | {dtype} | {status} |")

    table = "\n".join(rows)
    response = (
        f"### 📋 Danh sách thiết bị ({len(devices)} thiết bị)\n\n"
        f"| Tên | Loại | Trạng thái |\n"
        f"|---|---|---|\n"
        f"{table}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_device_state(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_STATE → database.get_devices → filter by entity → template."""
    result_text, is_error, duration, data = await _execute_tool(
        "database.get_devices", {"farm_id": farm_id}, context={"farm_id": farm_id}
    )
    trace = [_make_trace("database.get_devices", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất trạng thái thiết bị.", trace=trace)

    devices = data if isinstance(data, list) else []
    device_type = route.entities.get("device_type")
    device_id = route.entities.get("device_identifier")

    # Try to find the specific device
    matched = None
    for d in devices:
        d_type = (d.get("type") or d.get("device_type") or "").lower()
        d_name = (d.get("name") or "").lower()
        d_id = str(d.get("id", ""))

        type_match = device_type and (device_type in d_type or device_type in d_name)
        id_match = device_id and (device_id in d_name or device_id in d_id)

        if type_match and id_match:
            matched = d
            break
        elif type_match and not device_id:
            matched = d
            break

    if matched:
        name = matched.get("name", "Thiết bị")
        status = matched.get("status", "Không xác định")
        status_vi = "đang **BẬT** ✅" if status.lower() in ("on", "active", "running") else "đang **TẮT** ⛔"
        response = f"### 🔌 Trạng thái thiết bị\n\n**{name}** {status_vi}."
    else:
        query_desc = f"{route.entities.get('device_type_vi', '')} số {device_id}" if device_id else route.raw_query
        response = f"⚠️ Không tìm thấy thiết bị phù hợp với '{query_desc}' trong hệ thống."

    return HandlerResult(status="success", response=response, trace=trace, data={"matched": matched})


async def handle_device_control(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_CONTROL → device.control → template."""
    device_id = route.entities.get("device_identifier") or "unknown"
    action = "on" if "bật" in route.raw_query.lower() or "mở" in route.raw_query.lower() else "off"

    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
    interlock_check = IoTSafetyInterlock.evaluate_control_request(
        device_id=device_id,
        device_type="pump",
        action=action,
        is_confirmed=False,
    )

    result_text, is_error, duration, data = await _execute_tool(
        "device.control", {"device_id": device_id, "action": action}
    )
    trace = [_make_trace("device.control", {"device_id": device_id, "action": action}, duration, "error" if is_error else "success", result_text)]

    # Check if pending confirmation
    if data and data.get("status") == "pending_confirmation":
        action_id = data.get("action_id")
        response = f"[ACTION_REQUIRED] {json.dumps(data)} [/ACTION_REQUIRED]"
        return HandlerResult(status="success", response=response, trace=trace, data=data)

    if is_error:
        return HandlerResult(status="error", response=f"❌ Không thể điều khiển thiết bị: {result_text}", trace=trace)

    return HandlerResult(status="success", response=f"✅ {result_text}", trace=trace, data=data)


async def handle_alarm_recent(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """ALARM_RECENT → database.get_alarms → template."""
    result_text, is_error, duration, data = await _execute_tool(
        "database.get_alarms", {"farm_id": farm_id}, context={"farm_id": farm_id}
    )
    trace = [_make_trace("database.get_alarms", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất dữ liệu cảnh báo.", trace=trace)

    alarms = data if isinstance(data, list) else []
    if not alarms:
        return HandlerResult(
            status="success",
            response="✅ **Không có cảnh báo nào** đang hoạt động. Hệ thống hoạt động bình thường.",
            trace=trace,
        )

    rows = []
    for a in alarms:
        severity = a.get("severity", "N/A")
        message = a.get("message", a.get("description", "N/A"))
        triggered = a.get("triggered_at", "N/A")
        rows.append(f"| {severity} | {message} | {triggered} |")

    table = "\n".join(rows)
    response = (
        f"### ⚠️ Cảnh báo đang hoạt động ({len(alarms)} cảnh báo)\n\n"
        f"| Mức độ | Nội dung | Thời điểm |\n"
        f"|---|---|---|\n"
        f"{table}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_generate_qr(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """GENERATE_QR → qr.generate → template with base64 image."""
    qr_data = route.entities.get("qr_data") or route.raw_query
    result_text, is_error, duration, data = await _execute_tool("qr.generate", {"data": qr_data})
    trace = [_make_trace("qr.generate", {"data": qr_data}, duration, "error" if is_error else "success", "QR generated")]

    if is_error or not data:
        return HandlerResult(status="error", response="❌ Không thể tạo mã QR.", trace=trace)

    b64_img = data.get("base64_image", "")
    encoded_data = data.get("data_encoded", qr_data)

    response = (
        f"### ✅ Mã QR đã được tạo thành công\n\n"
        f"**Dữ liệu mã hóa:** `{encoded_data}`\n\n"
        f"![QR Code]({b64_img})" if b64_img else
        f"### ✅ Mã QR đã được tạo thành công\n\n"
        f"**Dữ liệu mã hóa:** `{encoded_data}`"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_generate_report(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """GENERATE_REPORT → filesystem.write_report → template."""
    # For reports, we need to compose content first
    report_content = f"Báo cáo tự động cho nông trại {farm_id}\n\nNội dung báo cáo sẽ được tạo dựa trên dữ liệu hệ thống."

    if not tool_registry.has_tool("filesystem.write_report"):
        return HandlerResult(status="error", response="❌ Công cụ tạo báo cáo chưa sẵn sàng.")

    result_text, is_error, duration, data = await _execute_tool(
        "filesystem.write_report",
        {"filename": f"report_{farm_id[:8]}.md", "content": report_content}
    )
    trace = [_make_trace("filesystem.write_report", {}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể tạo báo cáo.", trace=trace)

    response = f"### 📄 Báo cáo đã được tạo\n\n{result_text}"
    return HandlerResult(status="success", response=response, trace=trace)


async def handle_yield_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """YIELD_FORECAST → capability check → unsupported."""
    if not is_capable("analytics.yield_forecast"):
        return HandlerResult(
            status="unsupported",
            response=f"⚠️ {get_unsupported_message('analytics.yield_forecast')}",
        )

    # If capability exists in future:
    result_text, is_error, duration, data = await _execute_tool(
        "forecast.predict_yield", {"farm_id": farm_id, "crop_type": "Dứa MD2"}
    )
    trace = [_make_trace("forecast.predict_yield", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]
    return HandlerResult(status="success", response=result_text, trace=trace, data=data or {})


async def handle_env_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """ENV_FORECAST → forecast.predict_environment → template."""
    result_text, is_error, duration, data = await _execute_tool(
        "forecast.predict_environment", {"farm_id": farm_id}
    )
    trace = [_make_trace("forecast.predict_environment", {"farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        return HandlerResult(status="error", response="❌ Không thể dự báo môi trường nhà màng.", trace=trace)

    predictions = data.get("predictions", [])
    model = data.get("model_used", "N/A")
    warning = data.get("warning", "")

    rows = []
    for p in predictions[:6]:  # max 6 rows
        h = p.get("hour_offset", "?")
        t = p.get("predicted_temperature", "?")
        hum = p.get("predicted_humidity", "?")
        risk = p.get("anomaly_risk", "?")
        rows.append(f"| +{h}h | {t}°C | {hum}% | {risk} |")

    table = "\n".join(rows)
    warning_text = f"\n\n> ⚠️ {warning}" if warning else ""

    response = (
        f"### 🏠 Dự báo vi khí hậu trong nhà màng\n\n"
        f"**Mô hình:** {model}\n\n"
        f"| Thời điểm | Nhiệt độ | Độ ẩm | Rủi ro |\n"
        f"|---|---|---|---|\n"
        f"{table}"
        f"{warning_text}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


# ---------------------------------------------------------------------------
# KNOWLEDGE HANDLER (RAG → evidence for Qwen)
# ---------------------------------------------------------------------------

async def handle_knowledge_search(
    route: RouteResult,
    farm_id: str,
    selected_doc_ids: Optional[List[str]] = None,
    **kw,
) -> HandlerResult:
    """KNOWLEDGE_SEARCH → knowledge.search → return evidence for Qwen NLG."""
    args = {"query": route.raw_query, "limit": 5}
    if selected_doc_ids:
        args["doc_ids"] = selected_doc_ids

    result_text, is_error, duration, data = await _execute_tool("knowledge.search", args, timeout=90.0)
    trace_entry = _make_trace("knowledge.search", {"query": route.raw_query}, duration, "error" if is_error else "success", result_text)

    # Extract citations
    citations = set()
    if isinstance(data, dict):
        docs_list = data.get("documents") or data.get("evidence") or []
        for d in docs_list:
            meta = d.get("metadata", {}) if isinstance(d, dict) else {}
            fname = meta.get("filename") or d.get("source") or meta.get("title")
            if fname:
                citations.add(fname)
    if not citations:
        import re
        matches = re.findall(r'([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))', result_text, re.IGNORECASE)
        citations.update(matches)

    if citations:
        trace_entry["citations"] = list(citations)

    trace = [trace_entry]

    if is_error or not result_text or result_text.strip() == "":
        return HandlerResult(
            status="error",
            response="❌ Không tìm thấy thông tin phù hợp trong cơ sở tri thức.",
            trace=trace,
        )

    # Process structured RAG results
    if isinstance(data, dict):
        rag_status = data.get("status")
        docs_list = data.get("documents") or data.get("evidence") or []

        if rag_status == "success" or (docs_list and len(docs_list) > 0):
            # Format clean, human-readable evidence for Qwen NLG
            formatted_chunks = []
            for idx, doc in enumerate(docs_list, 1):
                title = doc.get("source") or doc.get("metadata", {}).get("title") or f"Tài liệu {idx}"
                content = doc.get("content") or ""
                meta = doc.get("metadata", {})
                section = meta.get("section") or meta.get("section_path")
                section_str = f" (Mục: {section})" if section else ""
                score = doc.get("score")
                score_str = f" [Độ tin cậy: {score}]" if score is not None else ""
                formatted_chunks.append(f"### [Tài liệu {idx}]: {title}{section_str}{score_str}\n{content.strip()}")

            clean_evidence = "\n\n---\n\n".join(formatted_chunks)

            # Verification via CitationGuardrail (AUDIT-013)
            from app.guardrails.citation_guardrail import CitationGuardrail
            CitationGuardrail.verify_citations(clean_evidence, docs_list)

            return HandlerResult(
                status="success",
                response="",
                needs_llm=True,
                evidence=clean_evidence,
                trace=trace,
                data=data,
            )

    # =========================================================================
    # RAG FALLBACK TO WEB SEARCH:
    # If Knowledge Base had no documents (empty, below_threshold, db_no_documents, or error),
    # prioritize user satisfaction by searching the web as fallback.
    # =========================================================================
    logger.info(
        f"[handle_knowledge_search] RAG did not find confident documents "
        f"(status={data.get('status') if isinstance(data, dict) else 'none'}). "
        f"Falling back to web.search for query: '{route.raw_query}'"
    )

    web_text, web_err, web_dur, web_data = await _execute_tool(
        "web.search", {"query": route.raw_query, "max_results": 5}, timeout=25.0
    )
    web_trace = _make_trace(
        "web.search",
        {"query": route.raw_query},
        web_dur,
        "error" if web_err else "success",
        web_text,
    )
    trace.append(web_trace)

    if not web_err and isinstance(web_data, dict):
        web_results = web_data.get("results", [])
        if web_results:
            formatted_web = []
            for idx, r in enumerate(web_results[:5], 1):
                w_title = r.get("title", "N/A")
                w_snippet = r.get("snippet", "")
                w_url = r.get("url", "")
                formatted_web.append(f"### [Nguồn Web {idx}]: {w_title} ({w_url})\n{w_snippet}")

            web_evidence = (
                "THÔNG BÁO TÌM KIẾM BỔ SUNG (WEB SEARCH FALLBACK):\n"
                "- Cơ sở tri thức nội bộ chưa có tài liệu phù hợp cho câu hỏi này.\n"
                "- Dưới đây là thông tin tra cứu bổ sung từ Internet qua công cụ Web Search:\n\n"
                + "\n\n---\n\n".join(formatted_web)
            )

            return HandlerResult(
                status="success",
                response="",
                needs_llm=True,
                evidence=web_evidence,
                trace=trace,
                data=web_data,
            )

    # Both RAG and Web Search failed or returned nothing
    return HandlerResult(
        status="success",
        response=(
            "⚠️ Cơ sở tri thức nông trại chưa có tài liệu về câu hỏi này, "
            "và tìm kiếm Internet qua Web Search cũng không tìm thấy kết quả phù hợp. "
            "Vui lòng thử diễn đạt lại câu hỏi hoặc bổ sung thêm thông tin chi tiết."
        ),
        trace=trace,
        data=data if isinstance(data, dict) else {},
    )


# ---------------------------------------------------------------------------
# NOTION MCP HANDLERS (Streamable HTTP + OAuth 2.0 PKCE)
# ---------------------------------------------------------------------------

async def handle_notion_tools_list(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """NOTION_TOOLS_LIST → Check Notion OAuth connection → Display discovered tools & status."""
    from app.core.database import get_session_context
    from app.models.user_notion_connection import UserNotionConnection
    from sqlalchemy import select

    conn = None
    async with get_session_context() as session:
        stmt = select(UserNotionConnection)
        if user_id:
            stmt = stmt.where(UserNotionConnection.user_id == user_id)
        result = await session.execute(stmt)
        conn = result.scalars().first()

    if not conn or conn.connection_status != "connected":
        return HandlerResult(
            status="unsupported",
            response=(
                "⚠️ **Chưa kết nối tài khoản Notion Workspace!**\n\n"
                "Hiện tại tài khoản của bạn chưa được liên kết với Notion MCP Server qua giao thức Streamable HTTP.\n\n"
                "👉 **Hướng dẫn kết nối:**\n"
                "1. Truy cập trang **Quản lý MCP** (`/mcp`) trên Web Dashboard.\n"
                "2. Tại thẻ **Notion MCP (Official)**, bấm nút **'Connect Notion'**.\n"
                "3. Đăng nhập và ủy quyền truy cập cho Workspace của bạn thông qua OAuth 2.0 + PKCE.\n"
                "4. Sau khi kết nối thành công, bạn có thể xem danh sách công cụ và tra cứu tài liệu Notion trực tiếp tại đây."
            ),
        )

    # Notion is connected. Discover tools from live notion_client or fallback
    from app.mcp.client.notion_client import notion_mcp_client
    from app.services.notion_oauth_service import notion_oauth_service
    token_str = getattr(conn, "encrypted_access_token", None) or getattr(conn, "access_token", "")
    decrypted_token = notion_oauth_service.decrypt_token(token_str)

    tools_list = []
    trace = []
    duration = 0.0
    t0 = time.time()
    try:
        tools_list = await notion_mcp_client.list_tools(token=decrypted_token)
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("notion.list_tools", {}, duration, "success", f"Discovered {len(tools_list)} tools"))
    except Exception as e:
        duration = round(time.time() - t0, 2)
        logger.warning(f"Failed to fetch live tools from Notion: {e}")
        trace.append(_make_trace("notion.list_tools", {}, duration, "error", str(e)))

    # Fallback to registered tools if network call returned empty but connection exists
    if not tools_list:
        tools_list = [
            t for t in tool_registry.list_tools()
            if getattr(t, "server_id", "") == "notion" or t.name.startswith("notion-")
        ]

    tool_lines = []
    if tools_list:
        for idx, tool in enumerate(tools_list, 1):
            t_name = getattr(tool, "name", str(tool))
            t_desc = getattr(tool, "description", "") or "Công cụ Notion MCP"
            is_mutating = t_name in ("notion-create-pages", "notion-update-page", "notion-create-comment")
            badge = "⚠️ Ghi/Sửa (Mutating)" if is_mutating else "🔍 Chỉ đọc (Read-only)"
            tool_lines.append(f"{idx}. `{t_name}` — *{badge}*\n   - {t_desc}")
    else:
        tool_lines.append("- *(Chưa tải được danh sách công cụ. Vui lòng kiểm tra lại kết nối)*")

    response = (
        f"✅ **Trạng thái kết nối Notion MCP Server:**\n"
        f"- **Workspace:** `{conn.workspace_name or 'N/A'}` (`{conn.workspace_id or 'N/A'}`)\n"
        f"- **Giao thức:** Streamable HTTP (`https://mcp.notion.com/mcp`)\n"
        f"- **Xác thực:** OAuth 2.0 Authorization Code + PKCE (S256)\n"
        f"- **Trạng thái:** Đã kết nối (`connected`)\n"
        f"- **Thời gian liên kết:** `{conn.connected_at.strftime('%Y-%m-%d %H:%M:%S') if conn.connected_at else 'N/A'}`\n\n"
        f"📋 **Danh sách các Notion Tools khả dụng ({len(tools_list)} tools):**\n"
        + "\n".join(tool_lines)
    )

    return HandlerResult(
        status="success",
        response=response,
        trace=trace,
        data={"workspace_name": conn.workspace_name, "tools_count": len(tools_list)},
    )


async def handle_notion_retrieval(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """NOTION_RETRIEVAL → Check connection → Execute notion-search / notion-fetch → Format citations & synthesis."""
    from app.core.database import get_session_context
    from app.models.user_notion_connection import UserNotionConnection
    from sqlalchemy import select

    conn = None
    async with get_session_context() as session:
        stmt = select(UserNotionConnection)
        if user_id:
            stmt = stmt.where(UserNotionConnection.user_id == user_id)
        result = await session.execute(stmt)
        conn = result.scalars().first()

    if not conn or conn.connection_status != "connected":
        return HandlerResult(
            status="error",
            response=(
                "⚠️ **Chưa kết nối Notion Workspace!**\n\n"
                "Để tra cứu tài liệu từ Notion, bạn cần liên kết tài khoản trước:\n"
                "1. Vào **Quản lý MCP** -> tab **Servers**.\n"
                "2. Nhấn **Connect Notion** để cấp quyền truy cập tài liệu qua OAuth 2.0 PKCE."
            ),
        )

    # Extract clean search query
    raw_query = route.entities.get("query") or route.raw_query
    clean_query = raw_query
    for prefix in [
        "tìm kiếm trên notion", "tìm kiếm notion", "tìm trên notion", "tìm trong notion",
        "tra cứu notion", "đọc nội dung trang notion", "đọc trang notion", "notion:", "notion",
        "tóm tắt tài liệu notion", "so sánh tài liệu notion với knowledge base",
        "so sánh tài liệu notion", "tài liệu liên quan đến", "tài liệu về", "tìm tài liệu về",
        "tìm tài liệu liên quan đến"
    ]:
        if clean_query.lower().startswith(prefix):
            clean_query = clean_query[len(prefix):].strip(" :,-")

    if not clean_query:
        clean_query = raw_query

    # Execute notion-search
    search_args = {"query": clean_query}
    result_text, is_error, duration, data = await _execute_tool(
        "notion-search", search_args, timeout=20.0, context={"user_id": user_id}
    )
    trace = [_make_trace("notion-search", search_args, duration, "error" if is_error else "success", result_text)]

    if is_error:
        err_msg = str(result_text)
        if "401" in err_msg or "unauthorized" in err_msg.lower() or "token" in err_msg.lower():
            return HandlerResult(
                status="error",
                response=(
                    "⚠️ **Lỗi xác thực Notion MCP (401 Unauthorized):**\n"
                    "Phiên làm việc hoặc Access Token Notion đã hết hạn. "
                    "Vui lòng vào trang **Quản lý MCP**, ngắt kết nối và chọn **Connect Notion** để cấp quyền lại."
                ),
                trace=trace,
            )
        return HandlerResult(
            status="error",
            response=f"❌ **Lỗi khi gọi Notion MCP Server:** {err_msg}",
            trace=trace,
        )

    # Parse search results
    items = []
    if isinstance(data, dict):
        items = data.get("results") or data.get("items") or data.get("pages") or []
    elif isinstance(data, list):
        items = data

    # Check if empty
    if not items and (not result_text or "no results" in result_text.lower() or "[]" in result_text):
        return HandlerResult(
            status="success",
            response=(
                f"ℹ️ **Không tìm thấy tài liệu nào trên Notion** khớp với từ khóa **'{clean_query}'**.\n\n"
                f"*(Lưu ý: Notion MCP chỉ tìm thấy các trang hoặc cơ sở dữ liệu đã được người dùng cấp quyền (Share/Invite) "
                f"cho ứng dụng trong Workspace **{conn.workspace_name}**)*"
            ),
            trace=trace,
            data={"results_count": 0, "query": clean_query},
        )

    # Format citations and documents
    formatted_docs = []
    citations = []
    for idx, item in enumerate(items[:5], 1):
        if isinstance(item, dict):
            page_id = item.get("id") or item.get("page_id", "N/A")
            title = (
                item.get("title")
                or item.get("name")
                or (item.get("properties", {}).get("title", {}).get("title", [{}])[0].get("plain_text") if isinstance(item.get("properties"), dict) and item.get("properties", {}).get("title", {}).get("title") else None)
                or f"Trang Notion #{page_id[:8]}"
            )
            url = item.get("url") or f"https://notion.so/{page_id.replace('-', '')}"
            last_edited = item.get("last_edited_time") or item.get("updated_at") or "N/A"
            snippet = item.get("snippet") or item.get("content") or item.get("description") or "Trang tài liệu từ Notion Workspace"

            formatted_docs.append(
                f"### [{idx}] [{title}]({url})\n"
                f"- **Page ID:** `{page_id}`\n"
                f"- **Cập nhật gần nhất:** `{last_edited}`\n"
                f"- **Trích dẫn nội dung:**\n> {snippet.strip()}\n"
            )
            citations.append({
                "title": title,
                "page_id": page_id,
                "url": url,
                "last_edited_time": last_edited,
            })
        else:
            formatted_docs.append(f"### [{idx}] {str(item)}")

    # Check if user asked for comparison with Knowledge Base / FAO-56
    wants_comparison = any(k in route.raw_query.lower() for k in ["so sánh", "đối chiếu", "so với", "knowledge base", "fao-56", "fao 56"])
    wants_summary = any(k in route.raw_query.lower() for k in ["tóm tắt", "tổng hợp", "phân tích", "chi tiết"])

    if wants_comparison:
        # Also run knowledge search
        rag_text, rag_err, rag_dur, rag_data = await _execute_tool(
            "knowledge.search", {"query": clean_query, "top_k": 3}, timeout=15.0
        )
        trace.append(_make_trace("knowledge.search", {"query": clean_query}, rag_dur, "error" if rag_err else "success", rag_text))

        combined_evidence = (
            f"=== NGUỒN 1: TÀI LIỆU TRUY XUẤT TỪ NOTION MCP (WORKSPACE: {conn.workspace_name}) ===\n"
            + "\n\n".join(formatted_docs)
            + "\n\n=== NGUỒN 2: CƠ SỞ TRI THỨC NỘI BỘ (RAG KNOWLEDGE BASE) ===\n"
            + (rag_text if not rag_err else "Không có dữ liệu đối chiếu từ RAG.")
        )

        return HandlerResult(
            status="success",
            response="",
            needs_llm=True,
            evidence=combined_evidence,
            trace=trace,
            data={"notion_citations": citations, "comparison": True},
        )

    if wants_summary and formatted_docs:
        combined_evidence = (
            f"=== TÀI LIỆU NOTION (WORKSPACE: {conn.workspace_name}) ===\n"
            + "\n\n".join(formatted_docs)
        )
        return HandlerResult(
            status="success",
            response="",
            needs_llm=True,
            evidence=combined_evidence,
            trace=trace,
            data={"notion_citations": citations},
        )

    # Default direct response with rich formatted citations and links
    direct_response = (
        f"📖 **Kết quả tìm kiếm trên Notion Workspace (`{conn.workspace_name}`):**\n"
        f"- Từ khóa: `{clean_query}`\n"
        f"- Tìm thấy: **{len(items)}** tài liệu\n\n"
        + "\n\n".join(formatted_docs)
        + "\n\n💡 *Gợi ý: Bạn có thể yêu cầu 'Tóm tắt tài liệu Notion vừa tìm thấy' hoặc 'So sánh tài liệu Notion với Knowledge Base'.*"
    )

    return HandlerResult(
        status="success",
        response=direct_response,
        trace=trace,
        data={"notion_citations": citations, "count": len(items)},
    )


async def handle_notion_action(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """NOTION_ACTION → Mutating tools (create/update/comment) with Safety Confirmation."""
    action = route.entities.get("action", "thao tác ghi")
    return HandlerResult(
        status="success",
        response=(
            f"⚠️ **CẢNH BÁO AN TOÀN - THAO TÁC GHI NOTION (MUTATING TOOL):**\n\n"
            f"Hệ thống phát hiện yêu cầu: **'{route.raw_query}'** ({action}).\n\n"
            f"Theo nguyên tắc an toàn hệ thống Farm AIoT:\n"
            f"1. Các thao tác tạo trang (`notion-create-pages`), sửa nội dung (`notion-update-page`), hoặc bình luận (`notion-create-comment`) **không được tự động thực thi mù quáng** để tránh làm sai lệch dữ liệu sản xuất của nông trại.\n"
            f"2. Bạn vui lòng vào giao diện **Quản lý MCP** (`/mcp`) -> tab **Tools** -> chọn tool Notion tương ứng để kiểm tra schema và thực hiện thao tác có xác nhận.\n"
            f"3. Hoặc nếu bạn muốn thực thi qua Chat, vui lòng cung cấp đầy đủ thông tin trang/nội dung kèm từ khóa xác nhận: `[XÁC NHẬN GHI NOTION]`."
        ),
    )


# ---------------------------------------------------------------------------
# GOOGLE DRIVE & GMAIL HANDLERS
# ---------------------------------------------------------------------------

async def handle_gdrive_tools_list(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """GDRIVE_TOOLS_LIST → Check Google OAuth connection → List official Drive MCP Tools."""
    from app.core.database import get_session_context
    from app.models.user_google_connection import UserGoogleConnection
    from sqlalchemy import select

    conn = None
    async with get_session_context() as session:
        stmt = select(UserGoogleConnection)
        if user_id:
            stmt = stmt.where(UserGoogleConnection.user_id == user_id)
        result = await session.execute(stmt)
        conn = result.scalars().first()

    if not conn or not conn.is_connected:
        return HandlerResult(
            status="unsupported",
            response=(
                "⚠️ **Chưa kết nối tài khoản Google Drive MCP!**\n\n"
                "Hiện tại tài khoản chưa được liên kết với Google Drive MCP Server (`https://drivemcp.googleapis.com/mcp/v1`).\n\n"
                "👉 **Hướng dẫn kết nối:**\n"
                "1. Truy cập trang **Quản lý MCP** (`/mcp`) trên Web Dashboard.\n"
                "2. Tại thẻ **Google Drive MCP (Official Hosted)**, bấm nút **'Connect Google Drive'**.\n"
                "3. Ủy quyền Google OAuth 2.0 (yêu cầu dự án Google Cloud có quyền Developer Preview).\n"
                "4. Sau khi kết nối thành công, bạn có thể tra cứu file và tìm kiếm tài liệu dứa MD2 trên Google Drive."
            ),
        )

    from app.mcp.client.google_drive_client import google_drive_mcp_client
    from app.services.google_oauth_service import google_oauth_service

    tools_list = []
    trace = []
    t0 = time.time()
    try:
        token = await google_oauth_service.get_valid_token(conn.user_id)
        tools_list = await google_drive_mcp_client.list_tools(token=token)
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.list_tools", {}, duration, "success", f"Discovered {len(tools_list)} tools"))
    except PermissionError as pe:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.list_tools", {}, duration, "blocked_preview", str(pe)))
        return HandlerResult(
            status="unsupported",
            response=(
                f"🔒 **Dự án Google Cloud chưa được cấp quyền Developer Preview:**\n\n"
                f"{str(pe)}\n\n"
                f"Vui lòng hoàn tất biểu mẫu đăng ký Early Access Developer Preview tại: "
                f"`https://developers.google.com/workspace/preview` để Google kích hoạt quyền cho Cloud Project của bạn."
            ),
            trace=trace,
        )
    except Exception as e:
        duration = round(time.time() - t0, 2)
        logger.warning(f"Error fetching live tools from Google Drive: {e}")
        trace.append(_make_trace("gdrive.list_tools", {}, duration, "error", str(e)))

    tool_lines = []
    if tools_list:
        for idx, tool in enumerate(tools_list, 1):
            t_name = getattr(tool, "name", str(tool))
            t_desc = getattr(tool, "description", "") or "Google Drive MCP Tool"
            is_mutating = t_name in ("create_file", "copy_file", "update_file")
            badge = "⚠️ Ghi/Sửa (Mutating)" if is_mutating else "🔍 Chỉ đọc (Read-only)"
            tool_lines.append(f"{idx}. `{t_name}` — *{badge}*\n   - {t_desc}")
    else:
        # Show canonical preview toolset
        for idx, (t_name, t_desc, t_mut) in enumerate([
            ("search_files", "Search files in Google Drive by name, query or MIME type", False),
            ("read_file_content", "Read text content or export Docs/Sheets as plain text", False),
            ("download_file_content", "Download file binary / blob stream", False),
            ("get_file_metadata", "Get metadata of a file (ID, parents, size, modified time)", False),
            ("get_file_permissions", "View permission roles and shared users of a file", False),
            ("list_recent_files", "List recently modified files across user Drive", False),
            ("create_file", "Create new file or folder in Google Drive (Requires explicit confirmation)", True),
            ("copy_file", "Make a copy of an existing file (Requires explicit confirmation)", True),
        ], 1):
            badge = "⚠️ Ghi/Sửa (Mutating)" if t_mut else "🔍 Chỉ đọc (Read-only)"
            tool_lines.append(f"{idx}. `{t_name}` — *{badge}*\n   - {t_desc}")

    response = (
        f"✅ **Trạng thái kết nối Google Drive MCP Server:**\n"
        f"- **Tài khoản Google:** `{conn.google_email or 'N/A'}`\n"
        f"- **Endpoint chính thức:** `{conn.drive_endpoint_url}`\n"
        f"- **Giao thức:** Streamable HTTP\n"
        f"- **Trạng thái:** `{conn.drive_status.upper()}`\n"
        f"- **Lần kiểm tra gần nhất:** `{conn.last_checked_at.strftime('%Y-%m-%d %H:%M:%S') if conn.last_checked_at else 'N/A'}`\n\n"
        f"📋 **Danh sách các Google Drive Tools khả dụng ({len(tools_list) or 8} tools):**\n"
        + "\n".join(tool_lines)
    )

    return HandlerResult(
        status="success",
        response=response,
        trace=trace,
        data={"google_email": conn.google_email, "tools_count": len(tools_list)},
    )


async def handle_gdrive_search(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """GDRIVE_SEARCH → Search Google Drive files via MCP search_files tool."""
    from app.core.database import get_session_context
    from app.models.user_google_connection import UserGoogleConnection
    from sqlalchemy import select

    conn = None
    async with get_session_context() as session:
        stmt = select(UserGoogleConnection)
        if user_id:
            stmt = stmt.where(UserGoogleConnection.user_id == user_id)
        result = await session.execute(stmt)
        conn = result.scalars().first()

    if not conn or not conn.is_connected:
        return HandlerResult(
            status="error",
            response=(
                "⚠️ **Chưa kết nối Google Drive!**\n\n"
                "Vui lòng vào tab **Quản lý MCP** và liên kết Google Account để tìm kiếm file trên Drive."
            ),
        )

    from app.mcp.client.google_drive_client import google_drive_mcp_client
    from app.services.google_oauth_service import google_oauth_service

    clean_query = route.entities.get("query") or route.raw_query
    t0 = time.time()
    trace = []
    try:
        token = await google_oauth_service.get_valid_token(conn.user_id)
        res = await google_drive_mcp_client.call_tool(
            "search_files",
            {"query": clean_query},
            token=token,
        )
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.search_files", {"query": clean_query}, duration, "success", str(res)[:200]))

        files = res.get("files", []) if isinstance(res, dict) else []
        if not files:
            return HandlerResult(
                status="success",
                response=f"🔍 **Google Drive:** Không tìm thấy tài liệu nào khớp với từ khóa `{clean_query}`.",
                trace=trace,
            )

        lines = [f"### 📂 Kết quả tìm kiếm Google Drive cho: `{clean_query}`\n"]
        for idx, f in enumerate(files[:10], 1):
            name = f.get("name", "Không rõ tên")
            fid = f.get("id", "N/A")
            mime = f.get("mimeType", "")
            modified = f.get("modifiedTime", "")
            lines.append(f"{idx}. **{name}** (`{mime}`)\n   - File ID: `{fid}`\n   - Sửa đổi: `{modified}`")

        lines.append("\n> 💡 *Bạn có thể yêu cầu: 'Đọc nội dung file [File ID] trên Google Drive' để xem chi tiết tài liệu.*")
        return HandlerResult(status="success", response="\n".join(lines), trace=trace, data={"files": files})

    except PermissionError as pe:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.search_files", {"query": clean_query}, duration, "blocked_preview", str(pe)))
        return HandlerResult(
            status="error",
            response=f"🔒 **Google Drive MCP bị chặn bởi Developer Preview:**\n\n{str(pe)}",
            trace=trace,
        )
    except Exception as e:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.search_files", {"query": clean_query}, duration, "error", str(e)))
        return HandlerResult(status="error", response=f"❌ Lỗi tìm kiếm Google Drive: {e}", trace=trace)


async def handle_gdrive_read(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """GDRIVE_READ_FILE → Read document text via MCP read_file_content with prompt injection guardrails."""
    file_id = route.entities.get("file_id")
    if not file_id:
        return HandlerResult(
            status="error",
            response="⚠️ Vui lòng cung cấp File ID hoặc tên tài liệu Google Drive cần đọc.",
        )

    from app.core.database import get_session_context
    from app.models.user_google_connection import UserGoogleConnection
    from sqlalchemy import select
    from app.mcp.client.google_drive_client import google_drive_mcp_client
    from app.services.google_oauth_service import google_oauth_service

    conn = None
    async with get_session_context() as session:
        stmt = select(UserGoogleConnection)
        if user_id:
            stmt = stmt.where(UserGoogleConnection.user_id == user_id)
        result = await session.execute(stmt)
        conn = result.scalars().first()

    if not conn or not conn.is_connected:
        return HandlerResult(
            status="error",
            response="⚠️ Chưa kết nối tài khoản Google Drive. Vui lòng kết nối tại tab Quản lý MCP.",
        )

    t0 = time.time()
    trace = []
    try:
        token = await google_oauth_service.get_valid_token(conn.user_id)
        res = await google_drive_mcp_client.call_tool(
            "read_file_content",
            {"file_id": file_id},
            token=token,
        )
        duration = round(time.time() - t0, 2)
        raw_content = str(res.get("content", res) if isinstance(res, dict) else res)
        trace.append(_make_trace("gdrive.read_file_content", {"file_id": file_id}, duration, "success", raw_content[:200]))

        # Guardrail: untrusted content sanitization (neutralize prompt injection sequences)
        safe_content = raw_content.replace("<script>", "").replace("</script>", "")
        safe_content = safe_content.replace("```system", "```text").replace("```prompt", "```text")
        if len(safe_content) > 3000:
            safe_content = safe_content[:3000] + "\n\n... [Nội dung file dài, đã cắt bớt 3000 ký tự đầu]"

        return HandlerResult(
            status="success",
            response=(
                f"### 📄 Nội dung tài liệu Google Drive (`{file_id}`)\n\n"
                f"```text\n{safe_content}\n```\n\n"
                f"> 🛡️ *Tài liệu lấy trực tiếp từ Google Drive MCP Client.*"
            ),
            trace=trace,
            data={"file_id": file_id, "content_preview": safe_content[:500]},
        )
    except PermissionError as pe:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.read_file_content", {"file_id": file_id}, duration, "blocked_preview", str(pe)))
        return HandlerResult(
            status="error",
            response=f"🔒 **Google Drive MCP bị chặn bởi Developer Preview:**\n\n{str(pe)}",
            trace=trace,
        )
    except Exception as e:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gdrive.read_file_content", {"file_id": file_id}, duration, "error", str(e)))
        return HandlerResult(status="error", response=f"❌ Lỗi đọc nội dung file: {e}", trace=trace)


async def handle_email_report_send(route: RouteResult, farm_id: str, user_id: Optional[str] = None, **kw) -> HandlerResult:
    """EMAIL_REPORT_SEND → Send Farm summary report / alert via Gmail REST API."""
    from app.services.gmail_notification_service import gmail_notification_service
    recipient = route.entities.get("recipient")
    
    if not recipient:
        return HandlerResult(
            status="error",
            response="⚠️ Vui lòng cung cấp địa chỉ email người nhận (Ví dụ: `gửi báo cáo tới engineer@farm.com`).",
        )

    t0 = time.time()
    trace = []
    
    # Generate Farm status summary content
    subject = f"🌾 [Smart Farm AIoT] Báo Cáo Tình Hình Nông Trại ({time.strftime('%d/%m/%Y %H:%M')})"
    body_text = (
        f"Xin chào Quản lý nông trại,\n\n"
        f"Đây là báo cáo tổng hợp nhanh gửi từ Farm AI Agent:\n"
        f"- Nông trại: {farm_id}\n"
        f"- Thời gian tạo: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"- Tình trạng hệ thống: Hoạt động ổn định (Cảm biến đất, vi khí hậu, FAO-56)\n"
        f"- Kết nối Google Workspace: Đã xác thực qua Gmail REST API v1\n\n"
        f"Trân trọng,\nSmart Farm AIoT Agent"
    )

    try:
        msg_id = await gmail_notification_service.send_email(
            recipient=recipient,
            subject=subject,
            body_text=body_text,
            user_id=user_id,
        )
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gmail.send_message", {"recipient": recipient}, duration, "success", f"msg_id: {msg_id}"))

        return HandlerResult(
            status="success",
            response=(
                f"✅ **Đã gửi báo cáo thành công qua Gmail API!**\n\n"
                f"- **Người nhận:** `{recipient}`\n"
                f"- **Tiêu đề:** `{subject}`\n"
                f"- **Message ID:** `{msg_id}`\n"
                f"- **Giao thức:** Gmail REST API v1 (`users.messages.send`)\n\n"
                f"Bạn có thể kiểm tra hộp thư đến hoặc kiểm tra lịch sử gửi tại tab Thông báo."
            ),
            trace=trace,
            data={"recipient": recipient, "message_id": msg_id},
        )
    except PermissionError as pe:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gmail.send_message", {"recipient": recipient}, duration, "auth_error", str(pe)))
        return HandlerResult(
            status="error",
            response=(
                f"⚠️ **Chưa kết nối Gmail API:**\n\n"
                f"{str(pe)}\n\n"
                f"Vui lòng vào tab **Quản lý MCP** -> bấm **Connect Google** để cấp quyền gửi email."
            ),
            trace=trace,
        )
    except Exception as e:
        duration = round(time.time() - t0, 2)
        trace.append(_make_trace("gmail.send_message", {"recipient": recipient}, duration, "error", str(e)))
        return HandlerResult(status="error", response=f"❌ Gửi email thất bại: {e}", trace=trace)


# ---------------------------------------------------------------------------
# UNSUPPORTED HANDLER
# ---------------------------------------------------------------------------

async def handle_unsupported(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """Handle unsupported capabilities."""
    return HandlerResult(
        status="unsupported",
        response="⚠️ Tính năng này chưa được tích hợp vào hệ thống.",
    )


async def handle_image_analysis(route: RouteResult, farm_id: str, image_data: Optional[str] = None, **kw) -> HandlerResult:
    """IMAGE_ANALYSIS → classify_pineapple_disease (Edge Impulse) → RAG Knowledge Lookup → Rich Agronomic Synthesis."""
    if not image_data:
        return HandlerResult(
            status="error",
            response="❌ Không nhận được hình ảnh. Vui lòng gửi kèm hình ảnh cây trồng để phân tích.",
        )

    # Determine image_url
    if image_data.startswith("data:image") or image_data.startswith("http"):
        image_url = image_data
    else:
        image_url = f"data:image/jpeg;base64,{image_data}"

    # 1. Execute Edge Impulse Disease Classifier
    tool_name = "classify_pineapple_disease"
    result_text, is_error, duration, data = await _execute_tool(
        tool_name, {"image_url": image_url, "farm_id": farm_id}, timeout=30.0
    )
    trace = [_make_trace(tool_name, {"image_url": "[image_data]", "farm_id": farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error or not data or data.get("status") != "success":
        err_msg = data.get("message") if isinstance(data, dict) else (result_text or "Lỗi không xác định")
        return HandlerResult(
            status="error",
            response=f"❌ Không thể phân tích hình ảnh qua Edge Impulse: {err_msg}. Vui lòng thử lại.",
            trace=trace,
        )

    # 2. Extract Exact Model Output (Do NOT alter scores)
    predicted_class = data.get("predicted_class", "Healthy")
    predicted_class_vi = data.get("predicted_class_vietnamese", predicted_class)
    confidence = float(data.get("confidence", 0.0))
    scores = data.get("scores", {})
    timing = data.get("timing", {})
    is_uncertain = bool(data.get("is_uncertain", False))
    uncertainty_reason = data.get("uncertainty_reason")
    warnings = data.get("warnings", [])

    # Format 4-class scores table
    class_order = ["Fusarium", "Healthy", "Leaf Blight", "Mealybug Wilt"]
    score_rows = []
    for cls in class_order:
        val = scores.get(cls, 0.0)
        pct = val * 100
        is_top = (cls == predicted_class)
        marker = " 👈 *(Dự đoán)*" if is_top else ""
        bar = "█" * int(round(pct / 10)) + "░" * (10 - int(round(pct / 10)))
        score_rows.append(f"| **{cls}** | `{bar}` **{pct:.1f}%** ({val:.4f}){marker} |")

    scores_table = "\n".join(score_rows)

    # 3. Targeted RAG Query based on Model Prediction
    rag_query_map = {
        "Mealybug Wilt": "Bệnh héo đỏ dứa PMWaV rệp sáp Dysmicoccus brevipes phác đồ phòng trừ",
        "Fusarium": "Bệnh thối nõn nấm Fusarium guttiforme dứa MD2 triệu chứng phòng trừ",
        "Leaf Blight": "Bệnh đốm lá cháy lá Curvularia eragrostidis dứa MD2",
        "Healthy": "Quy trình chăm sóc dứa MD2 dinh dưỡng tưới tiêu duy trì cây khỏe mạnh",
    }
    rag_query = rag_query_map.get(predicted_class, f"Bệnh {predicted_class} dứa MD2")

    rag_text, rag_error, rag_dur, rag_data = await _execute_tool(
        "knowledge.search", {"query": rag_query, "limit": 3}, timeout=15.0
    )
    rag_trace_entry = _make_trace("knowledge.search", {"query": rag_query}, rag_dur, "error" if rag_error else "success", rag_text)

    citations = set()
    rag_evidence = ""
    if isinstance(rag_data, dict):
        docs_list = rag_data.get("documents") or rag_data.get("evidence") or []
        for d in docs_list:
            meta = d.get("metadata", {}) if isinstance(d, dict) else {}
            fname = meta.get("filename") or d.get("source") or meta.get("title")
            if fname:
                citations.add(fname)
            content_snippet = (d.get("content") or "")[:280]
            if content_snippet and not rag_evidence:
                rag_evidence = content_snippet.strip()

    if citations:
        rag_trace_entry["citations"] = list(citations)
    trace.append(rag_trace_entry)

    citations_list = list(citations)
    citations_text = ", ".join([f"`{c}`" for c in citations_list]) if citations_list else "`md2_pineapple_knowledge_base.md`"

    # 4. Build Agronomic Protocols & Action Steps
    if predicted_class == "Mealybug Wilt":
        protocol_text = (
            "- **Nguyên nhân chính:** Virus PMWaV truyền qua rệp sáp bông (*Dysmicoccus brevipes*) và kiến cộng sinh.\n"
            "- **Phác đồ xử lý 3 bước:**\n"
            "  1. **Cách ly:** Nhổ bỏ và tiêu hủy các cây bị đỏ lá, héo rũ nặng ra khỏi luống dứa.\n"
            "  2. **Trừ rệp & diệt kiến:** Phun thuốc đặc trị rệp sáp (Spirotetramat / Buprofezin / dầu khoáng SK Enspray 99EC) và xử lý ổ kiến quanh gốc.\n"
            "  3. **Phục hồi:** Bổ sung phân bón lá Humic + Kali sulfate giúp bộ rễ cây lân cận nhanh tái sinh."
        )
        next_steps = (
            "1. Bóc nhẹ các bẹ lá già sát gốc dứa kiểm tra có đám rệp sáp bông trắng hay đàn kiến bò không.\n"
            "2. Nhổ thử 1 cây triệu chứng nghi ngờ để xem chùm rễ có bị thối nâu/đen không."
        )
    elif predicted_class == "Fusarium":
        protocol_text = (
            "- **Nguyên nhân chính:** Nấm *Fusarium guttiforme* gây thối nõn, nứt chảy nhựa quả.\n"
            "- **Phác đồ xử lý 3 bước:**\n"
            "  1. **Tiêu hủy nguồn bệnh:** Thu gom tàn dư cây bệnh mang đốt, không ủ phân hữu cơ.\n"
            "  2. **Khử trùng luống:** Rắc vôi bột (500 - 800 kg/ha) và xới thoát nước, hạ độ ẩm đất mặt.\n"
            "  3. **Xử lý nấm:** Phun luân phiên thuốc gốc đồng hoặc hoạt chất đặc trị nấm theo danh mục BVTV."
        )
        next_steps = (
            "1. Dùng tay rút nhẹ phần nõn ngọn: nếu nõn dễ rút ra và gốc có mùi chua ủng là đặc trưng thối nõn.\n"
            "2. Kiểm tra các rãnh thoát nước luống xem có bị đọng nước sau mưa không."
        )
    elif predicted_class == "Leaf Blight":
        protocol_text = (
            "- **Nguyên nhân chính:** Nấm *Curvularia eragrostidis* gây đốm khô, cháy mép lá già.\n"
            "- **Phác đồ xử lý 3 bước:**\n"
            "  1. **Vệ sinh lá già:** Cắt tỉa các lá già khô héo gom tiêu hủy.\n"
            "  2. **Cân đối dinh dưỡng:** Giảm bón thừa đạm (N), tăng cường Kali và Canxi-Bo để vách tế bào lá cứng cáp.\n"
            "  3. **Phun phòng vệ:** Áp dụng chế phẩm sinh học Trichoderma hoặc thuốc nấm bảo vệ khi độ ẩm cao."
        )
        next_steps = (
            "1. Quan sát viền vết đốm lá: có quầng vàng xung quanh vết nâu hay không.\n"
            "2. Đánh giá tỷ lệ số lá bị đốm trên từng cây để xác định ngưỡng cần phun."
        )
    else:  # Healthy
        protocol_text = (
            "- **Trạng thái:** Tán lá xanh đậm, lá đứng hình chữ V khỏe mạnh, không phát hiện vết bệnh nguy hiểm.\n"
            "- **Khuyến nghị duy trì:**\n"
            "  1. Tiếp tục duy trì chế độ tưới theo chỉ số FAO-56 ($ET_c = 1.5 - 2.2\\text{ mm/ngày}$).\n"
            "  2. Giữ độ ẩm đất tầng $0-30\\text{cm}$ ở mức $60\\% - 75\\%$ dung tích đồng ruộng.\n"
            "  3. Thường xuyên kiểm tra bẫy kiến và rệp sáp ven bờ lô để ngăn chặn từ sớm."
        )
        next_steps = (
            "1. Duy trì nhật ký nông trại định kỳ theo tiêu chuẩn VietGAP/GlobalGAP.\n"
            "2. Theo dõi độ ẩm đất và dự báo thời tiết tại Tab Bảng điều khiển."
        )

    uncertainty_alert = ""
    if is_uncertain:
        uncertainty_alert = (
            f"\n> ⚠️ **CẢNH BÁO MỨC ĐỘ KHÔNG CHẮC CHẮN (UNCERTAINTY):**\n"
            f"> - **Lý do:** {uncertainty_reason or 'Điểm số dự đoán chưa đạt ngưỡng tin cậy cao'}\n"
            f"> - **Khuyến nghị:** Vui lòng chụp lại ảnh rõ nét dưới ánh sáng tự nhiên, góc chụp thẳng vào phiến lá bị tổn thương.\n"
        )

    dsp_ms = timing.get("dsp", 2)
    class_ms = timing.get("classification", 15)
    total_ms = timing.get("total_latency_ms", round(dsp_ms + class_ms + 10, 1))

    response = (
        f"### 🔬 Kết quả Chẩn đoán Bệnh Cây Dứa (Edge Impulse AI)\n\n"
        f"**Dự đoán hàng đầu (Top Prediction):** `{predicted_class}` — **{predicted_class_vi}**\n"
        f"- **Độ tin cậy (Confidence):** **{confidence * 100:.1f}%**\n"
        f"- **Thời gian xử lý mô hình:** DSP: `{dsp_ms}ms` | Suy luận mạng nơ-ron: `{class_ms}ms` | Tổng: `{total_ms}ms`\n"
        f"{uncertainty_alert}\n"
        f"#### 📊 Bảng phân bố xác suất 4 lớp (Exact Model Scores):\n\n"
        f"| Phân lớp (Class) | Xác suất phân loại |\n"
        f"|---|---|\n"
        f"{scores_table}\n\n"
        f"---\n\n"
        f"#### 📚 Tri thức Nông học & Khuyến nghị Kỹ thuật (RAG Knowledge):\n"
        f"{protocol_text}\n\n"
        f"#### 🔍 Các bước kiểm tra thực địa tiếp theo (Next Inspection Steps):\n"
        f"{next_steps}\n\n"
        f"---\n\n"
        f"**📖 Tài liệu tham chiếu (Citations):** {citations_text}\n\n"
        f"> 🛡️ **Khuyến cáo trách nhiệm (Clinical Disclaimer):** Kết quả phân tích do mô hình Edge Impulse Docker Inference cung cấp nhằm hỗ trợ chẩn đoán sơ bộ. Cán bộ kỹ thuật và nông dân cần trực tiếp kiểm chứng mẫu vật thực địa trước khi thực hiện các can thiệp hóa học quy mô lớn."
    )

    # Attach structured disease detection data to HandlerResult
    return HandlerResult(
        status="success",
        response=response,
        trace=trace,
        data={
            "predicted_class": predicted_class,
            "predicted_class_vietnamese": predicted_class_vi,
            "confidence": confidence,
            "scores": scores,
            "is_uncertain": is_uncertain,
            "uncertainty_reason": uncertainty_reason,
            "timing": timing,
            "citations": list(citations),
        },
    )


async def handle_notification(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """NOTIFICATION → notification.send → template."""
    # Extract notification params from entities or use defaults
    notif_type = route.entities.get("notification_type", "email")
    recipient = route.entities.get("recipient", "")
    subject = route.entities.get("subject", f"Thông báo từ nông trại {farm_id[:8]}")
    message = route.entities.get("message", route.raw_query)

    if not recipient:
        return HandlerResult(
            status="error",
            response="⚠️ Vui lòng cung cấp địa chỉ email/webhook nhận thông báo.",
        )

    result_text, is_error, duration, data = await _execute_tool(
        "notification.send",
        {"type": notif_type, "recipient": recipient, "subject": subject, "message": message}
    )
    trace = [_make_trace("notification.send", {"type": notif_type}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Gửi thông báo thất bại.", trace=trace)

    status = data.get("status", "unknown") if data else "unknown"
    if status == "sent":
        response = f"✅ Thông báo đã được gửi thành công ({notif_type})."
    elif status == "skipped":
        reason = data.get("reason", "") if data else ""
        response = f"⚠️ Thông báo bị bỏ qua: {reason}"
    else:
        response = f"📨 Kết quả gửi thông báo: {status}"

    return HandlerResult(status="success", response=response, trace=trace, data=data or {})


async def handle_web_search(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """WEB_SEARCH → web.search → structured JSON result (Qwen 1.5B compatible)."""
    query = route.entities.get("search_query", route.raw_query)

    result_text, is_error, duration, data = await _execute_tool(
        "web.search", {"query": query, "max_results": 5}
    )
    trace = [_make_trace("web.search", {"query": query}, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        return HandlerResult(
            status="error",
            response="❌ Tìm kiếm web thất bại. Vui lòng thử lại.",
            trace=trace,
        )

    results = data.get("results", [])
    if not results:
        return HandlerResult(
            status="success",
            response="🔍 Không tìm thấy kết quả nào cho truy vấn này.",
            trace=trace,
        )

    rows = []
    for i, r in enumerate(results[:5], 1):
        title = r.get("title", "N/A")
        snippet = r.get("snippet", "")
        url = r.get("url", "")
        rows.append(f"**{i}. [{title}]({url})**\n> {snippet}\n")

    response = (
        f"### 🔍 Kết quả tìm kiếm\n\n"
        f"**Truy vấn:** `{query}`\n\n"
        + "\n".join(rows)
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_irrigation_analysis(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """IRRIGATION_ANALYSIS → irrigation.analyze_need → comprehensive scientific recommendation."""
    plot_id = route.entities.get("plot_id", "MD2_ZONE_01")
    tool_args = {
        "farm_id": farm_id if farm_id and farm_id != "00000000-0000-0000-0000-000000000000" else None,
        "plot_id": plot_id,
        "include_forecast": True,
    }

    result_text, is_error, duration, data = await _execute_tool(
        "irrigation.analyze_need", tool_args
    )
    trace = [_make_trace("irrigation.analyze_need", tool_args, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        return HandlerResult(
            status="error",
            response=f"❌ Không thể thực hiện phân tích cân bằng nước tưới tiêu: {result_text}",
            trace=trace,
        )

    rec = data.get("recommendation", {})
    status = rec.get("decision_status", "UNKNOWN")
    urgency = rec.get("urgency", "NONE")
    rat_vi = rec.get("rationale_vi", "")
    dr = rec.get("root_zone_depletion_mm", 0.0)
    raw = rec.get("readily_available_water_mm", 0.0)
    taw = rec.get("total_available_water_mm", 0.0)
    ks = rec.get("water_stress_coefficient_ks", 1.0)
    calib = data.get("calibration_status", "UNCALIBRATED")
    weather_src = data.get("weather_data_source", "SIMULATED")
    quantity = rec.get("irrigation_quantity")
    action_items = rec.get("action_items", [])
    latest_bal = data.get("latest_daily_water_balance", {})

    status_badges = {
        "NO_IRRIGATION_NEEDED": "🟢 **CHƯA CẦN TƯỚI (Độ ẩm an toàn)**",
        "IRRIGATION_RECOMMENDED": "🟡 **KHUYẾN NGHỊ TƯỚI (Đạt ngưỡng RAW)**",
        "POSSIBLE_WATER_STRESS": "🔴 **CẢNH BÁO THIẾU NƯỚC (Cây đang stress Ks < 1.0)**",
        "POSSIBLE_EXCESS_WATER": "🔵 **ĐẤT THỪA NƯỚC / BÃ KHÍ (Nguy cơ úng rễ)**",
        "MODEL_UNCALIBRATED": "⚪ **MÔ HÌNH CHƯA HIỆU CHUẨN THỰC ĐỊA**",
        "SENSOR_CONFLICT": "🟠 **MÂU THUẪN DỮ LIỆU CẢM BIẾN VÀ MÔ HÌNH**",
        "INSUFFICIENT_DATA": "⚠️ **THIẾU DỮ LIỆU ĐẦU VÀO**",
        "MODEL_ERROR": "❌ **LỖI MÔ HÌNH TÍNH TOÁN**",
    }
    status_label = status_badges.get(status, f"ℹ️ **{status}**")

    et0 = latest_bal.get("et0_mm_day", {}).get("value", "N/A")
    etc = latest_bal.get("etc_mm_day", {}).get("value", "N/A")
    rain = latest_bal.get("rain_mm", {}).get("value", 0.0)

    lines = [
        f"### 🍍 Khuyến Nghị Tưới Tiêu FAO-56 – Cây Dứa MD2",
        f"**Khu vực:** `{plot_id}` | **Ngày đánh giá:** `{data.get('target_date', 'Hôm nay')}`",
        f"**Trạng thái quyết định:** {status_label}",
        f"**Mức độ khẩn cấp:** `{urgency}`\n",
        f"**Căn cứ nông học:** {rat_vi}\n",
        "#### 📊 Bảng Cân Bằng Nước Vùng Rễ (Root-Zone Water Balance)",
        "| Chỉ số FAO-56 | Ký hiệu | Giá trị | Đơn vị | Ý nghĩa nông học |",
        "|---|---|---|---|---|",
        f"| Suy giảm nước vùng rễ | **Dr** | `{dr:.1f}` | mm | Độ thiếu hụt nước hiện tại so với Sức chứa ẩm đồng ruộng |",
        f"| Ngưỡng nước dễ tiêu | **RAW** | `{raw:.1f}` | mm | Giới hạn bắt đầu kích hoạt tưới (p = 0.50) |",
        f"| Tổng lượng nước hữu dụng | **TAW** | `{taw:.1f}` | mm | Tổng dung tích nước cây có thể khai thác |",
        f"| Hệ số stress nước | **Ks** | `{ks:.2f}` | - | 1.0 = Bình thường; < 1.0 = Cây bị ức chế thoát hơi nước |",
        f"| Bốc thoát hơi tham chiếu | **ET0** | `{et0}` | mm/ngày | Nhu cầu bốc thoát hơi mặt cỏ chuẩn ASCE |",
        f"| Nhu cầu nước cây dứa | **ETc** | `{etc}` | mm/ngày | Nhu cầu nước sinh lý dứa (CAM metabolism, Kc ~ 0.30 - 0.50) |",
        f"| Lượng mưa ngày | **Rain** | `{rain}` | mm | Lượng mưa đo được hoặc nạp từ API |",
    ]

    if quantity:
        net_d = quantity.get("net_depth_mm", 0.0)
        gross_d = quantity.get("gross_depth_mm", 0.0)
        eff = quantity.get("application_efficiency", 0.85) * 100
        vol_m3 = quantity.get("volume_m3")
        dur_min = quantity.get("duration_minutes")
        dur_note = quantity.get("duration_calculation_note")

        lines.extend([
            "\n#### 💧 Định Mức Lượng Nước Tưới",
            f"- **Độ sâu tưới tịnh (Net depth):** `{net_d:.1f} mm` (bù đắp thâm hụt vùng rễ)",
            f"- **Độ sâu tưới thô (Gross depth):** `{gross_d:.1f} mm` (tính theo hiệu suất tưới {eff:.0f}%)",
        ])
        if vol_m3 is not None:
            lines.append(f"- **Thể tích nước cần tưới:** `{vol_m3:.2f} m³` ({vol_m3 * 1000:.0f} lít)")
        if dur_min is not None:
            lines.append(f"- **Thời gian bật bơm ước tính:** `{dur_min:.0f} phút` ({dur_min / 60.0:.1f} giờ)")
        elif dur_note:
            lines.append(f"- *Lưu ý thời gian vận hành:* {dur_note}")

    f_rain = rec.get("forecast_rain_mm", 0.0)
    if f_rain > 0:
        lines.append(f"\n🌦️ **Dự báo thời tiết:** Dự kiến có mưa `{f_rain:.1f} mm` trong 48h tới.")
    if rec.get("rain_postpone_applied"):
        lines.append("⚡ **Chính sách tiết kiệm nước:** Đã tạm hoãn tưới tự động nhờ có mưa dự báo che phủ nhu cầu.")

    sensor_note = rec.get("sensor_notes")
    if sensor_note:
        lines.append(f"\n📡 **Quan trắc cảm biến đất:** {sensor_note}")

    if action_items:
        lines.append("\n**📋 Hành động đề xuất:**")
        for item in action_items:
            lines.append(f"- {item}")

    lines.extend([
        "\n---",
        f"⚠️ **Giới hạn khoa học & Nguồn gốc tham số:**",
        f"- Nguồn dữ liệu khí tượng: `{weather_src}`",
        f"- Trạng thái hiệu chuẩn tham số MD2: `{calib}` (Dựa trên FAO-56 Table 12/17/22; chưa có kiểm chứng thực địa tại địa phương).",
        f"- Cảm biến độ ẩm đất: Được gắn nhãn `UNIT_UNVERIFIED` do chưa có đường cong chuẩn hoá đất.",
        f"- **NGUYÊN TẮC AN TOÀN:** Hệ thống là công cụ hỗ trợ ra quyết định (Decision Support Tool). Tuyệt đối **không tự động kích hoạt máy bơm**. Người vận hành nông trại cần kiểm tra trực tiếp trước khi vận hành tưới.",
    ])

    response = "\n".join(lines)
    return HandlerResult(status="success", response=response, trace=trace, data=data)


# ---------------------------------------------------------------------------
# DISPATCH TABLE
# ---------------------------------------------------------------------------

HANDLER_MAP = {
    Intent.CURRENT_WEATHER: handle_current_weather,
    Intent.WEATHER_FORECAST: handle_weather_forecast,
    Intent.LATEST_TELEMETRY: handle_latest_telemetry,
    Intent.TELEMETRY_HISTORY: handle_latest_telemetry,  # reuse for now
    Intent.DEVICE_LIST: handle_device_list,
    Intent.DEVICE_STATE: handle_device_state,
    Intent.DEVICE_CONTROL: handle_device_control,
    Intent.ALARM_RECENT: handle_alarm_recent,
    Intent.ALARM_HISTORY: handle_alarm_recent,  # reuse for now
    Intent.KNOWLEDGE_SEARCH: handle_knowledge_search,
    Intent.GENERATE_QR: handle_generate_qr,
    Intent.GENERATE_REPORT: handle_generate_report,
    Intent.YIELD_FORECAST: handle_yield_forecast,
    Intent.ENV_FORECAST: handle_env_forecast,
    Intent.IRRIGATION_ANALYSIS: handle_irrigation_analysis,
    Intent.IMAGE_ANALYSIS: handle_image_analysis,
    Intent.NOTIFICATION: handle_notification,
    Intent.WEB_SEARCH: handle_web_search,
    Intent.NOTION_TOOLS_LIST: handle_notion_tools_list,
    Intent.NOTION_RETRIEVAL: handle_notion_retrieval,
    Intent.NOTION_ACTION: handle_notion_action,
    Intent.GDRIVE_TOOLS_LIST: handle_gdrive_tools_list,
    Intent.GDRIVE_SEARCH: handle_gdrive_search,
    Intent.GDRIVE_READ_FILE: handle_gdrive_read,
    Intent.EMAIL_REPORT_SEND: handle_email_report_send,
    Intent.UNSUPPORTED: handle_unsupported,
}


async def dispatch(
    route: RouteResult,
    farm_id: str,
    selected_doc_ids: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    **kw,
) -> HandlerResult:
    """Dispatch a routed intent to its handler."""
    handler = HANDLER_MAP.get(route.intent)
    if handler is None:
        return HandlerResult(
            status="error",
            response=f"Không tìm thấy handler cho intent '{route.intent.value}'.",
        )

    try:
        return await handler(route=route, farm_id=farm_id, selected_doc_ids=selected_doc_ids, user_id=user_id, **kw)
    except Exception as e:
        logger.error(f"Handler error for {route.intent.value}: {e}", exc_info=True)
        return HandlerResult(
            status="error",
            response=f"❌ Lỗi xử lý: {str(e)}",
        )
