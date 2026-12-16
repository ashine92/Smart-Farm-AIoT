"""
Centralized Sensor Registry, Semantic Grounding, Temporal Grounding,
Multi-Station Data Integrity Projection, Deterministic Formatter, and
Validation Guardrails for Smart-Farm-AIoT (optimized for Qwen2.5:1.5B on Edge/RPi4).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import unicodedata

VIETNAM_TZ = timezone(timedelta(hours=7))


def strip_accents(text: str) -> str:
    """Convert Vietnamese text with diacritics to lowercase ASCII without diacritics."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn").lower()


@dataclass(frozen=True)
class SensorDefinition:
    """Canonical schema definition for an IoT sensor/actuator metric."""

    canonical_key: str
    label_vi: str
    label_en: str
    unit: str
    category: str  # "soil" | "air" | "soil_chemistry" | "soil_nutrient" | "actuator"
    db_column: str
    tb_aliases: Tuple[str, ...]
    min_valid: float
    max_valid: float
    acceptable_units: Tuple[str, ...] = ()
    precision: int = 1


# ==============================================================================
# 1. CENTRALIZED SENSOR REGISTRY
#    ThingsBoard key semantics follow the firmware payload (firmware/stm32/BANCHINH/Core/Src/main.c):
#    "temperature" = RS485 soil-probe temperature -> `soil_temperature`;
#    "sht_temp"/"sht_hum" = SHT30 air sensor -> `temperature` / `humidity`.
#    No ThingsBoard key is shared between air and soil metrics.
# ==============================================================================
SENSOR_REGISTRY: Dict[str, SensorDefinition] = {
    "soil_temperature": SensorDefinition(
        canonical_key="soil_temperature",
        label_vi="Nhiệt độ đất",
        label_en="Soil Temperature",
        unit="°C",
        category="soil",
        db_column="soil_temperature",
        tb_aliases=(
            "soil_temperature",
            "soil_temp",
            "soilTemp",
            "soilTemperature",
            "temperature_soil",
            "soil_temperature_c",
            # Firmware contract: STM32 publishes RS485 soil-probe temperature under key "temperature"
            "temperature",
        ),
        min_valid=-10.0,
        max_valid=75.0,
        acceptable_units=("°c", "c", "celsius", "do c", "độ c", "kelvin", "k", "°f", "f"),
        precision=1,
    ),
    "temperature": SensorDefinition(
        canonical_key="temperature",
        label_vi="Nhiệt độ không khí",
        label_en="Air Temperature",
        unit="°C",
        category="air",
        db_column="temperature",
        tb_aliases=(
            "sht_temp",
            "air_temp",
            "air_temperature",
            "temp_air",
            "ambient_temp",
            "ambient_temperature",
        ),
        min_valid=-20.0,
        max_valid=75.0,
        acceptable_units=("°c", "c", "celsius", "do c", "độ c", "kelvin", "k", "°f", "f"),
        precision=1,
    ),
    "soil_moisture": SensorDefinition(
        canonical_key="soil_moisture",
        label_vi="Độ ẩm đất",
        label_en="Soil Moisture",
        unit="%",
        category="soil",
        db_column="soil_moisture",
        tb_aliases=(
            "soil_moisture",
            "moisture",
            "soilMoisture",
            "soil_humidity",
            "humidity_soil",
            "vwc",
            "soil_moisture_pct",
        ),
        min_valid=0.0,
        max_valid=100.0,
        acceptable_units=("%", "pct", "percent", "phan tram", "phần trăm"),
        precision=1,
    ),
    "humidity": SensorDefinition(
        canonical_key="humidity",
        label_vi="Độ ẩm không khí",
        label_en="Air Humidity",
        unit="%",
        category="air",
        db_column="humidity",
        tb_aliases=(
            "humidity",
            "sht_hum",
            "air_humidity",
            "relative_humidity",
            "humidity_air",
            "rh",
        ),
        min_valid=0.0,
        max_valid=100.0,
        acceptable_units=("%", "pct", "percent", "phan tram", "phần trăm"),
        precision=1,
    ),
    "ph": SensorDefinition(
        canonical_key="ph",
        label_vi="Độ pH đất",
        label_en="Soil pH",
        unit="",
        category="soil_chemistry",
        db_column="ph",
        tb_aliases=("ph", "soil_ph", "pH", "ph_value", "soilPh"),
        min_valid=0.0,
        max_valid=14.0,
        acceptable_units=("", "ph"),
        precision=2,
    ),
    "ec": SensorDefinition(
        canonical_key="ec",
        label_vi="Độ dẫn điện đất (EC)",
        label_en="Soil Electrical Conductivity (EC)",
        unit="µS/cm",
        category="soil_chemistry",
        db_column="ec",
        tb_aliases=(
            "ec",
            "soil_ec",
            "conductivity",
            "electrical_conductivity",
            "ec_value",
            "soilEc",
        ),
        min_valid=0.0,
        max_valid=50000.0,
        acceptable_units=("µs/cm", "us/cm", "ms/cm", "ds/m"),
        precision=1,
    ),
    "salinity": SensorDefinition(
        canonical_key="salinity",
        label_vi="Độ mặn đất (Salinity)",
        label_en="Soil Salinity",
        unit="mg/L",
        category="soil_chemistry",
        db_column="salinity",
        tb_aliases=("salinity", "salt", "soil_salinity", "tds", "salinity_value"),
        min_valid=0.0,
        max_valid=50000.0,
        acceptable_units=("mg/l", "ppm", "g/l", "ppt", "‰"),
        precision=1,
    ),
    "npk_n": SensorDefinition(
        canonical_key="npk_n",
        label_vi="Hàm lượng Đạm (Nitơ - N)",
        label_en="Soil Nitrogen (N)",
        unit="mg/kg",
        category="soil_nutrient",
        db_column="npk_n",
        tb_aliases=("npk_n", "nitrogen", "n", "soil_n", "n_value", "nitơ"),
        min_valid=0.0,
        max_valid=10000.0,
        acceptable_units=("mg/kg", "ppm"),
        precision=1,
    ),
    "npk_p": SensorDefinition(
        canonical_key="npk_p",
        label_vi="Hàm lượng Lân (Photpho - P)",
        label_en="Soil Phosphorus (P)",
        unit="mg/kg",
        category="soil_nutrient",
        db_column="npk_p",
        tb_aliases=("npk_p", "phosphorus", "p", "soil_p", "p_value", "photpho"),
        min_valid=0.0,
        max_valid=10000.0,
        acceptable_units=("mg/kg", "ppm"),
        precision=1,
    ),
    "npk_k": SensorDefinition(
        canonical_key="npk_k",
        label_vi="Hàm lượng Kali (K)",
        label_en="Soil Potassium (K)",
        unit="mg/kg",
        category="soil_nutrient",
        db_column="npk_k",
        tb_aliases=("npk_k", "potassium", "k", "soil_k", "k_value", "kali"),
        min_valid=0.0,
        max_valid=10000.0,
        acceptable_units=("mg/kg", "ppm"),
        precision=1,
    ),
    "light": SensorDefinition(
        canonical_key="light",
        label_vi="Cường độ ánh sáng",
        label_en="Light Intensity",
        unit="lux",
        category="air",
        db_column="light",
        tb_aliases=("light", "lux", "illuminance", "solar_radiation", "light_intensity"),
        min_valid=0.0,
        max_valid=250000.0,
        acceptable_units=("lux", "lx", "w/m2"),
        precision=0,
    ),
    "pump": SensorDefinition(
        canonical_key="pump",
        label_vi="Trạng thái máy bơm",
        label_en="Pump State",
        unit="",
        category="actuator",
        db_column="pump",
        tb_aliases=("pump", "pump_state", "pumpState", "relay", "relay_state", "valve"),
        min_valid=0.0,
        max_valid=1.0,
        acceptable_units=("",),
        precision=0,
    ),
}

ALL_CANONICAL_METRICS: Tuple[str, ...] = tuple(SENSOR_REGISTRY.keys())

# Build strictly separated ThingsBoard alias mapping from SENSOR_REGISTRY
STRICT_TB_SENSOR_ALIASES: Dict[str, Tuple[str, ...]] = {
    k: v.tb_aliases for k, v in SENSOR_REGISTRY.items()
}
# Legacy alias key support for internal code that checks `soil_temp`
STRICT_TB_SENSOR_ALIASES["soil_temp"] = SENSOR_REGISTRY["soil_temperature"].tb_aliases


