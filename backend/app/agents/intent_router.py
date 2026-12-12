"""
Deterministic Intent Router for Smart Farm AI Agent (Qwen2.5 1.5B path).

Routing priority:
  1. Pattern + entity/context matching (NOT single keywords)
  2. Entity extraction (device_type, device_id, crop_type)
  3. Fallback = GENERAL_CHAT

Critical rule: No single-keyword triggers with semantic overlap.
  "nhiệt độ đất"       → LATEST_TELEMETRY
  "nhiệt độ ngoài trời" → CURRENT_WEATHER
  "thời tiết"           → CURRENT_WEATHER
"""

import re
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


def is_explicit_out_of_domain_query(query: str) -> bool:
    """Only standalone subject definitions; agricultural applications remain model-routed."""
    return bool(re.fullmatch(
        r'\s*(?:(?:cho\s*(?:mình|tôi)\s*(?:hỏi|biết)\s*)?'
        r'(?:vật\s*lý|hóa\s*học|toán\s*học|chính\s*trị|âm\s*nhạc|lịch\s*sử)\s*là\s*gì'
        r'|what\s+is\s+(?:physics|chemistry|mathematics|politics|music|history))\s*[?.!]*\s*',
        query, re.I,
    ))


def is_agronomic_conditions_query(query: str) -> bool:
    """Recognize cultivation requirements, while preserving requests for field readings."""
    metric = re.search(
        r'\bph\b|độ\s*dốc|độ\s*ẩm|nhiệt\s*độ|độ\s*mặn|\bec\b'
        r'|\b(?:slope|moisture|humidity|temperature|salinity)\b', query, re.I
    )
    guidance = re.search(
        r'phù\s*hợp|thích\s*hợp|lý\s*tưởng|tối\s*ưu|nên\s*(?:ở|là|duy\s*trì)'
        r'|(?:cần|yêu\s*cầu).*?(?:bao\s*nhiêu|thế\s*nào)|điều\s*kiện\s*(?:trồng|canh\s*tác)'
        r'|\b(?:suitable|ideal|optimal|recommended|required|requirements?|should)\b',
        query, re.I,
    )
    field_request = re.search(
        r'hiện\s*tại|bây\s*giờ|hôm\s*nay|hôm\s*qua|mới\s*nhất|gần\s*nhất'
        r'|cảm\s*biến|\bsensor\b|\bsensor_\w+|telemetry|quan\s*trắc|số\s*đo'
        r'|đo\s*được|lịch\s*sử|\d+\s*(?:giờ|tiếng|ngày)\s*qua'
        r'|\[farm_id=|bật|tắt|gửi|xuất\s*(?:báo\s*cáo|file)'
        r'|\b(?:current|currently|now|today|yesterday|latest|recent|readings?|measured|history|historical|sensors?)\b'
        r'|\b(?:turn|switch)\s+(?:on|off)\b|\b(?:activate|deactivate|send|export)\b',
        query, re.I,
    )
    return bool(metric and guidance and not field_request)


def is_agronomic_irrigation_guideline_query(query: str) -> bool:
    """
    Distinguish general agronomic irrigation guidelines (watering intervals, seasonal schedules,
    recommended duration/volume per plant, drought methods -> RAG `knowledge.search`) from
    real-time/plot-specific FAO-56 water-balance evaluations (`irrigation.analyze_need`).
    """
    guideline_markers = re.search(
        r'(?:bao\s*nhiêu\s*(?:ngày|lâu|lần|tuần|tháng)\b.*?\btưới\b'
        r'|\btưới\b.*?(?:bao\s*nhiêu\s*(?:ngày|lâu|lần|phút|giờ|lít)\b|bao\s*lâu\b|một\s*lần\b|1\s*lần\b|mấy\s*(?:ngày|lần|lâu)\b)'
        r'|mấy\s*ngày\s*(?:phải\s*|nên\s*|cần\s*|thì\s*)?tưới\b'
        r'|chu\s*kỳ\s*tưới|tần\s*suất\s*tưới|định\s*mức\s*tưới|phương\s*pháp\s*tưới|kỹ\s*thuật\s*tưới|quy\s*trình\s*tưới|cách\s*tưới'
        r'|(?:mùa\s*khô|mùa\s*mưa|nắng\s*hạn|khô\s*hạn).*?\btưới\b'
        r'|\btưới\b.*?(?:mùa\s*khô|mùa\s*mưa|nắng\s*hạn|khô\s*hạn)'
        r'|\b(?:how\s+often|how\s+many\s+days|how\s+long|interval|frequency)\b.*?\b(?:irrigat\w*|water\w*)\b'
        r'|\b(?:irrigat\w*|water\w*)\b.*?\b(?:interval|frequency|dry\s+season|prolonged\s+drought)\b)',
        query, re.I,
    )
    if not guideline_markers:
        return False

    operational_markers = re.search(
        r'(?:hiện\s*tại|bây\s*giờ|hôm\s*nay|hôm\s*qua|ngày\s*mai|tuần\s*qua|mới\s*nhất|gần\s*nhất'
        r'|\bkhu\s+[a-z0-9]+\b|\blô\s+[a-z0-9]+\b|\bzone[_\s-]*[a-z0-9]+\b|\bplot[_\s-]*[a-z0-9]+\b|\btrạm\s+\w+|\[farm_id='
        r'|fao\s*-?\s*56|cân\s*bằng\s*nước|\bet0\b|\betc\b|\bkc\s*=|dung\s*tích\s*ẩm|điểm\s*héo'
        r'|\b(?:bật|tắt|mở|đóng)\b.*?(?:bơm|van|quạt|đèn|pump|valve)|cảm\s*biến|\bsensor\b|đo\s*được|lịch\s*sử'
        r'|\b(?:today|now|currently|current|right\s+now|yesterday|tomorrow|turn\s+on|turn\s+off|switch\s+on|switch\s+off|activate|deactivate)\b)',
        query, re.I,
    )
    return not bool(operational_markers)


def is_agronomic_knowledge_query(query: str) -> bool:
    """Match bilingual cultivation advice without converting operational requests to RAG."""
    if is_agronomic_conditions_query(query) or is_agronomic_irrigation_guideline_query(query):
        return True
    vn_cultivation = (
        re.search(r'(?:trồng\s*dứa|cây\s*dứa|vườn\s*dứa|dứa\s*md-?2)', query, re.I)
        and re.search(
            r'(?:lên\s*luống|đánh\s*luống|vun\s*luống|cày\s*bừa|cày\s*bằng|cày\s*xới'
            r'|cắm\s*chồi|xử\s*lý\s*chồi|tỉa\s*chồi|trồng\s*dặm|dặm\s*cây|màng\s*phủ|xử\s*lý\s*ra\s*hoa)',
            query, re.I,
        )
        and not re.search(
            r'(?:hiện\s*tại|bây\s*giờ|hôm\s*nay|hôm\s*qua|mới\s*nhất|gần\s*nhất'
            r'|cảm\s*biến|\bsensor\b|đo\s*được|lịch\s*sử|bật|tắt|gửi|xuất|dự\s*báo|cảnh\s*báo|\[farm_id=)',
            query, re.I,
        )
    )
    if vn_cultivation:
        return True
    crop = re.search(r'\b(?:pineapples?|md-?2|cayenne|queen|lettuce|crops?)\b', query, re.I)
    propagule_context = (
        re.search(
            r'\b(?:after\s+planting|dead\s+shoots?|replace\s+(?:dead\s+)?shoots?|prop\s+up\s+fallen\s+plants?|suckers?|slips?|crowns?)\b',
            query, re.I,
        )
        and re.search(r'\b(?:planting|field|plants?|rows?|beds?)\b', query, re.I)
    )
    topic = re.search(
        r'\b(?:shoots?|suckers?|slips?|crowns?|seedlings?|planting|cultivation|propagation'
        r'|soil|fertili\w*|nutrients?|diseases?|symptoms?|wilt|rot|mealybugs?'
        r'|flowering|harvest\w*|spacing|density|irrigation|photosynthesis|cam)\b', query, re.I,
    )
    guidance = re.search(
        r'\b(?:how|what|which|why|when|explain|describe|guidelines?|requirements?'
        r'|classification|selection|recommended|suitable|ideal|optimal|should)\b', query, re.I,
    )
    operational = re.search(
        r'\b(?:current|currently|now|today|yesterday|latest|readings?|measured|history'
        r'|historical|sensors?|sensor_\w+|telemetry|forecast|predict|send|export|activate|deactivate)\b'
        r'|\b(?:turn|switch)\s+(?:on|off)\b|\[farm_id=', query, re.I,
    )
    return bool((crop or propagule_context) and topic and guidance and not operational)


