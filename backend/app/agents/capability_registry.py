"""
Capability Registry for Smart Farm AI Agent.

Enhanced registry with structured metadata for each capability.
This is the single source of truth for feature availability.
Qwen MUST NOT hallucinate capabilities not listed here.

Luồng: User Query → IntentRouter → Capability Registry → Handler → Tool/RAG → Response
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class CapabilityStatus(str, Enum):
    ACTIVE = "active"           # Fully functional
    MOCK = "mock"               # Returns simulated data
    SCAFFOLD = "scaffold"       # Framework ready, model not deployed
    DISABLED = "disabled"       # Explicitly turned off


@dataclass
class Capability:
    """Structured capability definition with full metadata."""
    name: str
    description: str
    status: CapabilityStatus
    tools: List[str]                              # Tools this capability requires
    required_inputs: List[str] = field(default_factory=list)  # Required user inputs
    optional_inputs: List[str] = field(default_factory=list)  # Optional inputs
    needs_rag: bool = False                       # Whether RAG retrieval is needed
    needs_multi_step: bool = False                # Whether multi-step reasoning is needed
    lane: str = "simple"                          # "simple" | "knowledge" | "complex" | "chat"
    output_format: str = "table"                  # "table" | "text" | "image" | "json"
    preconditions: List[str] = field(default_factory=list)   # e.g., ["api_key_configured"]
    unsupported_message: str = ""                 # User-friendly message when unavailable


# ---------------------------------------------------------------------------
# Registry Data
# ---------------------------------------------------------------------------
CAPABILITIES: Dict[str, Capability] = {
    # ── Weather ──
    "weather.current": Capability(
        name="weather.current",
        description="Tra cứu thời tiết hiện tại tại vị trí nông trại",
        status=CapabilityStatus.ACTIVE,
        tools=["weather.get_current"],
        preconditions=["WEATHER_API_KEY configured"],
        output_format="table",
    ),
    "weather.forecast": Capability(
        name="weather.forecast",
        description="Dự báo thời tiết nhiều ngày",
        status=CapabilityStatus.ACTIVE,
        tools=["weather.get_forecast"],
        optional_inputs=["days"],
        preconditions=["WEATHER_API_KEY configured"],
        output_format="table",
    ),

    # ── IoT / Telemetry ──
    "iot.telemetry.latest": Capability(
        name="iot.telemetry.latest",
        description="Lấy dữ liệu cảm biến mới nhất (nhiệt độ, độ ẩm, pH, EC...)",
        status=CapabilityStatus.ACTIVE,
        tools=["database.query_sensors"],
        required_inputs=["farm_id"],
        output_format="table",
    ),
    "iot.telemetry.history": Capability(
        name="iot.telemetry.history",
        description="Lấy lịch sử dữ liệu cảm biến",
        status=CapabilityStatus.ACTIVE,
        tools=["database.query_sensors"],
        required_inputs=["farm_id"],
        optional_inputs=["hours", "sensor_type"],
        output_format="table",
    ),

    # ── Device ──
    "iot.device.list": Capability(
        name="iot.device.list",
        description="Danh sách thiết bị trong nông trại",
        status=CapabilityStatus.ACTIVE,
        tools=["database.get_devices"],
        required_inputs=["farm_id"],
        output_format="table",
    ),
    "iot.device.state": Capability(
        name="iot.device.state",
        description="Trạng thái cụ thể của một thiết bị",
        status=CapabilityStatus.ACTIVE,
        tools=["database.get_devices"],
        required_inputs=["farm_id"],
        optional_inputs=["device_type", "device_identifier"],
        output_format="text",
    ),

    # ── Alarms ──
    "alarm.recent": Capability(
        name="alarm.recent",
        description="Cảnh báo đang hoạt động",
        status=CapabilityStatus.ACTIVE,
        tools=["database.get_alarms"],
        required_inputs=["farm_id"],
        output_format="table",
    ),
    "alarm.history": Capability(
        name="alarm.history",
        description="Lịch sử cảnh báo",
        status=CapabilityStatus.ACTIVE,
        tools=["database.get_alarms"],
        required_inputs=["farm_id"],
        output_format="table",
    ),

    # ── Knowledge / RAG ──
    "knowledge.search": Capability(
        name="knowledge.search",
        description="Tra cứu tài liệu kỹ thuật nông nghiệp",
        status=CapabilityStatus.ACTIVE,
        tools=["knowledge.search"],
        required_inputs=["query"],
        needs_rag=True,
        lane="knowledge",
        output_format="text",
    ),

    # ── Analytics / ML ──
    "analytics.yield_forecast": Capability(
        name="analytics.yield_forecast",
        description="Dự báo sản lượng thu hoạch",
        status=CapabilityStatus.SCAFFOLD,
        tools=["forecast.predict_yield"],
        required_inputs=["farm_id", "crop_type"],
        unsupported_message=(
            "Hệ thống hiện chưa tích hợp mô hình dự báo sản lượng (Yield Forecast) "
            "nên chưa thể đưa ra dự báo đáng tin cậy. "
            "Mô hình đang được phát triển (XGBoost framework đã sẵn sàng)."
        ),
    ),
    "analytics.env_forecast": Capability(
        name="analytics.env_forecast",
        description="Dự báo biến động vi khí hậu theo giờ từ Open-Meteo API",
        status=CapabilityStatus.ACTIVE,
        tools=["forecast.predict_environment"],
        required_inputs=["farm_id"],
        output_format="table",
    ),

    # ── FAO-56 Irrigation Decision Support ──
    "irrigation.analyze": Capability(
        name="irrigation.analyze",
        description="Phân tích nhu cầu tưới tiêu cho dứa MD2 theo mô hình cân bằng nước FAO-56",
        status=CapabilityStatus.ACTIVE,
        tools=["irrigation.analyze_need"],
        optional_inputs=["farm_id", "plot_id", "date", "irrigated_area_m2", "flow_rate_m3_h"],
        output_format="table",
    ),

    # ── Vision ──
    "vision.disease_detection": Capability(
        name="vision.disease_detection",
        description="Phân tích hình ảnh cây trồng, phát hiện bệnh",
        status=CapabilityStatus.ACTIVE,
        tools=["classify_pineapple_disease"],
        required_inputs=["image_url"],
        output_format="table",
    ),

    # ── Actions ──
    "qr.generate": Capability(
        name="qr.generate",
        description="Tạo mã QR từ dữ liệu",
        status=CapabilityStatus.DISABLED,
        tools=[],
        required_inputs=["data"],
        output_format="text",
        unsupported_message="Nghiệp vụ tạo mã QR truy xuất nguồn gốc tạm thời chưa kích hoạt trên hệ thống.",
    ),
    "report.generate": Capability(
        name="report.generate",
        description="Tạo báo cáo nông trại trực quan",
        status=CapabilityStatus.ACTIVE,
        tools=["report.generate"],
        required_inputs=["title", "content_markdown"],
        output_format="text",
    ),
    "report.list": Capability(
        name="report.list",
        description="Danh sách báo cáo đã tạo",
        status=CapabilityStatus.DISABLED,
        tools=[],
        output_format="table",
        unsupported_message="Danh sách báo cáo tải về hiện được quản lý trực tiếp qua giao diện người dùng (UI).",
    ),
    "report.read": Capability(
        name="report.read",
        description="Đọc nội dung báo cáo",
        status=CapabilityStatus.ACTIVE,
        tools=["filesystem.read_file"],
        required_inputs=["filepath"],
        output_format="text",
    ),

    # ── Notification ──
    "notification.send": Capability(
        name="notification.send",
        description="Gửi thông báo qua email hoặc webhook",
        status=CapabilityStatus.ACTIVE,
        tools=["notification.send"],
        required_inputs=["type", "recipient", "subject", "message"],
        preconditions=["SMTP or Webhook configured"],
        output_format="text",
    ),

    # ── Web Search ──
    "web.search": Capability(
        name="web.search",
        description="Tìm kiếm thông tin trên Internet",
        status=CapabilityStatus.ACTIVE,
        tools=["web.search"],
        required_inputs=["query"],
        output_format="text",
    ),
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def is_capable(capability_key: str) -> bool:
    """Check if a capability is available and active."""
    cap = CAPABILITIES.get(capability_key)
    if cap is None:
        return False
    return cap.status in (CapabilityStatus.ACTIVE, CapabilityStatus.MOCK)


def get_capability(capability_key: str) -> Optional[Capability]:
    """Get full capability metadata."""
    return CAPABILITIES.get(capability_key)


def get_unsupported_message(capability_key: str) -> str:
    """Return a user-friendly message for unsupported capabilities."""
    cap = CAPABILITIES.get(capability_key)
    if cap and cap.unsupported_message:
        return cap.unsupported_message
    return f"Tính năng '{capability_key}' chưa được tích hợp vào hệ thống."


def list_capabilities(status_filter: Optional[CapabilityStatus] = None) -> List[Capability]:
    """List all capabilities, optionally filtered by status."""
    caps = list(CAPABILITIES.values())
    if status_filter:
        caps = [c for c in caps if c.status == status_filter]
    return caps


def get_capability_summary() -> Dict[str, List[str]]:
    """Get capabilities grouped by status for reporting."""
    summary: Dict[str, List[str]] = {}
    for cap in CAPABILITIES.values():
        status_key = cap.status.value
        if status_key not in summary:
            summary[status_key] = []
        summary[status_key].append(f"{cap.name}: {cap.description}")
    return summary
