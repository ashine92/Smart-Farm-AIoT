"""
Skill Router for Smart Farm AI Agent.
Routes user query to the appropriate Skill(s) using deterministic pattern matching
with LLM-based fallback support, selection rationale logging, and Stage 2 Episodic
Experience Replay (Few-Shot in-context learning from past reflections).
Optimized for Qwen2.5 1.5B Instruct and edge computing.
"""

from dataclasses import dataclass, field
import logging
import re
import time
from typing import Any, Dict, List, Optional

from app.agents.intent_router import Intent, IntentRouter, RouteResult, is_agronomic_knowledge_query
from app.agents.skill_registry import SkillMetadata, skill_registry
from app.memory.reflection_engine import EpisodicReflectionEngine, ExperienceTuple

logger = logging.getLogger(__name__)


@dataclass
class SkillRouteDecision:
    """Represents a routing decision to a skill enriched with past episodic experiences."""
    selected_skill: str
    confidence: str  # "high" | "medium" | "low"
    rationale: str
    route_result: RouteResult
    auxiliary_skills: List[str] = field(default_factory=list)
    routing_latency_ms: float = 0.0
    episodic_experiences: List[Dict[str, Any]] = field(default_factory=list)
    few_shot_reflection_prompt: str = ""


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

VIETGAP_KEYWORDS = [
    "vietgap", "nhật ký", "mã qr", "truy xuất", "lô dứa",
    "qr code", "tcvn 11892", "phụ lục c", "biểu mẫu c1", "biểu mẫu c2", "biểu mẫu c3", "biểu mẫu c4"
]