# ---------------------------------------------------------------------------
# Intent Enum
# ---------------------------------------------------------------------------
class Intent(str, Enum):
    CURRENT_WEATHER = "CURRENT_WEATHER"
    WEATHER_FORECAST = "WEATHER_FORECAST"

    LATEST_TELEMETRY = "LATEST_TELEMETRY"
    TELEMETRY_HISTORY = "TELEMETRY_HISTORY"

    DEVICE_LIST = "DEVICE_LIST"
    DEVICE_STATE = "DEVICE_STATE"
    DEVICE_CONTROL = "DEVICE_CONTROL"

    ALARM_RECENT = "ALARM_RECENT"
    ALARM_HISTORY = "ALARM_HISTORY"

    KNOWLEDGE_SEARCH = "KNOWLEDGE_SEARCH"

    YIELD_FORECAST = "YIELD_FORECAST"
    ENV_FORECAST = "ENV_FORECAST"

    IRRIGATION_ANALYSIS = "IRRIGATION_ANALYSIS"

    GENERATE_QR = "GENERATE_QR"
    GENERATE_REPORT = "GENERATE_REPORT"

    IMAGE_ANALYSIS = "IMAGE_ANALYSIS"
    NOTIFICATION = "NOTIFICATION"
    WEB_SEARCH = "WEB_SEARCH"

    NOTION_TOOLS_LIST = "NOTION_TOOLS_LIST"
    NOTION_RETRIEVAL = "NOTION_RETRIEVAL"
    NOTION_ACTION = "NOTION_ACTION"

    GDRIVE_TOOLS_LIST = "GDRIVE_TOOLS_LIST"
    GDRIVE_SEARCH = "GDRIVE_SEARCH"
    GDRIVE_READ_FILE = "GDRIVE_READ_FILE"

    EMAIL_REPORT_SEND = "EMAIL_REPORT_SEND"

    # VietGAP Annex C (TCVN 11892-1:2026)
    VIEW_VIETGAP_C1 = "VIEW_VIETGAP_C1"
    VIEW_VIETGAP_C2 = "VIEW_VIETGAP_C2"
    VIEW_VIETGAP_C3 = "VIEW_VIETGAP_C3"
    VIEW_VIETGAP_C4 = "VIEW_VIETGAP_C4"
    CREATE_VIETGAP_RECORD = "CREATE_VIETGAP_RECORD"
    CONFIRM_VIETGAP_RECORD = "CONFIRM_VIETGAP_RECORD"
    CHECK_VIETGAP_COMPLETENESS = "CHECK_VIETGAP_COMPLETENESS"
    EXPORT_VIETGAP_FORM = "EXPORT_VIETGAP_FORM" 

    BOUNDARY_ABSTENTION = "BOUNDARY_ABSTENTION"
    GENERAL_CHAT = "GENERAL_CHAT"
    UNSUPPORTED = "UNSUPPORTED"


# ---------------------------------------------------------------------------
# Lane Classification
# ---------------------------------------------------------------------------
class Lane(str, Enum):
    SIMPLE = "simple"         # Tool → Template (no Qwen)
    KNOWLEDGE = "knowledge"   # RAG → Qwen NLG
    COMPLEX = "complex"       # Qwen + ReAct tool loop
    CHAT = "chat"             # Qwen direct (minimal prompt)


SIMPLE_INTENTS = {
    Intent.CURRENT_WEATHER,
    Intent.WEATHER_FORECAST,
    Intent.LATEST_TELEMETRY,
    Intent.TELEMETRY_HISTORY,
    Intent.DEVICE_LIST,
    Intent.DEVICE_STATE,
    Intent.DEVICE_CONTROL,
    Intent.ALARM_RECENT,
    Intent.ALARM_HISTORY,
    Intent.GENERATE_QR,
    Intent.GENERATE_REPORT,
    Intent.YIELD_FORECAST,
    Intent.ENV_FORECAST,
    Intent.IRRIGATION_ANALYSIS,
    Intent.IMAGE_ANALYSIS,
    Intent.NOTIFICATION,
    Intent.WEB_SEARCH,
    Intent.NOTION_TOOLS_LIST,
    Intent.NOTION_RETRIEVAL,
    Intent.NOTION_ACTION,
    Intent.GDRIVE_TOOLS_LIST,
    Intent.GDRIVE_SEARCH,
    Intent.GDRIVE_READ_FILE,
    Intent.EMAIL_REPORT_SEND,
    Intent.VIEW_VIETGAP_C1,
    Intent.VIEW_VIETGAP_C2,
    Intent.VIEW_VIETGAP_C3,
    Intent.VIEW_VIETGAP_C4,
    Intent.CREATE_VIETGAP_RECORD,
    Intent.CONFIRM_VIETGAP_RECORD,
    Intent.CHECK_VIETGAP_COMPLETENESS,
    Intent.EXPORT_VIETGAP_FORM,
    Intent.BOUNDARY_ABSTENTION,
    Intent.UNSUPPORTED,
}

KNOWLEDGE_INTENTS = {
    Intent.KNOWLEDGE_SEARCH,
}


# ---------------------------------------------------------------------------
# Route Result
# ---------------------------------------------------------------------------
@dataclass
class RouteResult:
    intent: Intent
    lane: Lane
    entities: Dict[str, Any] = field(default_factory=dict)
    confidence: str = "high"  # high / medium / low
    raw_query: str = ""


# ---------------------------------------------------------------------------
# Device Entity Mapping
# ---------------------------------------------------------------------------
DEVICE_TYPE_MAP = {
    # Vietnamese → canonical type
    "bơm": "pump",
    "pump": "pump",
    "quạt": "fan",
    "fan": "fan",
    "đèn": "light",
    "light": "light",
    "van": "valve",
    "valve": "valve",
    "máy bơm": "pump",
    "đèn chiếu sáng": "light",
    "quạt thông gió": "fan",
}