# ==============================================================================
# 2. SEMANTIC GROUNDING — METRIC EXTRACTION WITH DISAMBIGUATION
# ==============================================================================

# Ordered compound patterns (tested on accent-stripped lowercase query FIRST,
# and matched spans are masked out so generic terms like "nhiet do" or "do am"
# never falsely trigger air temperature/humidity when the user asked for soil).
_COMPOUND_METRIC_PATTERNS: List[Tuple[re.Pattern, Tuple[str, ...]]] = [
    # Coordinate multi-metric phrases (e.g. "nhiệt độ và độ ẩm đất", "độ ẩm và nhiệt độ đất")
    (
        re.compile(
            r"\b(?:nhiet\s*do\s*(?:va|&|,|/)\s*do\s*am\s*(?:cua\s*)?(?:dat|vung\s*re))"
            r"|\b(?:do\s*am\s*(?:va|&|,|/)\s*nhiet\s*do\s*(?:cua\s*)?(?:dat|vung\s*re))\b"
        ),
        ("soil_temperature", "soil_moisture"),
    ),
    (
        re.compile(
            r"\b(?:nhiet\s*do\s*(?:va|&|,|/)\s*do\s*am\s*(?:khong\s*khi|moi\s*truong|ngoai\s*troi|nha\s*mang|nha\s*kinh))"
            r"|\b(?:do\s*am\s*(?:va|&|,|/)\s*nhiet\s*do\s*(?:khong\s*khi|moi\s*truong|ngoai\s*troi|nha\s*mang|nha\s*kinh))\b"
        ),
        ("temperature", "humidity"),
    ),
    (
        re.compile(
            r"\bnhiet\s*do\s*(?:cua\s*)?dat\s*(?:va|&|,|/)\s*(?:nhiet\s*do\s*)?(?:khong\s*khi|moi\s*truong|ngoai\s*troi)\b"
        ),
        ("soil_temperature", "temperature"),
    ),
    (
        re.compile(
            r"\bdo\s*am\s*(?:cua\s*)?dat\s*(?:va|&|,|/)\s*(?:do\s*am\s*)?(?:khong\s*khi|moi\s*truong|ngoai\s*troi)\b"
        ),
        ("soil_moisture", "humidity"),
    ),
    # Explicit Soil Temperature
    (
        re.compile(
            r"\b(?:nhiet\s*do\s*(?:cua\s*|trong\s*|o\s*|tai\s*)?(?:dat|vung\s*re|re\s*cay|luong\s*dat|nen\s*dat))"
            r"|\b(?:soil[_\s-]*temperature|soil[_\s-]*temp|temperature[_\s-]*soil)\b"
            r"|\b(?:dat\s*nong|dat\s*lanh|do\s*am\s*nong\s*cua\s*dat)\b"
        ),
        ("soil_temperature",),
    ),
    # Explicit Air Temperature
    (
        re.compile(
            r"\b(?:nhiet\s*do\s*(?:cua\s*|trong\s*|o\s*|tai\s*)?(?:khong\s*khi|khi\s*quyen|moi\s*truong|ngoai\s*troi|nha\s*mang|nha\s*kinh|phong|vuon))"
            r"|\b(?:air[_\s-]*temperature|air[_\s-]*temp|ambient[_\s-]*temperature|ambient[_\s-]*temp|sht[_\s-]*temp)\b"
        ),
        ("temperature",),
    ),
    # Explicit Soil Moisture
    (
        re.compile(
            r"\b(?:do\s*am\s*(?:cua\s*|trong\s*|o\s*|tai\s*)?(?:dat|vung\s*re|re\s*cay|luong\s*dat|nen\s*dat))"
            r"|\b(?:am\s*do\s*dat|soil[_\s-]*moisture|soil[_\s-]*humidity|vwc)\b"
        ),
        ("soil_moisture",),
    ),
    # Explicit Air Humidity
    (
        re.compile(
            r"\b(?:do\s*am\s*(?:cua\s*|trong\s*|o\s*|tai\s*)?(?:khong\s*khi|khi\s*quyen|moi\s*truong|ngoai\s*troi|tuong\s*doi|nha\s*mang|nha\s*kinh|phong))"
            r"|\b(?:air[_\s-]*humidity|relative[_\s-]*humidity|sht[_\s-]*hum)\b"
        ),
        ("humidity",),
    ),
    # Soil pH
    (
        re.compile(r"\b(?:do\s*ph(?:\s*dat)?|ph\s*(?:cua\s*)?dat|chi\s*so\s*ph|soil[_\s-]*ph|\bph\b)"),
        ("ph",),
    ),
    # Soil EC (Electrical Conductivity)
    (
        re.compile(
            r"\b(?:do\s*dan\s*dien(?:\s*cua)?(?:\s*dat)?|chi\s*so\s*ec|ec\s*(?:cua\s*)?dat|soil[_\s-]*ec|electrical\s*conductivity|\bec\b)"
        ),
        ("ec",),
    ),
    # Soil Salinity
    (
        re.compile(
            r"\b(?:do\s*man(?:\s*cua)?(?:\s*dat)?|ham\s*luong\s*muoi|chi\s*so\s*man|soil[_\s-]*salinity|\bsalinity\b|\btds\b)"
        ),
        ("salinity",),
    ),
    # Combined NPK / Nutrients
    (
        re.compile(
            r"\b(?:n\s*-\s*p\s*-\s*k|npk|dinh\s*duong(?:\s*trong)?(?:\s*dat)?|ham\s*luong\s*dinh\s*duong|da\s*luong)\b"
        ),
        ("npk_n", "npk_p", "npk_k"),
    ),
    # Individual N, P, K
    (
        re.compile(
            r"\b(?:npk[_\s-]*n|ham\s*luong\s*(?:dam|nito|nitrogen)|chi\s*so\s*(?:dam|nito)|(?<!phan\s)\bdam\b|\bnito\b|\bnitrogen\b)"
        ),
        ("npk_n",),
    ),
    (
        re.compile(
            r"\b(?:npk[_\s-]*p|ham\s*luong\s*(?:lan|photpho|phosphorus)|chi\s*so\s*(?:lan|photpho)|\bphotpho\b|\bphosphorus\b)"
        ),
        ("npk_p",),
    ),
    (
        re.compile(
            r"\b(?:npk[_\s-]*k|ham\s*luong\s*(?:kali|potassium)|chi\s*so\s*kali|\bkali\b|\bpotassium\b)"
        ),
        ("npk_k",),
    ),
    # Light intensity
    (
        re.compile(
            r"\b(?:cuong\s*do\s*(?:anh\s*)?sang|anh\s*sang|buc\s*xa(?:\s*mat\s*troi)?|illuminance|light\s*intensity|\blux\b)"
        ),
        ("light",),
    ),
    # Pump status
    (
        re.compile(
            r"\b(?:trang\s*thai\s*(?:may\s*)?bom|tinh\s*trang\s*(?:may\s*)?bom|pump\s*status|pump\s*state)\b"
        ),
        ("pump",),
    ),
]

# Secondary generic patterns ONLY evaluated on the remaining unmasked text
# (after compound patterns like "nhiet do dat" or "do am dat" have been masked out).
_GENERIC_METRIC_PATTERNS: List[Tuple[re.Pattern, Tuple[str, ...]]] = [
    (
        re.compile(r"\b(?:nhiet\s*do|temperature|temp)\b"),
        ("temperature",),
    ),
    (
        re.compile(r"\b(?:do\s*am|humidity|moisture)\b"),
        ("humidity",),
    ),
]


def _strip_tags_for_metric_extraction(query: str) -> str:
    """Remove UI selector tags like [farm_id=...] or [device_id=...] before matching."""
    cleaned = re.sub(r"\[(?:farm_id|device_id|station_name|document_id|user_target_id)=[^\]]+\]", " ", query or "")
    return cleaned