class SkillRouter:
    """Routes user queries to the optimal Agent Skill and attaches Episodic Reflections."""

    @classmethod
    def route_query(
        cls,
        user_message: str,
        active_farm_id: Optional[str] = None,
        include_reflections: bool = True,
    ) -> SkillRouteDecision:
        """
        Determines the primary skill to activate and retrieves similar past experiences
        from `EpisodicReflectionEngine` as Few-Shot In-Context Learning examples.
        """
        start_time = time.time()
        route = IntentRouter.route(user_message)
        q_low = user_message.lower()

        primary_skill = "farm-research"
        auxiliary: List[str] = []
        confidence = route.confidence
        rationale = ""

        # 1. Controlled Actions (S06: farm-controlled-actions)
        has_actuation_verb = any(v in q_low for v in ["bật", "tắt", "mở", "đóng", "khởi động", "dừng", "start", "stop", "turn on", "turn off"])
        has_actuator_noun = any(d in q_low for d in ["máy bơm", "bơm", "van", "quạt", "đèn", "thiết bị"])
        if (has_actuation_verb and has_actuator_noun) or route.intent == Intent.DEVICE_CONTROL:
            primary_skill = "farm-controlled-actions"
            confidence = "high"
            rationale = "Phát hiện yêu cầu thao tác phần cứng hoặc điều khiển thiết bị truyền động (S06)."

        # 2. VietGAP Traceability & QR Code (S07: vietgap-traceability)
        elif any(k in q_low for k in ["vietgap", "nhật ký", "mã qr", "truy xuất", "qr code", "tcvn 11892", "phụ lục c"]) or (
            "lô dứa" in q_low
            and not any(ik in q_low for ik in ["tưới", "lượng nước", "fao", "cảm biến", "độ ẩm đất", "nhiệt độ", "thời tiết", "dự báo", "bệnh", "héo", "thối"])
        ):
            primary_skill = "vietgap-traceability"
            confidence = "high"
            rationale = "Phát hiện yêu cầu lập nhật ký canh tác VietGAP TCVN 11892-1:2026 hoặc truy xuất nguồn gốc mã QR (S07)."

        # Cultivation requirements & seasonal irrigation guidelines are research even when mentioning metrics/watering.
        elif is_agronomic_knowledge_query(user_message):
            primary_skill = "farm-research"
            confidence = "high"
            rationale = "Tra cứu quy trình, chu kỳ tưới mùa vụ hoặc điều kiện canh tác khuyến nghị từ tài liệu (S01)."

        # 3. Scientific Advisory (S03: farm-scientific-advisor)
        elif route.intent == Intent.IRRIGATION_ANALYSIS or any(k in q_low for k in ["tưới", "lượng nước", "fao", "cân bằng nước", "stress nước", "thiếu nước", "nhỏ giọt"]):
            primary_skill = "farm-scientific-advisor"
            auxiliary = ["farm-data-acquisition"]
            confidence = "high"
            rationale = "Phát hiện truy vấn liên quan đến nhu cầu tưới tiêu và cân bằng nước nông trại FAO-56 (S03)."

        # 4. Data Acquisition: Weather (S02: farm-data-acquisition)
        elif route.intent in (Intent.CURRENT_WEATHER, Intent.WEATHER_FORECAST) or any(k in q_low for k in ["thời tiết", "dự báo", "mưa", "ngoài trời"]):
            primary_skill = "farm-data-acquisition"
            confidence = "high"
            rationale = "Phát hiện truy vấn thời tiết thực tế hoặc dự báo khí tượng nông nghiệp (S02)."

        # 5. Data Acquisition: Sensors (S02: farm-data-acquisition)
        elif route.intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY) or any(k in q_low for k in ["cảm biến", "độ ẩm đất", "nhiệt độ đất", "ec", "ph đất", "quan trắc"]):
            primary_skill = "farm-data-acquisition"
            confidence = "high"
            rationale = "Phát hiện truy vấn số đo cảm biến môi trường nông trại ThingsBoard (S02)."

        # 6. Crop Disease Diagnosis (S04: pineapple-disease-diagnosis)
        elif any(k in q_low for k in DISEASE_KEYWORDS):
            primary_skill = "pineapple-disease-diagnosis"
            auxiliary = ["farm-research"]
            confidence = "high"
            rationale = "Phát hiện triệu chứng dịch bệnh hoặc sâu hại trên cây dứa MD2 (S04)."

        # 7. Report Automation (S05: farm-report-automation)
        elif any(k in q_low for k in ["báo cáo", "report", "tổng hợp tuần", "xuất file", "gửi mail"]):
            primary_skill = "farm-report-automation"
            confidence = "high"
            rationale = "Phát hiện yêu cầu tổng hợp báo cáo vận hành trang trại hoặc phát cảnh báo (S05)."

        # 8. Research & Pineapple Agronomy (S01: farm-research)
        elif any(k in q_low for k in PINEAPPLE_MD2_KEYWORDS) or any(k in q_low for k in ["kc", "hệ số", "ra hoa", "khí khổng", "cam"]):
            primary_skill = "farm-research"
            confidence = "high"
            rationale = "Phát hiện câu hỏi về đặc tính sinh lý CAM, giống hoặc quy trình canh tác dứa MD2 (S01)."

        # 9. General Knowledge / RAG Fallback (S01: farm-research)
        elif route.intent == Intent.KNOWLEDGE_SEARCH or route.lane.value == "knowledge":
            primary_skill = "farm-research"
            confidence = "medium"
            rationale = "Truy xuất kiến thức chung từ cơ sở dữ liệu tri thức nông trại (S01)."

        # 10. Unrecognized Fallback
        else:
            primary_skill = "farm-research"
            confidence = "low"
            rationale = "Không khớp mẫu xác định; chuyển tiếp về quy trình đối chiếu bằng chứng tri thức (S01)."

        # Stage 2: Query similar past Episodic Reflections for Few-Shot Experience Replay
        experiences_dicts: List[Dict[str, Any]] = []
        few_shot_prompt = ""
        if include_reflections:
            try:
                similar_exps = EpisodicReflectionEngine.retrieve_similar_experiences_sync(
                    query=user_message,
                    skill_name=primary_skill,
                    top_k=2,
                )
                if similar_exps:
                    experiences_dicts = [e.to_dict() for e in similar_exps]
                    few_shot_prompt = EpisodicReflectionEngine.format_few_shot_prompt(similar_exps)
            except Exception as ref_err:
                logger.debug("SkillRouter reflection lookup skipped: %s", ref_err)

        latency_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(
            f"[SkillRouter] Query: '{user_message[:40]}' → Skill: {primary_skill} "
            f"(conf={confidence}, aux={auxiliary}, reflections={len(experiences_dicts)}, {latency_ms}ms)"
        )

        return SkillRouteDecision(
            selected_skill=primary_skill,
            confidence=confidence,
            rationale=rationale,
            route_result=route,
            auxiliary_skills=auxiliary,
            routing_latency_ms=latency_ms,
            episodic_experiences=experiences_dicts,
            few_shot_reflection_prompt=few_shot_prompt,
        )

    @classmethod
    async def route_query_with_experiences(
        cls,
        user_message: str,
        active_farm_id: Optional[str] = None,
    ) -> SkillRouteDecision:
        """Async routing that also pulls persisted reflections from PostgreSQL `agent_reflections`."""
        decision = cls.route_query(user_message, active_farm_id=active_farm_id, include_reflections=False)
        from app.agents.intent_router import Lane, is_conversational_greeting
        import asyncio
        if decision.route_result.lane != Lane.CHAT and not is_conversational_greeting(user_message):
            try:
                async with asyncio.timeout(1.5):
                    similar_exps = await EpisodicReflectionEngine.retrieve_similar_experiences(
                        query=user_message,
                        skill_name=decision.selected_skill,
                        farm_id=active_farm_id,
                        top_k=2,
                    )
                if similar_exps:
                    decision.episodic_experiences = [e.to_dict() for e in similar_exps]
                    decision.few_shot_reflection_prompt = EpisodicReflectionEngine.format_few_shot_prompt(similar_exps)
            except Exception as e:
                logger.debug("Async reflection retrieval in SkillRouter fallback to sync: %s", e)
                try:
                    similar_exps = EpisodicReflectionEngine.retrieve_similar_experiences_sync(
                        query=user_message,
                        skill_name=decision.selected_skill,
                        top_k=2,
                    )
                    if similar_exps:
                        decision.episodic_experiences = [e.to_dict() for e in similar_exps]
                        decision.few_shot_reflection_prompt = EpisodicReflectionEngine.format_few_shot_prompt(similar_exps)
                except Exception:
                    pass
        return decision