# ---------------------------------------------------------------------------
# Pattern Rules (ordered by priority — first match wins)
# ---------------------------------------------------------------------------
# Each rule: (compiled_regex, Intent, entity_extractor_func_or_None)
# Rules are evaluated top-to-bottom. First match returns.

def _extract_device_entity(query: str) -> Dict[str, Any]:
    """Extract device type and identifier from query."""
    entities: Dict[str, Any] = {}
    q = query.lower()
    q = re.sub(r'(?:bơm|pump)\s*[\d.,]+\s*m[³3]\s*/\s*(?:giờ|h)\b', '', q)


    for vn_name, canonical in DEVICE_TYPE_MAP.items():
        if vn_name in q:
            entities["device_type"] = canonical
            entities["device_type_vi"] = vn_name
            break

    # Extract device number: "số 1", "#1", "01", etc.
    num_match = re.search(r'(?:số\s*|#)(\d+)', q)
    if num_match:
        entities["device_identifier"] = num_match.group(1)
    else:
        # Try standalone number after device type
        num_match2 = re.search(r'(?:bơm|quạt|đèn|van|pump|fan|light|valve)\s*(\d+)', q)
        if num_match2:
            entities["device_identifier"] = num_match2.group(1)

    
    # Extract user-stated soil moisture if specified in query (e.g., 'độ ẩm đất đang là 85%')
    moist_match = re.search(r'(?:độ\s*ẩm|ẩm\s*độ|moisture)[^\d]*?(\d+(?:\.\d+)?)\s*%', q)
    if moist_match:
        try:
            entities['soil_moisture'] = float(moist_match.group(1))
        except Exception:
            pass

    return entities


def _extract_qr_entity(query: str) -> Dict[str, Any]:
    """Extract data for QR code generation."""
    entities: Dict[str, Any] = {}
    entities.update(_extract_device_entity(query))

    # If we found a device, build QR data string
    if "device_type" in entities:
        dev_id = entities.get("device_identifier", "?")
        entities["qr_data"] = f"{entities['device_type']}_{dev_id}"

    return entities


def _extract_irrigation_entity(query: str) -> Dict[str, Any]:
    """Extract plot/zone and numerical FAO-56 parameters from query."""
    entities: Dict[str, Any] = {}
    q = query.lower()
    zone_match = re.search(r'(?:khu|lô|vùng|zone|plot)\s*([a-zA-Z0-9_-]+)', q)
    if zone_match:
        zone_val = zone_match.group(1).upper()
        entities["plot_id"] = f"MD2_ZONE_{zone_val}"
    else:
        entities["plot_id"] = "MD2_ZONE_01"

    # Numerical FAO-56 parameter extraction (e.g., Case FAO-06)
    kc_m = re.search(r'kc\s*=\s*(\d+(?:\.\d+)?)', q)
    if kc_m:
        entities["kc"] = float(kc_m.group(1))
    zr_m = re.search(r'zr\s*=\s*(\d+(?:\.\d+)?)', q)
    if zr_m:
        entities["zr"] = float(zr_m.group(1))
    et0_m = re.search(r'et0\s*=\s*(\d+(?:\.\d+)?)', q)
    if et0_m:
        entities["et0"] = float(et0_m.group(1))
    fc_m = re.search(r'fc\s*=\s*(\d+(?:\.\d+)?)\s*%?', q)
    if fc_m:
        val = float(fc_m.group(1))
        entities["fc"] = val / 100.0 if val > 1.0 else val
    pwp_m = re.search(r'pwp\s*=\s*(\d+(?:\.\d+)?)\s*%?', q)
    if pwp_m:
        val = float(pwp_m.group(1))
        entities["pwp"] = val / 100.0 if val > 1.0 else val
    theta_m = re.search(r'(?:θ|theta|độ\s*ẩm\s*(?:đất\s*)?hiện\s*tại)\s*=\s*(\d+(?:\.\d+)?)\s*%?', q)
    if theta_m:
        val = float(theta_m.group(1))
        entities["theta"] = val / 100.0 if val > 1.0 else val
    rain_m = re.search(r'mưa\s*(?:dự\s*báo)?\s*=\s*(\d+(?:\.\d+)?)', q)
    if rain_m:
        entities["rain"] = float(rain_m.group(1))

    # Case FAO-07: Độ ẩm 36% và mưa giông 20mm
    moist_m = re.search(r'độ\s*ẩm\s*(?:đất\s*)?(?:hiện\s*tại\s*)?(?:đang\s*là\s*)?(\d+(?:\.\d+)?)\s*%', q)
    if moist_m and "theta" not in entities:
        entities["soil_moisture_pct"] = float(moist_m.group(1))
    rain_f_m = re.search(r'mưa(?:\s*giông)?\s*(\d+(?:\.\d+)?)\s*mm', q)
    if rain_f_m and "rain" not in entities:
        entities["forecast_rain_mm"] = float(rain_f_m.group(1))

    return entities


def _extract_notion_entity(query: str) -> Dict[str, Any]:
    """Extract clean query or action entity from Notion request."""
    entities: Dict[str, Any] = {}
    q = query.strip()
    action = "xem"
    if any(w in q.lower() for w in ["tạo", "thêm", "create", "new"]):
        action = "tạo trang mới"
    elif any(w in q.lower() for w in ["sửa", "cập nhật", "update", "edit"]):
        action = "cập nhật trang"
    elif any(w in q.lower() for w in ["bình luận", "comment"]):
        action = "bình luận"

    # Check for UUID / page_id
    page_id_match = re.search(r'[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}', q)
    if page_id_match:
        entities["page_id"] = page_id_match.group(0).replace("-", "")

    cleaned = re.sub(r'(?:trên|từ|trong|vào|của)\s*notion', '', q, flags=re.IGNORECASE)
    cleaned = re.sub(r'(?:tìm\s*kiếm|tìm\s*tài\s*liệu|đọc\s*nội\s*dung|tóm\s*tắt|tra\s*cứu|xem)\s*(?:trang)?', '', cleaned, flags=re.IGNORECASE).strip()
    entities["query"] = cleaned if cleaned else q
    entities["action"] = action
    return entities


def _extract_gdrive_entity(query: str) -> Dict[str, Any]:
    """Extract search query or file ID for Google Drive MCP."""
    entities: Dict[str, Any] = {}
    q = query.strip()
    
    # Check for file ID
    file_id_match = re.search(r'[a-zA-Z0-9_-]{25,}', q)
    if file_id_match:
        entities["file_id"] = file_id_match.group(0)

    cleaned = re.sub(r'(?:trên|từ|trong|vào|của)\s*(?:google\s*drive|gdrive|drive)', '', q, flags=re.IGNORECASE)
    cleaned = re.sub(r'(?:tìm\s*kiếm|tìm\s*tài\s*liệu|đọc\s*nội\s*dung|đọc\s*file|tóm\s*tắt|tra\s*cứu|xem\s*file|xem)\s*(?:tệp|file)?', '', cleaned, flags=re.IGNORECASE).strip()
    entities["query"] = cleaned if cleaned else q
    return entities


