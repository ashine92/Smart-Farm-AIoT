"""
Skill Router for Smart Farm AI Agent.
Routes user query to the appropriate Skill(s) using deterministic pattern matching
with LLM-based fallback support and selection rationale logging.
Optimized for Qwen2.5 1.5B Instruct and edge computing.
"""

from dataclasses import dataclass, field
import logging
import re
import time
from typing import Any, Dict, List, Optional

from app.agents.intent_router import Intent, IntentRouter, RouteResult
from app.agents.skill_registry import SkillMetadata, skill_registry

logger = logging.getLogger(__name__)


@dataclass
class SkillRouteDecision:
    """Represents a routing decision to a skill."""
    selected_skill: str
    confidence: str  # "high" | "medium" | "low"
    rationale: str
    route_result: RouteResult
    auxiliary_skills: List[str] = field(default_factory=list)
    routing_latency_ms: float = 0.0


# Keyword patterns for sub-topic disambiguation
DISEASE_KEYWORDS = [
    "bệnh", "héo", "thối", "sâu", "rệp", "nấm", "vàng lá", "cháy lá",
    "đốm lá", "wilt", "phytophthora", "thối nõn", "thối ngọn", "rệp sáp", "triệu chứng",
    "bảo vệ thực vật", "thuốc", "phác đồ"
]

PINEAPPLE_MD2_KEYWORDS = [
    "md2", "dứa", "cam", "khí khổng", "sinh lý", "giống dứa", "bén rễ",
    "xử lý ra hoa", "khí đá", "ethrel", "ethephon", "độ brix", "kali", "phân bón"
]

IRRIGATION_KEYWORDS = [
    "tưới", "nước", "hạn", "cần tưới", "fao", "eto", "etc", "độ ẩm", "đất khô",
    "bù nước", "bốc thoát hơi", "máy bơm tưới", "nhỏ giọt"
]


class SkillRouter:
    """Routes user queries to the optimal Agent Skill."""

    @classmethod
    def route_query(
        cls,
        user_message: str,
        active_farm_id: Optional[str] = None,
    ) -> SkillRouteDecision:
        """
        Determines the primary skill to activate.
        Deterministic priority:
        1. Base intent classification from IntentRouter
        2. Domain-specific keyword disambiguation
        3. Fallback to rag-evidence or general chat
        """
        start_time = time.time()
        route = IntentRouter.route(user_message)
        q_low = user_message.lower()

        primary_skill = "rag-evidence"
        auxiliary: List[str] = []
        confidence = route.confidence
        rationale = ""

        # 1. IoT Actuation & Device Control (Side-effecting or actuator state)
        has_actuation_verb = any(v in q_low for v in ["bật", "tắt", "mở", "đóng", "khởi động", "dừng", "start", "stop", "turn on", "turn off"])
        has_actuator_noun = any(d in q_low for d in ["máy bơm", "bơm", "van", "quạt", "đèn", "thiết bị"])
        if (has_actuation_verb and has_actuator_noun) or route.intent == Intent.DEVICE_CONTROL:
            primary_skill = "iot-control-safety"
            confidence = "high"
            rationale = "Phát hiện yêu cầu thao tác phần cứng hoặc điều khiển thiết bị truyền động."

        # 2. Irrigation Advisor (Water balance, irrigation planning, FAO-56, water stress)
        elif route.intent == Intent.IRRIGATION_ANALYSIS or any(k in q_low for k in ["tưới", "lượng nước", "fao", "cân bằng nước", "stress nước", "thiếu nước", "nhỏ giọt"]):
            primary_skill = "irrigation-advisor"
            auxiliary = ["sensor-validation", "weather-analysis"]
            confidence = "high"
            rationale = "Phát hiện truy vấn liên quan đến nhu cầu tưới tiêu và cân bằng nước nông trại."

        # 3. Weather Analysis (Current weather, forecast, rain, outdoor conditions)
        elif route.intent in (Intent.CURRENT_WEATHER, Intent.WEATHER_FORECAST) or any(k in q_low for k in ["thời tiết", "dự báo", "mưa", "ngoài trời"]):
            primary_skill = "weather-analysis"
            confidence = "high"
            rationale = "Phát hiện truy vấn thời tiết thực tế hoặc dự báo khí tượng."

        # 4. Sensor & Telemetry Validation (Soil moisture, soil temp, EC, sensor health)
        elif route.intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY) or any(k in q_low for k in ["cảm biến", "độ ẩm đất", "nhiệt độ đất", "ec", "ph đất", "quan trắc"]):
            primary_skill = "sensor-validation"
            confidence = "high"
            rationale = "Phát hiện truy vấn số đo cảm biến môi trường nông trại."

        # 5. Crop Disease Advisor
        elif any(k in q_low for k in DISEASE_KEYWORDS):
            primary_skill = "disease-advisor"
            auxiliary = ["rag-evidence"]
            confidence = "high"
            rationale = "Phát hiện triệu chứng dịch bệnh hoặc sâu hại trên cây trồng."

        # 6. Pineapple MD2 Physiology & Agronomy
        elif any(k in q_low for k in PINEAPPLE_MD2_KEYWORDS) or any(k in q_low for k in ["kc", "hệ số", "ra hoa", "khí khổng", "cam"]):
            primary_skill = "pineapple-md2-expert"
            auxiliary = ["rag-evidence"]
            confidence = "high"
            rationale = "Phát hiện câu hỏi về đặc tính sinh lý CAM, giống hoặc quy trình canh tác dứa MD2."

        # 7. Notion MCP Integration
        elif route.intent in (Intent.NOTION_TOOLS_LIST, Intent.NOTION_RETRIEVAL, Intent.NOTION_ACTION):
            primary_skill = "rag-evidence"
            confidence = "high"
            rationale = "Phát hiện truy vấn liên kết hoặc tài liệu trên Notion MCP Server."

        # 8. General Knowledge / RAG Fallback
        elif route.intent == Intent.KNOWLEDGE_SEARCH or route.lane.value == "knowledge":
            primary_skill = "rag-evidence"
            confidence = "medium"
            rationale = "Truy xuất kiến thức chung từ cơ sở dữ liệu tri thức nông trại."

        # 8. Unrecognized Fallback
        else:
            primary_skill = "rag-evidence"
            confidence = "low"
            rationale = "Không khớp mẫu xác định; chuyển tiếp về quy trình đối chiếu bằng chứng tri thức."

        latency_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(
            f"[SkillRouter] Query: '{user_message[:40]}' → Skill: {primary_skill} "
            f"(conf={confidence}, aux={auxiliary}, {latency_ms}ms)"
        )

        return SkillRouteDecision(
            selected_skill=primary_skill,
            confidence=confidence,
            rationale=rationale,
            route_result=route,
            auxiliary_skills=auxiliary,
            routing_latency_ms=latency_ms,
        )
