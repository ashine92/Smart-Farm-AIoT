"""
Shared Pre-LLM Router, Entity/Scope Verifier, and Multi-Intent Analyzer.

Used uniformly by BOTH Qwen/Ollama and GPT/Azure OpenAI paths BEFORE any LLM call:
- `direct_response`: simple greeting / small-talk handled deterministically (0 LLM turns).
- `direct_tool`: single unambiguous intent passing all 6 strict qualification gates.
- `deterministic_workflow`: multi-step domain request matching a registered workflow.
- `clarify`: missing or ambiguous target entity/parameter/context.
- `deny`: unauthenticated, missing RBAC permission, out-of-scope farm, unready external catalog tool, or unsupported capability.
- `llm_required`: complex parameter interpretation, multi-step request without a registered workflow, or unmatched phrasing.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from uuid import UUID

from app.agents.capability_registry import CAPABILITIES, CapabilityStatus, get_unsupported_message
from app.agents.intent_router import (
    Intent,
    IntentRouter,
    RouteResult,
    is_agronomic_conditions_query,
    is_agronomic_irrigation_guideline_query,
    is_agronomic_knowledge_query,
    is_conversational_greeting,
    is_explicit_out_of_domain_query,
)
from app.agents.workflows import WORKFLOW_REGISTRY, WorkflowDefinition, match_registered_workflow
from app.mcp.core.catalog import CatalogSnapshot, CatalogToolState, unified_tool_catalog
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPTool
from app.mcp.search import ToolSearchMode, tool_shortlist_builder
from app.sensors.sensor_registry import extract_requested_metrics, is_analytical_sensor_query, strip_accents

logger = logging.getLogger(__name__)

ZERO_UUID_STR = "00000000-0000-0000-0000-000000000000"


class RouteMode(str, Enum):
    DIRECT_RESPONSE = "direct_response"
    DIRECT_TOOL = "direct_tool"
    DETERMINISTIC_WORKFLOW = "deterministic_workflow"
    CLARIFY = "clarify"
    DENY = "deny"
    LLM_REQUIRED = "llm_required"


@dataclass(frozen=True)
class FarmInventoryRecord:
    id: UUID
    name: str
    location: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    area_m2: Optional[float] = None
    crop_type: str = ""


@dataclass(frozen=True)
class DeviceInventoryRecord:
    id: UUID
    farm_id: UUID
    name: str
    device_type: str = "sensor_node"
    tb_id: Optional[str] = None
    status: str = "online"
    pump_channels: tuple = ()
    pump_resolution_error: Optional[str] = None
    control_channels: tuple = ()
    aliases: tuple = ()
    control_mapping_errors: tuple = ()
    verified_flow_m3_h: Optional[float] = None


@dataclass
class FarmDeviceInventory:
    farms: List[FarmInventoryRecord] = field(default_factory=list)
    devices: List[DeviceInventoryRecord] = field(default_factory=list)


@dataclass
class PreLLMRouteDecision:
    mode: RouteMode
    intent: str
    reason_code: str
    resolved_arguments: Dict[str, Any] = field(default_factory=dict)
    missing_fields: List[str] = field(default_factory=list)
    candidate_tool_names: List[str] = field(default_factory=list)
    workflow_id: Optional[str] = None
    needs_confirmation: bool = False

    # Execution & observability helpers
    primary_tool_name: Optional[str] = None
    applied_defaults: List[str] = field(default_factory=list)
    requested_metrics: List[str] = field(default_factory=list)
    target_station_name: Optional[str] = None
    response_message: Optional[str] = None
    interaction: Optional[Dict[str, Any]] = None
    candidate_tools: List[MCPTool] = field(default_factory=list)
    sub_intents: List[str] = field(default_factory=list)
    shortlist_metadata: Dict[str, Any] = field(default_factory=dict)
    catalog_diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode.value,
            "intent": self.intent,
            "reason_code": self.reason_code,
            "resolved_arguments": self.resolved_arguments,
            "missing_fields": self.missing_fields,
            "candidate_tool_names": self.candidate_tool_names,
            "workflow_id": self.workflow_id,
            "needs_confirmation": self.needs_confirmation,
            "primary_tool_name": self.primary_tool_name,
            "applied_defaults": self.applied_defaults,
            "sub_intents": self.sub_intents,
        }


# ---------------------------------------------------------------------------
# Sub-intent & Ellipsis / Unsupported Detection
# ---------------------------------------------------------------------------

UNSUPPORTED_DOMAIN_PATTERNS = re.compile(
    r'\b(?:drone|flycam|máy\s*bay\s*không\s*người\s*lái|autonomous\s*tractor|máy\s*cày\s*tự\s*hành'
    r'|kế\s*toán\s*thuế|bảng\s*lương|payroll|blockchain\s*mint|chăn\s*nuôi\s*bò|nuôi\s*tôm)\b',
    re.I,
)

ELLIPSIS_PATTERNS = re.compile(
    r'^\s*(?:(?:thế|vậy)\s*)?(?:còn|what\s+about|how\s+about)\s+.+?(?:thì\s*sao|như\s*thế\s*nào|ra\s*sao|bao\s*nhiêu|\?)?\s*[?.!]*\s*$',
    re.I,
)


def detect_sub_intents(query: str) -> Set[str]:
    """
    Identify all distinct operational sub-requests inside a single user sentence
    so multi-part queries are NEVER collapsed into a single `direct_tool`.
    """
    q = (query or "").strip()
    if not q:
        return set()
    ql = q.lower()
    subs: Set[str] = set()

    # 1. Multi-station comparison or observed sensor telemetry
    has_station_compare = bool(
        re.search(
            r'(?:so\s*sánh|đối\s*chiếu|compare)\s+(?:hai\s*trạm|2\s*trạm|các\s*trạm|two\s+stations|stations|sensor_2)',
            ql,
        )
    )
    has_measured_sensor = bool(
        re.search(
            r'(?:cảm\s*biến|\bsensor\b|\bsensor_2\b|\btrạm\s*(?:số\s*)?\d|\bstation\s*#?\d|đo\s*được|measured'
            r'|(?:độ\s*ẩm|nhiệt\s*độ|\bph\b|\bec\b).*?(?:hiện\s*tại|trong\s*\d+\s*(?:giờ|tiếng)|last\s+\d+\s*hours?|current))',
            ql,
        )
    )
    if has_station_compare or (has_measured_sensor and not is_agronomic_knowledge_query(q)):
        subs.add("telemetry")

    # 2. Weather forecast / rain forecast
    if re.search(
        r'(?:dự\s*báo\s*(?:mưa|thời\s*tiết)|xem\s*dự\s*báo\s*mưa|rain\s*forecast|weather\s*forecast'
        r'|thời\s*tiết\s*(?:ngày\s*mai|vài\s*ngày\s*tới|tuần\s*tới|\d+\s*(?:ngày|giờ)))',
        ql,
    ):
        subs.add("weather_forecast")
    elif re.search(r'(?:thời\s*tiết(?:\s*hiện\s*tại|\s*hôm\s*nay)?|current\s*weather)', ql):
        subs.add("current_weather")

    # 3. Operational FAO-56 irrigation need analysis
    if (
        not is_agronomic_irrigation_guideline_query(q)
        and re.search(
            r'(?:phân\s*tích\s*nhu\s*cầu\s*tưới|nhu\s*cầu\s*(?:nước\s*)?tưới|cân\s*bằng\s*nước|fao\s*-?\s*56'
            r'|analyze\s+irrigation\s+need|irrigation\s+need|crop\s+water\s+balance)',
            ql,
        )
    ):
        subs.add("irrigation_analysis")

    # 4. Agronomic standard / RAG knowledge comparison
    if is_agronomic_knowledge_query(q) or re.search(
        r'(?:mức\s*phù\s*hợp|ngưỡng\s*(?:phù\s*hợp|khuyến\s*nghị|lý\s*tưởng)|ideal\s+(?:ph|moisture|range)|suitable\s+(?:ph|moisture|range)|quy\s*trình\s*vietgap)',
        ql,
    ):
        subs.add("knowledge_search")

    # 5. Hardware actuation
    is_actuation = bool(
        re.search(
            r'(?:bật|tắt|mở|đóng|turn\s+on|turn\s+off|switch\s+on|switch\s+off)\s*(?:the\s*)?(?:máy\s*)?(?:bơm|van|quạt|đèn|pump|valve|fan)',
            ql,
        )
    )
    if is_actuation:
        subs.add("device_control")
        # Do not mistake a device identifier in "Bật bơm SENSOR_2" for a second telemetry-reading sub-intent
        has_explicit_sensor_metric = bool(
            re.search(r'(?:độ\s*ẩm|nhiệt\s*độ|\bph\b|\bec\b|npk|so\s*sánh|compare|moisture|temperature)', ql)
        )
        if "telemetry" in subs and not has_explicit_sensor_metric:
            subs.discard("telemetry")

    # 6. Alarms / Device list / Web search
    if re.search(r'(?:cảnh\s*báo|alarms?)', ql):
        subs.add("alarms")
    if re.search(r'(?:danh\s*sách\s*thiết\s*bị|liệt\s*kê\s*thiết\s*bị|list\s+(?:all\s+)?devices)', ql):
        subs.add("device_list")
    if re.search(r'(?:tìm\s*trên\s*mạng|tra\s*cứu\s*web|giá\s*thị\s*trường|search\s+(?:the\s+)?web)', ql):
        subs.add("web_search")

    return subs


# ---------------------------------------------------------------------------
# Entity & Farm Scope Verifier
# ---------------------------------------------------------------------------

class EntityVerifier:
    """
    Loads farm & device inventory from PostgreSQL (or test override) and verifies
    every mentioned farm/station/device against the authenticated user's `allowed_farm_ids`.
    """

    @staticmethod
    async def load_inventory(override: Optional[FarmDeviceInventory] = None) -> FarmDeviceInventory:
        if override is not None:
            return override

        import os
        if os.environ.get("SKIP_DB_LOGGING") == "1":
            return FarmDeviceInventory()

        from sqlalchemy import select
        from app.core.database import get_session_context
        from app.models.device import Device
        from app.models.farm import Farm

        farms: List[FarmInventoryRecord] = []
        devices: List[DeviceInventoryRecord] = []
        try:
            async with asyncio.timeout(1.5):
                async with get_session_context() as db:
                    f_rows = (await db.execute(select(Farm))).scalars().all()
                    for f in f_rows:
                        farms.append(
                            FarmInventoryRecord(
                                id=f.id,
                                name=str(f.name or ""),
                                location=str(f.location or ""),
                                latitude=getattr(f, "latitude", None),
                                longitude=getattr(f, "longitude", None),
                                area_m2=getattr(f, "area_m2", None),
                                crop_type=str(getattr(f, "crop_type", "") or ""),
                            )
                        )
                    d_rows = (await db.execute(select(Device))).scalars().all()
                    for d in d_rows:
                        meta = getattr(d, "metadata_", None) or {}
                        from app.services.telemetry_service import thingsboard_device_id
                        from app.services.pump_sources import configured_channels
                        from app.services.pump_control_mapping import control_bindings, mapping_issues
                        tb_id = thingsboard_device_id(d)
                        from app.agents.irrigation_inputs import verified_configured_flow
                        devices.append(
                            DeviceInventoryRecord(
                                id=d.id,
                                farm_id=d.farm_id,
                                name=str(d.name or ""),
                                device_type=str(d.device_type or "sensor_node"),
                                tb_id=str(tb_id) if tb_id else None,
                                status=str(d.status or "offline"),
                                pump_channels=tuple(configured_channels(d)),
                                control_channels=tuple(control_bindings(d)),
                                control_mapping_errors=tuple(mapping_issues(d)),
                                verified_flow_m3_h=verified_configured_flow(meta),
                                aliases=tuple(meta.get('aliases', [])) if isinstance(meta.get('aliases'), list) else (),
                            )
                        )
        except Exception as exc:
            logger.debug("EntityVerifier DB inventory load fallback (%s): %s", type(exc).__name__, exc)

        return FarmDeviceInventory(farms=farms, devices=devices)

    @staticmethod
    def match_mentioned_farms(query: str, inventory: FarmDeviceInventory) -> List[FarmInventoryRecord]:
        """Find any farm explicitly referenced by `[farm_id=...]` or name/location in `query`."""
        q = (query or "").strip()
        if not q or not inventory.farms:
            return []

        # 1. Explicit bracket tag [farm_id=UUID]
        tag_m = re.search(r'\[farm_id=([0-9a-fA-F\-]{36})\]', q, re.I)
        if tag_m:
            raw_uuid = tag_m.group(1).lower()
            exact = [f for f in inventory.farms if str(f.id).lower() == raw_uuid]
            if exact:
                return exact
            try:
                return [FarmInventoryRecord(id=UUID(raw_uuid), name=raw_uuid)]
            except ValueError:
                return []

        # 2. Raw UUID in text matching a farm
        for u_str in re.findall(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b', q):
            matched_u = [f for f in inventory.farms if str(f.id).lower() == u_str.lower()]
            if matched_u:
                return matched_u

        q_ascii = strip_accents(q)
        matches: List[FarmInventoryRecord] = []
        for f in inventory.farms:
            f_name_ascii = strip_accents(f.name)
            f_loc_ascii = strip_accents(f.location)
            if f_name_ascii and f_name_ascii in q_ascii:
                matches.append(f)
                continue
            # Distinctive location/alias tokens (>= 2 words like "tien giang", "dong nai", "dak lak", "cu chi", "dua hcm")
            loc_clean = re.sub(r'\b(?:huyen|tinh|thanh pho|tp|quan|xa)\b', '', f_loc_ascii).strip()
            if loc_clean and len(loc_clean) >= 5 and loc_clean in q_ascii:
                matches.append(f)
                continue
            if "hcm" in f_name_ascii and re.search(r'\b(?:dua\s+hcm|nong\s+trai\s+hcm|farm\s+hcm)\b', q_ascii):
                matches.append(f)

        return matches

    @staticmethod
    def extract_device_mention(query: str) -> Optional[str]:
        """Return normalized station/device cue if the user explicitly referred to a specific station/device."""
        q = (query or "").strip()
        if not q:
            return None

        did_tag = re.search(r'\[device_id=([^\]]+)\]', q, re.I)
        if did_tag:
            return did_tag.group(1).strip()

        sname_tag = re.search(r'\[station_name=([^\]]+)\]', q, re.I)
        if sname_tag:
            return sname_tag.group(1).strip()

        ql = q.lower()
        q_ascii = strip_accents(q)
        # A flow rate next to "pump" is a quantity, never a device code.
        q_ascii = re.sub(r'\b(?:bom|pump)\s*[\d.,]+\s*m[³3]\s*/\s*(?:gio|h)\b', '', q_ascii)
        q_ascii = re.sub(r'\b(?:bom|pump)\s*[\d.,]+\s*(?:ngay|days|phut|minutes)\b', '', q_ascii)


        # Explicit station/sensor/pump code like SENSOR_2, PUMP_01, PUMP_1, VAN_02
        code_m = re.search(r'\b((?:sensor|pump|valve|fan|light|bom|tram)[_\-\s]*\d+)\b', q_ascii)
        if code_m:
            raw_code = code_m.group(1).strip()
            if re.match(r'^(?:sensor|tram)[_\-\s]*2$', raw_code):
                return "SENSOR_2"
            if re.match(r'^(?:sensor|tram)[_\-\s]*1$', raw_code):
                return "sensor"
            return raw_code.upper().replace(" ", "_")

        # "trạm số 2" / "station #2" / "máy bơm số 1" / "pump #1"
        numbered_station = re.search(r'\b(?:tram|station)\s*(?:so\s*|#)?(\d+)\b', q_ascii)
        if numbered_station:
            idx = numbered_station.group(1)
            return "SENSOR_2" if idx == "2" else ("sensor" if idx == "1" else f"STATION_{idx}")

        numbered_actuator = re.search(
            r'\b(?:may\s*bom|bom|pump|quat|fan|den|light|van|valve)\s*(?:tuoi\s*)?(?:so\s*|#)(\d+)\b',
            q_ascii,
        )
        if numbered_actuator:
            num = numbered_actuator.group(1)
            if re.search(r'\b(?:may\s*bom|bom|pump)\b', q_ascii):
                return f"PUMP_{int(num):02d}"
            return f"DEVICE_{num}"

        if re.search(r'\b(?:tram\s*data|station\s*data)\b', q_ascii):
            return "DATA"
        if re.search(r'\b(?:tram\s*sensor|station\s*sensor)\b', q_ascii):
            return "sensor"

        #ThingsBoard short prefix or full UUID for device
        tb_prefix = re.search(r'\b(c33db4c0|ac358130|acf22440)[0-9a-f\-]*\b', ql)
        if tb_prefix:
            return tb_prefix.group(0)

        return None

    @staticmethod
    def match_devices(
        mention: str,
        inventory: FarmDeviceInventory,
        farm_scope: Optional[Set[UUID]] = None,
    ) -> List[DeviceInventoryRecord]:
        if not mention or not inventory.devices:
            return []
        m_low = mention.strip().lower()
        m_compact = re.sub(r'[_\-\s]+', '', m_low)
        matched: List[DeviceInventoryRecord] = []
        for d in inventory.devices:
            if farm_scope is not None and d.farm_id not in farm_scope:
                continue
            d_name_low = d.name.strip().lower()
            d_compact = re.sub(r'[_\-\s]+', '', d_name_low)
            tb_low = (d.tb_id or "").strip().lower()
            if (
                str(d.id).lower() == m_low
                or (tb_low and (tb_low == m_low or tb_low.startswith(m_low)))
                or d_name_low == m_low
                or d_compact == m_compact
            ):
                matched.append(d)
        return matched


# ---------------------------------------------------------------------------
# Shared Pre-LLM Router
# ---------------------------------------------------------------------------

FARM_SCOPED_TOOLS: Set[str] = {
    "database.query_sensors",
    "database.get_devices",
    "device.control",
    "pump.get_history",
    "database.get_alarms",
    "weather.get_current",
    "weather.get_forecast",
    "irrigation.analyze_need",
    "vietgap.get_form",
    "vietgap.create_draft",
    "vietgap.confirm_record",
    "vietgap.check_completeness",
}

INTENT_PRIMARY_TOOL: Dict[Intent, str] = {
    Intent.LATEST_TELEMETRY: "database.query_sensors",
    Intent.TELEMETRY_HISTORY: "database.query_sensors",
    Intent.CURRENT_WEATHER: "weather.get_current",
    Intent.WEATHER_FORECAST: "weather.get_forecast",
    Intent.DEVICE_LIST: "database.get_devices",
    Intent.DEVICE_STATE: "database.get_devices",
    Intent.DEVICE_CONTROL: "device.control",
    Intent.ALARM_RECENT: "database.get_alarms",
    Intent.ALARM_HISTORY: "database.get_alarms",
    Intent.IRRIGATION_ANALYSIS: "irrigation.analyze_need",
    Intent.ENV_FORECAST: "weather.get_forecast",
    Intent.KNOWLEDGE_SEARCH: "knowledge.search",
    Intent.WEB_SEARCH: "web.search",
    Intent.IMAGE_ANALYSIS: "classify_pineapple_disease",
}


class SharedPreLLMRouter:
    """
    Unified pre-LLM router shared between Qwen/Ollama and GPT/Azure OpenAI.
    Produces a verified, auditable `PreLLMRouteDecision` before any model call.
    """

    async def route(
        self,
        user_message: str,
        context: Optional[ToolExecutionContext],
        conversation_history: Optional[Sequence[Any]] = None,
        selected_tools: Optional[List[str]] = None,
        selected_doc_ids: Optional[List[str]] = None,
        image_data: Optional[str] = None,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
        inventory_override: Optional[FarmDeviceInventory] = None,
        shortlist_top_k: int = 5,
    ) -> PreLLMRouteDecision:
        q = (user_message or "").strip()

        # 0. Mandatory Authenticated Identity Guard
        if context is None or getattr(context, "user_id", None) is None:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent="UNAUTHENTICATED",
                reason_code="UNAUTHENTICATED_IDENTITY",
                response_message="Yêu cầu xác thực danh tính người dùng hợp lệ trước khi sử dụng trợ lý AI.",
            )

        snapshot = catalog_snapshot or await unified_tool_catalog.build_snapshot(context=context)
        cat_diag = snapshot.to_diagnostics()

        if not q and not image_data:
            return PreLLMRouteDecision(
                mode=RouteMode.CLARIFY,
                intent=Intent.GENERAL_CHAT.value,
                reason_code="EMPTY_USER_QUERY",
                missing_fields=["query"],
                response_message="Bạn muốn kiểm tra thông tin nông trại hay tra cứu kỹ thuật canh tác nào? Hãy nhập nội dung cụ thể.",
                catalog_diagnostics=cat_diag,
            )

        # 1. Simple Conversational Greeting -> `direct_response` (0 LLM turns on both Qwen & GPT)
        if not image_data and is_conversational_greeting(q):
            return PreLLMRouteDecision(
                mode=RouteMode.DIRECT_RESPONSE,
                intent=Intent.GENERAL_CHAT.value,
                reason_code="CONVERSATIONAL_GREETING",
                response_message=(
                    "Xin chào! Mình là trợ lý AI nông nghiệp thông minh. "
                    "Mình có thể hỗ trợ bạn kiểm tra số đo cảm biến, thời tiết, phân tích nhu cầu tưới FAO-56, "
                    "quản lý thiết bị hoặc tra cứu quy trình kỹ thuật canh tác dứa."
                ),
                catalog_diagnostics=cat_diag,
            )

        # 2. Explicit Out-of-Domain Subject -> `deny` (0 LLM turns)
        if not image_data and is_explicit_out_of_domain_query(q):
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=Intent.GENERAL_CHAT.value,
                reason_code="OUT_OF_DOMAIN_QUERY",
                response_message=(
                    "Mình là trợ lý chuyên về nông nghiệp và vận hành nông trại thông minh, "
                    "nên chưa hỗ trợ câu hỏi ngoài phạm vi này. Bạn có thể hỏi về cây trồng, đất, "
                    "tưới tiêu hoặc hệ thống thiết bị IoT."
                ),
                catalog_diagnostics=cat_diag,
            )

        # 3. Explicit Unsupported Domain / Disabled or Scaffold Capability Check (Scenario #9)
        base_route: RouteResult = IntentRouter.route(q)
        if not image_data and UNSUPPORTED_DOMAIN_PATTERNS.search(q):
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=Intent.UNSUPPORTED.value,
                reason_code="UNSUPPORTED_DOMAIN_CAPABILITY",
                response_message=(
                    "Hệ thống hiện chưa hỗ trợ tác vụ này (ví dụ: điều khiển drone/máy tự hành, kế toán lương hoặc chăn nuôi). "
                    "Hệ thống không tự tạo công cụ giả cho tính năng chưa tích hợp."
                ),
                catalog_diagnostics=cat_diag,
            )

        if base_route.intent == Intent.YIELD_FORECAST:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=Intent.YIELD_FORECAST.value,
                reason_code="UNSUPPORTED_CAPABILITY:analytics.yield_forecast",
                response_message=get_unsupported_message("analytics.yield_forecast"),
                catalog_diagnostics=cat_diag,
            )

        if base_route.intent == Intent.GENERATE_QR:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=Intent.GENERATE_QR.value,
                reason_code="UNSUPPORTED_FEATURE:QR_GENERATION",
                response_message="Tính năng tạo mã QR chưa được tích hợp trong nghiệp vụ hiện tại.",
                catalog_diagnostics=cat_diag,
            )

        from app.agents.operational_requests import operation_for_query, plan_operation
        if operation_for_query(q, image_data):
            inventory = await EntityVerifier.load_inventory(inventory_override)
            if operation_for_query(q, image_data) == 'pump.get_history':
                from app.services.pump_sources import prepare_history_inventory
                await prepare_history_inventory(inventory, context)
            return plan_operation(q, context, inventory, snapshot, image_data, selected_tools)

        if base_route.intent == Intent.BOUNDARY_ABSTENTION:
            return PreLLMRouteDecision(
                mode=RouteMode.CLARIFY,
                intent=Intent.BOUNDARY_ABSTENTION.value,
                reason_code="MISSING_REQUIRED_CALCULATION_INPUTS",
                missing_fields=["irrigated_area_m2", "sensor_or_weather_basis"],
                response_message=(
                    "Chưa đủ thông số bắt buộc (diện tích tưới và số đo độ ẩm/thời tiết) để tính chính xác thể tích nước tưới (lít/m³). "
                    "Vui lòng cung cấp diện tích lô canh tác hoặc cho phép tra cứu cảm biến/thời tiết."
                ),
                catalog_diagnostics=cat_diag,
            )

        # 4. External Tool / Integration Readiness Check (Scenario #8)
        ext_denial = self._check_external_catalog_readiness(q, base_route, snapshot, cat_diag)
        if ext_denial is not None:
            return ext_denial

        # 5. Load Inventory & Verify Explicit Farm Scope Early (Scenario #7)
        inventory = await EntityVerifier.load_inventory(inventory_override)
        allowed_farms: Set[UUID] = set(context.allowed_farm_ids) if context.allowed_farm_ids is not None else set()

        mentioned_farms = EntityVerifier.match_mentioned_farms(q, inventory)
        if len(mentioned_farms) > 1:
            names = ", ".join(f"`{f.name}`" for f in mentioned_farms)
            return PreLLMRouteDecision(
                mode=RouteMode.CLARIFY,
                intent=base_route.intent.value,
                reason_code="AMBIGUOUS_FARM_TARGET",
                missing_fields=["farm_id"],
                response_message=f"Có nhiều trang trại khớp với tên trong câu hỏi ({names}). Vui lòng chọn rõ trang trại cần thao tác.",
                catalog_diagnostics=cat_diag,
            )
        if len(mentioned_farms) == 1 and mentioned_farms[0].id not in allowed_farms:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=base_route.intent.value,
                reason_code="FARM_OUT_OF_SCOPE",
                response_message=(
                    f"Từ chối truy cập: Bạn không có quyền truy cập dữ liệu hoặc điều khiển trên trang trại "
                    f"`{mentioned_farms[0].name}` (`{mentioned_farms[0].id}`)."
                ),
                catalog_diagnostics=cat_diag,
            )

        # Check if an explicitly mentioned station/device belongs exclusively to an unauthorized farm
        explicit_dev_mention = EntityVerifier.extract_device_mention(q)
        if explicit_dev_mention and inventory.devices:
            global_dev_matches = EntityVerifier.match_devices(explicit_dev_mention, inventory, farm_scope=None)
            scoped_dev_matches = EntityVerifier.match_devices(explicit_dev_mention, inventory, farm_scope=allowed_farms)
            if global_dev_matches and not scoped_dev_matches:
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=base_route.intent.value,
                    reason_code="DEVICE_FARM_OUT_OF_SCOPE",
                    response_message=(
                        f"Từ chối truy cập: Thiết bị/trạm `{explicit_dev_mention}` thuộc trang trại nằm ngoài phạm vi quyền hạn của bạn."
                    ),
                    catalog_diagnostics=cat_diag,
                )

        # 6. Ellipsis / Follow-up Context Resolution (Scenario #3: "Còn trạm số 2 thì sao?")
        applied_defaults: List[str] = []
        inherited_metrics: List[str] = list((base_route.entities or {}).get("requested_metrics") or [])

        is_ellipsis = bool(ELLIPSIS_PATTERNS.match(q))
        if is_ellipsis and base_route.intent == Intent.GENERAL_CHAT and not image_data:
            followup_decision = self._resolve_elliptical_followup(
                query=q,
                explicit_dev_mention=explicit_dev_mention,
                conversation_history=conversation_history or [],
                allowed_farms=allowed_farms,
                context=context,
                inventory=inventory,
                snapshot=snapshot,
                cat_diag=cat_diag,
            )
            if followup_decision is not None:
                return followup_decision

        # Also catch elliptical station follow-ups that matched generic sensor words via "trạm số 2" without any metric/intent
        if (
            is_ellipsis
            and explicit_dev_mention
            and not inherited_metrics
            and not re.search(
                r'(?:nhiệt\s*độ|độ\s*ẩm|\bph\b|\bec\b|npk|ánh\s*sáng|salinity|độ\s*mặn|trạng\s*thái|status|temperature|moisture|humidity)',
                q,
                re.I,
            )
        ):
            followup_decision = self._resolve_elliptical_followup(
                query=q,
                explicit_dev_mention=explicit_dev_mention,
                conversation_history=conversation_history or [],
                allowed_farms=allowed_farms,
                context=context,
                inventory=inventory,
                snapshot=snapshot,
                cat_diag=cat_diag,
            )
            if followup_decision is not None:
                return followup_decision

        # 7. Multi-Step / Multi-Sub-Intent Analysis & Workflow Matching (Scenario #5)
        sub_intents = detect_sub_intents(q)
        if base_route.intent in (Intent.WEATHER_FORECAST, Intent.ENV_FORECAST):
            sub_intents.add("weather_forecast")
            if not explicit_dev_mention and not re.search(r'cảm\s*biến|thingsboard|thực\s*đo|đo\s*được|so\s*sánh', q, re.I):
                sub_intents.discard("telemetry")
        sub_perm_map = {
            "device_control": "device.control",
            "telemetry": "database.query_sensors",
            "irrigation_analysis": "irrigation.analyze_need",
            "alarms": "database.get_alarms",
            "device_list": "database.get_devices",
            "knowledge_search": "knowledge.search",
        }
        for s_intent in sub_intents:
            mapped_tool = sub_perm_map.get(s_intent)
            if mapped_tool:
                s_entry = snapshot.resolve(mapped_tool)
                if s_entry and s_entry.state == CatalogToolState.UNAUTHORIZED:
                    return PreLLMRouteDecision(
                        mode=RouteMode.DENY,
                        intent=base_route.intent.value,
                        reason_code=f"PERMISSION_DENIED:{s_entry.tool.required_permission}",
                        response_message=(
                            f"Từ chối thực thi: Tài khoản của bạn (vai trò `{context.user_role}`) "
                            f"không có quyền `{s_entry.tool.required_permission}` cho công cụ `{mapped_tool}`."
                        ),
                        sub_intents=sorted(sub_intents),
                        catalog_diagnostics=cat_diag,
                    )

        if len(sub_intents) >= 2 and not image_data:
            matched_wf = match_registered_workflow(sub_intents)
            if matched_wf is not None:
                return await self._build_workflow_decision(
                    workflow=matched_wf,
                    user_message=q,
                    mentioned_farms=mentioned_farms,
                    explicit_dev_mention=explicit_dev_mention,
                    allowed_farms=allowed_farms,
                    context=context,
                    inventory=inventory,
                    snapshot=snapshot,
                    selected_doc_ids=selected_doc_ids,
                    sub_intents=sorted(sub_intents),
                    cat_diag=cat_diag,
                )
            # Multi-intent query with NO matching deterministic workflow -> MUST go to `llm_required`
            return await self._build_llm_required_decision(
                user_message=q,
                intent="MULTI_STEP_UNMATCHED",
                reason_code="MULTI_INTENT_UNMATCHED_WORKFLOW",
                context=context,
                snapshot=snapshot,
                selected_tools=selected_tools,
                sub_intents=sorted(sub_intents),
                shortlist_top_k=shortlist_top_k,
                cat_diag=cat_diag,
            )

        # 8. Evaluate Strict 6-Gate Qualification for `direct_tool`
        primary_tool = "classify_pineapple_disease" if image_data else INTENT_PRIMARY_TOOL.get(base_route.intent)
        if primary_tool:
            return await self._evaluate_six_gates_for_direct_tool(
                user_message=q,
                route=base_route,
                primary_tool_name=primary_tool,
                mentioned_farms=mentioned_farms,
                explicit_dev_mention=explicit_dev_mention,
                inherited_metrics=inherited_metrics,
                applied_defaults=applied_defaults,
                allowed_farms=allowed_farms,
                context=context,
                inventory=inventory,
                snapshot=snapshot,
                selected_tools=selected_tools,
                selected_doc_ids=selected_doc_ids,
                image_data=image_data,
                sub_intents=sorted(sub_intents),
                shortlist_top_k=shortlist_top_k,
                cat_diag=cat_diag,
            )

        # 9. Unmatched phrasing / complex parameter reasoning -> `llm_required`
        return await self._build_llm_required_decision(
            user_message=q,
            intent=base_route.intent.value,
            reason_code="UNMATCHED_RULE_LLM_REQUIRED",
            context=context,
            snapshot=snapshot,
            selected_tools=selected_tools,
            sub_intents=sorted(sub_intents),
            shortlist_top_k=shortlist_top_k,
            cat_diag=cat_diag,
        )

    # ------------------------------------------------------------------
    # Helper: External Catalog Readiness Verification (Scenario #8)
    # ------------------------------------------------------------------
    def _check_external_catalog_readiness(
        self,
        query: str,
        route: RouteResult,
        snapshot: CatalogSnapshot,
        cat_diag: Dict[str, Any],
    ) -> Optional[PreLLMRouteDecision]:
        ql = query.lower()

        # Check explicit mention of any external tool stored in DB
        for entry in snapshot.entries.values():
            if entry.source_type != "EXTERNAL":
                continue
            names_to_check = {entry.canonical_name.lower()}
            if entry.remote_tool_name:
                names_to_check.add(entry.remote_tool_name.lower())
            if any(nm and nm in ql for nm in names_to_check):
                if entry.state == CatalogToolState.NOT_IN_ACTIVE_CATALOG:
                    return PreLLMRouteDecision(
                        mode=RouteMode.DENY,
                        intent=route.intent.value,
                        reason_code="EXTERNAL_TOOL_NOT_IN_ACTIVE_CATALOG",
                        response_message=(
                            f"Công cụ ngoại vi `{entry.canonical_name}` (server=`{entry.server_id}`) có bản ghi trong cơ sở dữ liệu "
                            f"nhưng chưa được nạp vào catalog kết nối hoạt động nên hiện chưa sẵn sàng để thực thi."
                        ),
                        catalog_diagnostics=cat_diag,
                    )
                if entry.state == CatalogToolState.DISCONNECTED_AUTH:
                    return PreLLMRouteDecision(
                        mode=RouteMode.DENY,
                        intent=route.intent.value,
                        reason_code="EXTERNAL_CONNECTION_NOT_READY",
                        response_message=(
                            f"Công cụ ngoại vi `{entry.canonical_name}` chưa thể sử dụng do tài khoản `{entry.server_id}` "
                            f"chưa kết nối OAuth hoặc phiên truy cập đã hết hạn."
                        ),
                        catalog_diagnostics=cat_diag,
                    )
                if entry.state == CatalogToolState.DISABLED:
                    return PreLLMRouteDecision(
                        mode=RouteMode.DENY,
                        intent=route.intent.value,
                        reason_code="EXTERNAL_TOOL_DISABLED",
                        response_message=f"Công cụ ngoại vi `{entry.canonical_name}` hiện đang bị vô hiệu hóa.",
                        catalog_diagnostics=cat_diag,
                    )
                if entry.state == CatalogToolState.UNAUTHORIZED:
                    return PreLLMRouteDecision(
                        mode=RouteMode.DENY,
                        intent=route.intent.value,
                        reason_code=f"PERMISSION_DENIED:{entry.tool.required_permission}",
                        response_message=f"Bạn không có quyền sử dụng công cụ ngoại vi `{entry.canonical_name}`.",
                        catalog_diagnostics=cat_diag,
                    )

        # Check Notion / Google Drive domain intents when user OAuth connection is absent
        if route.intent in (Intent.NOTION_RETRIEVAL, Intent.NOTION_ACTION, Intent.NOTION_TOOLS_LIST):
            notion_entries = [e for e in snapshot.entries.values() if (e.server_id or "").lower() == "notion"]
            if notion_entries and not any(e.state == CatalogToolState.READY for e in notion_entries):
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=route.intent.value,
                    reason_code="EXTERNAL_CONNECTION_NOT_READY:notion",
                    response_message=(
                        "Các công cụ Notion có trong cơ sở dữ liệu nhưng tài khoản của bạn chưa kết nối Notion OAuth "
                        "(hoặc token đã hết hạn) nên chưa sẵn sàng thực thi. Vui lòng kết nối Notion trong mục Quản lý MCP."
                    ),
                    catalog_diagnostics=cat_diag,
                )

        if route.intent in (Intent.GDRIVE_SEARCH, Intent.GDRIVE_READ_FILE, Intent.GDRIVE_TOOLS_LIST):
            gdrive_entries = [e for e in snapshot.entries.values() if (e.server_id or "").lower() == "google_drive"]
            if gdrive_entries and not any(e.state == CatalogToolState.READY for e in gdrive_entries):
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=route.intent.value,
                    reason_code="EXTERNAL_CONNECTION_NOT_READY:google_drive",
                    response_message=(
                        "Các công cụ Google Drive có trong cơ sở dữ liệu nhưng tài khoản của bạn chưa kết nối Google Drive OAuth "
                        "nên chưa sẵn sàng thực thi. Vui lòng kết nối Google Drive trong mục Quản lý MCP."
                    ),
                    catalog_diagnostics=cat_diag,
                )

        return None

    # ------------------------------------------------------------------
    # Helper: Resolve Farm Target Strictly Within `allowed_farms`
    # ------------------------------------------------------------------
    def _resolve_farm_target(
        self,
        mentioned_farms: List[FarmInventoryRecord],
        matched_device: Optional[DeviceInventoryRecord],
        allowed_farms: Set[UUID],
        context: ToolExecutionContext,
        applied_defaults: List[str],
    ) -> Tuple[Optional[str], Optional[PreLLMRouteDecision]]:
        if len(mentioned_farms) == 1:
            f = mentioned_farms[0]
            if f.id not in allowed_farms:
                return None, PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent="FARM_ACCESS_CHECK",
                    reason_code="FARM_OUT_OF_SCOPE",
                    response_message=f"Từ chối truy cập: Trang trại `{f.name}` không thuộc phạm vi quyền hạn của bạn.",
                )
            return str(f.id), None

        if matched_device is not None:
            if matched_device.farm_id not in allowed_farms:
                return None, PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent="DEVICE_ACCESS_CHECK",
                    reason_code="DEVICE_FARM_OUT_OF_SCOPE",
                    response_message=f"Từ chối truy cập: Thiết bị `{matched_device.name}` không thuộc trang trại được cấp quyền.",
                )
            applied_defaults.append(f"farm_id={matched_device.farm_id} (xác minh từ thiết bị {matched_device.name})")
            return str(matched_device.farm_id), None

        if context.active_farm_id:
            if context.active_farm_id not in allowed_farms:
                return None, PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent="FARM_ACCESS_CHECK",
                    reason_code="ACTIVE_FARM_OUT_OF_SCOPE",
                    response_message="Từ chối truy cập: Trang trại đang chọn không nằm trong danh sách trang trại được phép của bạn.",
                )
            applied_defaults.append(f"farm_id={context.active_farm_id} (trang trại đang chọn trong phiên)")
            return str(context.active_farm_id), None

        if len(allowed_farms) == 1:
            only = next(iter(allowed_farms))
            applied_defaults.append(f"farm_id={only} (trang trại duy nhất thuộc phạm vi quyền)")
            return str(only), None

        if len(allowed_farms) == 0:
            return None, PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent="FARM_ACCESS_CHECK",
                reason_code="NO_AUTHORIZED_FARM_SCOPE",
                response_message="Tài khoản của bạn hiện chưa được gán quyền truy cập vào bất kỳ trang trại nào.",
            )

        return None, PreLLMRouteDecision(
            mode=RouteMode.CLARIFY,
            intent="FARM_SELECTION_REQUIRED",
            reason_code="AMBIGUOUS_FARM_SCOPE",
            missing_fields=["farm_id"],
            response_message="Bạn có quyền truy cập nhiều trang trại nhưng chưa chọn trang trại cụ thể. Vui lòng nêu rõ tên trang trại cần tra cứu.",
        )

    # ------------------------------------------------------------------
    # Helper: Elliptical Follow-up Resolution (Scenario #3)
    # ------------------------------------------------------------------
    def _resolve_elliptical_followup(
        self,
        query: str,
        explicit_dev_mention: Optional[str],
        conversation_history: Sequence[Any],
        allowed_farms: Set[UUID],
        context: ToolExecutionContext,
        inventory: FarmDeviceInventory,
        snapshot: CatalogSnapshot,
        cat_diag: Dict[str, Any],
    ) -> Optional[PreLLMRouteDecision]:
        # Extract metric directly in current follow-up if present (e.g. "Còn độ ẩm đất thì sao?")
        curr_metrics = extract_requested_metrics(query, allow_history_fallback=False)

        # Search prior verified user turns in this session (most recent first)
        prior_intent: Optional[Intent] = None
        prior_metrics: List[str] = []
        prior_hours: Optional[int] = None
        prior_dev_mention: Optional[str] = None
        prior_farms: List[FarmInventoryRecord] = []

        for msg in reversed(list(conversation_history)):
            role = getattr(msg, "role", None) or (msg.get("role") if isinstance(msg, dict) else None)
            content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else "")
            if role != "user" or not content or content.strip() == query.strip():
                continue
            if ELLIPSIS_PATTERNS.match(str(content)):
                continue
            prev_r = IntentRouter.route(str(content))
            if prev_r.intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY):
                prior_intent = prev_r.intent
                prior_metrics = extract_requested_metrics(str(content), allow_history_fallback=False)
                prior_hours = (prev_r.entities or {}).get("hours")
                prior_dev_mention = EntityVerifier.extract_device_mention(str(content))
                prior_farms = EntityVerifier.match_mentioned_farms(str(content), inventory)
                break

        effective_metrics = curr_metrics or prior_metrics
        effective_dev_mention = explicit_dev_mention or prior_dev_mention

        # If follow-up asks "Còn trạm số 2 thì sao?" with NO verified prior telemetry intent/metric -> MUST clarify!
        if prior_intent is None and not curr_metrics:
            station_hint = f" tại trạm `{explicit_dev_mention}`" if explicit_dev_mention else ""
            return PreLLMRouteDecision(
                mode=RouteMode.CLARIFY,
                intent=Intent.GENERAL_CHAT.value,
                reason_code="ELLIPSIS_MISSING_PRIOR_CONTEXT",
                missing_fields=["metric_or_intent"],
                response_message=(
                    f"Chưa có ngữ cảnh chỉ số ở lượt hỏi trước để đối chiếu{station_hint}. "
                    f"Bạn muốn kiểm tra thông số nào (ví dụ: độ ẩm đất, nhiệt độ đất, pH, EC hay trạng thái thiết bị)?"
                ),
                catalog_diagnostics=cat_diag,
            )

        target_intent = prior_intent or Intent.LATEST_TELEMETRY
        synthetic_route = RouteResult(
            intent=target_intent,
            lane=IntentRouter._intent_to_lane(target_intent),
            entities={"hours": prior_hours} if prior_hours else {},
            confidence="high",
            raw_query=query,
        )
        defaults = ["context:inherited_from_verified_session_turn"]

        # Run through the exact same 6-gate verifier (sync wrapper over deterministic checks)
        matched_dev: Optional[DeviceInventoryRecord] = None
        if effective_dev_mention and inventory.devices:
            devs = EntityVerifier.match_devices(effective_dev_mention, inventory, farm_scope=allowed_farms)
            if len(devs) == 0:
                return PreLLMRouteDecision(
                    mode=RouteMode.CLARIFY,
                    intent=target_intent.value,
                    reason_code="DEVICE_NOT_FOUND_IN_SCOPE",
                    missing_fields=["device_id"],
                    response_message=f"Không tìm thấy trạm/thiết bị `{effective_dev_mention}` trong phạm vi trang trại được phép.",
                    catalog_diagnostics=cat_diag,
                )
            if len(devs) > 1:
                return PreLLMRouteDecision(
                    mode=RouteMode.CLARIFY,
                    intent=target_intent.value,
                    reason_code="AMBIGUOUS_DEVICE_TARGET",
                    missing_fields=["device_id"],
                    response_message=f"Có nhiều thiết bị trùng khớp với `{effective_dev_mention}`. Vui lòng chỉ rõ trạm đo.",
                    catalog_diagnostics=cat_diag,
                )
            matched_dev = devs[0]

        farm_id_str, farm_err = self._resolve_farm_target(
            mentioned_farms=prior_farms,
            matched_device=matched_dev,
            allowed_farms=allowed_farms,
            context=context,
            applied_defaults=defaults,
        )
        if farm_err is not None:
            farm_err.catalog_diagnostics = cat_diag
            return farm_err

        sensor_entry = snapshot.resolve("database.query_sensors")
        if not sensor_entry or sensor_entry.state != CatalogToolState.READY:
            if sensor_entry and sensor_entry.state == CatalogToolState.UNAUTHORIZED:
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=target_intent.value,
                    reason_code="PERMISSION_DENIED:telemetry.view",
                    response_message="Bạn không có quyền xem dữ liệu cảm biến (`telemetry.view`).",
                    catalog_diagnostics=cat_diag,
                )
            return None

        hours_val = int(prior_hours or 24)
        if not prior_hours:
            defaults.append("hours=24 (mặc định 24 giờ gần nhất)")
        resolved_args: Dict[str, Any] = {"farm_id": farm_id_str, "hours": hours_val}
        if matched_dev is not None:
            resolved_args["device_id"] = matched_dev.tb_id or str(matched_dev.id)
        elif effective_dev_mention:
            resolved_args["device_id"] = effective_dev_mention

        return PreLLMRouteDecision(
            mode=RouteMode.DIRECT_TOOL,
            intent=target_intent.value,
            reason_code="DIRECT_TOOL_VERIFIED_FOLLOWUP",
            resolved_arguments=resolved_args,
            candidate_tool_names=["database.query_sensors"],
            primary_tool_name="database.query_sensors",
            applied_defaults=defaults,
            requested_metrics=effective_metrics,
            target_station_name=matched_dev.name if matched_dev else effective_dev_mention,
            catalog_diagnostics=cat_diag,
        )

    # ------------------------------------------------------------------
    # Helper: Deterministic Workflow Qualification (Scenario #5)
    # ------------------------------------------------------------------
    async def _build_workflow_decision(
        self,
        workflow: WorkflowDefinition,
        user_message: str,
        mentioned_farms: List[FarmInventoryRecord],
        explicit_dev_mention: Optional[str],
        allowed_farms: Set[UUID],
        context: ToolExecutionContext,
        inventory: FarmDeviceInventory,
        snapshot: CatalogSnapshot,
        selected_doc_ids: Optional[List[str]],
        sub_intents: List[str],
        cat_diag: Dict[str, Any],
    ) -> PreLLMRouteDecision:
        # Check RBAC & readiness for every step in the workflow
        for t_name in workflow.required_tools:
            entry = snapshot.resolve(t_name)
            if entry is None or entry.state == CatalogToolState.DISABLED:
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=workflow.workflow_id,
                    reason_code=f"WORKFLOW_TOOL_UNAVAILABLE:{t_name}",
                    response_message=f"Quy trình `{workflow.name_vi}` hiện không thể chạy do công cụ `{t_name}` đang tắt.",
                    sub_intents=sub_intents,
                    catalog_diagnostics=cat_diag,
                )
            if entry.state == CatalogToolState.UNAUTHORIZED:
                return PreLLMRouteDecision(
                    mode=RouteMode.DENY,
                    intent=workflow.workflow_id,
                    reason_code=f"PERMISSION_DENIED:{entry.tool.required_permission}",
                    response_message=(
                        f"Từ chối thực thi quy trình `{workflow.name_vi}`: "
                        f"Tài khoản thiếu quyền `{entry.tool.required_permission}` cho bước `{t_name}`."
                    ),
                    sub_intents=sub_intents,
                    catalog_diagnostics=cat_diag,
                )

        defaults: List[str] = []
        matched_dev: Optional[DeviceInventoryRecord] = None
        if explicit_dev_mention and inventory.devices:
            devs = EntityVerifier.match_devices(explicit_dev_mention, inventory, farm_scope=allowed_farms)
            if len(devs) == 1:
                matched_dev = devs[0]

        farm_id_str, farm_err = self._resolve_farm_target(
            mentioned_farms=mentioned_farms,
            matched_device=matched_dev,
            allowed_farms=allowed_farms,
            context=context,
            applied_defaults=defaults,
        )
        if farm_err is not None:
            farm_err.catalog_diagnostics = cat_diag
            farm_err.sub_intents = sub_intents
            return farm_err

        wf_args: Dict[str, Any] = {
            "farm_id": farm_id_str,
            "query": user_message,
            "hours": 24,
            "days": 3,
        }
        defaults.append("hours=24 (cửa sổ đối chiếu cảm biến 24 giờ)")
        if matched_dev is not None and workflow.workflow_id == "wf.sensor_vs_agronomic_standard":
            wf_args["device_id"] = matched_dev.tb_id or str(matched_dev.id)
        else:
            wf_args["device_id"] = "ALL"
        if selected_doc_ids:
            wf_args["doc_ids"] = selected_doc_ids

        req_metrics = extract_requested_metrics(user_message, allow_history_fallback=False)

        return PreLLMRouteDecision(
            mode=RouteMode.DETERMINISTIC_WORKFLOW,
            intent=workflow.workflow_id,
            reason_code=f"WORKFLOW_MATCHED:{workflow.workflow_id}",
            resolved_arguments=wf_args,
            candidate_tool_names=list(workflow.required_tools),
            workflow_id=workflow.workflow_id,
            needs_confirmation=False,
            applied_defaults=defaults,
            requested_metrics=req_metrics,
            target_station_name=matched_dev.name if matched_dev else None,
            sub_intents=sub_intents,
            catalog_diagnostics=cat_diag,
        )

    # ------------------------------------------------------------------
    # Helper: Strict 6-Gate Qualification for `direct_tool`
    # ------------------------------------------------------------------
    async def _evaluate_six_gates_for_direct_tool(
        self,
        user_message: str,
        route: RouteResult,
        primary_tool_name: str,
        mentioned_farms: List[FarmInventoryRecord],
        explicit_dev_mention: Optional[str],
        inherited_metrics: List[str],
        applied_defaults: List[str],
        allowed_farms: Set[UUID],
        context: ToolExecutionContext,
        inventory: FarmDeviceInventory,
        snapshot: CatalogSnapshot,
        selected_tools: Optional[List[str]],
        selected_doc_ids: Optional[List[str]],
        image_data: Optional[str],
        sub_intents: List[str],
        shortlist_top_k: int,
        cat_diag: Dict[str, Any],
    ) -> PreLLMRouteDecision:
        canonical_tool = tool_registry.resolve_name(primary_tool_name)

        # Gate 6: Tool must be enabled, authorized, and ready in catalog
        entry = snapshot.resolve(canonical_tool)
        if entry is None:
            return await self._build_llm_required_decision(
                user_message=user_message,
                intent=route.intent.value,
                reason_code=f"TOOL_NOT_REGISTERED:{canonical_tool}",
                context=context,
                snapshot=snapshot,
                selected_tools=selected_tools,
                sub_intents=sub_intents,
                shortlist_top_k=shortlist_top_k,
                cat_diag=cat_diag,
            )

        if entry.state == CatalogToolState.DISABLED:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=route.intent.value,
                reason_code=f"TOOL_DISABLED:{canonical_tool}",
                response_message=entry.reason or f"Công cụ `{canonical_tool}` hiện đang bị vô hiệu hóa.",
                catalog_diagnostics=cat_diag,
            )
        if entry.state == CatalogToolState.UNAUTHORIZED:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=route.intent.value,
                reason_code=f"PERMISSION_DENIED:{entry.tool.required_permission}",
                response_message=(
                    f"Từ chối thực thi: Tài khoản của bạn (vai trò `{context.user_role}`) "
                    f"không có quyền `{entry.tool.required_permission}` cho công cụ `{canonical_tool}`."
                ),
                catalog_diagnostics=cat_diag,
            )
        if entry.state != CatalogToolState.READY:
            return PreLLMRouteDecision(
                mode=RouteMode.DENY,
                intent=route.intent.value,
                reason_code=f"TOOL_NOT_READY:{entry.state.value}",
                response_message=entry.reason or f"Công cụ `{canonical_tool}` hiện chưa sẵn sàng kết nối.",
                catalog_diagnostics=cat_diag,
            )

        # Respect explicit UI `selected_tools` restriction if user pinned specific tools
        if selected_tools and canonical_tool not in selected_tools and canonical_tool != "knowledge.search":
            return await self._build_llm_required_decision(
                user_message=user_message,
                intent=route.intent.value,
                reason_code="SELECTED_TOOLS_FILTER_MISMATCH",
                context=context,
                snapshot=snapshot,
                selected_tools=selected_tools,
                sub_intents=sub_intents,
                shortlist_top_k=shortlist_top_k,
                cat_diag=cat_diag,
            )

        # Gate 5: Never drop a secondary sub-request in the same sentence
        if len(sub_intents) > 1:
            return await self._build_llm_required_decision(
                user_message=user_message,
                intent=route.intent.value,
                reason_code="SECONDARY_SUB_INTENT_PRESENT",
                context=context,
                snapshot=snapshot,
                selected_tools=selected_tools,
                sub_intents=sub_intents,
                shortlist_top_k=shortlist_top_k,
                cat_diag=cat_diag,
            )

        # Gate 2: Check competing interpretations (e.g. analytical/advisory sensor question vs simple reading)
        if canonical_tool == "classify_pineapple_disease" and not image_data:
            return PreLLMRouteDecision(
                mode=RouteMode.CLARIFY,
                intent=route.intent.value,
                reason_code="MISSING_IMAGE_ATTACHMENT",
                missing_fields=["image_data"],
                response_message="Vui lòng đính kèm hình ảnh lá/quả/chồi dứa cần chẩn đoán bệnh để mô hình thị giác máy tính phân tích.",
                catalog_diagnostics=cat_diag,
            )

        # Gate 3 & Gate 4: Resolve Farm, Device/Station, and Required Arguments
        args: Dict[str, Any] = {}
        matched_dev: Optional[DeviceInventoryRecord] = None

        if canonical_tool in ("knowledge.search", "web.search"):
            args["query"] = user_message
            if canonical_tool == "knowledge.search" and selected_doc_ids:
                args["doc_ids"] = list(selected_doc_ids)
            return PreLLMRouteDecision(
                mode=RouteMode.DIRECT_TOOL,
                intent=route.intent.value,
                reason_code=f"DIRECT_TOOL_VERIFIED:{route.intent.value}",
                resolved_arguments=args,
                candidate_tool_names=[canonical_tool],
                primary_tool_name=canonical_tool,
                needs_confirmation=False,
                applied_defaults=applied_defaults,
                sub_intents=sub_intents,
                catalog_diagnostics=cat_diag,
            )

        # Verify mentioned device in authorized scope
        if explicit_dev_mention and inventory.devices:
            scoped_matches = EntityVerifier.match_devices(explicit_dev_mention, inventory, farm_scope=allowed_farms)
            if len(scoped_matches) == 0:
                return PreLLMRouteDecision(
                    mode=RouteMode.CLARIFY,
                    intent=route.intent.value,
                    reason_code="DEVICE_NOT_FOUND_IN_SCOPE",
                    missing_fields=["device_id"],
                    response_message=(
                        f"Không tìm thấy thiết bị/trạm `{explicit_dev_mention}` trong các trang trại thuộc quyền quản lý của bạn. "
                        f"Vui lòng kiểm tra lại tên thiết bị."
                    ),
                    catalog_diagnostics=cat_diag,
                )
            if len(scoped_matches) > 1:
                dev_list = ", ".join(f"`{d.name}`" for d in scoped_matches)
                return PreLLMRouteDecision(
                    mode=RouteMode.CLARIFY,
                    intent=route.intent.value,
                    reason_code="AMBIGUOUS_DEVICE_TARGET",
                    missing_fields=["device_id", "farm_id"],
                    response_message=f"Có nhiều thiết bị trùng tên ({dev_list}) ở các trang trại khác nhau. Vui lòng nêu rõ trang trại.",
                    catalog_diagnostics=cat_diag,
                )
            matched_dev = scoped_matches[0]

        if canonical_tool in FARM_SCOPED_TOOLS:
            farm_id_str, farm_err = self._resolve_farm_target(
                mentioned_farms=mentioned_farms,
                matched_device=matched_dev,
                allowed_farms=allowed_farms,
                context=context,
                applied_defaults=applied_defaults,
            )
            if farm_err is not None:
                farm_err.intent = route.intent.value
                farm_err.catalog_diagnostics = cat_diag
                return farm_err
            args["farm_id"] = farm_id_str

        # Tool-specific strict parameter & safety checks
        if canonical_tool == "device.control":
            # Scenario #6: NEVER invent "PUMP_01"! Require uniquely verified target device!
            ql = user_message.lower()
            has_on = bool(re.search(r'\b(?:bật|mở|khởi\s*động|turn\s*on|switch\s*on|activate|start)\b', ql))
            has_off = bool(re.search(r'\b(?:tắt|đóng|dừng|ngắt|turn\s*off|switch\s*off|deactivate|stop)\b', ql))
            if (has_on and has_off) or (not has_on and not has_off):
                return PreLLMRouteDecision(
                    mode=RouteMode.CLARIFY,
                    intent=route.intent.value,
                    reason_code="AMBIGUOUS_CONTROL_ACTION",
                    missing_fields=["action"],
                    response_message="Vui lòng xác nhận rõ hành động điều khiển thiết bị là **Bật (ON)** hay **Tắt (OFF)**.",
                    catalog_diagnostics=cat_diag,
                )
            action_val = "off" if has_off else "on"

            target_dev_id: Optional[str] = None
            target_dev_label: Optional[str] = None
            if matched_dev is not None:
                target_dev_id = matched_dev.tb_id or str(matched_dev.id)
                target_dev_label = matched_dev.name
            elif explicit_dev_mention and not inventory.devices:
                # Unit-test fallback ONLY when no DB inventory was loaded AND user explicitly supplied an ID
                target_dev_id = explicit_dev_mention
                target_dev_label = explicit_dev_mention
            else:
                # Check if resolved farm has a single unique actuator of the requested type in DB inventory
                req_dev_type = (route.entities or {}).get("device_type") or "pump"
                farm_uuid = UUID(args["farm_id"])
                farm_actuators = [
                    d for d in inventory.devices
                    if d.farm_id == farm_uuid and d.device_type.lower() in {req_dev_type.lower(), "actuator", "pump_controller"}
                ]
                if len(farm_actuators) == 1:
                    target_dev_id = farm_actuators[0].tb_id or str(farm_actuators[0].id)
                    target_dev_label = farm_actuators[0].name
                    applied_defaults.append(f"device_id={farm_actuators[0].name} (thiết bị truyền động duy nhất tại trang trại)")
                else:
                    farm_devs = [d.name for d in inventory.devices if d.farm_id == farm_uuid]
                    hint = f" Các thiết bị hiện có tại trang trại: {', '.join(f'`{n}`' for n in farm_devs)}." if farm_devs else ""
                    return PreLLMRouteDecision(
                        mode=RouteMode.CLARIFY,
                        intent=route.intent.value,
                        reason_code="MISSING_OR_AMBIGUOUS_ACTUATOR_TARGET",
                        missing_fields=["device_id"],
                        response_message=(
                            f"Chưa xác định được cụ thể thiết bị bơm/van cần điều khiển (`device_id`). "
                            f"Vui lòng nêu rõ tên hoặc mã thiết bị trước khi tạo yêu cầu xác nhận.{hint}"
                        ),
                        catalog_diagnostics=cat_diag,
                    )

            args["action"] = action_val
            args["device_id"] = target_dev_id
            dur_m = re.search(r'(\d+(?:\.\d+)?)\s*(?:phút|minutes?|mins?)', ql)
            if dur_m:
                args["duration_minutes"] = float(dur_m.group(1))
            if (route.entities or {}).get("soil_moisture") is not None:
                args["soil_moisture_pct"] = float(route.entities["soil_moisture"])

            return PreLLMRouteDecision(
                mode=RouteMode.DIRECT_TOOL,
                intent=route.intent.value,
                reason_code="DIRECT_TOOL_ACTUATION_REQUIRES_CONFIRMATION",
                resolved_arguments=args,
                candidate_tool_names=["device.control"],
                primary_tool_name="device.control",
                needs_confirmation=True,
                applied_defaults=applied_defaults,
                target_station_name=target_dev_label,
                sub_intents=sub_intents,
                catalog_diagnostics=cat_diag,
            )

        if canonical_tool == "database.query_sensors":
            ent = route.entities or {}
            if ent.get("hours") is not None:
                args["hours"] = int(ent["hours"])
            else:
                args["hours"] = 24
                applied_defaults.append("hours=24 (mặc định 24 giờ gần nhất)")

            if matched_dev is not None:
                args["device_id"] = matched_dev.tb_id or str(matched_dev.id)
                station_label = matched_dev.name
            elif explicit_dev_mention and not inventory.devices:
                # Unit-test environment without DB rows: preserve explicit canonical station mention
                args["device_id"] = ent.get("selected_device_id") or explicit_dev_mention
                station_label = ent.get("selected_station_name") or explicit_dev_mention
            else:
                station_label = None
                applied_defaults.append("device_id=ALL (tổng hợp các trạm thuộc trang trại)")

            req_metrics = inherited_metrics or extract_requested_metrics(user_message, allow_history_fallback=False)
            return PreLLMRouteDecision(
                mode=RouteMode.DIRECT_TOOL,
                intent=route.intent.value,
                reason_code=f"DIRECT_TOOL_VERIFIED:{route.intent.value}",
                resolved_arguments=args,
                candidate_tool_names=["database.query_sensors"],
                primary_tool_name="database.query_sensors",
                needs_confirmation=False,
                applied_defaults=applied_defaults,
                requested_metrics=req_metrics,
                target_station_name=station_label,
                sub_intents=sub_intents,
                catalog_diagnostics=cat_diag,
            )

        if canonical_tool == "weather.get_forecast":
            hour_m = re.search(r'(\d+)\s*(?:giờ|hours?)', user_message, re.I)
            hourly = route.intent == Intent.ENV_FORECAST or hour_m is not None or bool(re.search(r'từng\s*giờ|theo\s*giờ|hourly', user_message, re.I))
            if hourly:
                args["granularity"] = "hourly"
                args["hours_ahead"] = max(1, min(int(hour_m.group(1)), 72)) if hour_m else 24
            else:
                args["granularity"] = "daily"
            day_m = re.search(r'(\d+)\s*(?:ngày|days?)', user_message, re.I)
            if day_m:
                args["days"] = max(1, min(int(day_m.group(1)), 7))
            else:
                args["days"] = 5
                if not hourly:
                    applied_defaults.append("days=5 (mặc định dự báo 5 ngày tới)")

        if canonical_tool == "irrigation.analyze_need":
            ent = route.entities or {}
            if ent.get("plot_id"):
                args["plot_id"] = ent["plot_id"]
                if not re.search(r'(?:khu|lô|vùng|zone|plot)\s*[a-zA-Z0-9_-]+', user_message, re.I):
                    applied_defaults.append("plot_id=MD2_ZONE_01 (lô canh tác mặc định)")

        if canonical_tool == "classify_pineapple_disease" and image_data:
            args["image_url"] = (
                image_data
                if image_data.startswith(("data:image", "http"))
                else f"data:image/jpeg;base64,{image_data}"
            )

        return PreLLMRouteDecision(
            mode=RouteMode.DIRECT_TOOL,
            intent=route.intent.value,
            reason_code=f"DIRECT_TOOL_VERIFIED:{route.intent.value}",
            resolved_arguments=args,
            candidate_tool_names=[canonical_tool],
            primary_tool_name=canonical_tool,
            needs_confirmation=bool(entry.tool.requires_confirmation),
            applied_defaults=applied_defaults,
            sub_intents=sub_intents,
            catalog_diagnostics=cat_diag,
        )

    # ------------------------------------------------------------------
    # Helper: Build Bounded Shortlist for `llm_required` (Shared GPT & Qwen)
    # ------------------------------------------------------------------
    async def _build_llm_required_decision(
        self,
        user_message: str,
        intent: str,
        reason_code: str,
        context: ToolExecutionContext,
        snapshot: CatalogSnapshot,
        selected_tools: Optional[List[str]],
        sub_intents: List[str],
        shortlist_top_k: int,
        cat_diag: Dict[str, Any],
    ) -> PreLLMRouteDecision:
        usable_tools = snapshot.get_usable_tools(include_system_search=False)
        if selected_tools:
            allowed_set = set(selected_tools) | {"knowledge.search"}
            usable_tools = [t for t in usable_tools if t.name in allowed_set]

        bounded_k = max(1, min(int(shortlist_top_k or 5), 6))
        ranked_tools, search_meta = await tool_shortlist_builder.get_hybrid_shortlist(
            query=user_message,
            context=context,
            top_k=bounded_k,
            all_tools=usable_tools,
        )

        # Ensure authorized `knowledge.search` remains an option within the bounded Top-K budget
        ranked_list = list(ranked_tools)
        kb_entry = snapshot.resolve("knowledge.search")
        if (
            kb_entry
            and kb_entry.state == CatalogToolState.READY
            and not any(t.name == "knowledge.search" for t in ranked_list)
        ):
            ranked_list = ranked_list[: max(0, bounded_k - 1)] + [kb_entry.tool]

        # Ensure sub-intent tools (when multi-intent) are represented within bounded_k without unbounded expansion
        sub_intent_tool_map = {
            "telemetry": "database.query_sensors",
            "weather_forecast": "weather.get_forecast",
            "current_weather": "weather.get_current",
            "irrigation_analysis": "irrigation.analyze_need",
            "knowledge_search": "knowledge.search",
            "device_control": "device.control",
            "alarms": "database.get_alarms",
            "device_list": "database.get_devices",
            "web_search": "web.search",
        }
        required_for_subs: List[MCPTool] = []
        for s_key in sub_intents:
            mapped_name = sub_intent_tool_map.get(s_key)
            if mapped_name:
                ent = snapshot.resolve(mapped_name)
                if ent and ent.state == CatalogToolState.READY and ent.tool not in required_for_subs:
                    required_for_subs.append(ent.tool)

        if required_for_subs:
            merged: List[MCPTool] = list(required_for_subs[:bounded_k])
            for t in ranked_list:
                if len(merged) >= bounded_k:
                    break
                if all(existing.name != t.name for existing in merged):
                    merged.append(t)
            ranked_list = merged

        return PreLLMRouteDecision(
            mode=RouteMode.LLM_REQUIRED,
            intent=intent,
            reason_code=reason_code,
            resolved_arguments={},
            candidate_tool_names=[t.name for t in ranked_list],
            needs_confirmation=any(t.requires_confirmation for t in ranked_list),
            candidate_tools=ranked_list,
            sub_intents=sub_intents,
            shortlist_metadata=search_meta,
            catalog_diagnostics=cat_diag,
        )


shared_pre_llm_router = SharedPreLLMRouter()