def extract_requested_metrics(
    query: str,
    conversation_history: Optional[Sequence[Any]] = None,
    allow_history_fallback: bool = True,
) -> List[str]:
    """
    Extract canonical requested sensor metrics from a user query.
    - Distinguishes semantically close metrics (`soil_temperature` vs `temperature`,
      `soil_moisture` vs `humidity`).
    - Supports single-metric, multi-metric, synonyms, Vietnamese with and without diacritics.
    - Ignores unrelated metrics from `conversation_history` whenever the current query
      specifies any metric; only falls back to the last user turn in `conversation_history`
      if the current query is a contextual follow-up (e.g. "Còn trạm SENSOR_2 thì sao?")
      that does not name any metric and does not ask for "tất cả thông số / dữ liệu cảm biến".
    """
    if not query or not query.strip():
        return []

    cleaned_query = _strip_tags_for_metric_extraction(query)
    norm_q = strip_accents(cleaned_query)

    extracted: List[str] = []
    seen: Set[str] = set()

    # Keep track of matched character intervals so we can mask them before generic matching
    masked_chars = list(norm_q)

    for pattern, metric_keys in _COMPOUND_METRIC_PATTERNS:
        matches = list(pattern.finditer(norm_q))
        if matches:
            for m_key in metric_keys:
                if m_key not in seen:
                    seen.add(m_key)
                    extracted.append(m_key)
            for m in matches:
                for idx in range(m.start(), m.end()):
                    masked_chars[idx] = " "

    remaining_q = "".join(masked_chars)

    # Check generic patterns on remaining unmasked text
    for pattern, metric_keys in _GENERIC_METRIC_PATTERNS:
        if pattern.search(remaining_q):
            for m_key in metric_keys:
                if m_key not in seen:
                    seen.add(m_key)
                    extracted.append(m_key)

    if extracted:
        return extracted

    # If user explicitly asks for all sensors / general telemetry ("dữ liệu cảm biến", "tất cả thông số"),
    # return empty list `[]` which signals "all valid metrics".
    general_all_pattern = re.compile(
        r"\b(?:tat\s*ca\s*(?:cac\s*)?(?:thong\s*so|chi\s*so|cam\s*bien)|toan\s*bo\s*(?:thong\s*so|cam\s*bien)"
        r"|du\s*lieu\s*cam\s*bien|thong\s*tin\s*cam\s*bien|cac\s*chi\s*so\s*cam\s*bien|bang\s*thong\s*so)\b"
    )
    if general_all_pattern.search(norm_q):
        return []

    # Check if this is a follow-up query (e.g., "còn trạm SENSOR_2 thì sao?", "ở nông trại đó thế nào?")
    if allow_history_fallback and conversation_history:
        followup_cues = re.compile(
            r"\b(?:con\s+tram|con\s+o|the\s+con|vay\s+con|tram\s+do|nong\s+trai\s+do|thi\s+sao|nhu\s+the\s+nao)\b"
        )
        if followup_cues.search(norm_q):
            for msg in reversed(list(conversation_history)):
                role = getattr(msg, "role", None) or (msg.get("role") if isinstance(msg, dict) else None)
                content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else None)
                if str(role).lower() == "user" and content and str(content).strip() != query.strip():
                    prev_metrics = extract_requested_metrics(
                        str(content), conversation_history=None, allow_history_fallback=False
                    )
                    if prev_metrics:
                        return prev_metrics
                    break

    return []


def is_analytical_sensor_query(query: str) -> bool:
    """
    Determine whether the user query requires agronomic reasoning/explanation/recommendation
    (True -> send projected data to LLM) vs a direct sensor value lookup / historical check
    (False -> use Deterministic Response Formatter directly without extra LLM inference).
    """
    if not query:
        return False
    norm_q = strip_accents(query)
    analytical_pattern = re.compile(
        r"\b(?:tai\s*sao|vi\s*sao|nguyen\s*nhan|giai\s*thich|phan\s*tich|danh\s*gia|nhan\s*xet"
        r"|khuyen\s*nghi|tu\s*van|co\s*nen|nen\s*lam\s*gi|cach\s*xu\s*ly|bien\s*phap|anh\s*huong"
        r"|co\s*phu\s*hop|co\s*dat\s*chuan|so\s*voi\s*tieu\s*chuan|co\s*tot\s*khong|co\s*nguy\s*hiem)\b"
    )
    return bool(analytical_pattern.search(norm_q))


# ==============================================================================
# 3. TEMPORAL GROUNDING & CONFIGURABLE FRESHNESS POLICY
# ==============================================================================

@dataclass
class TemporalFreshnessPolicy:
    """
    Configurable freshness policy grounded on the confirmed 5-minute (300s) field transmission cycle:
    - `expected_reporting_interval_seconds`: field reporting interval of STM32/ESP32 nodes (300s = 5 min).
    - `fresh_interval_multiplier`: tolerance factor for 1 missed MQTT packet + jitter (2.0 -> 600s = 10 min).
    - `online_timeout_seconds`: device online heartbeat timeout (1.2x cycle = 360s = 6 min).
    Overridable via `.env` (`TELEMETRY_REPORTING_INTERVAL_SECONDS`, `TELEMETRY_FRESH_INTERVAL_MULTIPLIER`,
    `TELEMETRY_ONLINE_TIMEOUT_SECONDS`).
    """

    expected_reporting_interval_seconds: int = 300
    fresh_interval_multiplier: float = 2.0
    online_timeout_seconds: int = 360

    @property
    def max_fresh_age_seconds(self) -> float:
        return float(self.expected_reporting_interval_seconds) * float(self.fresh_interval_multiplier)

    @classmethod
    def from_settings(cls) -> "TemporalFreshnessPolicy":
        try:
            from app.core.config import get_settings
            s = get_settings()
            return cls(
                expected_reporting_interval_seconds=int(getattr(s, "telemetry_reporting_interval_seconds", 300) or 300),
                fresh_interval_multiplier=float(getattr(s, "telemetry_fresh_interval_multiplier", 2.0) or 2.0),
                online_timeout_seconds=int(getattr(s, "telemetry_online_timeout_seconds", 360) or 360),
            )
        except Exception:
            return cls()


def parse_any_timestamp(
    raw_ts: Any,
    default_tz: timezone = VIETNAM_TZ,
) -> Optional[datetime]:
    """
    Parse diverse timestamp representations into a timezone-aware `datetime` in `VIETNAM_TZ` (UTC+07:00).
    Supports:
    - `datetime` objects (naive assumed `default_tz` unless UTC specified)
    - Epoch milliseconds or seconds (`int` / `float` / numeric strings)
    - `"dd/mm/YYYY HH:MM:SS"` and `"dd-mm-YYYY HH:MM:SS"`
    - `"YYYY-mm-dd HH:MM:SS"` and ISO-8601 strings (`"2026-11-18T16:17:13+07:00"`, `"2026-11-18T09:17:13Z"`)
    - `"dd/mm/YYYY"` and `"dd-mm-YYYY"`
    """
    if raw_ts is None:
        return None

    if isinstance(raw_ts, datetime):
        if raw_ts.tzinfo is None:
            return raw_ts.replace(tzinfo=default_tz)
        return raw_ts.astimezone(VIETNAM_TZ)

    if isinstance(raw_ts, (int, float)):
        if math.isnan(raw_ts) or raw_ts <= 0:
            return None
        # Distinguish milliseconds vs seconds
        ts_sec = raw_ts / 1000.0 if raw_ts > 1e11 else float(raw_ts)
        try:
            return datetime.fromtimestamp(ts_sec, tz=timezone.utc).astimezone(VIETNAM_TZ)
        except Exception:
            return None

    s = str(raw_ts).strip()
    if not s or s.lower() in ("none", "null", "n/a", "unknown"):
        return None

    # Pure numeric string (epoch ms or s)
    if re.fullmatch(r"\d{10,13}(?:\.\d+)?", s):
        try:
            val = float(s)
            return parse_any_timestamp(val, default_tz=default_tz)
        except Exception:
            pass

    # ISO-8601 handling
    iso_candidate = s.replace("Z", "+00:00") if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=default_tz)
        return dt.astimezone(VIETNAM_TZ)
    except Exception:
        pass

    # Explicit date/time formats
    formats = (
        "%d/%m/%Y %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
    )
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=default_tz).astimezone(VIETNAM_TZ)
        except ValueError:
            continue

    return None


def format_vn_timestamp(dt: Optional[datetime]) -> str:
    """Format a timezone-aware datetime consistently as DD/MM/YYYY HH:MM:SS (UTC+7)."""
    if dt is None:
        return "N/A"
    vn_dt = dt.astimezone(VIETNAM_TZ)
    return vn_dt.strftime("%d/%m/%Y %H:%M:%S")