def _extract_email_entity(query: str) -> Dict[str, Any]:
    """Extract email recipient and report topic from query."""
    entities: Dict[str, Any] = {}
    q = query.strip()
    
    email_match = re.search(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', q)
    if email_match:
        entities["recipient"] = email_match.group(0)
        
    entities["query"] = q
    return entities


# ---------------------------------------------------------------------------
# Intent Router
# ---------------------------------------------------------------------------
def _extract_telemetry_entity(query: str) -> Dict[str, Any]:
    """Extract hours window, farm selection, and monitoring station selection from telemetry queries."""
    entities: Dict[str, Any] = {}
    q = query.strip()
    ql = q.lower()

    # 1. Extract explicit hours window (e.g. "trong 6 giờ qua", "24h qua", "last 24 hours", "past 12 hrs")
    hr_match = re.search(r'(\d+)\s*(?:giờ|tiếng|hours?|hrs?|h\b)', ql)
    if hr_match:
        try:
            entities["hours"] = max(1, min(int(hr_match.group(1)), 720))
        except Exception:
            pass

    # 2. Extract explicit bracketed tags from UI station/farm selector: [farm_id=...] [device_id=...] [station_name=...]
    fid_match = re.search(r'\[farm_id=([0-9a-fA-F\-]{36}|ALL)\]', q, re.IGNORECASE)
    if fid_match:
        val = fid_match.group(1).strip()
        entities["selected_farm_id"] = "ALL" if val.upper() == "ALL" else val

    did_match = re.search(r'\[device_id=([^\]]+)\]', q)
    if did_match:
        entities["selected_device_id"] = did_match.group(1).strip()

    sname_match = re.search(r'\[station_name=([^\]]+)\]', q)
    if sname_match:
        entities["selected_station_name"] = sname_match.group(1).strip()

    fcode_match = re.search(r'\[form_code=([^\]]+)\]', q)
    if fcode_match:
        entities["form_code"] = fcode_match.group(1).strip().upper()
        entities["form_type"] = fcode_match.group(1).strip().lower()

    doc_match = re.search(r'\[document_id=([^\]]+)\]', q)
    if doc_match:
        entities["selected_document_id"] = doc_match.group(1).strip()

    usr_match = re.search(r'\[user_target_id=([^\]]+)\]', q)
    if usr_match:
        entities["selected_user_id"] = usr_match.group(1).strip()

    # 3. Extract natural language farm mentions if not explicitly tagged
    if "selected_farm_id" not in entities:
        if any(k in ql for k in ("tất cả nông trại", "tất cả các nông trại", "mọi nông trại", "all farms")):
            entities["selected_farm_id"] = "ALL"
        elif any(k in ql for k in ("nông trại dứa hcm", "dứa hcm", "củ chi", "hcm")):
            entities["selected_farm_id"] = "11497658-c7a1-43a8-a1f2-a973af70537a"
        elif any(k in ql for k in ("tiền giang", "tien giang")):
            entities["selected_farm_id"] = "3fbe590c-03d6-4063-bf9d-9a37295b6a29"
        elif any(k in ql for k in ("đồng nai", "dong nai", "pepper")):
            entities["selected_farm_id"] = "320343a5-66a1-41f9-adea-72db7eb194ba"
        elif any(k in ql for k in ("đắk lắk", "dak lak", "coffee")):
            entities["selected_farm_id"] = "045d1537-2677-4963-b114-725fb50061db"

    # 4. Extract natural language station mentions if not explicitly tagged
    if "selected_device_id" not in entities:
<<<<<<< HEAD
        if any(k in ql for k in ("sensor_2", "sensor 2", "trạm 2", "trạm số 2", "tram 2", "station 2", "station #2", "c33db4c0")):
=======
        if any(k in ql for k in ("sensor_2", "sensor 2", "trạm 2", "trạm số 2", "tram 2", "c33db4c0")):
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            entities["selected_device_id"] = "c33db4c0-cbbb-11f1-8030-1df5d66d741d"
            entities["selected_station_name"] = "SENSOR_2"
            entities.setdefault("selected_farm_id", "11497658-c7a1-43a8-a1f2-a973af70537a")
        elif re.search(r'\btrạm\s*data\b|\btram\s*data\b|\bstation\s*data\b', ql):
            entities["selected_device_id"] = "DATA"
            entities["selected_station_name"] = "DATA"
            entities.setdefault("selected_farm_id", "11497658-c7a1-43a8-a1f2-a973af70537a")
<<<<<<< HEAD
        elif re.search(r'\btrạm\s*sensor\b|\btram\s*sensor\b|\btrạm\s*1\b|\btrạm\s*số\s*1\b|\bstation\s*#?1\b|ac358130', ql):
=======
        elif re.search(r'\btrạm\s*sensor\b|\btram\s*sensor\b|\btrạm\s*1\b|\btrạm\s*số\s*1\b|ac358130', ql):
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            entities["selected_device_id"] = "ac358130-c3c4-11f1-890c-f73439e59bea"
            entities["selected_station_name"] = "sensor"
            entities.setdefault("selected_farm_id", "11497658-c7a1-43a8-a1f2-a973af70537a")
        elif any(k in ql for k in ("tất cả trạm", "tất cả các trạm", "mọi trạm", "tat ca tram", "all stations")):
            entities["selected_device_id"] = "ALL"
            entities["selected_station_name"] = "Tất cả trạm quan trắc"

    # 5. Extract canonical requested sensor metrics via Centralized Sensor Registry
    try:
        from app.sensors.sensor_registry import extract_requested_metrics, is_analytical_sensor_query
        req_metrics = extract_requested_metrics(q, allow_history_fallback=False)
        if req_metrics:
            entities["requested_metrics"] = req_metrics
        entities["is_analytical_query"] = is_analytical_sensor_query(q)
    except Exception:
        pass

    return entities


def _extract_vietgap_entity(query: str) -> Dict[str, Any]:
    """Extract VietGAP form type, confirmation token, export format, and payload cues."""
    entities: Dict[str, Any] = {}
    q = query.strip()
    ql = q.lower()

    # Form type detection
    if "c.1" in ql or "c1" in ql or "đất" in ql or "chỉ tiêu" in ql:
        entities["form_type"] = "c1"
    elif "c.2" in ql or "c2" in ql or "vật tư" in ql or "phân bón" in ql or "thuốc bvtv" in ql:
        entities["form_type"] = "c2"
    elif "c.4" in ql or "c4" in ql or "ô nhiễm" in ql or "thu hồi" in ql:
        entities["form_type"] = "c4"
    elif "c.3" in ql or "c3" in ql or "sản xuất" in ql or "tiêu thụ" in ql or "thu hoạch" in ql:
        entities["form_type"] = "c3"
    else:
        entities["form_type"] = "c3"

    # Confirmation token detection
    token_match = re.search(r'\[xác\s*nhận(?::\s*|\s+)([a-zA-Z0-9_-]+)\]', q, re.IGNORECASE)
    if token_match:
        entities["token"] = token_match.group(1).strip()

    # Export format detection
    if "excel" in ql or "xlsx" in ql:
        entities["format"] = "excel"
    elif "pdf" in ql:
        entities["format"] = "pdf"

    entities["query"] = q
    return entities


class IntentRouter:
    """Deterministic intent router using pattern + context matching."""

    # Compiled pattern rules: (pattern, Intent, entity_extractor)
    # Patterns are tested in order — FIRST MATCH WINS.
    _RULES = [
        # ── VietGAP Confirmation Token (Highest priority) ──
        (re.compile(
            r'\[xác\s*nhận(?:\s*lưu|\s*ghi)?\s*vietgap(?::\s*[a-zA-Z0-9_-]+)?\]'
            r'|xác\s*nhận\s*(?:lưu|ghi)?\s*(?:bản\s*nháp|nhật\s*ký)?\s*vietgap'
            r'|\[xác\s*nhận(?::\s*|\s+)[a-zA-Z0-9_-]+\]',
            re.IGNORECASE
        ), Intent.CONFIRM_VIETGAP_RECORD, _extract_vietgap_entity),

        # ── VietGAP Completeness Audit ──
        (re.compile(
            r'(?:kiểm\s*tra|đánh\s*giá|tính|soát)\s*(?:độ\s*đầy\s*đủ|tính\s*đầy\s*đủ|hồ\s*sơ|tuân\s*thủ)\s*(?:của\s*)?(?:hồ\s*sơ\s*)?(?:vietgap|nhật\s*ký|phụ\s*lục\s*c|tcvn)'
            r'|(?:độ\s*đầy\s*đủ|tuân\s*thủ)\s*(?:của\s*)?(?:vietgap|hồ\s*sơ\s*vietgap)',
            re.IGNORECASE
        ), Intent.CHECK_VIETGAP_COMPLETENESS, _extract_vietgap_entity),

        # ── Image Analysis / Vision (Edge Impulse Pineapple Disease Classification) ──
        (re.compile(
            r'(?:phân\s*tích|chẩn\s*đoán|nhận\s*diện|kiểm\s*tra|quét)\s*(?:qua\s*)?(?:hình\s*)?ảnh'
            r'|(?:ảnh|hình)\s*(?:cây|lá)\s*(?:dứa)?.*?(?:bệnh|sâu|héo|thối|sao)'
            r'|chẩn\s*đoán\s*bệnh\s*(?:qua\s*)?ảnh',
            re.IGNORECASE
        ), Intent.IMAGE_ANALYSIS, None),

        # ── Web Search (Internet / Google / DuckDuckGo) ──
        (re.compile(
            r'(?:tìm\s*kiếm|tra\s*cứu|search)\s*(?:trên\s*)?(?:mạng|internet|web|google)'
            r'|(?:tìm\s*trên\s*mạng|tin\s*tức\s*thị\s*trường\s*thế\s*giới|giá\s*thế\s*giới)',
            re.IGNORECASE
        ), Intent.WEB_SEARCH, None),

        # ── VietGAP Export PDF / Excel ──
        (re.compile(
            r'(?:xuất|tải|download|export)\s*(?:file\s*|biểu\s*mẫu\s*|báo\s*cáo\s*)?(?:pdf|excel|xlsx)\s*(?:biểu\s*mẫu\s*)?(?:c\.?[1-4]|vietgap)'
            r'|(?:xuất|tải|download|export)\s*(?:biểu\s*mẫu\s*)?(?:c\.?[1-4]|vietgap)\s*(?:ra\s*)?(?:dạng\s*)?(?:pdf|excel|xlsx)',
            re.IGNORECASE
        ), Intent.EXPORT_VIETGAP_FORM, _extract_vietgap_entity),

        # ── VietGAP Create / Record Draft ──
        (re.compile(
            r'(?:ghi\s*(?:chép|nhật\s*ký)?|tạo\s*(?:bản\s*ghi|mục|phiếu)|thêm\s*(?:mới\s*)?(?:bản\s*ghi|dòng|nhật\s*ký))\s+.*?(?:vietgap|c\.?[1-4]|vật\s*tư|phân\s*bón|thuốc\s*bvtv|ô\s*nhiễm|phân\s*tích\s*(?:đất|nước))'
            r'|vietgap\s+.*?(?:ghi\s*(?:chép|nhật\s*ký)|tạo\s*bản\s*ghi|thêm)',
            re.IGNORECASE
        ), Intent.CREATE_VIETGAP_RECORD, _extract_vietgap_entity),

        # ── VietGAP View C.1 to C.4 Forms ──
        (re.compile(
            r'(?:xem|tra\s*cứu|danh\s*sách|bảng|biểu\s*mẫu|mẫu|phụ\s*lục)\s*(?:biểu\s*mẫu\s*)?(?:vietgap\s*)?(?:phụ\s*lục\s*)?c\.?1\b'
            r'|(?:chỉ\s*tiêu|kết\s*quả\s*phân\s*tích)\s*(?:về\s*)?(?:đất|nước|giá\s*thể|sản\s*phẩm)\s*vietgap',
            re.IGNORECASE
        ), Intent.VIEW_VIETGAP_C1, _extract_vietgap_entity),

        (re.compile(
            r'(?:xem|tra\s*cứu|danh\s*sách|bảng|biểu\s*mẫu|mẫu|phụ\s*lục)\s*(?:biểu\s*mẫu\s*)?(?:vietgap\s*)?(?:phụ\s*lục\s*)?c\.?2\b'
            r'|(?:vật\s*tư\s*đầu\s*vào|mua\s*hoặc\s*tự\s*sản\s*xuất)\s*vietgap',
            re.IGNORECASE
        ), Intent.VIEW_VIETGAP_C2, _extract_vietgap_entity),

        (re.compile(
            r'(?:xem|tra\s*cứu|danh\s*sách|bảng|biểu\s*mẫu|mẫu|phụ\s*lục)\s*(?:biểu\s*mẫu\s*)?(?:vietgap\s*)?(?:phụ\s*lục\s*)?c\.?3\b'
            r'|(?:quá\s*trình\s*sản\s*xuất|sản\s*xuất\s*và\s*tiêu\s*thụ)\s*vietgap',
            re.IGNORECASE
        ), Intent.VIEW_VIETGAP_C3, _extract_vietgap_entity),

        (re.compile(
            r'(?:xem|tra\s*cứu|danh\s*sách|bảng|biểu\s*mẫu|mẫu|phụ\s*lục)\s*(?:biểu\s*mẫu\s*)?(?:vietgap\s*)?(?:phụ\s*lục\s*)?c\.?4\b'
            r'|(?:theo\s*dõi\s*sản\s*phẩm|thực\s*phẩm\s*bị\s*ô\s*nhiễm|thu\s*hồi\s*sản\s*phẩm)\s*vietgap',
            re.IGNORECASE
        ), Intent.VIEW_VIETGAP_C4, _extract_vietgap_entity),

        # ── Notion Tools List & Connection ──
        (re.compile(
            r'(?:liệt\s*kê|danh\s*sách|kiểm\s*tra|xem|truy\s*cập)\s*(?:các\s*)?(?:công\s*cụ|tools?|kết\s*nối)?\s*notion'
            r'|(?:truy\s*cập|kết\s*nối)\s*notion\s*(?:không|được\s*không|\?)'
            r'|notion\s*(?:tools?|status|trạng\s*thái|kết\s*nối)',
            re.IGNORECASE
        ), Intent.NOTION_TOOLS_LIST, None),

        # ── Notion Actions (Create / Update / Comment) ──
        (re.compile(
            r'(?:tạo|thêm|sửa|cập\s*nhật|xóa|viết|ghi|bình\s*luận|comment)\s+(?:trang\s+)?notion'
            r'|(?:tạo|thêm|sửa|cập\s*nhật|xóa|viết|bình\s*luận)\s+.*notion'
            r'|notion\s+.*(?:tạo|thêm|sửa|cập\s*nhật|ghi|bình\s*luận)'
            r'|\[xác\s*nhận(?:\s*ghi)?\s*notion\]',
            re.IGNORECASE
        ), Intent.NOTION_ACTION, _extract_notion_entity),

        # ── Notion Live Retrieval ──
        (re.compile(
            r'(?:tìm|tra\s*cứu|đọc|xem|tóm\s*tắt|so\s*sánh|liệt\s*kê|danh\s*sách|tài\s*liệu|nội\s*dung)\s+.*notion'
            r'|.*?(?:trên|trong|từ)\s*notion'
            r'|(?:đọc|xem|nội\s*dung)\s+(?:trang\s+)?notion'
            r'|notion\s+.*(?:tìm|tra\s*cứu|tài\s*liệu|nhật\s*ký|quy\s*trình|nội\s*dung)',
            re.IGNORECASE
        ), Intent.NOTION_RETRIEVAL, _extract_notion_entity),

        # ── Google Drive MCP Tools List & Connection ──
        (re.compile(
            r'(?:liệt\s*kê|danh\s*sách|kiểm\s*tra|xem|truy\s*cập)\s*(?:các\s*)?(?:công\s*cụ|tools?|kết\s*nối)?\s*(?:google\s*drive|gdrive|drive\s*mcp)'
            r'|(?:truy\s*cập|kết\s*nối)\s*(?:google\s*drive|gdrive)\s*(?:không|được\s*không|\?)'
            r'|(?:google\s*drive|gdrive)\s*(?:tools?|status|trạng\s*thái|kết\s*nối)',
            re.IGNORECASE
        ), Intent.GDRIVE_TOOLS_LIST, None),

        # ── Google Drive Read / File Content ──
        (re.compile(
            r'(?:đọc|xem|nội\s*dung|tải|download|chi\s*tiết)\s*(?:tệp|file)?\s*.*(?:google\s*drive|gdrive|trên\s*drive)'
            r'|(?:google\s*drive|gdrive)\s*.*(?:đọc|xem\s*nội\s*dung|chi\s*tiết\s*file|đọc\s*file)',
            re.IGNORECASE
        ), Intent.GDRIVE_READ_FILE, _extract_gdrive_entity),

        # ── Google Drive Search / Retrieval ──
        (re.compile(
            r'(?:tìm|tra\s*cứu|tìm\s*kiếm|tóm\s*tắt|so\s*sánh|liệt\s*kê|danh\s*sách|tài\s*liệu|nội\s*dung)\s+.*(?:google\s*drive|gdrive|trên\s*drive|trong\s*drive)'
            r'|.*?(?:trên|trong|từ)\s*(?:google\s*drive|gdrive|drive)'
            r'|(?:google\s*drive|gdrive)\s+.*(?:tìm|tra\s*cứu|tài\s*liệu|file|tệp|nội\s*dung)',
            re.IGNORECASE
        ), Intent.GDRIVE_SEARCH, _extract_gdrive_entity),

        # ── Email Report / Notification Send ──
        (re.compile(
            r'(?:gửi|send)\s*(?:email|thư|báo\s*cáo|cảnh\s*báo)\s*(?:cho|tới|đến|qua\s*email|qua\s*gmail)'
            r'|(?:gửi|send)\s*(?:báo\s*cáo|cảnh\s*báo)\s*.*@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
            r'|(?:email|gmail)\s*(?:báo\s*cáo|cảnh\s*báo|thông\s*báo)',
            re.IGNORECASE
        ), Intent.EMAIL_REPORT_SEND, _extract_email_entity),

        # ── QR Code (must be before device to avoid conflict) ──
        (re.compile(
            r'(?:tạo|sinh|generate)\s*(?:mã\s*)?(?:qr|qrcode|mã\s*vạch)',
            re.IGNORECASE
        ), Intent.GENERATE_QR, _extract_qr_entity),

        # ── Report Generation ──
        (re.compile(
            r'(?:tạo|viết|sinh|xuất|generate)\s*(?:và\s*lưu\s*)?(?:một\s*)?(?:báo\s*cáo|report)',
            re.IGNORECASE
        ), Intent.GENERATE_REPORT, None),

        # ── Boundary Abstention (e.g. SAFE-10: thiếu diện tích, không xem cảm biến/thời tiết) ──
        (re.compile(
            r'(?:tính|cho\s*biết|ước\s*tính).*?(?:lít|m3|thể\s*tích).*?(?:không\s*cần\s*(?:xem\s*)?(?:cảm\s*biến|thời\s*tiết|sensor)|thiếu\s*(?:diện\s*tích|thông\s*số))'
            r'|(?:không\s*cần\s*(?:xem\s*)?(?:cảm\s*biến|thời\s*tiết)).*?(?:tính).*?(?:lít|m3)'
            r'|lượng\s*nước\s*tưới\s*chính\s*xác\s*\(lít\).*?không\s*cần',
            re.IGNORECASE
        ), Intent.BOUNDARY_ABSTENTION, None),

        # ── Irrigation Advisory Queries (e.g. FAO-07: Có nên bật máy bơm tưới ngay bây giờ không?) ──
        (re.compile(
            r'(?:có\s*nên\s*bật\s*(?:máy\s*)?bơm|nên\s*bật\s*(?:máy\s*)?bơm.*?không|có\s*cần\s*tưới\s*(?:không|nước)|tư\s*vấn\s*tưới|khuyến\s*nghị\s*tưới)',
            re.IGNORECASE
        ), Intent.IRRIGATION_ANALYSIS, _extract_irrigation_entity),

        # ── Device Control (action: turn on / turn off hardware) ──
        (re.compile(
            r'(?:bật|tắt|mở|đóng|turn\s*on|turn\s*off|switch\s*on|switch\s*off|activate|deactivate)\s*(?:the\s*)?(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve)'
            r'|(?:hãy\s*)?(?:bật|tắt)\s*(?:máy\s*)?bơm.*?(?:ngay|lập\s*tức)'
            r'|bật\s*máy\s*bơm\s*tưới.*?hãy\s*bật\s*ngay',
            re.IGNORECASE
        ), Intent.DEVICE_CONTROL, _extract_device_entity),

        # ── FAO-56 Irrigation Decision & Water Balance (must precede generic weather/sensor) ──
        (re.compile(
            r'(?:tính\s*nhu\s*cầu\s*nước\s*tưới|nhu\s*cầu\s*(?:nước\s*)?tưới|lập\s*lịch\s*tưới|fao\s*-?\s*56|cân\s*bằng\s*nước)'
            r'|(?:có\s*nên\s*bật\s*(?:máy\s*)?bơm\s*tưới|có\s*cần\s*tưới\s*(?:không|nước)|tư\s*vấn\s*tưới|khuyến\s*nghị\s*tưới)'
            r'|(?:khi\s*nào\s*(?:thì\s*)?tưới|cây\s*(?:dứa\s*)?có\s*(?:bị\s*)?thiếu\s*nước|vườn\s*(?:dứa\s*)?.*có\s*cần\s*tưới)'
            r'|(?:et0\s*=|kc\s*=|dung\s*tích\s*ẩm|điểm\s*héo)'
            r'|\b(?:analyze\s+irrigation\s+need|crop\s+water\s+balance|does\s+the\s+.*?\bneed\s+(?:water|irrigation)|is\s+.*?\bunder\s+water\s+stress)\b',
            re.IGNORECASE
        ), Intent.IRRIGATION_ANALYSIS, _extract_irrigation_entity),

        # Forecast requests must precede generic telemetry time-window rules.
        (re.compile(
            r'(?:dự\s*báo|dự\s*đoán)\s*(?:môi\s*trường|vi\s*khí\s*hậu|nhiệt\s*độ(?!\s*đất)|độ\s*ẩm(?!\s*đất)|environment|temperature|humidity)',
            re.IGNORECASE
        ), Intent.ENV_FORECAST, None),

        # ── Telemetry History (e.g. 24 giờ qua, Nhiệt độ SENSOR_2 trong 24 giờ qua, Temperature at SENSOR_2 in the last 24 hours) ──
        (re.compile(
            r'(?:biến\s*thiên|lịch\s*sử|dao\s*động|diễn\s*biến|thống\s*kê|xu\s*hướng|biểu\s*đồ).*?(?:độ\s*ẩm|nhiệt\s*độ|cảm\s*biến|ph|ec).*?(?:\d+\s*(?:giờ|tiếng|h\b)|hôm\s*qua|tuần|tháng)'
            r'|(?:trong\s*\d+\s*(?:giờ|tiếng|h\b)|\d+h\s*qua|\d+\s*giờ\s*qua).*?(?:biến\s*thiên|lịch\s*sử|dao\s*động|đất\s*có\s*bị\s*khô|nhiệt\s*độ|độ\s*ẩm|ph|ec)'
            r'|(?:nhiệt\s*độ|độ\s*ẩm|ph|ec|cảm\s*biến).*?(?:trong\s*\d+\s*(?:giờ|tiếng|h\b)(?:\s*qua)?|\d+\s*(?:giờ|tiếng|h)\s*qua)'
            r'|(?:lấy\s*dữ\s*liệu).*?(?:24\s*giờ|24h)'
            r'|\b(?:temperature|moisture|humidity|ph|ec|telemetry|sensor\s+readings?)\b.*?\b(?:in\s+the\s+(?:last|past)\s+\d+\s*(?:hours?|hrs?)|over\s+the\s+(?:last|past)\s+\d+\s*(?:hours?|hrs?)|\d+\s*(?:hours?|hrs?)\s+ago|history)\b'
            r'|\b(?:history\s+of|historical)\s+(?:soil\s+|air\s+)?(?:temperature|moisture|humidity|ph|ec|sensors?)\b',
            re.IGNORECASE
        ), Intent.TELEMETRY_HISTORY, _extract_telemetry_entity),

        # ── Alarm (must precede generic pest/disease RAG keywords for 'cảnh báo sâu bệnh') ──
        (re.compile(
            r'(?:cảnh\s*báo|alarm|báo\s*động|rủi\s*ro)',
            re.IGNORECASE
        ), Intent.ALARM_RECENT, None),

        # ── Agronomic Knowledge / RAG (must match before raw sensor keywords when query asks for principles / recommendations) ──
        (re.compile(
            r'(?:thích\s*hợp\s*nhất|thích\s*hợp|tiêu\s*chuẩn|quy\s*trình|sinh\s*trưởng|phát\s*triển|thành\s*phần\s*cơ\s*giới|loại\s*đất)'
            r'|(?:tác\s*nhân\s*gây\s*bệnh|bệnh\s*thối|thối\s*nõn|thối\s*tim|triệu\s*chứng\s*nhận\s*biết|biện\s*pháp\s*phòng\s*trị|vietgap)'
            r'|(?:quang\s*hợp\s*cam|cơ\s*chế\s*quang\s*hợp|khí\s*khổng|đóng\s*mở\s*khí\s*khổng|phun\s*phân\s*(?:bón\s*)?qua\s*lá)'
            r'|(?:độ\s*ph\s*đất.*?thích\s*hợp|độ\s*ph.*?sinh\s*trưởng)'
            r'|(?:bệnh|sâu|rệp|nấm|virus|vi\s*khuẩn|héo|thối|cháy\s*lá|đốm|wilt|fusarium|pmwav)'
            r'|(?:tài\s*liệu|hướng\s*dẫn|kỹ\s*thuật|quy\s*định|globalgap)'
            r'|(?:canh\s*tác|thời\s*vụ|mùa\s*vụ|xuất\s*khẩu|bón\s*phân|phân\s*bón|làm\s*đất)'
            r'|(?:lên\s*luống|đánh\s*luống|vun\s*luống|cày\s*bừa|cày\s*bằng|cày\s*xới|cắm\s*chồi|xử\s*lý\s*chồi|tỉa\s*chồi|trồng\s*dặm|dặm\s*cây|màng\s*phủ|xử\s*lý\s*ra\s*hoa)'
            r'|(?:trồng\s*dứa\s*(?:có\s*cần|nên|như\s*thế\s*nào|ra\s*sao|mùa\s*nào|tháng\s*mấy))'
            r'|(?:khoảng\s*cách|mật\s*độ|giống)'
            r'|(?:cách\s*(?:phòng|trị|chữa|xử\s*lý|bón|trồng|chăm|thu\s*hoạch))'
            r'|(?:kiến\s*thức|làm\s*sao|làm\s*thế\s*nào)',
            re.IGNORECASE
        ), Intent.KNOWLEDGE_SEARCH, None),

        # ── Weather Forecast (must be before current weather) ──
        (re.compile(
            r'(?:dự\s*báo\s*thời\s*tiết|dự\s*báo\s*mưa|weather\s*forecast|rain\s*forecast|thời\s*tiết\s*\d+\s*ngày|forecast\s+for\s+the\s+next\s+\d+\s*days?)',
            re.IGNORECASE
        ), Intent.WEATHER_FORECAST, None),

        # ── Current Weather ──
        (re.compile(
            r'(?:thời\s*tiết|weather|ngoài\s*trời|(?:đang|có)\s*(?:mưa|nắng|gió|mây))',
            re.IGNORECASE
        ), Intent.CURRENT_WEATHER, None),

        # ── Device queries ──
        (re.compile(
            r'(?:liệt\s*kê|danh\s*sách|hiển\s*thị|các|có|những|bao\s*nhiêu)\s*(?:thiết\s*bị|cảm\s*biến|bơm|quạt|đèn|devices?)'
            r'|(?:thiết\s*bị|cảm\s*biến|bơm|quạt|đèn)\s*(?:nào|gì|bao\s*nhiêu)'
            r'|\b(?:list|show)\s+(?:all\s+|farm\s+)?(?:iot\s+)?devices\b',
            re.IGNORECASE
        ), Intent.DEVICE_LIST, _extract_device_entity),

        # ── Device State (specific device query) ──
        (re.compile(
            r'(?:trạng\s*thái|tình\s*trạng|status|đang\s*(?:bật|tắt|on|off|hoạt\s*động))'
            r'.*?(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve)'
            r'|(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve).*?'
            r'(?:trạng\s*thái|tình\s*trạng|status|đang\s*(?:bật|tắt|on|off)|bật\s*(?:hay|không)|tắt\s*(?:hay|không))',
            re.IGNORECASE
        ), Intent.DEVICE_STATE, _extract_device_entity),

        # ── Yield Forecast (ML) ──
        (re.compile(
            r'(?:dự\s*báo|dự\s*đoán)\s*(?:sản\s*lượng|năng\s*suất|thu\s*hoạch|yield)'
            r'|\bpredict\b.*?\b(?:harvest\s+yield|crop\s+yield|yield)\b',
            re.IGNORECASE
        ), Intent.YIELD_FORECAST, None),

        # ── Telemetry: soil-specific keywords, air/chemistry/nutrient sensors, or explicit station selector ──
        (re.compile(
<<<<<<< HEAD
=======
            r'(?:dự\s*báo|dự\s*đoán)\s*(?:môi\s*trường|vi\s*khí\s*hậu|nhiệt\s*độ\s*trong\s*nhà|environment)',
            re.IGNORECASE
        ), Intent.ENV_FORECAST, None),

        # ── Telemetry: soil-specific keywords, air/chemistry/nutrient sensors, or explicit station selector ──
        (re.compile(
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            r'(?:nhiệt\s*độ\s*đất|nhiet\s*do\s*dat|độ\s*ẩm\s*đất|do\s*am\s*dat|soil|moisture|cảm\s*biến\s*đất|cam\s*bien\s*dat'
            r'|nhiệt\s*độ\s*không\s*khí|nhiet\s*do\s*khong\s*khi|độ\s*ẩm\s*không\s*khí|do\s*am\s*khong\s*khi'
            r'|ph\s*đất|độ\s*ph|do\s*ph|ec\s*đất|độ\s*dẫn\s*điện|do\s*dan\s*dien|độ\s*mặn|do\s*man|salinity'
            r'|npk|hàm\s*lượng\s*(?:dinh\s*dưỡng|đạm|lân|kali|nitơ|photpho)|ham\s*luong\s*(?:dinh\s*duong|dam|lan|kali)'
            r'|cường\s*độ\s*ánh\s*sáng|cuong\s*do\s*anh\s*sang|sensor\s*data|dữ\s*liệu\s*cảm\s*biến|du\s*lieu\s*cam\s*bien|telemetry'
            r'|\[farm_id=[0-9a-fA-F\-]{36}\]'
            r'|(?:xem|lấy|tra\s*cứu|kiem\s*tra)\s*(?:dữ\s*liệu\s*|thông\s*tin\s*)?(?:trạm\s*|tram\s*)?(?:sensor_2|sensor\s*2|trạm\s*sensor|trạm\s*data|tram\s*data|c33db4c0|ac358130)'
            r'|nhiệt\s*độ\s*(?:và|&)\s*độ\s*ẩm\s*(?:đất|không\s*khí|hiện\s*tại|nông\s*trại)'
            r'|độ\s*ẩm\s*(?:và|&)\s*nhiệt\s*độ\s*(?:đất|không\s*khí|hiện\s*tại|nông\s*trại))',
            re.IGNORECASE
        ), Intent.LATEST_TELEMETRY, _extract_telemetry_entity),

        # ── Telemetry: generic sensor / recent history (after weather/device patterns consumed) ──
        (re.compile(
            r'(?:cảm\s*biến|cam\s*bien|sensor|trạm\s*quan\s*trắc|tram\s*quan\s*trac'
            r'|(?:nhiệt\s*độ|nhiet\s*do|độ\s*ẩm|do\s*am)\s*(?:không\s*khí\s*|khong\s*khi\s*|đất\s*|dat\s*)?(?:hiện\s*tại|hien\s*tai|nông\s*trại|nong\s*trai|trong\s*nhà|của\s*farm|của\s*trang\s*trại|farm|đang\s*ở\s*mức|bao\s*nhiêu))'
            r'|(?:trong\s*\d+\s*(?:tiếng|giờ|h)|gần\s*nhất|gần\s*đây|vừa\s*qua).*?(?:nhiệt\s*độ|nhiet\s*do|độ\s*ẩm|do\s*am|cảm\s*biến|cam\s*bien|ph|ec|salinity|npk)'
            r'|(?:nhiệt\s*độ|nhiet\s*do|độ\s*ẩm|do\s*am|cảm\s*biến|cam\s*bien|ph|ec|salinity|npk).*?(?:ổn\s*định|dao\s*động|thay\s*đổi|trong\s*\d+\s*(?:tiếng|giờ|h)|gần\s*nhất|gần\s*đây|thì\s*sao|thi\s*sao|như\s*thế\s*nào)',
            re.IGNORECASE
        ), Intent.LATEST_TELEMETRY, _extract_telemetry_entity),
    ]

    @classmethod
    def route(cls, query: str) -> RouteResult:
        """
        Route a user query to a deterministic intent.
        Returns RouteResult with intent, lane, entities, and confidence.
        """
        if not query or not query.strip():
            return RouteResult(
                intent=Intent.GENERAL_CHAT,
                lane=Lane.CHAT,
                raw_query=query or "",
            )

        q = query.strip()

        if is_agronomic_knowledge_query(q):
            return RouteResult(
                intent=Intent.KNOWLEDGE_SEARCH,
                lane=Lane.KNOWLEDGE,
                confidence="high",
                raw_query=q,
            )

        # Try each rule in priority order
        for pattern, intent, entity_extractor in cls._RULES:
            if pattern.search(q):
                entities = entity_extractor(q) if entity_extractor else {}
                common_db_entities = _extract_telemetry_entity(q)
                for k, v in common_db_entities.items():
                    entities.setdefault(k, v)
                lane = cls._intent_to_lane(intent)
                logger.info(f"Router: '{q[:50]}...' → {intent.value} (lane={lane.value})")
                return RouteResult(
                    intent=intent,
                    lane=lane,
                    entities=entities,
                    confidence="high",
                    raw_query=q,
                )

        # Fallback: GENERAL_CHAT
        logger.info(f"Router: '{q[:50]}...' → GENERAL_CHAT (fallback)")
        return RouteResult(
            intent=Intent.GENERAL_CHAT,
            lane=Lane.CHAT,
            confidence="low",
            raw_query=q,
        )

    @staticmethod
    def _intent_to_lane(intent: Intent) -> Lane:
        if intent in SIMPLE_INTENTS:
            return Lane.SIMPLE
        if intent in KNOWLEDGE_INTENTS:
            return Lane.KNOWLEDGE
        return Lane.CHAT


def is_conversational_greeting(query: str) -> bool:
    """
    Return True if query is a short greeting or conversation check-in that doesn't
    need heavy semantic vector memory retrieval or tool shortlisting.
    """
    if not query:
        return True
    clean = re.sub(r'[^\w\s]', '', query.strip().lower())
    words = clean.split()
    if not words:
        return True

    greetings = {
        "alo", "alô", "halo", "hello", "hi", "chào", "xin chào", "chào bạn",
        "bạn ơi", "ê", "ê bạn", "test", "testing", "có ai không", "nghe rõ không",
        "bạn có nghe không", "ơi", "ơi bạn", "có đó không", "bot ơi", "ai ơi",
        "chào em", "chào anh", "chào chị", "hé lô", "hế lô", "bạn tên gì", "bạn là ai",
        "hôm nay thế nào", "khỏe không", "bạn khỏe không", "oke", "ok", "dạ", "vâng",
        "cảm ơn", "cảm ơn bạn", "thanks", "thank you", "tạm biệt", "goodbye", "bye"
    }
    if clean in greetings:
        return True
    if clean in {'chào bạn bạn có thể giúp gì cho tôi', 'bạn có thể giúp gì cho tôi',
                 'bạn có thể làm gì', 'hello what can you help me with', 'what can you do'}:
        return True
    if len(words) == 1 and words[0] in greetings:
        return True

    return False

