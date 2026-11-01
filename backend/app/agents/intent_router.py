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
    """Extract plot/zone and parameters for irrigation analysis."""
    entities: Dict[str, Any] = {}
    q = query.lower()
    zone_match = re.search(r'(?:khu|lô|vùng|zone|plot)\s*([a-zA-Z0-9_-]+)', q)
    if zone_match:
        zone_val = zone_match.group(1).upper()
        entities["plot_id"] = f"MD2_ZONE_{zone_val}"
    else:
        entities["plot_id"] = "MD2_ZONE_01"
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
class IntentRouter:
    """Deterministic intent router using pattern + context matching."""

    # Compiled pattern rules: (pattern, Intent, entity_extractor)
    # Patterns are tested in order — FIRST MATCH WINS.
    _RULES = [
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
            r'(?:tìm|tra\s*cứu|đọc|xem|tóm\s*tắt|so\s*sánh)\s+.*notion'
            r'|(?:đọc|xem|nội\s*dung)\s+(?:trang\s+)?notion'
            r'|notion\s+.*(?:tìm|tra\s*cứu|tài\s*liệu|nhật\s*ký|quy\s*trình)',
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
            r'(?:tìm|tra\s*cứu|tìm\s*kiếm|tóm\s*tắt|so\s*sánh)\s+.*(?:google\s*drive|gdrive|trên\s*drive|trong\s*drive)'
            r'|(?:google\s*drive|gdrive)\s+.*(?:tìm|tra\s*cứu|tài\s*liệu|file|tệp)',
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

        # ── Weather Forecast (must be before current weather) ──
        (re.compile(
            r'(?:dự\s*báo\s*thời\s*tiết|weather\s*forecast|thời\s*tiết\s*\d+\s*ngày)',
            re.IGNORECASE
        ), Intent.WEATHER_FORECAST, None),

        # ── Current Weather ──
        (re.compile(
            r'(?:thời\s*tiết|weather|ngoài\s*trời|(?:đang|có)\s*(?:mưa|nắng|gió|mây))',
            re.IGNORECASE
        ), Intent.CURRENT_WEATHER, None),

        # ── Device queries ──
        (re.compile(r'(?:liệt\s*kê|danh\s*sách|hiển\s*thị|các|có|những|bao\s*nhiêu)\s*(?:thiết\s*bị|cảm\s*biến|bơm|quạt|đèn|device)|(?:thiết\s*bị|cảm\s*biến|bơm|quạt|đèn)\s*(?:nào|gì|bao\s*nhiêu)', re.IGNORECASE), Intent.DEVICE_LIST, _extract_device_entity),

        # ── Device State (specific device query) ──
        (re.compile(
            r'(?:trạng\s*thái|tình\s*trạng|status|đang\s*(?:bật|tắt|on|off|hoạt\s*động))'
            r'.*?(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve)'
            r'|(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve).*?'
            r'(?:trạng\s*thái|tình\s*trạng|status|đang\s*(?:bật|tắt|on|off)|bật\s*(?:hay|không)|tắt\s*(?:hay|không))',
            re.IGNORECASE
        ), Intent.DEVICE_STATE, _extract_device_entity),

        # ── Device Control (action) ──
        (re.compile(
            r'(?:bật|tắt|mở|đóng|turn\s*on|turn\s*off)\s*(?:máy\s*)?(?:bơm|quạt|đèn|van|pump|fan|light|valve)',
            re.IGNORECASE
        ), Intent.DEVICE_CONTROL, _extract_device_entity),

        # ── Alarm ──
        (re.compile(
            r'(?:cảnh\s*báo|alarm|báo\s*động|rủi\s*ro)',
            re.IGNORECASE
        ), Intent.ALARM_RECENT, None),

        # ── Yield Forecast (ML) ──
        (re.compile(
            r'(?:dự\s*báo|dự\s*đoán|predict)\s*(?:sản\s*lượng|năng\s*suất|thu\s*hoạch|yield)',
            re.IGNORECASE
        ), Intent.YIELD_FORECAST, None),

        # ── Environment Forecast (LSTM in-greenhouse) ──
        (re.compile(
            r'(?:dự\s*báo|dự\s*đoán)\s*(?:môi\s*trường|vi\s*khí\s*hậu|nhiệt\s*độ\s*trong\s*nhà|environment)',
            re.IGNORECASE
        ), Intent.ENV_FORECAST, None),

        # ── Telemetry: soil-specific keywords ──
        (re.compile(
            r'(?:nhiệt\s*độ\s*đất|độ\s*ẩm\s*đất|soil|moisture|cảm\s*biến\s*đất'
            r'|ph\s*đất|ec\s*đất|npk|sensor\s*data|dữ\s*liệu\s*cảm\s*biến'
            r'|nhiệt\s*độ\s*(?:và|&)\s*độ\s*ẩm\s*(?:đất|hiện\s*tại|nông\s*trại)'
            r'|độ\s*ẩm\s*(?:và|&)\s*nhiệt\s*độ\s*(?:đất|hiện\s*tại|nông\s*trại))',
            re.IGNORECASE
        ), Intent.LATEST_TELEMETRY, None),

        # ── Telemetry: generic sensor / recent history (after weather/device patterns consumed) ──
        (re.compile(
            r'(?:cảm\s*biến|sensor|(?:nhiệt\s*độ|độ\s*ẩm)\s*(?:hiện\s*tại|nông\s*trại|trong\s*nhà|của\s*farm|của\s*trang\s*trại|farm))'
            r'|(?:trong\s*\d+\s*(?:tiếng|giờ)|gần\s*nhất|gần\s*đây|vừa\s*qua).*?(?:nhiệt\s*độ|độ\s*ẩm|cảm\s*biến)'
            r'|(?:nhiệt\s*độ|độ\s*ẩm|cảm\s*biến).*?(?:ổn\s*định|dao\s*động|thay\s*đổi|trong\s*\d+\s*(?:tiếng|giờ)|gần\s*nhất|gần\s*đây)',
            re.IGNORECASE
        ), Intent.LATEST_TELEMETRY, None),

        # ── FAO-56 Irrigation Decision Analysis ──
        (re.compile(
            r'(?:có\s*cần\s*tưới|cần\s*tưới\s*(?:không|nước|cho\s*dứa)|tư\s*vấn\s*tưới|khuyến\s*nghị\s*tưới'
            r'|nhu\s*cầu\s*tưới|lập\s*lịch\s*tưới|lượng\s*nước\s*tưới|tưới\s*bao\s*nhiêu'
            r'|khi\s*nào\s*(?:thì\s*)?tưới|cây\s*(?:dứa\s*)?có\s*(?:bị\s*)?thiếu\s*nước|vườn\s*(?:dứa\s*)?.*có\s*cần\s*tưới'
            r'|thiếu\s*nước|cân\s*bằng\s*nước|fao\s*-?\s*56|pyfao56|irrigation|water\s*balance)',
            re.IGNORECASE
        ), Intent.IRRIGATION_ANALYSIS, _extract_irrigation_entity),

        # ── Knowledge / RAG ──
        (re.compile(
            r'(?:bệnh|sâu|rệp|nấm|virus|vi\s*khuẩn|héo|thối|cháy\s*lá|đốm|wilt|fusarium|pmwav'
            r'|tài\s*liệu|hướng\s*dẫn|kỹ\s*thuật|quy\s*trình|quy\s*định|tiêu\s*chuẩn|vietgap|globalgap'
            r'|canh\s*tác|trồng|chăm\s*sóc|thu\s*hoạch|thời\s*vụ|mùa\s*vụ|xuất\s*khẩu'
            r'|bón\s*phân|phân\s*bón|phân\s*hữu\s*cơ|tưới\s*nước|làm\s*đất|đất\s*trồng|độ\s*ph'
            r'|sinh\s*trưởng|phát\s*triển|năng\s*suất|đặc\s*điểm|nguồn\s*gốc|công\s*dụng|tác\s*dụng'
            r'|khoảng\s*cách|mật\s*độ|giống'
            r'|dứa|khóm|thơm|pineapple|md2|queen|cayenne'
            r'|cách\s*(?:phòng|trị|chữa|xử\s*lý|bón|tưới|trồng|chăm|thu\s*hoạch)'
            r'|kiến\s*thức|làm\s*sao|làm\s*thế\s*nào)',
            re.IGNORECASE
        ), Intent.KNOWLEDGE_SEARCH, None),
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

        # Try each rule in priority order
        for pattern, intent, entity_extractor in cls._RULES:
            if pattern.search(q):
                entities = entity_extractor(q) if entity_extractor else {}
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
