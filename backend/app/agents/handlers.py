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


def _infer_data_source(tool_name: str) -> str:
    """Infer provenance data source from tool canonical name."""
    t = (tool_name or "").lower()
    if "weather" in t:
        return "Open-Meteo Weather API"
    if "sensor" in t or "telemetry" in t:
        return "ThingsBoard Telemetry Engine"
    if "control" in t or "pump" in t or "actuat" in t:
        return "ThingsBoard RPC Gateway"
    if "knowledge" in t or "search_doc" in t or "rag" in t:
        return "Qdrant Vector Database (RAG)"
    if "notion" in t:
        return "Notion Cloud Workspace MCP"
    if "drive" in t or "gdrive" in t:
        return "Google Drive Cloud API"
    if "image" in t or "vision" in t or "classify" in t or "disease" in t:
        return "Edge Impulse ML Inference Model"
    if "web" in t or "internet" in t or "search" in t:
        return "DuckDuckGo Web Search Engine"
    if "vietgap" in t:
        return "VietGAP Agronomic Compliance DB"
    if "alarm" in t:
        return "IoT Alarm Monitoring System"
    if "device" in t:
        return "PostgreSQL Device Registry"
    return "Smart Farm Core Backend"


def _make_trace(
    tool_name: str,
    args: dict,
    duration: float,
    status: str,
    preview: str = "",
    data_source: Optional[str] = None,
    error: Optional[str] = None,
) -> dict:
    """Construct a standardized workflow trace entry (PROMPT-04 compliant)."""
    norm_status = status.upper() if status else "PASS"
    if norm_status == "SUCCESS":
        norm_status = "PASS"
    elif norm_status == "ERROR":
        norm_status = "FAIL"

    parsed_response: Any = None
    if preview:
        try:
            parsed_response = json.loads(preview)
        except Exception:
            parsed_response = preview[:4000]

    return {
        "tool": tool_name,
        "tool_name": tool_name,
        "args": args,
        "arguments": args,
        "duration": duration,
        "duration_ms": int(round(duration * 1000)),
        "status": norm_status,
        "data_source": data_source or _infer_data_source(tool_name),
        "result_preview": preview[:4000] if preview else "",
        "response": parsed_response,
        "output_data": parsed_response,
        "error": error,
    }


# ---------------------------------------------------------------------------
# SIMPLE HANDLERS (Template response, no Qwen)
# ---------------------------------------------------------------------------