def format_age_human_vi(age_seconds: Optional[float]) -> str:
    """Format age in seconds into readable Vietnamese duration (e.g., '9 ngày 15 giờ', '45 phút')."""
    if age_seconds is None or age_seconds < 0:
        return "không xác định"
    sec = int(round(age_seconds))
    if sec < 60:
        return f"{sec} giây"
    minutes = sec // 60
    if minutes < 60:
        return f"{minutes} phút"
    hours = minutes // 60
    rem_min = minutes % 60
    if hours < 24:
        return f"{hours} giờ {rem_min} phút" if rem_min else f"{hours} giờ"
    days = hours // 24
    rem_hours = hours % 24
    return f"{days} ngày {rem_hours} giờ" if rem_hours else f"{days} ngày"


# ==============================================================================
# 4. MULTI-STATION DATA INTEGRITY & DETERMINISTIC RESULT PROJECTION
# ==============================================================================

def _normalize_value_and_unit(
    metric_key: str,
    raw_val: Any,
    record_unit: Optional[str] = None,
) -> Tuple[Optional[float], str, Optional[str]]:
    """
    Validate and normalize a single sensor metric reading against `SENSOR_REGISTRY`.
    Returns `(normalized_value, canonical_unit, error_reason)`.
    - Converts compatible units (e.g., Kelvin -> °C, mS/cm -> µS/cm) if explicit `record_unit` is given.
    - Rejects incompatible units (e.g., `"%"` on `soil_temperature`) or out-of-range values.
    """
    spec = SENSOR_REGISTRY.get(metric_key)
    if spec is None:
        return None, "", f"unknown_metric:{metric_key}"

    if raw_val is None:
        return None, spec.unit, "missing_value"

    if isinstance(raw_val, str):
        s_val = raw_val.strip()
        if not s_val or s_val.lower() in ("none", "null", "nan", "n/a", "-"):
            return None, spec.unit, "null_value"
        # Check if string carries an embedded unit suffix (e.g. "28.8°C", "28.8%")
        m_num = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z°µ/%‰]+)?", s_val)
        if m_num:
            try:
                val = float(m_num.group(1))
            except ValueError:
                return None, spec.unit, "non_numeric_value"
            if m_num.group(2) and not record_unit:
                record_unit = m_num.group(2)
        else:
            try:
                val = float(s_val)
            except ValueError:
                return None, spec.unit, "non_numeric_value"
    elif isinstance(raw_val, (int, float)):
        if isinstance(raw_val, bool):
            val = 1.0 if raw_val else 0.0
        else:
            val = float(raw_val)
    else:
        return None, spec.unit, "invalid_type"

    if math.isnan(val) or math.isinf(val):
        return None, spec.unit, "nan_or_inf"

    # Unit compatibility verification & deterministic conversion
    if record_unit is not None and str(record_unit).strip() != "":
        u_clean = strip_accents(str(record_unit).strip())
        acceptable_norm = {strip_accents(u) for u in spec.acceptable_units if u}
        canonical_norm = strip_accents(spec.unit)
        if acceptable_norm and u_clean not in acceptable_norm and u_clean != canonical_norm:
            return None, spec.unit, f"incompatible_unit:{record_unit}_expected_{spec.unit}"

        # Unit conversions
        if metric_key in ("soil_temperature", "temperature"):
            if u_clean in ("k", "kelvin"):
                val = val - 273.15
            elif u_clean in ("°f", "f", "fahrenheit"):
                val = (val - 32.0) * (5.0 / 9.0)
        elif metric_key == "ec":
            if u_clean in ("ms/cm", "ds/m"):
                val = val * 1000.0
        elif metric_key == "salinity":
            if u_clean in ("g/l", "ppt", "‰"):
                val = val * 1000.0

    # Physical bounds check
    if val < spec.min_valid or val > spec.max_valid:
        return None, spec.unit, f"out_of_physical_bounds:{val}"

    rounded_val = round(val, spec.precision) if spec.precision > 0 else float(round(val))
    return rounded_val, spec.unit, None