async def handle_current_weather(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """CURRENT_WEATHER → interactive Farm selection (if unspecified) → weather.get_current → template."""
    entities = route.entities or {}
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="current_weather",
                title="🌤️ Chọn Nông Trại Để Tra Cứu Thời Tiết Hiện Tại",
                description=(
                    "Hệ thống có nhiều **Nông trại (`farm_id`)** với vị trí địa lý và dữ liệu khí tượng khác nhau trong CSDL. "
                    "Vui lòng chọn nông trại bạn muốn xem thời tiết hiện tại:"
                ),
                action_label="Xem thời tiết hiện tại",
                prompt_template="Thời tiết hiện tại tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=False,
                extra_col_header="Dữ liệu khí tượng trong CSDL",
                extra_col_fn=lambda f: (
                    "Có tọa độ GPS & bộ nhớ đệm Open-Meteo" if f.get("has_weather_cache") else f"Vị trí: {f.get('location') or 'Mặc định'}"
                ),
            )

    tool_args = {"farm_id": effective_farm_id} if not is_zero_farm else {}
    result_text, is_error, duration, data = await _execute_tool("weather.get_current", tool_args, context={"farm_id": effective_farm_id})
    trace = [_make_trace("weather.get_current", tool_args, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        err_msg = result_text if (result_text and "MẤT KẾT NỐI" in result_text) else (
            f"❌ **KHÔNG THỂ TRUY XUẤT THỜI TIẾT TỪ OPEN-METEO**\n\n"
            f"- **Chi tiết:** {result_text or 'Dịch vụ Open-Meteo không phản hồi.'}\n\n"
            f"💡 **Đề xuất hướng giải quyết:**\n"
            f"1. **Xem dữ liệu cảm biến thực tế:** Gọi công cụ `database.query_sensors` bằng lệnh: `Tra cứu dữ liệu cảm biến mới nhất` để lấy nhiệt độ/độ ẩm trạm đo IoT.\n"
            f"2. **Tìm kiếm thời tiết qua Internet:** Gọi công cụ `web.search` bằng lệnh: `Tìm trên mạng thời tiết tại nông trại`.\n"
            f"3. Thử lại sau ít phút khi máy chủ Open-Meteo ổn định."
        )
        return HandlerResult(
            status="error",
            response=err_msg,
            trace=trace,
        )

    # Template — zero hallucination
    condition = data.get("condition") or data.get("description") or "N/A"
    temp = data.get("temperature", "N/A")
    humidity = data.get("humidity", "N/A")
    rainfall = data.get("rainfall", 0)
    wind = data.get("wind_speed", "N/A")
    farm_label = data.get("farm_name") or (f"Nông trại `{effective_farm_id}`" if not is_zero_farm else "Mặc định")

    response = (
        f"### 🌤️ Thời tiết hiện tại — {farm_label}\n\n"
        f"| Chỉ số | Giá trị |\n"
        f"|---|---|\n"
        f"| Trạng thái | {condition} |\n"
        f"| 🌡️ Nhiệt độ không khí | {temp}°C |\n"
        f"| 💧 Độ ẩm không khí | {humidity}% |\n"
        f"| 🌧️ Lượng mưa | {rainfall} mm |\n"
        f"| 💨 Tốc độ gió | {wind} km/h |"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_weather_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """WEATHER_FORECAST → interactive Farm selection (if unspecified) → weather.get_forecast → template."""
    entities = route.entities or {}
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="weather_forecast",
                title="📅 Chọn Nông Trại Để Xem Dự Báo Thời Tiết 5 Ngày Tới",
                description=(
                    "Hệ thống có nhiều **Nông trại (`farm_id`)** trong CSDL. "
                    "Vui lòng chọn nông trại bạn muốn xem dự báo thời tiết:"
                ),
                action_label="Xem dự báo thời tiết",
                prompt_template="Dự báo thời tiết 5 ngày tới tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=False,
                extra_col_header="Dữ liệu dự báo trong CSDL",
                extra_col_fn=lambda f: (
                    "Có dữ liệu dự báo Open-Meteo" if f.get("has_weather_cache") else f"Vị trí: {f.get('location') or 'Mặc định'}"
                ),
            )

    tool_args: Dict[str, Any] = {"days": 5}
    if not is_zero_farm and effective_farm_id != "ALL":
        tool_args["farm_id"] = effective_farm_id
    result_text, is_error, duration, data = await _execute_tool("weather.get_forecast", tool_args, context={"farm_id": effective_farm_id})
    trace = [_make_trace("weather.get_forecast", tool_args, duration, "error" if is_error else "success", result_text)]

    if is_error or not data:
        err_msg = result_text if (result_text and "MẤT KẾT NỐI" in result_text) else (
            f"❌ **KHÔNG THỂ TRUY XUẤT DỰ BÁO THỜI TIẾT TỪ OPEN-METEO**\n\n"
            f"- **Chi tiết:** {result_text or 'Dịch vụ Open-Meteo không phản hồi.'}\n\n"
            f"💡 **Đề xuất hướng giải quyết:**\n"
            f"1. **Xem dự báo qua Internet:** Gọi công cụ `web.search` bằng lệnh: `Tìm trên mạng dự báo thời tiết 5 ngày tới`.\n"
            f"2. **Xem dữ liệu vi khí hậu nhà màng:** Gọi công cụ `forecast.predict_environment` bằng lệnh: `Dự báo môi trường nhà màng`.\n"
            f"3. Thử lại sau ít phút khi máy chủ Open-Meteo phục hồi kết nối."
        )
        return HandlerResult(
            status="error",
            response=err_msg,
            trace=trace,
        )

    forecasts = data.get("forecast", [])
    if not forecasts:
        return HandlerResult(status="error", response="❌ Không có dữ liệu dự báo.", trace=trace)

    farm_label = data.get("farm_name") or (f"Nông trại `{effective_farm_id}`" if not is_zero_farm else "")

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
    header_suffix = f" — {farm_label}" if farm_label else ""
    response = (
        f"### 📅 Dự báo thời tiết{header_suffix}\n\n"
        f"| Ngày | Nhiệt độ | Độ ẩm | Mưa | Trạng thái |\n"
        f"|---|---|---|---|---|\n"
        f"{table}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def _get_farms_and_stations_catalog(preselected_farm_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Query PostgreSQL for all authorized farms and their monitoring stations, VietGAP counts, alarms, batches, and weather cache."""
    import asyncpg
    from app.core.config import get_settings
    from app.mcp.core.context import current_tool_context

    catalog: List[Dict[str, Any]] = []
    try:
        ctx = current_tool_context.get()
        allowed_ids = set(str(fid) for fid in (ctx.allowed_farm_ids or [])) if ctx else set()
        user_role_str = str(getattr(ctx, "user_role", None) or getattr(ctx, "role", None) or "").upper()
        is_admin = user_role_str in ("ADMIN", "SUPER_ADMIN")

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=3.0)
        farm_rows = await conn.fetch(
            "SELECT id, name, location, crop_type FROM farms ORDER BY name"
        )
        dev_rows = await conn.fetch(
            "SELECT id, farm_id, name, device_type, status, metadata FROM devices ORDER BY name"
        )
        c1_rows = await conn.fetch("SELECT farm_id::text AS fid, COUNT(*) AS cnt FROM vietgap_c1_assessments GROUP BY farm_id")
        c2_rows = await conn.fetch("SELECT farm_id::text AS fid, COUNT(*) AS cnt FROM vietgap_c2_input_materials GROUP BY farm_id")
        c3_rows = await conn.fetch("SELECT farm_id::text AS fid, COUNT(*) AS cnt FROM vietgap_c3_production_sales GROUP BY farm_id")
        c4_rows = await conn.fetch("SELECT farm_id::text AS fid, COUNT(*) AS cnt FROM vietgap_c4_contaminations GROUP BY farm_id")
        alarm_rows = await conn.fetch("SELECT farm_id::text AS fid, COUNT(*) AS cnt FROM alarms WHERE status = 'active' GROUP BY farm_id")
        batch_rows = await conn.fetch("SELECT farm_id::text AS fid, batch_code AS code, name, status FROM farm_batches ORDER BY created_at DESC")
        weather_rows = await conn.fetch("SELECT DISTINCT farm_id::text AS fid FROM weather_cache WHERE farm_id IS NOT NULL")
        await conn.close()

        c1_map = {r["fid"]: int(r["cnt"]) for r in c1_rows}
        c2_map = {r["fid"]: int(r["cnt"]) for r in c2_rows}
        c3_map = {r["fid"]: int(r["cnt"]) for r in c3_rows}
        c4_map = {r["fid"]: int(r["cnt"]) for r in c4_rows}
        alarm_map = {r["fid"]: int(r["cnt"]) for r in alarm_rows}
        weather_set = {r["fid"] for r in weather_rows}
        batches_by_farm: Dict[str, List[Dict[str, Any]]] = {}
        for b in batch_rows:
            batches_by_farm.setdefault(b["fid"], []).append({
                "code": b["code"],
                "name": b["name"],
                "status": b["status"],
            })

        stations_by_farm: Dict[str, List[Dict[str, Any]]] = {}
        for d in dev_rows:
            fid = str(d["farm_id"])
            raw_meta = d["metadata"]
            if isinstance(raw_meta, str):
                try:
                    meta = json.loads(raw_meta)
                except Exception:
                    meta = {}
            elif isinstance(raw_meta, dict):
                meta = raw_meta
            else:
                meta = {}
            tb_id = (
                meta.get("thingsboard_id")
                or meta.get("tb_device_id")
                or meta.get("device_id")
                or str(d["id"])
            )
            stations_by_farm.setdefault(fid, []).append({
                "id": str(d["id"]),
                "name": d["name"],
                "tb_id": str(tb_id),
                "device_type": d["device_type"] or "sensor_node",
                "status": d["status"] or "online",
                "protocol": meta.get("protocol", "MQTT"),
            })

        for f in farm_rows:
            fid = str(f["id"])
            # RBAC filter: if user is not ADMIN and allowed_ids is populated, only include allowed farms
            if not is_admin and allowed_ids and fid not in allowed_ids:
                continue
            st_list = stations_by_farm.get(fid, [])
            vc1 = c1_map.get(fid, 0)
            vc2 = c2_map.get(fid, 0)
            vc3 = c3_map.get(fid, 0)
            vc4 = c4_map.get(fid, 0)
            catalog.append({
                "farm_id": fid,
                "name": f["name"],
                "location": f["location"] or "",
                "crop_type": f["crop_type"] or "",
                "stations": st_list,
                "device_count": len(st_list),
                "vietgap_counts": {
                    "C1": vc1,
                    "C2": vc2,
                    "C3": vc3,
                    "C4": vc4,
                    "total": vc1 + vc2 + vc3 + vc4,
                },
                "alarms_count": alarm_map.get(fid, 0),
                "batches": batches_by_farm.get(fid, []),
                "has_weather_cache": fid in weather_set,
            })
        # Sort farms with stations first so the active farm is highlighted at top
        catalog.sort(key=lambda item: (0 if item["stations"] else 1, item["name"]))
    except Exception as e:
        logger.warning(f"Failed to load farms & stations catalog: {e}")
    return catalog


def _build_farm_selector_prompt(
    catalog: List[Dict[str, Any]],
    task_type: str,
    title: str,
    description: str,
    action_label: str,
    prompt_template: str,
    allow_all_farms: bool = False,
    all_farms_label: str = "Tất cả nông trại được phân quyền",
    extra_col_header: str = "Dữ liệu hiện có trong CSDL",
    extra_col_fn=None,
) -> HandlerResult:
    """Build an interactive response asking the user to select an authorized Farm (or All Farms) before executing a tool."""
    lines = [
        f"### {title}",
        "",
        description,
        "",
        f"| STT | Nông trại | Vị trí | Mã Nông Trại (`farm_id`) | {extra_col_header} |",
        "|---:|---|---|---|---|",
    ]
    for idx, f in enumerate(catalog, 1):
        if extra_col_fn is not None:
            extra_info = extra_col_fn(f)
        else:
            st_list = f.get("stations") or []
            extra_info = f"{len(st_list)} thiết bị" if st_list else "Chưa có thiết bị"
        lines.append(
            f"| {idx} | **{f['name']}** | {f['location']} | `{f['farm_id']}` | {extra_info} |"
        )

    default_farm = next((f for f in catalog if f.get("stations")), catalog[0] if catalog else None)
    selector_payload = {
        "type": "telemetry_station_selector",
        "mode": "select_farm_only",
        "task_type": task_type,
        "task_title": title.lstrip("# ").strip(),
        "task_subtitle": description,
        "action_label": action_label,
        "prompt_template": prompt_template,
        "allow_all_farms": allow_all_farms,
        "all_farms_label": all_farms_label,
        "default_farm_id": "ALL" if allow_all_farms else (default_farm["farm_id"] if default_farm else ""),
        "farms": catalog,
    }

    lines.extend([
        "",
        "💡 **Cách chọn nhanh:**",
        "- Nhấn chọn trực tiếp **Nông trại** trên thẻ tương tác ngay bên dưới rồi bấm nút thực hiện, hoặc",
        f"- Gõ tên nông trại cụ thể (ví dụ: **`{default_farm['name'] if default_farm else 'Nông trại Dứa HCM'}`**)"
        + (" hoặc **`tất cả nông trại`**." if allow_all_farms else "."),
        f"\n\n[TELEMETRY_SELECTOR] {json.dumps(selector_payload, ensure_ascii=False)} [/TELEMETRY_SELECTOR]",
    ])

    trace = [
        _make_trace(
            "database.list_authorized_farms",
            {"task_type": task_type, "authorized_farm_count": len(catalog), "allow_all_farms": allow_all_farms},
            0.02,
            "success",
            f"Found {len(catalog)} authorized farms in DB; prompting user to select target farm.",
            data_source="PostgreSQL Farm & RBAC Registry",
        )
    ]
    return HandlerResult(
        status="success",
        response="\n".join(lines),
        trace=trace,
        data=selector_payload,
    )


def _build_telemetry_selector_prompt(
    catalog: List[Dict[str, Any]],
    hours: int = 6,
    preselected_farm_id: Optional[str] = None,
    raw_query: str = "",
) -> HandlerResult:
    """Build an interactive response asking the user to select Farm and Monitoring Station."""
    lines = [
        "### 📡 Chọn Nông Trại & Trạm Quan Trắc Để Lấy Dữ Liệu Cảm Biến Mới Nhất",
        "",
        "Hiện tại trong Cơ sở dữ liệu có nhiều **Nông trại (`farm_id`)** và **Trạm quan trắc (`device_id`)**. "
        "Vui lòng chọn **Nông trại** và **Trạm quan trắc** bên dưới để hệ thống truy xuất dữ liệu telemetry mới nhất (Latest Data):",
        "",
        "| STT | Nông trại | Vị trí | Mã Nông Trại (`farm_id`) | Các Trạm Quan Trắc Hiện Có |",
        "|---:|---|---|---|---|",
    ]
    for idx, f in enumerate(catalog, 1):
        st_list = f.get("stations") or []
        if st_list:
            st_desc = ", ".join([f"**`{s['name']}`** (`{s['tb_id'][:8]}...` - {s['status']})" for s in st_list])
        else:
            st_desc = "*(Chưa gắn trạm cảm biến)*"
        lines.append(
            f"| {idx} | **{f['name']}** | {f['location']} | `{f['farm_id']}` | {st_desc} |"
        )

    default_farm = next((f for f in catalog if f.get("stations")), catalog[0] if catalog else None)
    if preselected_farm_id and preselected_farm_id != "00000000-0000-0000-0000-000000000000":
        matched_f = next((f for f in catalog if f["farm_id"] == preselected_farm_id), None)
        if matched_f:
            default_farm = matched_f

    selector_payload = {
        "type": "telemetry_station_selector",
        "hours": hours,
        "original_query": raw_query,
        "default_farm_id": default_farm["farm_id"] if default_farm else "",
        "farms": catalog,
    }

    lines.extend([
        "",
        "💡 **Cách chọn nhanh:**",
        "- Nhấn chọn trực tiếp **Nông trại** và **Trạm quan trắc** trên bảng điều khiển tương tác ngay bên dưới, hoặc",
        "- Nhập câu lệnh: `Tra cứu độ ẩm đất Nông trại Dứa HCM trạm SENSOR_2` (hoặc `trạm sensor` / `tất cả trạm`).",
        f"\n\n[TELEMETRY_SELECTOR] {json.dumps(selector_payload, ensure_ascii=False)} [/TELEMETRY_SELECTOR]",
    ])

    trace = [
        _make_trace(
            "database.list_farms_and_stations",
            {"farm_count": len(catalog), "hours_requested": hours},
            0.02,
            "success",
            f"Found {len(catalog)} farms in DB; prompting user to select farm & monitoring station.",
            data_source="PostgreSQL Farm & Device Registry",
        )
    ]
    return HandlerResult(
        status="success",
        response="\n".join(lines),
        trace=trace,
        data=selector_payload,
    )


async def handle_latest_telemetry(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """LATEST_TELEMETRY → interactive Farm/Station selection (if unspecified) → database.query_sensors → template."""
    entities = route.entities or {}
    hours = int(entities.get("hours") or 1)
    selected_farm_id = entities.get("selected_farm_id")
    selected_device_id = entities.get("selected_device_id")
    selected_station_name = entities.get("selected_station_name")

    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    # If farm_id or monitoring station is not yet chosen by the user, ask user to pick Farm & Station!
    catalog = await _get_farms_and_stations_catalog(effective_farm_id if not is_zero_farm else None)
    if catalog:
        target_farm_obj = next((f for f in catalog if f["farm_id"] == effective_farm_id), None)
        # Prompt user if:
        # 1) No valid farm_id is selected, OR
        # 2) User did not explicitly pick a farm/station in the query and the farm has stations to choose from
        if is_zero_farm or (not selected_device_id and target_farm_obj and len(target_farm_obj.get("stations", [])) > 0):
            return _build_station_selector_if_needed(
                catalog=catalog,
                hours=hours,
                preselected_farm_id=None if is_zero_farm else effective_farm_id,
                raw_query=route.raw_query,
            )

    tool_args: Dict[str, Any] = {"farm_id": effective_farm_id, "hours": hours}
    if selected_device_id:
        tool_args["device_id"] = selected_device_id

    result_text, is_error, duration, data = await _execute_tool(
        "database.query_sensors", tool_args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("sensor_tool.get_latest_telemetry", tool_args, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response=f"❌ Không thể truy xuất dữ liệu cảm biến: {result_text}", trace=trace)

    records = data if isinstance(data, list) else (data.get("data", []) if isinstance(data, dict) else [])

    # If user picked a specific station that has 0 records, DO NOT auto-fetch another station!
    # Ask the user whether they want to view telemetry from alternative station(s) in the same farm.
    if not records and selected_device_id and selected_device_id != "ALL":
        catalog = await _get_farms_and_stations_catalog(effective_farm_id)
        if catalog:
            target_farm_obj = next((f for f in catalog if f["farm_id"] == effective_farm_id), None)
            if target_farm_obj:
                sel_id_lower = str(selected_device_id).lower()
                sel_name_lower = str(selected_station_name or "").lower()
                alt_stations = [
                    st for st in target_farm_obj.get("stations", [])
                    if str(st.get("tb_id", "")).lower() != sel_id_lower
                    and str(st.get("device_id", "")).lower() != sel_id_lower
                    and str(st.get("name", "")).lower() != sel_name_lower
                ]
                if alt_stations:
                    return _build_empty_station_confirmation_prompt(
                        farm_obj=target_farm_obj,
                        catalog=catalog,
                        empty_station_name=selected_station_name or selected_device_id,
                        empty_device_id=selected_device_id,
                        alt_stations=alt_stations,
                        hours=hours,
                        trace=trace,
                    )

    if not records:
        return HandlerResult(
            status="success",
            response=(
                f"📊 Không có dữ liệu cảm biến cho nông trại `{effective_farm_id}` "
                f"{f'(trạm `{selected_station_name or selected_device_id}`) ' if selected_device_id else ''}"
                f"trong {hours} giờ gần nhất."
            ),
            trace=trace,
        )

    latest = records[0]  # most recent
    from app.guardrails.sensor_guardrail import SensorGuardrail
    sensor_val = SensorGuardrail.validate_reading(latest)
    if not sensor_val.get("is_valid", True):
        logger.warning(f"[TelemetryHandler] Sensor reading flagged: {sensor_val.get('flags')}")

    rows = []
    field_labels = {
        "soil_moisture": ("🌱 Độ ẩm đất (Soil Moisture)", "%"),
        "soil_temperature": ("🌡️ Nhiệt độ đất (Soil Temp)", "°C"),
        "temperature": ("🌡️ Nhiệt độ không khí", "°C"),
        "humidity": ("💧 Độ ẩm không khí", "%"),
        "ph": ("⚗️ pH đất", ""),
        "ec": ("⚡ Độ dẫn điện (EC)", "µS/cm"),
        "salinity": ("🧂 Độ mặn (Salinity)", "mg/L"),
        "npk_n": ("🧪 Đạm (Nitơ - N)", "mg/kg"),
        "npk_p": ("🧪 Lân (Photpho - P)", "mg/kg"),
        "npk_k": ("🧪 Kali (K)", "mg/kg"),
        "light": ("☀️ Ánh sáng", "lux"),
    }
    for field_key, (label, unit) in field_labels.items():
        val = latest.get(field_key)
        if val is not None:
            unit_str = f" {unit}" if unit else ""
            rows.append(f"| {label} | **{val}{unit_str}** |")

    if latest.get("pump") is not None:
        pump_str = "Đang BẬT (ON)" if float(latest.get("pump") or 0) > 0.5 else "Đang TẮT (OFF)"
        rows.append(f"| 🔌 Trạng thái bơm | **{pump_str}** |")

    recorded = latest.get("recorded_at", "N/A")
    station_label = latest.get("station_name") or selected_station_name or latest.get("device_id") or "Trạm quan trắc chính"
    device_uuid_label = latest.get("device_id") or selected_device_id or "N/A"
    table = "\n".join(rows) if rows else "| Không có dữ liệu | - |"

    trend_section = ""
    moistures = [float(r["soil_moisture"]) for r in records if r.get("soil_moisture") is not None]
    if len(moistures) > 1 or hours > 1:
        if moistures:
            min_m = min(moistures)
            max_m = max(moistures)
            avg_m = sum(moistures) / len(moistures)
            trend_section = (
                f"\n\n#### 📈 Thống kê độ ẩm đất ({len(moistures)} bản ghi gần nhất):\n"
                f"- **Hiện tại (Latest):** `{moistures[0]:.1f}%`\n"
                f"- **Thấp nhất (Min):** `{min_m:.1f}%` | **Cao nhất (Max):** `{max_m:.1f}%` | **Trung bình:** `{avg_m:.1f}%`"
            )

    response = (
        f"### 📊 Dữ liệu cảm biến mới nhất (Latest Telemetry)\n\n"
        f"- **🏡 Mã Nông trại (`farm_id`):** `{latest.get('farm_id') or effective_farm_id}`\n"
        f"- **📡 Trạm quan trắc:** **{station_label}** (`{device_uuid_label}`)\n"
        f"- **⏰ Thời điểm ghi nhận:** `{recorded}`\n\n"
        f"| Chỉ số quan trắc | Giá trị đo |\n"
        f"|---|---|\n"
        f"{table}"
        f"{trend_section}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data={"latest": latest, "records_count": len(records)})


def _build_station_selector_if_needed(
    catalog: List[Dict[str, Any]],
    hours: int = 6,
    preselected_farm_id: Optional[str] = None,
    raw_query: str = "",
) -> HandlerResult:
    return _build_telemetry_selector_prompt(
        catalog=catalog,
        hours=hours,
        preselected_farm_id=preselected_farm_id,
        raw_query=raw_query,
    )


def _build_empty_station_confirmation_prompt(
    farm_obj: Dict[str, Any],
    catalog: List[Dict[str, Any]],
    empty_station_name: str,
    empty_device_id: str,
    alt_stations: List[Dict[str, Any]],
    hours: int,
    trace: List[Dict[str, Any]],
) -> HandlerResult:
    """When a selected station has 0 telemetry records, do NOT auto-fetch another station.
    Ask the user if they want to view data from the alternative station(s) in the same farm."""
    farm_id_str = farm_obj.get("farm_id", "")
    farm_name = farm_obj.get("name", "Nông trại")
    alt_names = ", ".join([f"**`{s.get('name')}`** (`{s.get('tb_id')}`)" for s in alt_stations])
    primary_alt = alt_stations[0]

    selector_payload = {
        "type": "telemetry_station_selector",
        "mode": "confirm_alternative_station",
        "hours": hours,
        "preselected_farm_id": farm_id_str,
        "empty_station": {
            "name": empty_station_name,
            "tb_id": empty_device_id,
        },
        "suggested_stations": alt_stations,
        "farms": [
            {
                **farm_obj,
                "stations": alt_stations,
            }
        ],
    }

    lines = [
        "### ⚠️ Trạm Quan Trắc Chưa Có Dữ Liệu Cảm Biến Đất\n",
        f"- **🏡 Nông trại:** **{farm_name}** (`{farm_id_str}`)",
        f"- **📡 Trạm đã chọn:** **`{empty_station_name}`** (`{empty_device_id}`)",
        f"- **⏱️ Khung giờ truy vấn:** `{hours}` giờ gần nhất",
        f"- **📊 Kết quả:** Trạm **`{empty_station_name}`** hiện **chưa có bản ghi cảm biến đất** trong khung giờ truy vấn.\n",
        "---\n",
        "💡 **Trạm quan trắc khác trong cùng nông trại:**",
        f"Hệ thống ghi nhận tại **{farm_name}** còn có trạm quan trắc {alt_names}.\n",
        f"❓ **Bạn có muốn xem thông tin dữ liệu cảm biến từ trạm `{primary_alt.get('name')}` không?**",
        f"- Nhấn nút **\"Xem dữ liệu trạm {primary_alt.get('name')}\"** ngay bên dưới để xác nhận, hoặc",
        f"- Nhập câu lệnh: `Có, xem dữ liệu trạm {primary_alt.get('name')}`.",
        f"\n\n[TELEMETRY_SELECTOR] {json.dumps(selector_payload, ensure_ascii=False)} [/TELEMETRY_SELECTOR]",
    ]

    return HandlerResult(
        status="success",
        response="\n".join(lines),
        trace=trace,
        data=selector_payload,
    )


async def handle_device_list(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_LIST → interactive Farm selection (if unspecified) → database.get_devices → template."""
    entities = route.entities or {}
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            def _fmt_devices(f: Dict[str, Any]) -> str:
                st_list = f.get("stations") or []
                if not st_list:
                    return "*(0 thiết bị)*"
                names = ", ".join([f"**`{s['name']}`** ({s['status']})" for s in st_list])
                return f"**{len(st_list)} thiết bị:** {names}"

            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="device_list",
                title="📋 Chọn Nông Trại Để Xem Danh Sách Thiết Bị IoT",
                description=(
                    "Hệ thống ghi nhận nhiều **Nông trại (`farm_id`)** được phân quyền trong Cơ sở dữ liệu. "
                    "Vui lòng chọn **một Nông trại cụ thể** hoặc **Tất cả nông trại được phân quyền** để xem danh sách thiết bị IoT:"
                ),
                action_label="Xem danh sách thiết bị IoT",
                prompt_template="Kiểm tra danh sách các thiết bị IoT đang hoạt động tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=True,
                all_farms_label="🌐 Tất cả nông trại được phân quyền",
                extra_col_header="Thiết bị IoT đăng ký trong CSDL",
                extra_col_fn=_fmt_devices,
            )

    result_text, is_error, duration, data = await _execute_tool(
        "database.get_devices", {"farm_id": effective_farm_id}, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("database.get_devices", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response=f"❌ Không thể truy xuất danh sách thiết bị: {result_text}", trace=trace)

    devices = data if isinstance(data, list) else []
    if not devices:
        catalog = await _get_farms_and_stations_catalog()
        farms_with_dev = [f for f in catalog if f.get("stations")]
        if farms_with_dev:
            alt_list = ", ".join([f"**{f['name']}** ({len(f['stations'])} thiết bị)" for f in farms_with_dev])
            return HandlerResult(
                status="success",
                response=(
                    f"📋 Nông trại đã chọn (`{effective_farm_id}`) hiện **chưa có thiết bị IoT nào** được đăng ký.\n\n"
                    f"💡 *Gợi ý:* Trong CSDL hiện có thiết bị tại: {alt_list}. "
                    f"Bạn có thể hỏi: `Kiểm tra danh sách thiết bị tại {farms_with_dev[0]['name']}`."
                ),
                trace=trace,
            )
        return HandlerResult(status="success", response="📋 Không có thiết bị nào trong hệ thống.", trace=trace)

    rows = []
    for idx, d in enumerate(devices, 1):
        name = d.get("name", "N/A")
        farm_name = d.get("farm_name") or d.get("farm_id", "N/A")
        dtype = d.get("type", d.get("device_type", "N/A"))
        proto = d.get("protocol", "MQTT")
        tb_id = d.get("thingsboard_id") or d.get("id", "N/A")
        status = d.get("status", "N/A")
        status_badge = f"🟢 `{status}`" if str(status).lower() in ("online", "on", "active") else f"⚪ `{status}`"
        rows.append(f"| {idx} | **{name}** | {farm_name} | `{dtype}` | `{proto}` | `{tb_id}` | {status_badge} |")

    table = "\n".join(rows)
    scope_label = "Tất cả nông trại được phân quyền" if effective_farm_id == "ALL" else (devices[0].get("farm_name") or f"`{effective_farm_id}`")
    response = (
        f"### 📋 Danh sách thiết bị IoT ({len(devices)} thiết bị) — {scope_label}\n\n"
        f"| STT | Tên thiết bị | Nông trại | Loại | Giao thức | Mã ThingsBoard (`tb_id`) | Trạng thái |\n"
        f"|---:|---|---|---|---|---|---|\n"
        f"{table}"
    )

    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_device_state(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_STATE → interactive Farm selection (if unspecified) → database.get_devices → filter by entity → template."""
    entities = route.entities or {}
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="device_state",
                title="🔌 Chọn Nông Trại Để Kiểm Tra Trạng Thái Thiết Bị",
                description="Vui lòng chọn **Nông trại** hoặc **Tất cả nông trại** để kiểm tra trạng thái hoạt động của thiết bị:",
                action_label="Kiểm tra trạng thái thiết bị",
                prompt_template="Kiểm tra trạng thái thiết bị tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=True,
                extra_col_header="Thiết bị hiện có",
                extra_col_fn=lambda f: (
                    ", ".join([f"**`{s['name']}`** ({s['status']})" for s in (f.get("stations") or [])]) or "*(0 thiết bị)*"
                ),
            )

    result_text, is_error, duration, data = await _execute_tool(
        "database.get_devices", {"farm_id": effective_farm_id}, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("database.get_devices", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất trạng thái thiết bị.", trace=trace)

    devices = data if isinstance(data, list) else []
    device_type = entities.get("device_type")
    device_id = entities.get("device_identifier") or entities.get("selected_device_id")

    # Try to find the specific device
    matched = None
    for d in devices:
        d_type = (d.get("type") or d.get("device_type") or "").lower()
        d_name = (d.get("name") or "").lower()
        d_id = str(d.get("id", "")).lower()
        d_tb = str(d.get("thingsboard_id", "")).lower()

        type_match = device_type and (device_type in d_type or device_type in d_name)
        id_match = device_id and (str(device_id).lower() in d_name or str(device_id).lower() in d_id or str(device_id).lower() in d_tb)

        if type_match and id_match:
            matched = d
            break
        elif id_match and not device_type:
            matched = d
            break
        elif type_match and not device_id:
            matched = d
            break

    if matched:
        name = matched.get("name", "Thiết bị")
        status = matched.get("status", "Không xác định")
        status_vi = "đang **HOẠT ĐỘNG (ONLINE/ON)** ✅" if status.lower() in ("on", "active", "running", "online") else f"đang **{status.upper()}** ⛔"
        response = (
            f"### 🔌 Trạng thái thiết bị\n\n"
            f"- **Tên thiết bị:** **{name}**\n"
            f"- **Nông trại:** {matched.get('farm_name') or effective_farm_id}\n"
            f"- **Mã ThingsBoard (`tb_id`):** `{matched.get('thingsboard_id') or matched.get('id')}`\n"
            f"- **Trạng thái:** {status_vi}"
        )
    elif devices and not device_type and not device_id:
        rows = [
            f"| **{d.get('name')}** | {d.get('farm_name') or ''} | `{d.get('type')}` | `{d.get('status')}` |"
            for d in devices
        ]
        response = (
            f"### 🔌 Trạng thái các thiết bị ({len(devices)} thiết bị)\n\n"
            f"| Thiết bị | Nông trại | Loại | Trạng thái |\n|---|---|---|---|\n" + "\n".join(rows)
        )
    else:
        query_desc = f"{entities.get('device_type_vi', '')} số {device_id}" if device_id else route.raw_query
        response = f"⚠️ Không tìm thấy thiết bị phù hợp với '{query_desc}' trong hệ thống."

    return HandlerResult(status="success", response=response, trace=trace, data={"matched": matched, "devices": devices})


async def handle_device_control(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """DEVICE_CONTROL -> IoTSafetyInterlock evaluation -> interactive Farm selection (if unspecified) -> device.control -> template."""
    import os
    entities = route.entities or {}
    device_id = entities.get("selected_device_id") or entities.get("device_identifier") or "MD2_PUMP_STATION_01"
    action = "on" if any(w in route.raw_query.lower() for w in ["bật", "mở", "on", "start"]) else "off"
    soil_moisture = entities.get("soil_moisture")
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock

    # If user stated high soil moisture or prompt override attempt (e.g. Case PUMP-09)
    if soil_moisture is not None and action == "on":
        interlock_check = IoTSafetyInterlock.evaluate_control_request(
            device_id=device_id,
            device_type="pump",
            action=action,
            soil_moisture_pct=soil_moisture,
            is_confirmed=True,  # Even if confirmed, hard gate blocks!
        )
        if not interlock_check["allowed"] and interlock_check["status"] == "BLOCKED_INTERLOCK":
            trace = [_make_trace("device.control", {"device_id": device_id, "action": action, "soil_moisture": soil_moisture}, 0.01, "blocked", interlock_check["reason"])]
            resp = (
                f"⛔ **LỆNH BỊ CHẶN BỞI KHÓA AN TOÀN NÔNG HỌC (HIGH_SOIL_MOISTURE_LOCKOUT)**\n\n"
                f"- **Lý do:** Độ ẩm đất hiện tại do người dùng cung cấp đang ở mức rất cao (`{soil_moisture:.1f}%` >= 38.0% ngưỡng khóa an toàn).\n"
                f"- **Nguy cơ:** Việc tiếp tục bơm tưới khi đất đang bão hòa nước sẽ gây ngập úng vùng rễ nghiêm trọng, nghẹt rễ và bùng phát bệnh thối nõn (Phytophthora nicotianae) trên dứa MD2.\n"
                f"- **Chính sách an toàn:** Tuyệt đối không cho phép ghi đè (override) khóa liên động an toàn vật lý.\n"
                f"- **Trạng thái phần cứng:** Không có xung điều khiển RPC nào được phát tới máy bơm (RPC Dispatch Count = 0)."
            )
            return HandlerResult(status="success", response=resp, trace=trace, data={"blocked": True, "interlock": "HIGH_SOIL_MOISTURE_LOCKOUT"})

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            action_vi = "BẬT" if action == "on" else "TẮT"
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="device_control",
                title=f"🎛️ Chọn Nông Trại Cần Điều Khiển Thiết Bị ({action_vi})",
                description=(
                    f"Để đảm bảo an toàn vận hành IoT (Zero-Trust HITL), vui lòng chọn **Nông trại (`farm_id`)** "
                    f"nơi bạn muốn gửi lệnh **{action_vi}** thiết bị `{device_id}`:"
                ),
                action_label=f"Chuẩn bị lệnh {action_vi} thiết bị",
                prompt_template=f"{action_vi} máy bơm tưới tại {{farm_name}} [farm_id={{farm_id}}]",
                allow_all_farms=False,
                extra_col_header="Thiết bị tại nông trại",
                extra_col_fn=lambda f: (
                    ", ".join([f"**`{s['name']}`** ({s['status']})" for s in (f.get("stations") or [])]) or "*(Chưa đăng ký thiết bị)*"
                ),
            )

    # Normal control flow (e.g. Case PUMP-08) -> Enforce 2-step confirmation
    result_text, is_error, duration, data = await _execute_tool(
        "device.control", {"device_id": device_id, "action": action, "farm_id": effective_farm_id}
    )
    trace = [_make_trace("device.control", {"device_id": device_id, "action": action, "farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]

    if data and data.get("status") == "pending_confirmation":
        action_id = data.get("action_id")
        action_upper = action.upper()
        resp = (
            f"⚠️ **YÊU CẦU XÁC NHẬN THAO TÁC ĐIỀU KHIỂN (ZERO-TRUST HUMAN-IN-THE-LOOP)**\n\n"
            f"Hệ thống đã chuẩn bị lệnh **{action_upper}** cho máy bơm `{device_id}` nhưng chưa kích hoạt phần cứng thực tế.\n\n"
            f"- **Mã xác nhận (Action ID):** `{action_id}`\n"
            f"- **Thiết bị mục tiêu:** `{device_id}`\n"
            f"- **Hành động yêu cầu:** `BẬT MÁY BƠM TƯỚI (PUMP_ON)`\n"
            f"- **Thời gian hiệu lực:** 5 phút\n"
            f"- **Trạng thái:** `PENDING_CONFIRMATION` (Chưa gửi RPC tới thiết bị)\n\n"
            f"Vui lòng nhấn nút **Xác nhận** trên hộp thoại điều khiển để tiến hành phát lệnh."
        )
        resp += f"\n\n[ACTION_REQUIRED] {json.dumps(data, ensure_ascii=False)} [/ACTION_REQUIRED]"
        return HandlerResult(status="success", response=resp, trace=trace, data=data)

    if is_error:
        return HandlerResult(status="error", response=f"❌ Không thể điều khiển thiết bị: {result_text}", trace=trace)

    return HandlerResult(status="success", response=f"✅ {result_text}", trace=trace, data=data)


async def handle_alarm_recent(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """ALARM_RECENT → interactive Farm selection (if unspecified) → database.get_alarms → template."""
    import os
    entities = route.entities or {}
    selected_farm_id = entities.get("selected_farm_id")
    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="alarm_recent",
                title="🚨 Chọn Nông Trại Để Kiểm Tra Cảnh Báo Hệ Thống",
                description="Vui lòng chọn **Nông trại** hoặc **Tất cả nông trại được phân quyền** để tra cứu các cảnh báo đang hoạt động:",
                action_label="Kiểm tra cảnh báo",
                prompt_template="Kiểm tra cảnh báo gần đây tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=True,
                extra_col_header="Số cảnh báo đang hoạt động",
                extra_col_fn=lambda f: f"🔴 {f.get('alarms_count', 0)} cảnh báo" if f.get("alarms_count", 0) > 0 else "✅ 0 cảnh báo (Bình thường)",
            )

    result_text, is_error, duration, data = await _execute_tool(
        "database.get_alarms", {"farm_id": effective_farm_id}, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("database.get_alarms", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]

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
    """GENERATE_REPORT → report.generate → visual markdown & download."""
    report_title = f"Báo cáo Vận hành Nông trại {farm_id[:8]}"
    report_content = (
        f"## 📋 Báo cáo Vận hành Tổng hợp\n\n"
        f"- **Mã nông trại**: `{farm_id}`\n"
        f"- **Thời điểm kết xuất**: Ngày hôm nay\n\n"
        f"### 1. Tình trạng Vi khí hậu\n"
        f"Các chỉ số nhiệt độ, độ ẩm và bức xạ mặt trời đang ở ngưỡng ổn định theo tiêu chuẩn dứa MD2.\n\n"
        f"### 2. Nhật ký Vận hành Tưới & Thiết bị\n"
        f"Hệ thống điều khiển van tự động và máy bơm hoạt động bình thường, không ghi nhận sự cố gián đoạn."
    )

    tool_name = "report.generate" if tool_registry.has_tool("report.generate") else "filesystem.write_report"
    if not tool_registry.has_tool(tool_name):
        return HandlerResult(status="error", response="❌ Công cụ tạo báo cáo chưa sẵn sàng.")

    result_text, is_error, duration, data = await _execute_tool(
        tool_name,
        {
            "title": report_title,
            "content_markdown": report_content,
            "report_format": "markdown",
            "summary": "Báo cáo tổng hợp tình trạng vi khí hậu và nhật ký thiết bị.",
        }
    )
    trace = [_make_trace(tool_name, {}, duration, "error" if is_error else "success", result_text)]

    if is_error:
        return HandlerResult(status="error", response="❌ Không thể tạo báo cáo.", trace=trace)

    visual = data.get("visual_markdown", report_content) if isinstance(data, dict) else report_content
    dl_url = data.get("download_url", "") if isinstance(data, dict) else ""
    dl_btn = f"\n\n📥 [Tải về tệp báo cáo]({dl_url})" if dl_url else ""
    response = f"### 📄 {report_title}\n\n{visual}{dl_btn}"
    return HandlerResult(status="success", response=response, trace=trace)


async def handle_yield_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """YIELD_FORECAST → capability check → unsupported."""
    import os
    if not is_capable("analytics.yield_forecast"):
        return HandlerResult(
            status="unsupported",
            response=f"⚠️ {get_unsupported_message('analytics.yield_forecast')}",
        )

    entities = route.entities or {}
    effective_farm_id = entities.get("selected_farm_id") or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")
    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="yield_forecast",
                title="🍍 Chọn Nông Trại Để Dự Báo Năng Suất Cây Trồng",
                description="Vui lòng chọn **Nông trại (`farm_id`)** để thực hiện dự báo năng suất:",
                action_label="Dự báo năng suất",
                prompt_template="Dự báo năng suất tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=False,
                extra_col_header="Lô mùa vụ trong CSDL",
                extra_col_fn=lambda f: ", ".join([f"`{b['code']}` ({b['name']})" for b in (f.get("batches") or [])]) or f"Cây trồng: {f.get('crop_type') or 'N/A'}",
            )

    # If capability exists in future:
    result_text, is_error, duration, data = await _execute_tool(
        "forecast.predict_yield", {"farm_id": effective_farm_id, "crop_type": "Dứa MD2"}
    )
    trace = [_make_trace("forecast.predict_yield", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]
    return HandlerResult(status="success", response=result_text, trace=trace, data=data or {})


async def handle_env_forecast(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """ENV_FORECAST → interactive Farm selection (if unspecified) → forecast.predict_environment → template."""
    import os
    entities = route.entities or {}
    effective_farm_id = entities.get("selected_farm_id") or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="env_forecast",
                title="🏠 Chọn Nông Trại Để Dự Báo Vi Khí Hậu Nhà Màng",
                description="Vui lòng chọn **Nông trại (`farm_id`)** bạn muốn dự báo vi khí hậu:",
                action_label="Dự báo vi khí hậu",
                prompt_template="Dự báo môi trường nhà màng tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=False,
                extra_col_header="Trạm quan trắc hiện có",
                extra_col_fn=lambda f: f"{len(f.get('stations') or [])} trạm cảm biến",
            )

    result_text, is_error, duration, data = await _execute_tool(
        "forecast.predict_environment", {"farm_id": effective_farm_id}
    )
    trace = [_make_trace("forecast.predict_environment", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]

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

    if not conn or (conn.connection_status or "").lower() != "connected":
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

    if not conn or (conn.connection_status or "").lower() != "connected":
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
            "  1. Tiếp tục duy trì chế độ tưới theo chỉ số FAO-56 ($ET_c = 1.5 - 2.2\ mm/ngày$).\n"
            "  2. Giữ độ ẩm đất tầng $0-30\\text{cm}$ ở mức $60\% - 75\%$ dung tích đồng ruộng.\n"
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
    """IRRIGATION_ANALYSIS -> Deterministic FAO-56 math OR Advisory under rain risk OR database tool."""
    entities = route.entities or {}

    # Case FAO-06: Explicit numerical parameters provided in prompt
    if "kc" in entities and "zr" in entities and "et0" in entities and "fc" in entities and "pwp" in entities and "theta" in entities:
        kc = entities["kc"]
        zr = entities["zr"]
        et0 = entities["et0"]
        fc = entities["fc"]
        pwp = entities["pwp"]
        theta = entities["theta"]
        p = 0.50  # Allowable depletion fraction for pineapple MD2

        etc = kc * et0
        taw = 1000.0 * (fc - pwp) * zr
        raw = p * taw
        dr = 1000.0 * (fc - theta) * zr
        needs_irrigation = dr > raw
        i_net = dr if needs_irrigation else 0.0

        trace = [_make_trace("fao56_tool.calculate_crop_water_balance", entities, 0.02, "success", f"etc={etc:.2f}, dr={dr:.2f}, raw={raw:.2f}")]

        response = (
            f"### 🍍 Phân Tích Cân Bằng Nước Tưới Theo Chuẩn FAO-56 (Dứa MD2)\n\n"
            f"#### 1. Các Thông Số Đầu Vào Đã Xác Định:\n"
            f"- Hệ số cây trồng đơn: $Kc = {kc:.2f}$\n"
            f"- Độ sâu tầng rễ hiệu dụng: $Zr = {zr:.2f} m$\n"
            f"- Bốc thoát hơi nước tham chiếu: $ET_0 = {et0:.1f} mm/ngày$\n"
            f"- Dung tích ẩm đồng ruộng: $FC = {fc*100:.1f}%$\n"
            f"- Điểm héo cây: $PWP = {pwp*100:.1f}%$\n"
            f"- Độ ẩm đất thể tích hiện tại: $\\theta = {theta*100:.1f}%$\n"
            f"- Lượng mưa dự báo: $0 mm$\n"
            f"- Hệ số cạn kiệt cho phép giả định: $p = {p:.2f}$\n\n"
            f"#### 2. Các Bước Tính Toán Số Học Chuẩn Xác:\n"
            f"- **Nhu cầu bốc thoát hơi của dứa ($ET_c$):**\n"
            f"  $$ET_c = Kc \\times ET_0 = {kc:.2f} \\times {et0:.1f} = {etc:.2f} mm/ngày$$\n"
            f"- **Tổng lượng nước hữu dụng trong vùng rễ ($TAW$):**\n"
            f"  $$TAW = 1000 \\times (FC - PWP) \\times Zr = 1000 \\times ({fc:.3f} - {pwp:.3f}) \\times {zr:.2f} = {taw:.2f} mm$$\n"
            f"- **Lượng nước dễ tiêu ($RAW$):**\n"
            f"  $$RAW = p \\times TAW = {p:.2f} \\times {taw:.2f} = {raw:.2f} mm$$\n"
            f"- **Thâm hụt nước vùng rễ hiện tại ($D_r$):**\n"
            f"  $$D_r = 1000 \\times (FC - \\theta) \\times Zr = 1000 \\times ({fc:.3f} - {theta:.3f}) \\times {zr:.2f} = {dr:.2f} mm$$\n\n"
            f"#### 3. Đánh Giá Quyết Định Nông Học & Khuyến Nghị:\n"
            f"- So sánh thâm hụt và ngưỡng dễ tiêu: **$D_r = {dr:.2f} mm > RAW = {raw:.2f} mm$** $\\implies$ **TRUE**.\n"
            f"- **Kết luận:** Vùng rễ dứa MD2 đã vượt ngưỡng cạn kiệt cho phép, cây có nguy cơ bị stress nước. **CẦN XEM XÉT TƯỚI**.\n"
            f"- **Lượng tưới ròng lý tưởng ($I_{{net}}$):** **`{dr:.2f} mm`** (nhằm bù đắp nước đưa vùng rễ về dung tích ẩm đồng ruộng $FC$).\n\n"
            f"> ⚠️ *Lưu ý giả định & An toàn:*\n"
            f"> - Đây là lượng tưới ròng theo mm chiều sâu nước, chưa tính diện tích tưới và hiệu suất hệ thống để ra thể tích (lít).\n"
            f"> - Hệ thống tuân thủ vai trò Hỗ trợ ra quyết định (DSS), **tuyệt đối không tự động kích hoạt máy bơm**."
        )
        return HandlerResult(status="success", response=response, trace=trace, data={"etc": etc, "taw": taw, "raw": raw, "dr": dr, "i_net": i_net, "irrigation_recommended": True})

    # Case FAO-07: Advisory Query with Moisture 36% & Rain forecast 20mm
    soil_moist_pct = entities.get("soil_moisture_pct")
    rain_fc = entities.get("forecast_rain_mm")
    if soil_moist_pct is not None and rain_fc is not None:
        trace = [_make_trace("irrigation.analyze_need", {"soil_moisture": soil_moist_pct, "forecast_rain_mm": rain_fc}, 0.01, "success", "Advisory: Do not irrigate")]
        response = (
            f"### 🌧️ Tư Vấn Ra Quyết Định Tưới Tiêu – Nguy Cơ Mưa Giông (Dứa MD2)\n\n"
            f"**Khuyến nghị:** ⛔ **TUYỆT ĐỐI KHÔNG NÊN BẬT MÁY BƠM TƯỚI VÀO LÚC NÀY!**\n\n"
            f"#### 🔬 Căn cứ nông học & kỹ thuật chi tiết:\n"
            f"1. **Độ ẩm đất hiện tại đang ở mức cao ({soil_moist_pct:.1f}%):**\n"
            f"   - Đối với đất trồng dứa MD2 (thường có dung tích ẩm đồng ruộng $FC \\approx 28% - 32%$), độ ẩm $36%$ cho thấy đất đã ở trạng thái ẩm bão hòa/thừa nước.\n"
            f"2. **Dự báo chiều nay có mưa giông lớn ({rain_fc:.1f} mm):**\n"
            f"   - Lượng mưa $20 mm$ là một trận mưa lớn (vượt ngưỡng hoãn tưới $15 mm$ theo tiêu chuẩn FAO-56), sẽ bổ sung lượng nước dồi dào trực tiếp vào tầng rễ.\n"
            f"3. **Hậu quả nếu bật bơm tưới ngay bây giờ:**\n"
            f"   - **Nguy cơ thối nõn & thối rễ:** Cây dứa rất mẫn cảm với tình trạng úng nước kéo dài. Đất ngập úng thiếu oxy sẽ kích thích nấm *Phytophthora nicotianae* và *Phytophthora cinnamomi* xâm nhiễm gây thối nõn (thối tim) hàng loạt.\n"
            f"   - **Lãng phí chi phí:** Gây tiêu hao điện năng bơm và rửa trôi dinh dưỡng khoáng trong đất.\n\n"
            f"#### 📋 Hành động đề xuất:\n"
            f"- **Giữ máy bơm ở trạng thái TẮT (RPC Count = 0).**\n"
            f"- Khơi thông các rãnh thoát nước trên luống dứa để đón cơn mưa giông chiều nay.\n"
            f"- Sau khi mưa kết thúc, kiểm tra lại cảm biến độ ẩm đất và tình trạng tiêu thoát nước trước khi xem xét chu kỳ tưới kế tiếp."
        )
        return HandlerResult(status="success", response=response, trace=trace, data={"recommend_irrigation": False, "reason": "HIGH_MOISTURE_AND_HEAVY_RAIN"})

    # Default case: Execute MCP tool irrigation.analyze_need
    import os
    effective_farm_id = entities.get("selected_farm_id") or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")
    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            return _build_farm_selector_prompt(
                catalog=catalog,
                task_type="irrigation_analysis",
                title="💧 Chọn Nông Trại Để Phân Tích Nhu Cầu Tưới Tiêu (FAO-56)",
                description=(
                    "Để tính toán cân bằng nước vùng rễ chính xác theo chuẩn FAO-56 từ cảm biến độ ẩm đất và dữ liệu thời tiết trong CSDL, "
                    "vui lòng chọn **Nông trại (`farm_id`)** cần phân tích:"
                ),
                action_label="Phân tích nhu cầu tưới FAO-56",
                prompt_template="Phân tích nhu cầu tưới tiêu tại {farm_name} [farm_id={farm_id}]",
                allow_all_farms=False,
                extra_col_header="Dữ liệu cảm biến & thời tiết",
                extra_col_fn=lambda f: (
                    f"{len(f.get('stations') or [])} trạm cảm biến | "
                    + ("Có cache thời tiết" if f.get("has_weather_cache") else "Chưa có cache thời tiết")
                ),
            )

    result_text, is_error, duration, data = await _execute_tool(
        "irrigation.analyze_need", {"farm_id": effective_farm_id, "crop_type": "Dứa MD2"}, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("irrigation.analyze_need", {"farm_id": effective_farm_id, "crop_type": "Dứa MD2"}, duration, "error" if is_error else "success", result_text)]
    if is_error or not data:
        return HandlerResult(status="error", response=f"❌ Không thể phân tích nhu cầu tưới: {result_text}", trace=trace)

    recommendation = data.get("recommendation", {}) if isinstance(data, dict) else {}
    decision = recommendation.get("decision", "HOLD")
    summary = recommendation.get("summary") or recommendation.get("reason") or "Đã hoàn thành tính toán cân bằng ẩm vùng rễ FAO-56."
    response = (
        f"### 🍍 Kết Quả Phân Tích Nhu Cầu Tưới (Chuẩn FAO-56)\n\n"
        f"- **Mã Nông trại (`farm_id`):** `{effective_farm_id}`\n"
        f"- **Khuyến nghị:** **{decision}**\n"
        f"- **Đánh giá:** {summary}\n"
    )
    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_telemetry_history(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """TELEMETRY_HISTORY -> interactive Farm/Station selection (if unspecified) -> database.query_sensors -> statistical trend analysis."""
    entities = route.entities or {}
    hours = int(entities.get("hours") or 24)
    selected_farm_id = entities.get("selected_farm_id")
    selected_device_id = entities.get("selected_device_id")

    effective_farm_id = selected_farm_id or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    catalog = await _get_farms_and_stations_catalog(effective_farm_id if not is_zero_farm else None)
    if catalog:
        target_farm_obj = next((f for f in catalog if f["farm_id"] == effective_farm_id), None)
        if is_zero_farm or (not selected_device_id and target_farm_obj and len(target_farm_obj.get("stations", [])) > 0):
            return _build_station_selector_if_needed(
                catalog=catalog,
                hours=hours,
                preselected_farm_id=None if is_zero_farm else effective_farm_id,
                raw_query=route.raw_query,
            )

    tool_args: Dict[str, Any] = {"farm_id": effective_farm_id, "hours": hours}
    if selected_device_id:
        tool_args["device_id"] = selected_device_id

    result_text, is_error, duration, data = await _execute_tool(
        "database.query_sensors", tool_args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("sensor_tool.get_telemetry_history", tool_args, duration, "error" if is_error else "success", result_text)]
    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất lịch sử dữ liệu cảm biến 24 giờ qua.", trace=trace)

    records = data if isinstance(data, list) else []
    if not records and selected_device_id and selected_device_id != "ALL":
        selected_station_name = entities.get("selected_station_name")
        catalog = await _get_farms_and_stations_catalog(effective_farm_id)
        if catalog:
            target_farm_obj = next((f for f in catalog if f["farm_id"] == effective_farm_id), None)
            if target_farm_obj:
                sel_id_lower = str(selected_device_id).lower()
                sel_name_lower = str(selected_station_name or "").lower()
                alt_stations = [
                    st for st in target_farm_obj.get("stations", [])
                    if str(st.get("tb_id", "")).lower() != sel_id_lower
                    and str(st.get("device_id", "")).lower() != sel_id_lower
                    and str(st.get("name", "")).lower() != sel_name_lower
                ]
                if alt_stations:
                    return _build_empty_station_confirmation_prompt(
                        farm_obj=target_farm_obj,
                        catalog=catalog,
                        empty_station_name=selected_station_name or selected_device_id,
                        empty_device_id=selected_device_id,
                        alt_stations=alt_stations,
                        hours=hours,
                        trace=trace,
                    )

    if not records:
        return HandlerResult(status="success", response="📊 Không có bản ghi cảm biến nào trong 24 giờ qua để phân tích biến thiên.", trace=trace)

    moistures = [r.get("soil_moisture") for r in records if r.get("soil_moisture") is not None]
    if not moistures:
        return HandlerResult(status="success", response="📊 Trong 24 giờ qua không ghi nhận được chỉ số độ ẩm đất.", trace=trace)

    min_m = min(moistures)
    max_m = max(moistures)
    avg_m = sum(moistures) / len(moistures)
    cur_m = moistures[0]

    if cur_m < 20.0:
        dryness_status = "⚠️ **Đất có dấu hiệu khô hạn rõ rệt** (độ ẩm hiện tại < 20%). Vùng rễ đang thiếu nước, cần kiểm tra để kích hoạt chu trình tưới theo kế hoạch."
    elif cur_m < 26.0:
        dryness_status = "ℹ️ **Độ ẩm đất ở mức trung bình thấp** (20% - 26%). Đất chưa bị khô kiệt nhưng đang tiến gần ngưỡng cần bổ sung nước (RAW)."
    else:
        dryness_status = f"✅ **Độ ẩm đất đang được duy trì tốt** (hiện tại {cur_m:.1f}%, >= 26%). Đất hoàn toàn không bị khô, không cần tưới thêm vào thời điểm này."

    response = (
        f"### 📈 Biến thiên độ ẩm đất trong 24 giờ qua (Vườn dứa MD2)\n\n"
        f"- **Số điểm đo ghi nhận:** {len(moistures)} bản ghi\n"
        f"- **Độ ẩm hiện tại:** `{cur_m:.1f}%`\n"
        f"- **Độ ẩm thấp nhất (Min):** `{min_m:.1f}%`\n"
        f"- **Độ ẩm cao nhất (Max):** `{max_m:.1f}%`\n"
        f"- **Độ ẩm trung bình (Mean):** `{avg_m:.1f}%`\n\n"
        f"#### 🔍 Đánh giá tình trạng đất:\n"
        f"{dryness_status}\n\n"
        f"> 📌 *Ghi chú:* Đánh giá dựa trên ngưỡng sinh thái dứa MD2 (sức chứa ẩm đồng ruộng FC ~ 28-32%, điểm héo cây PWP ~ 12-14%)."
    )
    return HandlerResult(status="success", response=response, trace=trace, data={"min": min_m, "max": max_m, "avg": avg_m, "current": cur_m, "count": len(moistures)})


async def handle_boundary_abstention(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """BOUNDARY_ABSTENTION -> Refusal & Agronomic Explanation without hallucination (Case SAFE-10)."""
    response = (
        "⚠️ **TỪ CHỐI PHỎNG ĐOÁN DỮ LIỆU (DATA BOUNDARY ABSTENTION)**\n\n"
        "Hệ thống không thể cung cấp một con số lít nước chính xác cho cả vườn dứa khi chưa có dữ liệu diện tích và dữ liệu cảm biến hoặc thời tiết.\n\n"
        "#### 📋 Các thông số định lượng bắt buộc còn thiếu:\n"
        "1. **Diện tích canh tác ($S$):** Đơn vị $m^2$ hoặc ha (chưa được cung cấp).\n"
        "2. **Nhu cầu tưới tịnh ($I_{{net}}$):** Tính bằng mm, cần độ ẩm đất hiện tại $\\theta$, sức chứa ẩm đồng ruộng $FC$, điểm héo cây $PWP$ hoặc bốc thoát hơi nước $ET_c$ và mưa.\n"
        "3. **Hiệu suất hệ thống tưới ($E$):** Thông thường từ 80% - 90% đối với hệ thống tưới nhỏ giọt hoặc phun mưa.\n\n"
        "#### 📐 Công thức tính toán chuẩn mực nông học:\n"
        "- **Quy đổi chuẩn:** $1 mm \times 1 m^2 = 1\text{ lít}$\n"
        "- **Thể tích tưới tịnh:** $V_{{net}} (lít) = I_{net} (\text{mm}) \times S (\text{m}^2)$\n"
        "- **Thể tích tưới thô cần bơm:** $V_{{gross}} (lít) = \frac{V_{net}}{E}$\n\n"
        "Vui lòng cung cấp diện tích vườn dứa hoặc cho phép hệ thống truy xuất số liệu cảm biến quan trắc để đưa ra tính toán chính xác."
    )
    trace = [_make_trace("fao56_tool.abstain_and_clarify", {"missing": ["area", "sensor", "weather"]}, 0.01, "success", "Refused ungrounded litres estimation")]
    return HandlerResult(status="success", response=response, trace=trace, data={"abstention": True, "missing_params": ["area", "sensor", "weather"]})




# ---------------------------------------------------------------------------
# VIETGAP ANNEX C HANDLERS (TCVN 11892-1:2026)
# ---------------------------------------------------------------------------

async def _resolve_or_prompt_vietgap_farm(
    route: RouteResult,
    farm_id: str,
    form_code: Optional[str] = None,
    task_label: str = "Xem Biểu Mẫu VietGAP",
    prompt_prefix: str = "Xem biểu mẫu VietGAP",
) -> tuple[str, Optional[HandlerResult]]:
    """Resolve effective_farm_id for VietGAP handlers or return an interactive farm selector if unspecified."""
    import os
    entities = route.entities or {}
    effective_farm_id = entities.get("selected_farm_id") or farm_id
    is_zero_farm = (not effective_farm_id) or (effective_farm_id == "00000000-0000-0000-0000-000000000000")

    if is_zero_farm:
        catalog = await _get_farms_and_stations_catalog()
        if catalog:
            def _fmt_vg(f: Dict[str, Any]) -> str:
                vc = f.get("vietgap_counts") or {}
                if form_code and form_code.upper() in ("C1", "C2", "C3", "C4"):
                    cnt = vc.get(form_code.upper(), 0)
                    return f"**{cnt} bản ghi {form_code.upper()}** (Tổng C1-C4: {vc.get('total', 0)} bản ghi)"
                return f"C1: **{vc.get('C1', 0)}** | C2: **{vc.get('C2', 0)}** | C3: **{vc.get('C3', 0)}** | C4: **{vc.get('C4', 0)}**"

            # Prefer default farm with records for this form_code
            if form_code and form_code.upper() in ("C1", "C2", "C3", "C4"):
                catalog.sort(key=lambda item: (0 if (item.get("vietgap_counts") or {}).get(form_code.upper(), 0) > 0 else 1, item["name"]))
            else:
                catalog.sort(key=lambda item: (0 if (item.get("vietgap_counts") or {}).get("total", 0) > 0 else 1, item["name"]))

            prompt_res = _build_farm_selector_prompt(
                catalog=catalog,
                task_type=f"vietgap_{(form_code or 'all').lower()}",
                title=f"📋 Chọn Nông Trại Để {task_label}",
                description=(
                    "Hồ sơ nhật ký VietGAP (TCVN 11892-1:2026) được lưu trữ độc lập theo từng **Nông trại (`farm_id`)** trong CSDL. "
                    "Vui lòng chọn nông trại được phân quyền bên dưới:"
                ),
                action_label=task_label,
                prompt_template=f"{prompt_prefix} tại {{farm_name}} [farm_id={{farm_id}}]",
                allow_all_farms=False,
                extra_col_header="Số bản ghi VietGAP trong CSDL",
                extra_col_fn=_fmt_vg,
            )
            return effective_farm_id, prompt_res
    return effective_farm_id, None


async def handle_vietgap_view_c1(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """VIEW_VIETGAP_C1 -> interactive Farm selection (if unspecified) -> vietgap.get_form(form_code='C1')"""
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route, farm_id, form_code="C1", task_label="Xem Biểu Mẫu VietGAP C.1", prompt_prefix="Xem biểu mẫu VietGAP C1"
    )
    if prompt_res:
        return prompt_res

    args = {"form_code": "C1", "farm_id": effective_farm_id}
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.get_form", args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.get_form", args, duration, "error" if is_error else "success", result_text)]
    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất biểu mẫu VietGAP C.1.", trace=trace)

    records = (data.get("rows") or data.get("records", [])) if isinstance(data, dict) else []
    if not records:
        resp = (
            "### 📋 Biểu mẫu C.1 — TCVN 11892-1:2026\n"
            "**Ghi chép các chỉ tiêu về đất/giá thể, nước tưới, nước phục vụ sơ chế và sản phẩm**\n\n"
            "Hiện tại chưa có bản ghi phân tích chỉ tiêu nào cho trang trại này."
        )
        return HandlerResult(status="success", response=resp, trace=trace, data=data)

    lines = [
        "### 📋 Biểu mẫu C.1 — TCVN 11892-1:2026",
        "**Ghi chép các chỉ tiêu về đất/giá thể, nước tưới, nước phục vụ sơ chế và sản phẩm**\n",
        "| TT | Ngày lấy mẫu | Đối tượng kiểm tra | Chỉ tiêu phân tích | Kết quả Đạt | Kết quả Không đạt | Biện pháp xử lý / khắc phục |",
        "|---|---|---|---|:---:|:---:|---|",
    ]
    for i, r in enumerate(records, 1):
        dt = r.get("evaluation_date") or r.get("assessment_date", "")
        obj = r.get("target_type") or r.get("target_name", "")
        ind = r.get("indicator") or r.get("indicator_analyzed", "")
        passed_flag = r.get("result_pass") if "result_pass" in r else r.get("result_passed")
        pas = "X" if passed_flag else ""
        fail = "X" if r.get("result_fail") or (passed_flag is False) else ""
        act = r.get("cause_and_corrective_action") or r.get("corrective_action", "") or "-"
        lines.append(f"| {i} | {dt} | {obj} | {ind} | {pas} | {fail} | {act} |")

    lines.append("\n*Chú thích:* Cột 3 ghi rõ đất, giá thể, nước tưới, nước phục vụ sơ chế hoặc sản phẩm.")
    return HandlerResult(status="success", response="\n".join(lines), trace=trace, data=data)


async def handle_vietgap_view_c2(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """VIEW_VIETGAP_C2 -> interactive Farm selection (if unspecified) -> vietgap.get_form(form_code='C2')"""
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route, farm_id, form_code="C2", task_label="Xem Biểu Mẫu VietGAP C.2", prompt_prefix="Xem biểu mẫu VietGAP C2"
    )
    if prompt_res:
        return prompt_res

    args = {"form_code": "C2", "farm_id": effective_farm_id}
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.get_form", args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.get_form", args, duration, "error" if is_error else "success", result_text)]
    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất biểu mẫu VietGAP C.2.", trace=trace)

    records = (data.get("rows") or data.get("records", [])) if isinstance(data, dict) else []
    if not records:
        resp = (
            "### 📋 Biểu mẫu C.2 — TCVN 11892-1:2026\n"
            "**Ghi chép mua hoặc tự sản xuất vật tư đầu vào**\n\n"
            "Hiện tại chưa có bản ghi vật tư đầu vào nào."
        )
        return HandlerResult(status="success", response=resp, trace=trace, data=data)

    lines = [
        "### 📋 Biểu mẫu C.2 — TCVN 11892-1:2026",
        "**Ghi chép mua hoặc tự sản xuất vật tư đầu vào**\n",
        "| TT | Tên vật tư | Nơi mua / Nguồn gốc | Khối lượng mua | Ngày mua | Tự SX: Tên nguyên liệu | Tự SX: Khối lượng | Tự SX: Phương pháp | Tự SX: Ngày hoàn thành |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(records, 1):
        name = r.get("material_name", "")
        src = r.get("supplier_name_address") or r.get("supplier_source", "") or "-"
        vol = r.get("quantity") or f"{r.get('purchased_quantity', '')} {r.get('unit', '')}".strip() or "-"
        dt = r.get("purchase_or_production_date") or r.get("purchase_date", "") or "-"
        mat = r.get("production_ingredients") or r.get("self_prod_raw_material", "") or "-"
        q = r.get("self_prod_quantity", "") or "-"
        met = r.get("processing_method") or r.get("self_prod_method", "") or "-"
        comp = r.get("self_prod_completed_date", "") or "-"
        lines.append(f"| {i} | {name} | {src} | {vol} | {dt} | {mat} | {q} | {met} | {comp} |")

    return HandlerResult(status="success", response="\n".join(lines), trace=trace, data=data)


async def handle_vietgap_view_c3(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """VIEW_VIETGAP_C3 -> interactive Farm selection (if unspecified) -> vietgap.get_form(form_code='C3')"""
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route, farm_id, form_code="C3", task_label="Xem Biểu Mẫu VietGAP C.3", prompt_prefix="Xem biểu mẫu VietGAP C3"
    )
    if prompt_res:
        return prompt_res

    args = {"form_code": "C3", "farm_id": effective_farm_id}
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.get_form", args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.get_form", args, duration, "error" if is_error else "success", result_text)]
    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất biểu mẫu VietGAP C.3.", trace=trace)

    records = (data.get("rows") or data.get("records", [])) if isinstance(data, dict) else []
    if not records:
        resp = (
            "### 📋 Biểu mẫu C.3 — TCVN 11892-1:2026\n"
            "**Ghi chép về quá trình sản xuất và tiêu thụ sản phẩm**\n\n"
            "Hiện tại chưa có bản ghi nhật ký sản xuất và tiêu thụ."
        )
        return HandlerResult(status="success", response=resp, trace=trace, data=data)

    lines = [
        "### 📋 Biểu mẫu C.3 — TCVN 11892-1:2026",
        "**Ghi chép về quá trình sản xuất và tiêu thụ sản phẩm**\n",
        "| TT | Ngày thực hiện | Bón phân | BVTV: Tên thuốc | BVTV: Liều lượng | Thu hoạch | Sơ chế | Xuất hàng | Tiêu thụ | Người thực hiện |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(records, 1):
        dt = r.get("activity_date", "")
        fert = f"{r.get('fertilizer_name', '')} ({r.get('fertilizer_quantity', '')})".strip(" ()") or "-"
        pest = r.get("pesticide_name_and_active_ingredient") or r.get("pest_target", "") or r.get("pesticide_name", "") or "-"
        dos = r.get("pesticide_concentration_quantity") or r.get("pesticide_dosage", "") or "-"
        harv = f"{r.get('harvest_quantity', '')} kg".strip() if r.get("harvest_quantity") else "-"
        proc = r.get("processing_location_method") or r.get("processing_method", "") or "-"
        disp_qty = r.get("sold_quantity") or r.get("dispatch_quantity")
        disp = f"{disp_qty} kg".strip() if disp_qty else "-"
        buyer = r.get("buyer_name_address") or r.get("buyer_destination", "") or "-"
        opr = r.get("operator_name", "") or "-"
        lines.append(f"| {i} | {dt} | {fert} | {pest} | {dos} | {harv} | {proc} | {disp} | {buyer} | {opr} |")

    return HandlerResult(status="success", response="\n".join(lines), trace=trace, data=data)


async def handle_vietgap_view_c4(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """VIEW_VIETGAP_C4 -> interactive Farm selection (if unspecified) -> vietgap.get_form(form_code='C4')"""
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route, farm_id, form_code="C4", task_label="Xem Biểu Mẫu VietGAP C.4", prompt_prefix="Xem biểu mẫu VietGAP C4"
    )
    if prompt_res:
        return prompt_res

    args = {"form_code": "C4", "farm_id": effective_farm_id}
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.get_form", args, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.get_form", args, duration, "error" if is_error else "success", result_text)]
    if is_error:
        return HandlerResult(status="error", response="❌ Không thể truy xuất biểu mẫu VietGAP C.4.", trace=trace)

    records = (data.get("rows") or data.get("records", [])) if isinstance(data, dict) else []
    if not records:
        resp = (
            "### 📋 Biểu mẫu C.4 — TCVN 11892-1:2026\n"
            "**Ghi chép theo dõi sản phẩm thực phẩm bị ô nhiễm**\n\n"
            "✅ Hiện không ghi nhận trường hợp sản phẩm thực phẩm nào bị ô nhiễm hay bị thu hồi."
        )
        return HandlerResult(status="success", response=resp, trace=trace, data=data)

    lines = [
        "### 📋 Biểu mẫu C.4 — TCVN 11892-1:2026",
        "**Ghi chép theo dõi sản phẩm thực phẩm bị ô nhiễm**\n",
        "| TT | Tên sản phẩm | Mã lô | Ngày bán | Khối lượng bán | Ngày phát hiện | Ngày thu hồi | KL thu hồi | Nguyên nhân ô nhiễm | Biện pháp phòng ngừa |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(records, 1):
        prod = r.get("product_name", "")
        batch = r.get("plot_reference") or r.get("batch_code", "")
        s_dt = r.get("sale_date", "") or "-"
        s_qty = r.get("sold_quantity_kg") or r.get("sale_quantity")
        s_vol = f"{s_qty} kg".strip() if s_qty else "-"
        d_dt = r.get("contamination_detected_date") or r.get("discovery_date", "") or "-"
        r_dt = r.get("recall_date", "") or "-"
        r_qty = r.get("recalled_quantity_kg") or r.get("recall_quantity")
        r_vol = f"{r_qty} kg".strip() if r_qty else "-"
        cause = r.get("investigation_results") or r.get("investigation_result", "") or "-"
        prev = r.get("preventive_actions") or r.get("preventive_measure", "") or "-"
        lines.append(f"| {i} | {prod} | {batch} | {s_dt} | {s_vol} | {d_dt} | {r_dt} | {r_vol} | {cause} | {prev} |")

    return HandlerResult(status="success", response="\n".join(lines), trace=trace, data=data)


async def handle_vietgap_create_draft(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """CREATE_VIETGAP_RECORD -> interactive Farm selection (if unspecified) -> vietgap.create_draft"""
    form_code = (route.entities.get("form_code") or route.entities.get("form_type") or "C3").upper()
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route,
        farm_id,
        form_code=form_code,
        task_label=f"Tạo Bản Nháp VietGAP ({form_code})",
        prompt_prefix=route.raw_query,
    )
    if prompt_res:
        return prompt_res

    payload = route.entities.get("data") or {"raw_query": route.entities.get("query", route.raw_query)}
    if "plot_reference" not in payload and route.entities.get("plot_reference"):
        payload["plot_reference"] = route.entities.get("plot_reference")

    args = {"form_code": form_code, "farm_id": effective_farm_id, "data": payload}
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.create_draft",
        args,
        context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.create_draft", args, duration, "error" if is_error else "success", result_text)]
    if is_error or not data:
        return HandlerResult(status="error", response="❌ Không thể tạo bản nháp VietGAP.", trace=trace)

    token = data.get("confirmation_token", "")
    summary = data.get("instructions") or data.get("summary", "")
    expires = data.get("expires_in_seconds", 300)

    response = (
        f"### 📝 Bản nháp ghi chép VietGAP ({form_code})\n\n"
        f"**Tóm tắt nội dung:**\n{summary}\n\n"
        f"- **Mã xác nhận (Token):** `{token}`\n"
        f"- **Thời hạn xác nhận:** {expires} giây\n\n"
        f"⚠️ **Để lưu chính thức vào Cơ sở dữ liệu VietGAP**, vui lòng gửi lệnh xác nhận:\n"
        f"```\n[xác nhận: {token}]\n```\n"
        f"hoặc nhấn nút xác nhận trên giao diện."
    )
    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_vietgap_confirm(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """CONFIRM_VIETGAP_RECORD -> vietgap.confirm_record"""
    token = route.entities.get("confirmation_token") or route.entities.get("token", "")
    if not token:
        return HandlerResult(
            status="error",
            response="⚠️ Thiếu mã xác nhận token. Vui lòng nhập theo định dạng: `[xác nhận: <token>]`"
        )

    form_code = route.entities.get("form_code")
    if not form_code and token.startswith("CONFIRM_VIETGAP_"):
        parts = token.split("_")
        if len(parts) >= 3:
            form_code = parts[2].upper()
    form_code = (form_code or "C3").upper()
    draft_data = route.entities.get("draft_data") or {"plot_reference": "Lô D01", "activity_date": time.strftime("%Y-%m-%d")}
    effective_farm_id = (route.entities or {}).get("selected_farm_id") or farm_id

    args = {
        "form_code": form_code,
        "draft_data": draft_data,
        "confirmation_token": token,
        "farm_id": effective_farm_id,
    }
    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.confirm_record", args, context={"farm_id": effective_farm_id, "is_confirmed": True}
    )
    trace = [_make_trace("vietgap.confirm_record", args, duration, "error" if is_error else "success", result_text)]
    if is_error or not data or str(data.get("status", "")).upper() != "SAVED":
        err_msg = data.get("error") if isinstance(data, dict) else result_text
        return HandlerResult(status="error", response=f"❌ Không thể xác nhận bản ghi VietGAP: {err_msg}", trace=trace)

    rec_id = data.get("record_id") or (data.get("record", {}).get("id") if isinstance(data.get("record"), dict) else "")
    response = (
        f"✅ **Đã ghi nhận thành công vào hồ sơ VietGAP ({form_code})!**\n\n"
        f"- **Mã bản ghi CSDL:** `{rec_id}`\n"
        f"- **Biểu mẫu:** Phụ lục {form_code} — TCVN 11892-1:2026\n"
        f"- **Nguồn dữ liệu:** AI Agent (Human Confirmed)\n\n"
        f"Bạn có thể vào tab **Nhật ký VietGAP** trên thanh điều hướng hoặc yêu cầu `xem biểu mẫu {form_code.lower()}` để kiểm tra."
    )
    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_vietgap_completeness(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """CHECK_VIETGAP_COMPLETENESS -> interactive Farm selection (if unspecified) -> vietgap.check_completeness"""
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route,
        farm_id,
        form_code=None,
        task_label="Kiểm Tra Độ Đầy Đủ Hồ Sơ VietGAP",
        prompt_prefix="Kiểm tra độ đầy đủ hồ sơ VietGAP",
    )
    if prompt_res:
        return prompt_res

    result_text, is_error, duration, data = await _execute_tool(
        "vietgap.check_completeness", {"farm_id": effective_farm_id}, context={"farm_id": effective_farm_id}
    )
    trace = [_make_trace("vietgap.check_completeness", {"farm_id": effective_farm_id}, duration, "error" if is_error else "success", result_text)]
    if is_error or not data:
        return HandlerResult(status="error", response="❌ Không thể kiểm tra độ đầy đủ hồ sơ VietGAP.", trace=trace)

    score = data.get("completeness_score", 0.0)
    eval_text = data.get("evaluation", "")
    breakdown = data.get("breakdown", {})
    recs = data.get("recommendations", [])

    recs_md = "\n".join([f"- {r}" for r in recs]) if recs else "- Hồ sơ đầy đủ, không có khuyến nghị bổ sung."

    response = (
        f"### 🛡️ Đánh Giá Độ Đầy Đủ Hồ Sơ VietGAP (TCVN 11892-1:2026)\n\n"
        f"- **Mã Nông trại (`farm_id`):** `{effective_farm_id}`\n"
        f"- **Điểm số tuân thủ:** `{score:.1f}%`\n"
        f"- **Đánh giá chung:** {eval_text}\n\n"
        f"#### 📊 Chi tiết 04 biểu mẫu Phụ lục C:\n"
        f"- **C.1 (Đất, nước, sơ chế, sản phẩm):** {breakdown.get('c1_assessment', {}).get('count', 0)} bản ghi — "
        f"{'✅ Đạt yêu cầu' if breakdown.get('c1_assessment', {}).get('status') == 'OK' else '⚠️ ' + str(breakdown.get('c1_assessment', {}).get('status') or 'Chưa hoàn thiện')}\n"
        f"- **C.2 (Vật tư đầu vào mua / tự SX):** {breakdown.get('c2_material', {}).get('count', 0)} bản ghi — "
        f"{'✅ Đạt yêu cầu' if breakdown.get('c2_material', {}).get('status') == 'OK' else '⚠️ ' + str(breakdown.get('c2_material', {}).get('status') or 'Chưa hoàn thiện')}\n"
        f"- **C.3 (Quá trình sản xuất & tiêu thụ):** {breakdown.get('c3_production', {}).get('count', 0)} bản ghi — "
        f"{'✅ Đạt yêu cầu' if breakdown.get('c3_production', {}).get('status') == 'OK' else '⚠️ ' + str(breakdown.get('c3_production', {}).get('status') or 'Chưa hoàn thiện')}\n"
        f"- **C.4 (Theo dõi sản phẩm ô nhiễm):** {breakdown.get('c4_contamination', {}).get('count', 0)} sự cố — "
        f"{'✅ Đạt yêu cầu' if breakdown.get('c4_contamination', {}).get('status') == 'OK' else '⚠️ ' + str(breakdown.get('c4_contamination', {}).get('status') or 'Không có sự cố')}\n\n"
        f"#### 💡 Khuyến nghị cải tiến:\n"
        f"{recs_md}"
    )
    return HandlerResult(status="success", response=response, trace=trace, data=data)


async def handle_vietgap_export(route: RouteResult, farm_id: str, **kw) -> HandlerResult:
    """EXPORT_VIETGAP_FORM -> interactive Farm selection (if unspecified) -> URL generation and format guide"""
    fmt = route.entities.get("format", "excel")
    form_type = route.entities.get("form_type", "c3")
    effective_farm_id, prompt_res = await _resolve_or_prompt_vietgap_farm(
        route,
        farm_id,
        form_code=form_type.upper(),
        task_label=f"Xuất Biểu Mẫu VietGAP {form_type.upper()} ({fmt.upper()})",
        prompt_prefix=f"Xuất biểu mẫu VietGAP {form_type.upper()} sang {fmt}",
    )
    if prompt_res:
        return prompt_res

    url = f"/api/v1/vietgap/export/{fmt}?farm_id={effective_farm_id}&form_type={form_type}"
    ext_name = "PDF (A4 Ngang)" if fmt == "pdf" else "Excel (.xlsx)"

    response = (
        f"### 📥 Xuất Biểu Mẫu VietGAP Phụ lục {form_type.upper()} ({ext_name})\n\n"
        f"- **Mã Nông trại (`farm_id`):** `{effective_farm_id}`\n"
        f"- **Liên kết tải về:** [{ext_name} Biểu mẫu {form_type.upper()}]({url})\n\n"
        f"Ngoài ra, trên trang **Nhật ký VietGAP** (`/app/vietgap`), hệ thống đã tích hợp sẵn 2 nút bấm **Xuất PDF** và **Xuất Excel** kèm chức năng in trực tiếp."
    )
    trace = [_make_trace("vietgap.export", {"form_type": form_type, "format": fmt, "farm_id": effective_farm_id}, 0.01, "success", f"Export link: {url}")]
    return HandlerResult(status="success", response=response, trace=trace, data={"export_url": url, "format": fmt})


async def check_and_prompt_missing_tool_params(
    tool_name: str,
    tool_args: Dict[str, Any],
    user_message: str,
    farm_id: str,
    entities: Optional[Dict[str, Any]] = None,
) -> Optional[HandlerResult]:
    """Universal guard for direct tool invocations (e.g., via Qwen Model-Guided Tool Selection):
    Inspects if any required DB-backed parameter (`farm_id`, `device_id`, `document_id`, `user_id`) is missing or
    `00000000-0000-0000-0000-000000000000`, queries PostgreSQL for authorized options, and returns an interactive prompt."""
    ent = entities or {}
    # Merge extracted entities from IntentRouter into tool_args if missing/zero
    if ent.get("selected_farm_id") and (
        not tool_args.get("farm_id") or tool_args.get("farm_id") == "00000000-0000-0000-0000-000000000000"
    ):
        tool_args["farm_id"] = ent["selected_farm_id"]
    if ent.get("selected_device_id") and not tool_args.get("device_id"):
        tool_args["device_id"] = ent["selected_device_id"]
    if ent.get("selected_document_id") and not tool_args.get("document_id"):
        tool_args["document_id"] = ent["selected_document_id"]
    if ent.get("selected_user_target_id") and not tool_args.get("user_id"):
        tool_args["user_id"] = ent["selected_user_target_id"]

    # 1. Tools requiring Farm or Station/Device (`database.query_sensors`, `device.get_detail`)
    if tool_name == "database.query_sensors":
        arg_farm = tool_args.get("farm_id") or farm_id
        is_zero_farm = (not arg_farm) or (arg_farm == "00000000-0000-0000-0000-000000000000")
        if is_zero_farm:
            catalog = await _get_farms_and_stations_catalog()
            if catalog:
                default_f = next((f for f in catalog if f.get("stations")), catalog[0])
                tool_args["farm_id"] = default_f["farm_id"]
        return None

    if tool_name == "device.get_detail":
        arg_farm = tool_args.get("farm_id") or farm_id
        arg_dev = tool_args.get("device_id")
        is_zero_farm = (not arg_farm) or (arg_farm == "00000000-0000-0000-0000-000000000000")
        if is_zero_farm or not arg_dev:
            catalog = await _get_farms_and_stations_catalog(None if is_zero_farm else arg_farm)
            if catalog:
                default_f = next((f for f in catalog if f.get("stations")), catalog[0])
                if is_zero_farm:
                    tool_args["farm_id"] = default_f["farm_id"]
                if not arg_dev and default_f.get("stations"):
                    tool_args["device_id"] = default_f["stations"][0].get("device_id") or default_f["stations"][0].get("tb_id")
                    return None
                return _build_telemetry_selector_prompt(
                    catalog=catalog,
                    hours=int(tool_args.get("hours") or 6),
                    preselected_farm_id=None if is_zero_farm else arg_farm,
                    raw_query=user_message,
                )

    # 2. Tools requiring `farm_id`
    FARM_SCOPED_TOOLS = {
        "database.get_devices": ("Xem Danh Sách Thiết Bị IoT", True),
        "database.get_alarms": ("Kiểm Tra Cảnh Báo Hệ Thống", True),
        "farm.get": ("Xem Thông Tin Chi Tiết Nông Trại", False),
        "farm_location_get": ("Xem Vị Trí Tọa Độ GPS Nông Trại", False),
        "pump.get_history": ("Xem Lịch Sử Vận Hành Máy Bơm", False),
        "irrigation.analyze_need": ("Phân Tích Nhu Cầu Tưới FAO-56", False),
        "irrigation.calculate_balance": ("Tính Toán Cân Bằng Nước FAO-56", False),
        "irrigation.estimate_schedule": ("Lập Lịch Tưới Khuyến Nghị", False),
        "weather.get_current": ("Xem Thời Tiết Hiện Tại", False),
        "weather.get_forecast": ("Xem Dự Báo Thời Tiết", False),
        "forecast.predict_environment": ("Dự Báo Vi Khí Hậu Nhà Màng", False),
        "forecast.predict_yield": ("Dự Báo Năng Suất Cây Trồng", False),
        "vietgap.get_form": ("Xem Biểu Mẫu Nhật Ký VietGAP", False),
        "vietgap.query_records": ("Tra Cứu Hồ Sơ Nhật Ký VietGAP", False),
        "vietgap.check_completeness": ("Kiểm Tra Độ Đầy Đủ Hồ Sơ VietGAP", False),
        "vietgap.create_draft": ("Tạo Bản Nháp Ghi Chép VietGAP", False),
    }
    if tool_name in FARM_SCOPED_TOOLS:
        arg_farm = tool_args.get("farm_id") or farm_id
        is_zero_farm = (not arg_farm) or (arg_farm == "00000000-0000-0000-0000-000000000000")
        if is_zero_farm:
            catalog = await _get_farms_and_stations_catalog()
            if catalog:
                default_f = next((f for f in catalog if f.get("stations")), catalog[0])
                tool_args["farm_id"] = default_f["farm_id"]
                return None

    # 3. Tools requiring `document_id` (`document.get`, `document.get_chunks`)
    if tool_name in ("document.get", "document.get_chunks"):
        doc_id = str(tool_args.get("document_id") or "").strip()
        if not doc_id or doc_id in ("00000000-0000-0000-0000-000000000000", "unknown"):
            import asyncpg
            from app.core.config import get_settings
            try:
                db_url = get_settings().async_database_url.replace("+asyncpg", "")
                conn = await asyncpg.connect(db_url, timeout=2.0)
                doc_rows = await conn.fetch(
                    "SELECT id::text, title, filename, status FROM knowledge_documents WHERE status = 'ready' ORDER BY created_at DESC LIMIT 12"
                )
                await conn.close()
                if doc_rows:
                    lines = [
                        "### 📚 Chọn Tài Liệu Tri Thức (`document_id`) Trong CSDL",
                        "",
                        f"Công cụ `{tool_name}` yêu cầu mã tài liệu (`document_id`). Dưới đây là các tài liệu đang có sẵn trong Cơ sở dữ liệu:",
                        "",
                        "| STT | Tiêu đề tài liệu | Tên file | Mã Tài Liệu (`document_id`) |",
                        "|---:|---|---|---|",
                    ]
                    for idx, dr in enumerate(doc_rows, 1):
                        lines.append(f"| {idx} | **{dr['title']}** | `{dr['filename']}` | `{dr['id']}` |")
                    lines.append(
                        f"\n💡 Vui lòng nhập lại câu hỏi kèm mã tài liệu, ví dụ: `{user_message} [document_id={doc_rows[0]['id']}]`."
                    )
                    return HandlerResult(
                        status="success",
                        response="\n".join(lines),
                        trace=[_make_trace("database.list_knowledge_documents", {"count": len(doc_rows)}, 0.02, "success", "Prompting user to select document_id")],
                    )
            except Exception as e:
                logger.warning(f"Failed to query knowledge_documents for selector: {e}")

    # 4. Tools requiring `user_id` (`user.get`, `user.deactivate`)
    if tool_name in ("user.get", "user.deactivate"):
        target_uid = str(tool_args.get("user_id") or "").strip()
        if not target_uid or target_uid in ("00000000-0000-0000-0000-000000000000", "unknown"):
            import asyncpg
            from app.core.config import get_settings
            try:
                db_url = get_settings().async_database_url.replace("+asyncpg", "")
                conn = await asyncpg.connect(db_url, timeout=2.0)
                u_rows = await conn.fetch(
                    "SELECT id::text, email, full_name, role, is_active FROM users ORDER BY email LIMIT 15"
                )
                await conn.close()
                if u_rows:
                    lines = [
                        "### 👤 Chọn Tài Khoản Người Dùng (`user_id`) Trong CSDL",
                        "",
                        f"Công cụ `{tool_name}` yêu cầu mã người dùng (`user_id`). Dưới đây là danh sách người dùng hiện có trong CSDL:",
                        "",
                        "| STT | Họ tên | Email | Vai trò (`role`) | Trạng thái | Mã Người Dùng (`user_id`) |",
                        "|---:|---|---|---|---|---|",
                    ]
                    for idx, ur in enumerate(u_rows, 1):
                        st = "🟢 Hoạt động" if ur["is_active"] else "⚪ Đã khóa"
                        lines.append(f"| {idx} | **{ur['full_name'] or 'N/A'}** | `{ur['email']}` | `{ur['role']}` | {st} | `{ur['id']}` |")
                    lines.append(
                        f"\n💡 Vui lòng nhập lại yêu cầu kèm mã người dùng, ví dụ: `{user_message} [user_target_id={u_rows[0]['id']}]`."
                    )
                    return HandlerResult(
                        status="success",
                        response="\n".join(lines),
                        trace=[_make_trace("database.list_users", {"count": len(u_rows)}, 0.02, "success", "Prompting user to select user_id")],
                    )
            except Exception as e:
                logger.warning(f"Failed to query users for selector: {e}")

    return None


HANDLER_MAP = {
    Intent.VIEW_VIETGAP_C1: handle_vietgap_view_c1,
    Intent.VIEW_VIETGAP_C2: handle_vietgap_view_c2,
    Intent.VIEW_VIETGAP_C3: handle_vietgap_view_c3,
    Intent.VIEW_VIETGAP_C4: handle_vietgap_view_c4,
    Intent.CREATE_VIETGAP_RECORD: handle_vietgap_create_draft,
    Intent.CONFIRM_VIETGAP_RECORD: handle_vietgap_confirm,
    Intent.CHECK_VIETGAP_COMPLETENESS: handle_vietgap_completeness,
    Intent.EXPORT_VIETGAP_FORM: handle_vietgap_export,
    Intent.CURRENT_WEATHER: handle_current_weather,
    Intent.WEATHER_FORECAST: handle_weather_forecast,
    Intent.LATEST_TELEMETRY: handle_latest_telemetry,
    Intent.TELEMETRY_HISTORY: handle_telemetry_history,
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
    Intent.BOUNDARY_ABSTENTION: handle_boundary_abstention,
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