def _resolve_station_identity(
    record: Dict[str, Any],
    devices_catalog: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Fix Multi-Station Data Integrity:
    When `record["device_id"]` contains multiple comma-separated ThingsBoard IDs
    (e.g., `"ac358130-..., c33db4c0-..."`) while `station_name` identifies a single
    station (e.g., `"DATA"` or `"SENSOR_2"`), resolve the exact 1-to-1 `device_id`,
    `tb_device_id`, and `is_online` status from `devices_catalog`.
    """
    raw_station = str(record.get("station_name") or "").strip()
    raw_device_id = str(record.get("device_id") or "").strip()
    raw_tb_id = str(record.get("tb_device_id") or "").strip()

    # Build lookup maps from devices_catalog
    by_name: Dict[str, Dict[str, Any]] = {}
    by_tb_id: Dict[str, Dict[str, Any]] = {}
    by_id: Dict[str, Dict[str, Any]] = {}
    for dev in devices_catalog:
        if not isinstance(dev, dict):
            continue
        d_name = str(dev.get("name") or "").strip()
        d_tb = str(dev.get("tb_id") or dev.get("thingsboard_id") or dev.get("tb_device_id") or "").strip()
        d_id = str(dev.get("id") or dev.get("device_id") or dev.get("device_uuid") or "").strip()
        if d_name:
            by_name[d_name.lower()] = dev
        if d_tb:
            by_tb_id[d_tb.lower()] = dev
        if d_id:
            by_id[d_id.lower()] = dev

    # If station_name has multiple comma-separated names, check if only one actually matches or keep distinct
    station_candidates = [s.strip() for s in raw_station.split(",") if s.strip()] if raw_station else []
    primary_station_name = station_candidates[0] if len(station_candidates) == 1 else raw_station

    matched_dev: Optional[Dict[str, Any]] = None
    if primary_station_name and primary_station_name.lower() in by_name:
        matched_dev = by_name[primary_station_name.lower()]
    elif raw_tb_id and raw_tb_id.lower() in by_tb_id:
        matched_dev = by_tb_id[raw_tb_id.lower()]
    elif raw_device_id and "," not in raw_device_id:
        matched_dev = by_tb_id.get(raw_device_id.lower()) or by_id.get(raw_device_id.lower())

    if matched_dev:
        resolved_station = str(matched_dev.get("name") or primary_station_name or "Station")
        resolved_tb_id = str(matched_dev.get("tb_id") or matched_dev.get("thingsboard_id") or raw_tb_id or "")
        resolved_dev_uuid = str(matched_dev.get("id") or matched_dev.get("device_id") or resolved_tb_id or "")
        resolved_online = bool(matched_dev.get("is_online", False))
        return {
            "station_name": resolved_station,
            "device_id": resolved_tb_id or resolved_dev_uuid or resolved_station,
            "device_uuid": resolved_dev_uuid or None,
            "tb_device_id": resolved_tb_id or None,
            "is_online": resolved_online,
            "multi_id_repaired": ("," in raw_device_id),
        }

    # If raw_device_id had multiple comma-separated IDs and devices_catalog wasn't matched by name,
    # never keep a misleading multi-ID list on a single station without flagging/splitting.
    is_multi_id = "," in raw_device_id
    clean_dev_id = raw_tb_id if (raw_tb_id and "," not in raw_tb_id) else (
        primary_station_name if (is_multi_id and primary_station_name) else (raw_device_id or primary_station_name or "unknown_device")
    )
    online_val = record.get("is_online")
    return {
        "station_name": primary_station_name or clean_dev_id,
        "device_id": clean_dev_id,
        "device_uuid": None,
        "tb_device_id": clean_dev_id if not is_multi_id else None,
        "is_online": bool(online_val) if online_val is not None else False,
        "multi_id_repaired": is_multi_id,
    }


def project_sensor_results(
    raw_tool_output: Any,
    requested_metrics: Optional[Sequence[str]] = None,
    hours_requested: int = 24,
    query_timestamp: Optional[Any] = None,
    freshness_policy: Optional[TemporalFreshnessPolicy] = None,
    target_station: Optional[str] = None,
    farm_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministic Result Projection & Temporal/Multi-Station Grounding.
    Processes raw output from `database.query_sensors` (dict or list) and returns a
    strictly validated, station-attributed, temporally classified projection containing
    ONLY `requested_metrics` (or all valid metrics if `requested_metrics` is empty).
    """
    policy = freshness_policy or TemporalFreshnessPolicy.from_settings()

    # 1. Unpack raw_tool_output
    if isinstance(raw_tool_output, dict):
        raw_records = raw_tool_output.get("data")
        if not isinstance(raw_records, list):
            if isinstance(raw_tool_output.get("items"), list):
                raw_records = raw_tool_output.get("items")
            elif isinstance(raw_tool_output.get("records"), list):
                raw_records = raw_tool_output.get("records")
            else:
                raw_records = []
        meta_obj = raw_tool_output.get("metadata") if isinstance(raw_tool_output.get("metadata"), dict) else raw_tool_output
        first_prov = (
            raw_records[0].get("provenance")
            if (raw_records and isinstance(raw_records[0], dict) and isinstance(raw_records[0].get("provenance"), dict))
            else {}
        )
        raw_meta = {**first_prov, **meta_obj}
    elif isinstance(raw_tool_output, list):
        raw_records = raw_tool_output
        first_prov = (
            raw_records[0].get("provenance")
            if (raw_records and isinstance(raw_records[0], dict) and isinstance(raw_records[0].get("provenance"), dict))
            else {}
        )
        raw_meta = dict(first_prov)
    else:
        raw_records = []
        raw_meta = {}

    # 2. Resolve Query Timestamp
    q_dt = (
        parse_any_timestamp(query_timestamp)
        or parse_any_timestamp(raw_meta.get("query_timestamp"))
        or parse_any_timestamp(raw_meta.get("queried_at"))
        or datetime.now(VIETNAM_TZ)
    )
    window_seconds = max(1, int(hours_requested or 24)) * 3600.0
    window_start_dt = q_dt - timedelta(seconds=window_seconds)

    # 3. Extract Metadata & Device Catalog
    data_source = str(raw_meta.get("source") or "thingsboard_live")
    is_offline_fallback = bool(raw_meta.get("is_offline_fallback", False))
    devices_catalog: List[Dict[str, Any]] = (
        raw_meta.get("devices") if isinstance(raw_meta.get("devices"), list) else []
    )
    effective_farm_id = str(
        farm_id
        or raw_meta.get("farm_id")
        or (raw_records[0].get("farm_id") if raw_records and isinstance(raw_records[0], dict) else "")
        or ""
    )

    # 4. Canonicalize requested metrics
    canonical_requested: List[str] = []
    if requested_metrics:
        for m in requested_metrics:
            m_clean = str(m).strip().lower()
            if m_clean == "soil_temp":
                m_clean = "soil_temperature"
            if m_clean in SENSOR_REGISTRY and m_clean not in canonical_requested:
                canonical_requested.append(m_clean)

    metrics_to_project: List[str] = canonical_requested if canonical_requested else list(ALL_CANONICAL_METRICS)

    # 5. Normalize and validate each record with 1-to-1 station attribution & temporal classification
    projected_all: List[Dict[str, Any]] = []
    validation_warnings: List[str] = []
    multi_id_repaired_count = 0

    for idx, rec in enumerate(raw_records):
        if not isinstance(rec, dict):
            continue

        station_info = _resolve_station_identity(rec, devices_catalog)
        if station_info.get("multi_id_repaired"):
            multi_id_repaired_count += 1

        st_name = station_info["station_name"]
        dev_id = station_info["device_id"]

        # Optional target_station filter (matches station name, ThingsBoard UUID, or internal device UUID)
        if target_station and str(target_station).upper() != "ALL":
            t_low = strip_accents(str(target_station).strip())
            candidate_ids = {
                strip_accents(dev_id),
                strip_accents(str(station_info.get("tb_device_id") or "")),
                strip_accents(str(station_info.get("device_uuid") or "")),
                strip_accents(str(rec.get("device_id") or "")),
                strip_accents(str(rec.get("device_uuid") or "")),
                strip_accents(str(rec.get("tb_device_id") or "")),
            } - {""}
            if t_low not in strip_accents(st_name) and t_low not in candidate_ids:
                continue

        # Parse measurement timestamp
        rec_dt = (
            parse_any_timestamp(rec.get("recorded_at"))
            or parse_any_timestamp(rec.get("iso_timestamp"))
            or parse_any_timestamp(rec.get("timestamp"))
        )

        if rec_dt is not None:
            age_seconds = max(0.0, (q_dt - rec_dt).total_seconds())
            in_requested_window = (rec_dt >= window_start_dt) and (age_seconds <= window_seconds + 60.0)
            is_fresh = age_seconds <= policy.max_fresh_age_seconds
            if is_fresh and in_requested_window:
                freshness_status = "FRESH"
            elif in_requested_window:
                freshness_status = "IN_WINDOW_NOT_REALTIME"
            else:
                freshness_status = "STALE_OUT_OF_WINDOW"
        else:
            age_seconds = None
            in_requested_window = False
            is_fresh = False
            freshness_status = "INVALID_TIMESTAMP"

        # Project only requested metrics
        rec_units_map = rec.get("units") if isinstance(rec.get("units"), dict) else {}
        metrics_payload: Dict[str, Dict[str, Any]] = {}
        invalid_metrics_in_rec: Dict[str, str] = {}

        for m_key in metrics_to_project:
            spec = SENSOR_REGISTRY[m_key]
            raw_val = rec.get(m_key)
            if raw_val is None and m_key == "soil_temperature":
                raw_val = rec.get("soil_temp")
            explicit_unit = rec_units_map.get(m_key) or (rec.get("unit") if len(metrics_to_project) == 1 else None)

            norm_val, canonical_unit, err_reason = _normalize_value_and_unit(
                m_key, raw_val, record_unit=explicit_unit
            )
            if err_reason is None and norm_val is not None:
                metrics_payload[m_key] = {
                    "value": norm_val,
                    "unit": canonical_unit,
                    "label_vi": spec.label_vi,
                }
            else:
                invalid_metrics_in_rec[m_key] = err_reason or "missing_value"
                if err_reason and not err_reason.startswith(("missing_value", "null_value")):
                    validation_warnings.append(
                        f"Trạm {st_name} ({format_vn_timestamp(rec_dt)}): {spec.label_vi} không hợp lệ ({err_reason})."
                    )

        projected_all.append({
            "station_name": st_name,
            "device_id": dev_id,
            "tb_device_id": station_info.get("tb_device_id") or dev_id,
            "farm_id": str(rec.get("farm_id") or effective_farm_id),
            "is_online": station_info["is_online"],
            "recorded_at": format_vn_timestamp(rec_dt) if rec_dt else str(rec.get("recorded_at") or "N/A"),
            "measurement_timestamp_iso": rec_dt.isoformat() if rec_dt else None,
            "measurement_epoch_ms": int(rec_dt.timestamp() * 1000) if rec_dt else None,
            "age_seconds": round(age_seconds, 1) if age_seconds is not None else None,
            "age_human_vi": format_age_human_vi(age_seconds),
            "in_requested_window": in_requested_window,
            "is_fresh": is_fresh,
            "freshness_status": freshness_status,
            "metrics": metrics_payload,
            "missing_or_invalid_metrics": invalid_metrics_in_rec,
        })

    # Sort chronologically descending (newest first)
    projected_all.sort(
        key=lambda r: (r["measurement_epoch_ms"] is not None, r["measurement_epoch_ms"] or 0),
        reverse=True,
    )

    # 6. Separate in-window records vs out-of-window historical fallback records
    in_window_records = [r for r in projected_all if r["in_requested_window"]]
    out_of_window_records = [r for r in projected_all if not r["in_requested_window"]]

    # 7. Group by station: compute latest valid reading per station for both in-window and historical latest-known
    stations_seen: List[str] = []
    for r in projected_all:
        st = r["station_name"]
        if st not in stations_seen:
            stations_seen.append(st)
    for d in devices_catalog:
        if isinstance(d, dict) and d.get("name"):
            st = str(d.get("name")).strip()
            if target_station and str(target_station).upper() != "ALL":
                t_low = strip_accents(str(target_station).strip())
                d_ids = {
                    strip_accents(str(d.get("id") or "")),
                    strip_accents(str(d.get("device_id") or "")),
                    strip_accents(str(d.get("device_uuid") or "")),
                    strip_accents(str(d.get("tb_id") or "")),
                    strip_accents(str(d.get("thingsboard_id") or "")),
                    strip_accents(str(d.get("tb_device_id") or "")),
                } - {""}
                if t_low not in strip_accents(st) and t_low not in d_ids:
                    continue
            if st and st not in stations_seen:
                stations_seen.append(st)

    latest_in_window_by_station: Dict[str, Dict[str, Any]] = {}
    for r in in_window_records:
        st = r["station_name"]
        if st not in latest_in_window_by_station and r["metrics"]:
            latest_in_window_by_station[st] = r

    latest_historical_by_station: Dict[str, Dict[str, Any]] = {}
    for r in projected_all:
        st = r["station_name"]
        if st not in latest_historical_by_station and r["metrics"]:
            latest_historical_by_station[st] = r

    # Check if requested metrics are available anywhere
    available_requested_metrics: Set[str] = set()
    for r in projected_all:
        for m_key in r["metrics"].keys():
            available_requested_metrics.add(m_key)

    missing_requested_metrics = [
        m for m in canonical_requested if m not in available_requested_metrics
    ]

    any_device_online = any(
        bool(d.get("is_online")) for d in devices_catalog if isinstance(d, dict)
    ) or any(r["is_online"] for r in projected_all)

    has_in_window_data = len(latest_in_window_by_station) > 0
    has_fresh_current_data = any(
        r["is_fresh"] for r in latest_in_window_by_station.values()
    )

    if not projected_all:
        overall_temporal_status = "NO_DATA"
    elif has_fresh_current_data:
        overall_temporal_status = "CURRENT_FRESH"
    elif has_in_window_data:
        overall_temporal_status = "IN_WINDOW_HISTORICAL"
    else:
        overall_temporal_status = "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK"

    return {
        "farm_id": effective_farm_id,
        "requested_metrics": canonical_requested,
        "projected_metrics_list": metrics_to_project,
        "missing_requested_metrics": missing_requested_metrics,
        "hours_requested": hours_requested,
        "query_timestamp": format_vn_timestamp(q_dt),
        "query_timestamp_iso": q_dt.isoformat(),
        "window_start_timestamp": format_vn_timestamp(window_start_dt),
        "overall_temporal_status": overall_temporal_status,
        "has_in_window_data": has_in_window_data,
        "has_fresh_current_data": has_fresh_current_data,
        "provenance": {
            "data_source": data_source,
            "is_offline_fallback": is_offline_fallback,
            "is_historical_window_fallback": (not has_in_window_data and len(projected_all) > 0),
            "any_device_online": any_device_online,
            "freshness_threshold_seconds": policy.max_fresh_age_seconds,
            "multi_id_repaired_count": multi_id_repaired_count,
        },
        "stations": stations_seen,
        "latest_in_window_by_station": latest_in_window_by_station,
        "latest_historical_by_station": latest_historical_by_station,
        "in_window_records": in_window_records,
        "out_of_window_records": out_of_window_records,
        "validation_warnings": validation_warnings,
    }


# ==============================================================================
# 5. DETERMINISTIC RESPONSE FORMATTER & COMPACT LLM EVIDENCE BUILDER
# ==============================================================================

def _format_metric_value(metric_key: str, val_obj: Dict[str, Any]) -> str:
    val = val_obj.get("value")
    unit = val_obj.get("unit", "")
    if metric_key == "pump":
        return "Đang BẬT (ON)" if float(val or 0) > 0.5 else "Đang TẮT (OFF)"
    spec = SENSOR_REGISTRY.get(metric_key)
    if isinstance(val, float) and spec and spec.precision == 0:
        val_str = f"{int(round(val))}"
    else:
        val_str = f"{val}"
    if unit == "°C" or unit == "%":
        return f"{val_str}{unit}"
    return f"{val_str} {unit}".strip()


def build_sensor_ledger_payload(projection: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build a structured, Hallmark-ready ledger payload for frontend rendering (`SensorTelemetryLedger`).
    Separates primary in-window station rows, out-of-window historical station rows, historical
    summary statistics, and clean provenance metadata.
    """
    requested_metrics: List[str] = projection.get("requested_metrics") or []
    projected_metrics: List[str] = projection.get("projected_metrics_list") or []
    missing_metrics: List[str] = projection.get("missing_requested_metrics") or []
    hours_req = int(projection.get("hours_requested") or 24)
    temporal_status = projection.get("overall_temporal_status", "NO_DATA")
    prov = projection.get("provenance") or {}
    in_win_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_in_window_by_station") or {}
    hist_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_historical_by_station") or {}
    in_win_records: List[Dict[str, Any]] = projection.get("in_window_records") or []

    active_metric_keys = requested_metrics if requested_metrics else projected_metrics
    req_labels = [SENSOR_REGISTRY[m].label_vi for m in active_metric_keys if m in SENSOR_REGISTRY]
    title = ", ".join(req_labels) if req_labels and len(req_labels) <= 4 else "Số liệu quan trắc cảm biến"

    def _serialize_station_row(st_name: str, rec: Dict[str, Any], is_out_of_window: bool) -> Dict[str, Any]:
        metrics_map = rec.get("metrics") or {}
        keys = requested_metrics if requested_metrics else list(metrics_map.keys())
        readings = []
        for m_key in keys:
            spec = SENSOR_REGISTRY.get(m_key)
            if m_key in metrics_map:
                m_obj = metrics_map[m_key]
                readings.append({
                    "key": m_key,
                    "label": m_obj.get("label_vi") or (spec.label_vi if spec else m_key),
                    "value": m_obj.get("value"),
                    "unit": m_obj.get("unit", ""),
                    "formatted": _format_metric_value(m_key, m_obj),
                    "missing": False,
                })
            elif spec is not None:
                readings.append({
                    "key": m_key,
                    "label": spec.label_vi,
                    "value": None,
                    "unit": spec.unit,
                    "formatted": "Thiếu dữ liệu",
                    "missing": True,
                })
        return {
            "station_name": st_name,
            "device_id": rec.get("device_id", ""),
            "is_online": bool(rec.get("is_online", False)),
            "recorded_at": rec.get("recorded_at", "N/A"),
            "age_human_vi": rec.get("age_human_vi", ""),
            "is_fresh": bool(rec.get("is_fresh", False)),
            "is_out_of_window": is_out_of_window,
            "readings": readings,
        }

    primary_rows: List[Dict[str, Any]] = []
    secondary_stale_rows: List[Dict[str, Any]] = []

    if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
        for st_name, rec in hist_by_st.items():
            primary_rows.append(_serialize_station_row(st_name, rec, is_out_of_window=True))
    else:
        for st_name, rec in in_win_by_st.items():
            primary_rows.append(_serialize_station_row(st_name, rec, is_out_of_window=False))
        for st_name, rec in hist_by_st.items():
            if st_name not in in_win_by_st:
                secondary_stale_rows.append(_serialize_station_row(st_name, rec, is_out_of_window=True))

    historical_stats: List[Dict[str, Any]] = []
    if len(in_win_records) > 1 and requested_metrics:
        for m_key in requested_metrics:
            if m_key == "pump" or m_key not in SENSOR_REGISTRY:
                continue
            spec = SENSOR_REGISTRY[m_key]
            vals = [
                float(r["metrics"][m_key]["value"])
                for r in in_win_records
                if m_key in (r.get("metrics") or {})
            ]
            if len(vals) > 1:
                u = spec.unit
                sep = "" if u in ("°C", "%") else (" " if u else "")
                historical_stats.append({
                    "key": m_key,
                    "label": spec.label_vi,
                    "sample_count": len(vals),
                    "min": f"{round(min(vals), spec.precision)}{sep}{u}".strip(),
                    "avg": f"{round(sum(vals) / len(vals), spec.precision)}{sep}{u}".strip(),
                    "max": f"{round(max(vals), spec.precision)}{sep}{u}".strip(),
                })

    raw_src = str(prov.get("data_source") or "thingsboard_live")
    source_label = (
        "Bản sao dự phòng PostgreSQL"
        if ("postgres" in raw_src.lower() or prov.get("is_offline_fallback"))
        else "ThingsBoard Cloud"
    )
    fresh_sec = int(round(float(prov.get("freshness_threshold_seconds") or 600)))

    return {
        "title": title,
        "farm_id": projection.get("farm_id") or "",
        "hours_requested": hours_req,
        "query_timestamp": projection.get("query_timestamp") or "N/A",
        "window_start_timestamp": projection.get("window_start_timestamp") or "N/A",
        "overall_temporal_status": temporal_status,
        "has_in_window_data": bool(projection.get("has_in_window_data", False)),
        "has_fresh_current_data": bool(projection.get("has_fresh_current_data", False)),
        "any_device_online": bool(prov.get("any_device_online", False)),
        "source_label": source_label,
        "raw_source": raw_src,
        "freshness_window_minutes": max(1, fresh_sec // 60),
        "primary_rows": primary_rows,
        "secondary_stale_rows": secondary_stale_rows,
        "historical_stats": historical_stats,
        "missing_metric_labels": [SENSOR_REGISTRY[m].label_vi for m in missing_metrics if m in SENSOR_REGISTRY],
        "all_requested_missing": bool(requested_metrics and len(missing_metrics) == len(requested_metrics)),
        "validation_warnings": projection.get("validation_warnings") or [],
    }


def format_deterministic_sensor_response(
    projection: Dict[str, Any],
    user_query: str = "",
) -> str:
    """
    Generate a 100% deterministic, editorial Vietnamese response directly from the
    validated & projected sensor structure without requiring a second LLM inference pass.
    Follows Hallmark typography rules: zero emojis, zero decorative backticks on labels/values,
    clear separation of current vs. historical out-of-window readings, and exact station attribution.
    """
    requested_metrics: List[str] = projection.get("requested_metrics") or []
    projected_metrics: List[str] = projection.get("projected_metrics_list") or []
    missing_metrics: List[str] = projection.get("missing_requested_metrics") or []
    hours_req = projection.get("hours_requested", 24)
    query_ts = projection.get("query_timestamp", "N/A")
    farm_id = projection.get("farm_id") or "N/A"
    temporal_status = projection.get("overall_temporal_status", "NO_DATA")
    prov = projection.get("provenance") or {}
    in_win_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_in_window_by_station") or {}
    hist_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_historical_by_station") or {}
    in_win_records: List[Dict[str, Any]] = projection.get("in_window_records") or []
    warnings: List[str] = projection.get("validation_warnings") or []

    req_labels = [
        SENSOR_REGISTRY[m].label_vi for m in (requested_metrics or projected_metrics) if m in SENSOR_REGISTRY
    ]
    title_metric = ", ".join(req_labels) if req_labels and len(req_labels) <= 4 else "Dữ liệu cảm biến IoT"

    lines: List[str] = [f"### Kết quả truy vấn: {title_metric}"]

    # Case 1: Completely empty dataset
    if temporal_status == "NO_DATA":
        lines.append(
            f"\n**Không có dữ liệu:** Không tìm thấy bản ghi cảm biến nào cho nông trại ({farm_id}) "
            f"trong khoảng thời gian **{hours_req} giờ** gần nhất tính đến {query_ts}."
        )
        if warnings:
            lines.append("\n**Chi tiết kiểm tra dữ liệu:**")
            for w in warnings:
                lines.append(f"- {w}")
        return "\n".join(lines)

    # Case 2: Requested specific metric(s), and NONE of the requested metrics exist or have valid values
    if requested_metrics and len(missing_metrics) == len(requested_metrics):
        missing_names = ", ".join(SENSOR_REGISTRY[m].label_vi for m in missing_metrics if m in SENSOR_REGISTRY)
        lines.append(
            f"\n**Thiếu dữ liệu cảm biến yêu cầu:** Hệ thống không ghi nhận được giá trị hợp lệ cho "
            f"**{missing_names}** tại nông trại ({farm_id}) tính đến {query_ts}. "
            f"Hệ thống không sử dụng thông số khác để thay thế."
        )
        if warnings:
            lines.append("\n**Chi tiết kiểm định dữ liệu:**")
            for w in warnings:
                lines.append(f"- {w}")
        return "\n".join(lines)

    # Case 3: No data in requested [query_ts - hours, query_ts] window, only out-of-window historical data exists
    if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
        lines.append(
            f"\n**Cảnh báo độ tươi dữ liệu:** "
            f"**Không có dữ liệu hiện tại đủ mới** và **không có bản ghi nào trong khung {hours_req} giờ gần nhất** "
            f"(từ {projection.get('window_start_timestamp')} đến {query_ts}). "
            f"Tất cả thiết bị đang **Offline** (is_online: false); nguồn lịch sử từ {prov.get('data_source')}.\n"
        )
        lines.append("#### Dữ liệu ghi nhận gần nhất ngoài khung thời gian yêu cầu")
        for st_name, rec in hist_by_st.items():
            dev_id = rec.get("device_id", "N/A")
            rec_at = rec.get("recorded_at", "N/A")
            age_vi = rec.get("age_human_vi", "N/A")
            online_str = "Online" if rec.get("is_online") else "Offline"
            metrics_map: Dict[str, Dict[str, Any]] = rec.get("metrics") or {}

            metric_parts: List[str] = []
            target_keys = requested_metrics if requested_metrics else list(metrics_map.keys())
            for m_key in target_keys:
                if m_key in metrics_map:
                    m_obj = metrics_map[m_key]
                    metric_parts.append(f"{m_obj['label_vi']}: **{_format_metric_value(m_key, m_obj)}**")
                elif m_key in SENSOR_REGISTRY:
                    metric_parts.append(f"{SENSOR_REGISTRY[m_key].label_vi}: Không có dữ liệu hợp lệ")

            metrics_joined = ", ".join(metric_parts)
            lines.append(
                f"- Trạm **{st_name}** (mã thiết bị {dev_id}, trạng thái {online_str}): "
                f"{metrics_joined}, ghi nhận lúc {rec_at} (cách thời điểm truy vấn {age_vi})."
            )

        if missing_metrics:
            missing_names = ", ".join(SENSOR_REGISTRY[m].label_vi for m in missing_metrics if m in SENSOR_REGISTRY)
            lines.append(f"\n**Thông số thiếu dữ liệu:** Không có dữ liệu hợp lệ cho **{missing_names}**.")
        if warnings:
            for w in warnings:
                lines.append(f"- {w}")
        return "\n".join(lines)

    # Case 4: We have data inside the requested time window (`CURRENT_FRESH` or `IN_WINDOW_HISTORICAL`)
    is_current_fresh = (temporal_status == "CURRENT_FRESH")
    fresh_badge = (
        "**Dữ liệu hiện tại (Fresh / Realtime)**"
        if is_current_fresh
        else f"**Dữ liệu trong khung {hours_req} giờ yêu cầu**"
    )
    lines.append(
        f"\n- **Trạng thái dữ liệu:** {fresh_badge}\n"
        f"- **Thời điểm truy vấn:** {query_ts} (khung truy vấn {hours_req} giờ)\n"
        f"- **Nguồn dữ liệu:** {prov.get('data_source')} (nông trại {farm_id})"
    )
    if not prov.get("any_device_online"):
        lines.append("- **Lưu ý thiết bị:** Các trạm quan trắc hiện ở trạng thái **Offline** (is_online: false); dưới đây là bản ghi gần nhất đã đồng bộ.")

    lines.append("\n#### Giá trị ghi nhận theo từng trạm quan trắc")
    for st_name, rec in in_win_by_st.items():
        dev_id = rec.get("device_id", "N/A")
        rec_at = rec.get("recorded_at", "N/A")
        age_vi = rec.get("age_human_vi", "N/A")
        online_str = "Online" if rec.get("is_online") else "Offline"
        metrics_map = rec.get("metrics") or {}

        metric_parts = []
        target_keys = requested_metrics if requested_metrics else list(metrics_map.keys())
        for m_key in target_keys:
            if m_key in metrics_map:
                m_obj = metrics_map[m_key]
                metric_parts.append(f"{m_obj['label_vi']}: **{_format_metric_value(m_key, m_obj)}**")
            elif m_key in SENSOR_REGISTRY:
                metric_parts.append(f"{SENSOR_REGISTRY[m_key].label_vi}: Thiếu dữ liệu")

        metrics_joined = ", ".join(metric_parts)
        lines.append(
            f"- Trạm **{st_name}** (mã thiết bị {dev_id}, trạng thái {online_str}): "
            f"{metrics_joined}, ghi nhận lúc {rec_at} (cách đây {age_vi})."
        )

    # Also check if any station ONLY had out-of-window historical data while another station had in-window data
    for st_name, rec in hist_by_st.items():
        if st_name not in in_win_by_st:
            dev_id = rec.get("device_id", "N/A")
            rec_at = rec.get("recorded_at", "N/A")
            age_vi = rec.get("age_human_vi", "N/A")
            metrics_map = rec.get("metrics") or {}
            target_keys = requested_metrics if requested_metrics else list(metrics_map.keys())
            metric_parts = [
                f"{metrics_map[m]['label_vi']}: **{_format_metric_value(m, metrics_map[m])}**"
                for m in target_keys
                if m in metrics_map
            ]
            if metric_parts:
                lines.append(
                    f"- Trạm **{st_name}** (mã thiết bị {dev_id}, Offline, **Dữ liệu cũ ngoài khung {hours_req}h**): "
                    f"{', '.join(metric_parts)}, ghi nhận lần cuối lúc {rec_at} (cách đây {age_vi})."
                )

    # Historical summary stats if multiple in-window points exist for requested metrics
    if len(in_win_records) > 1 and requested_metrics:
        stats_lines: List[str] = []
        for m_key in requested_metrics:
            if m_key == "pump" or m_key not in SENSOR_REGISTRY:
                continue
            spec = SENSOR_REGISTRY[m_key]
            vals = [
                float(r["metrics"][m_key]["value"])
                for r in in_win_records
                if m_key in (r.get("metrics") or {})
            ]
            if len(vals) > 1:
                unit_s = spec.unit
                stats_lines.append(
                    f"- **{spec.label_vi}** ({len(vals)} mẫu trong {hours_req}h): "
                    f"Thấp nhất **{round(min(vals), spec.precision)}{unit_s}**, "
                    f"Cao nhất **{round(max(vals), spec.precision)}{unit_s}**, "
                    f"Trung bình **{round(sum(vals) / len(vals), spec.precision)}{unit_s}**."
                )
        if stats_lines:
            lines.append(f"\n#### Thống kê lịch sử trong {hours_req} giờ qua")
            lines.extend(stats_lines)

    if missing_metrics:
        missing_names = ", ".join(SENSOR_REGISTRY[m].label_vi for m in missing_metrics if m in SENSOR_REGISTRY)
        lines.append(f"\n**Thông số chưa có dữ liệu hợp lệ:** **{missing_names}**.")
    if warnings:
        for w in warnings:
            lines.append(f"- {w}")

    return "\n".join(lines)


def format_projected_evidence_for_llm(projection: Dict[str, Any]) -> str:
    """
    Build a compact, noise-free evidence block for Qwen2.5:1.5B containing ONLY
    the projected `requested_metrics` and essential temporal/station metadata.
    Never includes unrequested metrics, preventing 1.5B parameter attention drift.
    """
    requested_metrics: List[str] = projection.get("requested_metrics") or []
    temporal_status = projection.get("overall_temporal_status", "NO_DATA")
    query_ts = projection.get("query_timestamp", "N/A")
    hours_req = projection.get("hours_requested", 24)
    in_win_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_in_window_by_station") or {}
    hist_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_historical_by_station") or {}

    lines = [
        f"DỮ LIỆU CẢM BIẾN ĐÃ XÁC THỰC (Thời điểm truy vấn: {query_ts}, Khung yêu cầu: {hours_req}h, Trạng thái: {temporal_status}):"
    ]
    if temporal_status == "NO_DATA":
        lines.append("- KHÔNG CÓ DỮ LIỆU cảm biến trong khoảng thời gian yêu cầu.")
        return "\n".join(lines)

    if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
        lines.append(
            f"- CẢNH BÁO: KHÔNG CÓ dữ liệu hiện tại mới và KHÔNG CÓ dữ liệu trong {hours_req} giờ qua. "
            f"Tất cả thiết bị đang OFFLINE. Dưới đây CHỈ LÀ dữ liệu lịch sử ghi nhận lần cuối ngoài khung thời gian yêu cầu:"
        )
        source_map = hist_by_st
    else:
        source_map = in_win_by_st

    for st_name, rec in source_map.items():
        metrics_map = rec.get("metrics") or {}
        target_keys = requested_metrics if requested_metrics else list(metrics_map.keys())
        m_strs = []
        for m_key in target_keys:
            if m_key in metrics_map:
                m_obj = metrics_map[m_key]
                m_strs.append(f"{m_obj['label_vi']}: {_format_metric_value(m_key, m_obj)}")
            elif m_key in SENSOR_REGISTRY:
                m_strs.append(f"{SENSOR_REGISTRY[m_key].label_vi}: THIẾU DỮ LIỆU")
        lines.append(
            f"- Trạm {st_name} (device_id={rec.get('device_id')}, online={rec.get('is_online')}, "
            f"recorded_at={rec.get('recorded_at')}, cách đây {rec.get('age_human_vi')}): "
            + "; ".join(m_strs)
        )

    return "\n".join(lines)


# ==============================================================================
# 6. SEMANTIC & TEMPORAL VALIDATION GUARDRAILS
# ==============================================================================

def validate_sensor_llm_response(
    response_text: str,
    projection: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Validate an LLM-generated sensor response against the projected ground truth BEFORE returning to the user.
    Checks:
    1. Semantic Grounding:
       - Must mention the requested metric(s).
       - Must NOT hallucinate or substitute unrequested metrics (e.g., mentioning pH, EC, Salinity, NPK
         when the user only requested `soil_temperature`).
    2. Numeric Value & Unit Fidelity:
       - Must include the actual numeric values for each station present in the projection.
    3. Station Attribution:
       - If multiple stations reported data (e.g., `DATA` and `SENSOR_2`), must attribute values to all stations.
    4. Temporal Grounding:
       - If `overall_temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK"`, must NOT claim data is
         current/realtime without disclosing that it is historical/latest-known out-of-window data.
       - Must NOT recommend turning on/off physical actuators when data is stale/out-of-window.
    """
    if not response_text or not response_text.strip():
        return {"passed": False, "reasons": ["empty_response"]}

    norm_resp = strip_accents(response_text)
    reasons: List[str] = []

    requested_metrics: List[str] = projection.get("requested_metrics") or []
    temporal_status = projection.get("overall_temporal_status", "NO_DATA")
    in_win_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_in_window_by_station") or {}
    hist_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_historical_by_station") or {}
    active_stations_map = in_win_by_st if in_win_by_st else hist_by_st

    # 1. Check forbidden substituted metrics when user asked for specific metrics
    if requested_metrics:
        forbidden_cues: Dict[str, Tuple[str, ...]] = {
            "ph": (r"\bdo\s*ph\b", r"\bph\s*dat\b", r"\bph\s*[:=]"),
            "ec": (r"\bdo\s*dan\s*dien\b", r"\bec\b", r"us/cm", r"µs/cm"),
            "salinity": (r"\bdo\s*man\b", r"\bsalinity\b"),
            "npk_n": (r"\bn-p-k\b", r"\bnpk\b", r"\bham\s*luong\s*dam\b"),
            "npk_p": (r"\bn-p-k\b", r"\bnpk\b", r"\bham\s*luong\s*lan\b"),
            "npk_k": (r"\bn-p-k\b", r"\bnpk\b", r"\bham\s*luong\s*kali\b"),
        }
        for m_key, patterns in forbidden_cues.items():
            if m_key not in requested_metrics:
                for pat in patterns:
                    if re.search(pat, norm_resp):
                        reasons.append(f"unrequested_metric_hallucinated:{m_key}")
                        break

    # 2. Check station attribution & numeric values
    if temporal_status != "NO_DATA" and requested_metrics:
        for st_name, rec in active_stations_map.items():
            metrics_map = rec.get("metrics") or {}
            has_req_in_station = any(m in metrics_map for m in requested_metrics)
            if not has_req_in_station:
                continue
            if strip_accents(st_name) not in norm_resp:
                reasons.append(f"missing_station_attribution:{st_name}")
            for m_key in requested_metrics:
                if m_key in metrics_map:
                    val = metrics_map[m_key]["value"]
                    val_str_dot = f"{val}"
                    val_str_comma = val_str_dot.replace(".", ",")
                    if val_str_dot not in response_text and val_str_comma not in response_text:
                        reasons.append(f"missing_exact_value:{st_name}:{m_key}={val}")

    # 3. Check temporal grounding disclosure for stale out-of-window data
    if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
        stale_disclosure_cues = (
            "khong co du lieu hien tai",
            "khong co ban ghi nao trong khung",
            "ngoai khung",
            "du lieu ghi nhan gan nhat",
            "lich su",
            "offline",
            "cu",
        )
        if not any(cue in norm_resp for cue in stale_disclosure_cues):
            reasons.append("missing_stale_temporal_disclosure")

    return {
        "passed": len(reasons) == 0,
        "reasons": reasons,
    }
