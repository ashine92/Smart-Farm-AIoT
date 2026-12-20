"""
Unified 7-Layer Execution Context & Builder (`AgentExecutionContext` / `ExecutionContextBuilder`).

Constructs and validates the complete Execution Context on the Backend AFTER authentication
and BEFORE dispatching a request into `FarmAgent`:

1. User Request Context (`request_input`): Text, speech recognition transcript, attached image metadata.
2. Identity Context (`identity`): Authenticated user ID, username, conversation ID, and request ID.
3. Authorization Context (`authorization`): Role, effective permissions, and Zero-Trust farm access scope.
4. Farm Context (`farm_context`): Selected farm profile, monitoring stations, actuators, and matched entities.
5. Conversation Context (`conversation_context`): Exchange history and structured mentioned entities across turns.
6. Knowledge Context (`knowledge_context`): Selected Knowledge Base documents or active repository scope.
7. Tool Context (`tool_context_layer`): Available, authorized, and connected MCP tools (`CatalogSnapshot`).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Set
from uuid import UUID, uuid4

from app.agents.unified_router import (
    DeviceInventoryRecord,
    EntityVerifier,
    FarmDeviceInventory,
    FarmInventoryRecord,
    ZERO_UUID_STR,
)
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.catalog import CatalogSnapshot, unified_tool_catalog
from app.mcp.core.context import ToolExecutionContext
from app.models.enums import ApprovalStatus, UserRole
from app.sensors.sensor_registry import SENSOR_REGISTRY, extract_requested_metrics

logger = logging.getLogger(__name__)

VIETNAM_TZ = timezone(timedelta(hours=7))

ROLE_LABELS_VI: Dict[str, str] = {
    "ADMIN": "Quản trị hệ thống",
    "FARM_MANAGER": "Quản lý nông trại",
    "AGRICULTURAL_EXPERT": "Chuyên gia nông nghiệp",
    "FARMER": "Nông dân vận hành",
}

PERMISSION_DOMAIN_LABELS_VI: List[tuple[str, str]] = [
    ("sensor.read", "Đọc số đo cảm biến"),
    ("device.read", "Xem trạng thái thiết bị"),
    ("device.control", "Điều khiển thiết bị (cần xác nhận)"),
    ("irrigation.analyze", "Phân tích tưới FAO-56"),
    ("knowledge.read", "Tra cứu cơ sở tri thức"),
    ("alarm.read", "Giám sát cảnh báo"),
    ("report.generate", "Xuất báo cáo canh tác"),
    ("user.manage", "Quản trị người dùng"),
]

MODALITY_LABELS_VI: Dict[str, str] = {
    "text": "Văn bản trực tiếp",
    "voice": "Nhận dạng giọng nói (STT)",
    "image": "Hình ảnh đính kèm",
    "multimodal": "Đa phương thức (Văn bản / Giọng nói + Ảnh)",
}

TOPIC_PATTERNS: List[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:md2|dứa\s*md2)\b", re.I), "Dứa MD2"),
    (re.compile(r"\b(?:queen|dứa\s*queen)\b", re.I), "Dứa Queen"),
    (re.compile(r"\b(?:cayenne|dứa\s*cayenne)\b", re.I), "Dứa Cayenne"),
    (re.compile(r"\b(?:wilt|pmwav|héo\s*đỏ|rệp\s*sáp)\b", re.I), "Bệnh héo Wilt / Rệp sáp"),
    (re.compile(r"\b(?:fusarium|thối\s*nõn|thối\s*rễ|phytophthora)\b", re.I), "Bệnh thối nõn / nấm rễ"),
    (re.compile(r"\b(?:fao\s*-?\s*56|nhỏ\s*giọt|tưới\s*tiêu)\b", re.I), "Tưới tiêu & Cân bằng nước"),
]


def _extract_image_meta(image_data: Optional[str]) -> tuple[bool, Optional[str], Optional[float]]:
    """Safely inspect image data header/length without retaining or exposing raw base64 bytes."""
    if not image_data or not isinstance(image_data, str) or not image_data.strip():
        return False, None, None
    trimmed = image_data.strip()
    mime = "image/jpeg"
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,", trimmed, re.I)
    if m:
        mime = m.group(1).lower()
        b64_part = trimmed[m.end():]
        approx_kb = round((len(b64_part) * 3 / 4) / 1024.0, 1)
        return True, mime, approx_kb
    if trimmed.startswith(("http://", "https://")):
        return True, "image/url", None
    approx_kb = round((len(trimmed) * 3 / 4) / 1024.0, 1)
    return True, mime, approx_kb


def _summarize_permissions_vi(permissions: Set[str]) -> List[str]:
    """Map raw permission strings into concise Vietnamese capability domains for safe UI display."""
    labels: List[str] = []
    perm_lower = {str(p).lower() for p in permissions}
    if "*" in perm_lower or "admin" in perm_lower:
        return ["Toàn quyền quản trị và vận hành trong phạm vi"]

    for prefix, label in PERMISSION_DOMAIN_LABELS_VI:
        key_root = prefix.split(".")[0]
        if prefix in perm_lower or any(p.startswith(f"{key_root}.") or p.startswith(f"{key_root}:") for p in perm_lower):
            if label not in labels:
                labels.append(label)

    if not labels and "ai.assistant.use" in perm_lower:
        labels.append("Sử dụng trợ lý AI và tra cứu cơ bản")
    return labels


def _mask_identifier(raw_id: Optional[Any]) -> Optional[str]:
    if not raw_id:
        return None
    s = str(raw_id)
    if len(s) <= 12:
        return s
    return f"{s[:8]}…{s[-4:]}"


# ---------------------------------------------------------------------------
# 7 Structured Context Layer Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class UserRequestContext:
    """1. Yêu cầu người dùng: Văn bản, nội dung nhận dạng giọng nói, hình ảnh đính kèm."""
    raw_text: str
    input_modality: str = "text"  # text | voice | image | multimodal
    voice_transcript: Optional[str] = None
    stt_provider: Optional[str] = None
    has_image: bool = False
    image_mime: Optional[str] = None
    image_size_kb: Optional[float] = None


@dataclass
class IdentityContext:
    """2. Thông tin định danh: Mã người dùng và mã hội thoại."""
    user_id: UUID
    conversation_id: str
    request_id: str
    username: Optional[str] = None
    full_name: Optional[str] = None
    created_at_iso: str = ""


@dataclass
class AuthorizationContext:
    """3. Thông tin phân quyền: Vai trò, danh sách quyền và phạm vi truy cập."""
    role: str
    role_label_vi: str
    permissions: Set[str] = field(default_factory=set)
    permission_domains_vi: List[str] = field(default_factory=list)
    allowed_farm_ids: Set[UUID] = field(default_factory=set)
    scope_status: str = "SCOPED"  # SCOPED | UNASSIGNED


@dataclass
class FarmExecutionContext:
    """4. Ngữ cảnh nông trại: Nông trại đang được lựa chọn, trạm quan trắc và thiết bị liên quan."""
    active_farm_id: Optional[UUID] = None
    active_farm_name: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    area_m2: Optional[Any] = None
    crop_type: Optional[str] = None
    description: Optional[str] = None
    stations: List[Dict[str, Any]] = field(default_factory=list)
    actuators: List[Dict[str, Any]] = field(default_factory=list)
    matched_farm_mentions: List[str] = field(default_factory=list)
    matched_device_mentions: List[Dict[str, Any]] = field(default_factory=list)
    formatted_profile: str = ""
    inventory: FarmDeviceInventory = field(default_factory=FarmDeviceInventory)


@dataclass
class MentionedEntitiesSnapshot:
    """Structured session entity memory extracted across recent conversation turns."""
    last_station_name: Optional[str] = None
    last_device_id: Optional[str] = None
    last_metrics: List[str] = field(default_factory=list)
    last_metric_labels_vi: List[str] = field(default_factory=list)
    last_time_window_hours: Optional[int] = None
    last_tools_used: List[str] = field(default_factory=list)
    mentioned_topics: List[str] = field(default_factory=list)

    def has_any(self) -> bool:
        return bool(
            self.last_station_name
            or self.last_metrics
            or self.last_time_window_hours
            or self.last_tools_used
            or self.mentioned_topics
        )


@dataclass
class ConversationExecutionContext:
    """5. Ngữ cảnh hội thoại: Lịch sử trao đổi và các thực thể đã được đề cập."""
    message_count: int = 0
    recent_turn_count: int = 0
    db_history: List[Any] = field(default_factory=list)
    mentioned_entities: MentionedEntitiesSnapshot = field(default_factory=MentionedEntitiesSnapshot)


@dataclass
class KnowledgeExecutionContext:
    """6. Ngữ cảnh tri thức: Tài liệu hoặc phạm vi Knowledge Base được lựa chọn."""
    scope_mode: str = "all_kb"  # all_kb | selected_docs
    total_approved_docs: int = 0
    selected_doc_ids: List[str] = field(default_factory=list)
    resolved_doc_titles: List[str] = field(default_factory=list)


@dataclass
class ToolExecutionLayerContext:
    """7. Ngữ cảnh công cụ: Danh sách công cụ có thể sử dụng."""
    selection_mode: str = "auto_catalog"  # auto_catalog | user_pinned
    db_stored_count: int = 0
    enabled_count: int = 0
    agent_visible_count: int = 0
    user_usable_count: int = 0
    usable_tool_names: List[str] = field(default_factory=list)
    user_pinned_tools: List[str] = field(default_factory=list)
    shortlisted_candidates: List[str] = field(default_factory=list)
    route_mode: Optional[str] = None
    route_reason: Optional[str] = None
    catalog_snapshot: Optional[CatalogSnapshot] = None


@dataclass
class AgentExecutionContext:
    """Complete 7-layer Execution Context constructed before entering `FarmAgent`."""
    request_input: UserRequestContext
    identity: IdentityContext
    authorization: AuthorizationContext
    farm_context: FarmExecutionContext
    conversation_context: ConversationExecutionContext
    knowledge_context: KnowledgeExecutionContext
    tool_context_layer: ToolExecutionLayerContext

    def to_tool_context(self) -> ToolExecutionContext:
        """Produce the MCP `ToolExecutionContext` used by `current_tool_context` and tool handlers."""
        return ToolExecutionContext(
            user_id=self.identity.user_id,
            user_role=self.authorization.role,
            permissions=set(self.authorization.permissions),
            active_farm_id=self.farm_context.active_farm_id,
            allowed_farm_ids=set(self.authorization.allowed_farm_ids),
            conversation_id=self.identity.conversation_id,
            request_id=self.identity.request_id,
        )

    def bind_route_decision(self, pre_route: Any) -> None:
        """Enrich Layer 7 (`tool_context_layer`) once `SharedPreLLMRouter` selects candidate tools."""
        if pre_route is None:
            return
        mode_val = getattr(pre_route.mode, "value", str(pre_route.mode))
        self.tool_context_layer.route_mode = mode_val
        self.tool_context_layer.route_reason = getattr(pre_route, "reason_code", None)
        cands = list(getattr(pre_route, "candidate_tool_names", None) or [])
        if cands:
            self.tool_context_layer.shortlisted_candidates = cands

    def to_public_ui_summary(self) -> Dict[str, Any]:
        """
        Safe, sanitized projection of all 7 Execution Context groups for Frontend rendering.
        Never leaks raw base64 payloads, tokens, or out-of-scope farm UUIDs.
        """
        req = self.request_input
        ident = self.identity
        auth = self.authorization
        farm = self.farm_context
        conv = self.conversation_context
        kb = self.knowledge_context
        tools = self.tool_context_layer
        ents = conv.mentioned_entities

        online_stations = sum(1 for s in farm.stations if str(s.get("status", "")).lower() == "online")

        return {
            "built_at": ident.created_at_iso,
            "request_input": {
                "modality": req.input_modality,
                "modality_label": MODALITY_LABELS_VI.get(req.input_modality, "Văn bản trực tiếp"),
                "query_preview": (req.raw_text or "")[:180],
                "has_voice_transcript": bool(req.voice_transcript),
                "voice_transcript_preview": (req.voice_transcript or "")[:140] if req.voice_transcript else None,
                "stt_provider": req.stt_provider,
                "has_image": req.has_image,
                "image_mime": req.image_mime,
                "image_size_kb": req.image_size_kb,
            },
            "identity": {
                "user_display": ident.full_name or ident.username or "Người dùng xác thực",
                "user_id_masked": _mask_identifier(ident.user_id),
                "conversation_id": ident.conversation_id,
                "conversation_id_masked": _mask_identifier(ident.conversation_id),
                "request_id": ident.request_id,
                "request_id_masked": _mask_identifier(ident.request_id),
            },
            "authorization": {
                "role": auth.role,
                "role_label": auth.role_label_vi,
                "scope_status": auth.scope_status,
                "allowed_farm_count": len(auth.allowed_farm_ids),
                "permission_count": len(auth.permissions),
                "permission_domains": auth.permission_domains_vi,
            },
            "farm_context": {
                "active_farm_id_masked": _mask_identifier(farm.active_farm_id),
                "active_farm_name": farm.active_farm_name or "Chưa chọn nông trại",
                "location": farm.location or None,
                "latitude": farm.latitude,
                "longitude": farm.longitude,
                "crop_type": farm.crop_type or None,
                "area_m2": farm.area_m2,
                "station_count": len(farm.stations),
                "online_station_count": online_stations,
                "stations": [
                    {"name": s["name"], "status": s["status"]}
                    for s in farm.stations[:8]
                ],
                "actuator_count": len(farm.actuators),
                "actuators": [
                    {"name": a["name"], "type": a["device_type"], "status": a["status"]}
                    for a in farm.actuators[:6]
                ],
                "matched_devices": farm.matched_device_mentions,
                "matched_farms": farm.matched_farm_mentions,
            },
            "conversation_context": {
                "history_message_count": conv.message_count,
                "recent_turn_count": conv.recent_turn_count,
                "has_mentioned_entities": ents.has_any(),
                "mentioned_entities": {
                    "last_station_name": ents.last_station_name,
                    "last_metrics": ents.last_metric_labels_vi,
                    "last_time_window_hours": ents.last_time_window_hours,
                    "last_tools_used": ents.last_tools_used[:3],
                    "mentioned_topics": ents.mentioned_topics[:3],
                },
            },
            "knowledge_context": {
                "scope_mode": kb.scope_mode,
                "scope_label": (
                    f"Giới hạn {len(kb.resolved_doc_titles)} tài liệu đã chọn"
                    if kb.scope_mode == "selected_docs"
                    else f"Toàn bộ kho tri thức ({kb.total_approved_docs} tài liệu chuẩn)"
                ),
                "total_approved_docs": kb.total_approved_docs,
                "selected_count": len(kb.resolved_doc_titles),
                "selected_titles": kb.resolved_doc_titles[:8],
            },
            "tool_context": {
                "selection_mode": tools.selection_mode,
                "db_stored_count": tools.db_stored_count,
                "enabled_count": tools.enabled_count,
                "agent_visible_count": tools.agent_visible_count,
                "user_usable_count": len(tools.usable_tool_names),
                "usable_tool_names": list(tools.usable_tool_names),
                "unauthorized_count": int(
                    (tools.catalog_snapshot.to_diagnostics().get("by_state", {}) if tools.catalog_snapshot else {}).get("UNAUTHORIZED", 0)
                ),
                "disabled_count": int(
                    (tools.catalog_snapshot.to_diagnostics().get("by_state", {}) if tools.catalog_snapshot else {}).get("DISABLED", 0)
                ),
                "disconnected_auth_count": int(
                    (tools.catalog_snapshot.to_diagnostics().get("by_state", {}) if tools.catalog_snapshot else {}).get("DISCONNECTED_AUTH", 0)
                ),
                "user_pinned_tools": tools.user_pinned_tools,
                "shortlisted_candidates": tools.shortlisted_candidates,
                "route_mode": tools.route_mode,
                "route_reason": tools.route_reason,
            },
        }


# ---------------------------------------------------------------------------
# Conversation Entity Extractor (Layer 5)
# ---------------------------------------------------------------------------

def extract_conversation_entities(
    history: Sequence[Any],
    inventory: FarmDeviceInventory,
    allowed_farms: Set[UUID],
) -> MentionedEntitiesSnapshot:
    """
    Scan recent verified session messages (newest to oldest, up to 8 messages) to extract
    structured anchor entities (`last_station_name`, `last_metrics`, `last_time_window_hours`,
    `last_tools_used`, `mentioned_topics`) for multi-turn grounding.
    """
    snap = MentionedEntitiesSnapshot()
    if not history:
        return snap

    recent_slice = list(history)[-8:]
    seen_tools: List[str] = []
    seen_topics: List[str] = []

    for msg in reversed(recent_slice):
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", "")
        content = (
            msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
        ) or ""
        trace_data = (
            msg.get("trace_data") if isinstance(msg, dict) else getattr(msg, "trace_data", None)
        )

        # Extract verified tools & resolved station/hours from assistant `trace_data`
        if role == "assistant" and isinstance(trace_data, list):
            for step in reversed(trace_data):
                if not isinstance(step, dict):
                    continue
                if step.get("phase") and step.get("phase") != "execution":
                    continue
                if str(step.get("status") or "").lower() in {"error", "failed", "rejected", "timeout"}:
                    continue
                t_name = step.get("tool") or step.get("tool_name")
                if t_name and t_name not in seen_tools:
                    seen_tools.append(str(t_name))
                args = step.get("args") or step.get("arguments") or step.get("input_data") or {}
                if isinstance(args, dict):
                    if not snap.last_time_window_hours and isinstance(args.get("hours"), int):
                        snap.last_time_window_hours = args["hours"]
                    dev_arg = args.get("device_id")
                    if not snap.last_station_name and dev_arg and str(dev_arg).upper() != "ALL":
                        matched_devs = [
                            d for d in inventory.devices
                            if d.farm_id in allowed_farms
                            and (str(d.id) == str(dev_arg) or str(d.tb_id) == str(dev_arg) or d.name == str(dev_arg))
                        ]
                        if len(matched_devs) == 1:
                            snap.last_station_name = matched_devs[0].name
                            snap.last_device_id = matched_devs[0].tb_id or str(matched_devs[0].id)

        if role == "user" and content:
            if not snap.last_metrics:
                req_metrics = extract_requested_metrics(content)
                if req_metrics:
                    snap.last_metrics = list(req_metrics)
                    snap.last_metric_labels_vi = [
                        SENSOR_REGISTRY[m].label_vi if m in SENSOR_REGISTRY else m
                        for m in req_metrics
                    ]

            if not snap.last_station_name:
                cue = EntityVerifier.extract_device_mention(content)
                if cue:
                    matched = EntityVerifier.match_devices(cue, inventory, farm_scope=allowed_farms)
                    if len(matched) == 1:
                        snap.last_station_name = matched[0].name
                        snap.last_device_id = matched[0].tb_id or str(matched[0].id)

            if not snap.last_time_window_hours:
                hm = re.search(r"(\d+)\s*(?:giờ|tiếng|hours?|hrs?|h)\b", content, re.I)
                if hm:
                    snap.last_time_window_hours = max(1, min(168, int(hm.group(1))))
                elif re.search(r"\b(\d+)\s*(?:ngày|days?)\b", content, re.I):
                    dm = re.search(r"\b(\d+)\s*(?:ngày|days?)\b", content, re.I)
                    if dm:
                        snap.last_time_window_hours = max(1, min(168, int(dm.group(1)) * 24))

        for pat, label in TOPIC_PATTERNS:
            if content and pat.search(content) and label not in seen_topics:
                seen_topics.append(label)

    snap.last_tools_used = seen_tools
    snap.mentioned_topics = seen_topics
    return snap


# ---------------------------------------------------------------------------
# Unified Execution Context Builder
# ---------------------------------------------------------------------------

class ExecutionContextBuilder:
    """
    Centralized Backend builder that resolves and verifies all 7 context groups
    prior to `FarmAgent.chat()` execution.
    """

    @classmethod
    async def build(
        cls,
        *,
        user_id: UUID,
        user_role: str,
        session_id: str,
        user_message: str = "",
        requested_farm_id: Optional[str] = None,
        allowed_farm_ids: Optional[Set[UUID]] = None,
        permissions: Optional[Set[str]] = None,
        username: Optional[str] = None,
        full_name: Optional[str] = None,
        selected_doc_ids: Optional[List[str]] = None,
        selected_tools: Optional[List[str]] = None,
        image_data: Optional[str] = None,
        input_modality: Optional[str] = None,
        voice_transcript: Optional[str] = None,
        stt_provider: Optional[str] = None,
        request_id: Optional[str] = None,
        db_history_override: Optional[List[Any]] = None,
        inventory_override: Optional[FarmDeviceInventory] = None,
        catalog_snapshot_override: Optional[CatalogSnapshot] = None,
    ) -> AgentExecutionContext:
        now_iso = datetime.now(VIETNAM_TZ).isoformat(timespec="seconds")
        req_id = request_id or str(uuid4())
        role_str = str(getattr(user_role, "value", user_role) or "UNKNOWN")

        # ── 1. USER REQUEST CONTEXT ──
        clean_text = (user_message or voice_transcript or "").strip()
        has_img, img_mime, img_kb = _extract_image_meta(image_data)
        has_voice = bool(voice_transcript and voice_transcript.strip()) or input_modality == "voice"

        if input_modality in ("text", "voice", "image", "multimodal"):
            resolved_modality = input_modality
            if has_img and resolved_modality in ("text", "voice") and clean_text:
                resolved_modality = "multimodal"
        elif has_img and (clean_text or has_voice):
            resolved_modality = "multimodal"
        elif has_img:
            resolved_modality = "image"
        elif has_voice:
            resolved_modality = "voice"
        else:
            resolved_modality = "text"

        request_ctx = UserRequestContext(
            raw_text=clean_text,
            input_modality=resolved_modality,
            voice_transcript=voice_transcript.strip() if voice_transcript else (clean_text if has_voice else None),
            stt_provider=stt_provider or ("web_speech_api" if has_voice else None),
            has_image=has_img,
            image_mime=img_mime,
            image_size_kb=img_kb,
        )

        # ── 2. IDENTITY CONTEXT ──
        identity_ctx = IdentityContext(
            user_id=user_id,
            conversation_id=str(session_id),
            request_id=req_id,
            username=username,
            full_name=full_name,
            created_at_iso=now_iso,
        )

        # ── 3. AUTHORIZATION CONTEXT (Zero-Trust) ──
        try:
            role_enum = UserRole(role_str)
        except ValueError:
            role_enum = None

        eff_perms: Set[str] = (
            set(permissions)
            if permissions is not None
            else set(ROLE_PERMISSIONS.get(role_enum, set()))
        )
        eff_allowed_farms: Set[UUID] = set(allowed_farm_ids) if allowed_farm_ids is not None else set()

        auth_ctx = AuthorizationContext(
            role=role_str,
            role_label_vi=ROLE_LABELS_VI.get(role_str, role_str),
            permissions=eff_perms,
            permission_domains_vi=_summarize_permissions_vi(eff_perms),
            allowed_farm_ids=eff_allowed_farms,
            scope_status="SCOPED" if eff_allowed_farms else "UNASSIGNED",
        )

        # Resolve active_farm_id strictly inside `eff_allowed_farms`
        resolved_farm_uuid: Optional[UUID] = None
        if requested_farm_id and requested_farm_id != ZERO_UUID_STR:
            try:
                cand_uuid = UUID(str(requested_farm_id))
                if cand_uuid in eff_allowed_farms:
                    resolved_farm_uuid = cand_uuid
            except ValueError:
                resolved_farm_uuid = None

        if resolved_farm_uuid is None and len(eff_allowed_farms) == 1:
            resolved_farm_uuid = next(iter(eff_allowed_farms))

        # ── 4, 5, 6. LOAD FARM + CONVERSATION + KNOWLEDGE METADATA IN ONE BOUNDED DB WINDOW ──
        farm_ctx, db_history, kb_ctx = await cls._load_domain_layers(
            active_farm_id=resolved_farm_uuid,
            allowed_farms=eff_allowed_farms,
            session_id=str(session_id),
            user_id=user_id,
            query=clean_text,
            selected_doc_ids=selected_doc_ids,
            db_history_override=db_history_override,
            inventory_override=inventory_override,
        )

        mentioned_entities = extract_conversation_entities(
            history=db_history,
            inventory=farm_ctx.inventory,
            allowed_farms=eff_allowed_farms,
        )
        conv_ctx = ConversationExecutionContext(
            message_count=len(db_history),
            recent_turn_count=min(len(db_history), 8),
            db_history=db_history,
            mentioned_entities=mentioned_entities,
        )

        # ── 7. TOOL EXECUTION LAYER CONTEXT ──
        base_tool_ctx = ToolExecutionContext(
            user_id=identity_ctx.user_id,
            user_role=auth_ctx.role,
            permissions=set(auth_ctx.permissions),
            active_farm_id=farm_ctx.active_farm_id,
            allowed_farm_ids=set(auth_ctx.allowed_farm_ids),
            conversation_id=identity_ctx.conversation_id,
            request_id=identity_ctx.request_id,
        )

        snapshot = catalog_snapshot_override or await unified_tool_catalog.build_snapshot(context=base_tool_ctx)
        diag = snapshot.to_diagnostics()
        usable_names = [t.name for t in snapshot.get_usable_tools()]
        pinned_list = [str(t) for t in (selected_tools or []) if t]
        if pinned_list:
            pinned_set = set(pinned_list)
            effective_usable = [n for n in usable_names if n in pinned_set]
            selection_mode = "user_pinned"
        else:
            effective_usable = usable_names
            selection_mode = "auto_catalog"

        tool_layer = ToolExecutionLayerContext(
            selection_mode=selection_mode,
            db_stored_count=int(diag.get("db_stored_count", len(usable_names))),
            enabled_count=int(diag.get("enabled_count", len(usable_names))),
            agent_visible_count=int(diag.get("agent_visible_count", len(usable_names))),
            user_usable_count=len(effective_usable),
            usable_tool_names=effective_usable,
            user_pinned_tools=pinned_list,
            catalog_snapshot=snapshot,
        )

        return AgentExecutionContext(
            request_input=request_ctx,
            identity=identity_ctx,
            authorization=auth_ctx,
            farm_context=farm_ctx,
            conversation_context=conv_ctx,
            knowledge_context=kb_ctx,
            tool_context_layer=tool_layer,
        )

    @classmethod
    async def _load_domain_layers(
        cls,
        *,
        active_farm_id: Optional[UUID],
        allowed_farms: Set[UUID],
        session_id: str,
        query: str,
        selected_doc_ids: Optional[List[str]],
        user_id: Optional[UUID] = None,
        db_history_override: Optional[List[Any]],
        inventory_override: Optional[FarmDeviceInventory],
    ) -> tuple[FarmExecutionContext, List[Any], KnowledgeExecutionContext]:
        """Single-session bounded PostgreSQL read for Farm/Device, Chat History, and KB scope."""
        farm_records: List[FarmInventoryRecord] = []
        device_records: List[DeviceInventoryRecord] = []
        active_farm_obj: Any = None
        db_history: List[Any] = list(db_history_override) if db_history_override is not None else []
        total_approved_docs = 0
        resolved_titles: List[str] = []
        pinned_docs = [str(d).strip() for d in (selected_doc_ids or []) if str(d).strip()]

        skip_db = os.environ.get("SKIP_DB_LOGGING") == "1"

        if not skip_db:
            try:
                from sqlalchemy import select
                from app.core.database import get_session_context
                from app.models.device import Device
                from app.models.farm import Farm
                from app.models.knowledge import KnowledgeDocument
                from app.repositories.chat_history_repository import ChatHistoryRepository

                async with asyncio.timeout(2.5):
                    async with get_session_context() as db:
                        # 1. Farm & Device inventory (single pass)
                        if inventory_override is None:
                            f_rows = (await db.execute(select(Farm))).scalars().all()
                            for f in f_rows:
                                farm_records.append(
                                    FarmInventoryRecord(
                                        id=f.id,
                                        name=str(f.name or ""),
                                        location=str(f.location or ""),
                                        latitude=float(f.latitude) if f.latitude is not None else None,
                                        longitude=float(f.longitude) if f.longitude is not None else None,
                                        area_m2=float(f.area_m2) if getattr(f, "area_m2", None) is not None else None,
                                        crop_type=str(getattr(f, "crop_type", "") or ""),
                                    )
                                )
                                if active_farm_id and f.id == active_farm_id:
                                    active_farm_obj = f

                            d_rows = (await db.execute(select(Device))).scalars().all()
                            for d in d_rows:
                                meta = getattr(d, "metadata_", None) or {}
                                from app.services.telemetry_service import thingsboard_device_id
                                from app.services.pump_sources import configured_channels
                                from app.services.pump_control_mapping import control_bindings, mapping_issues
                                tb_id = thingsboard_device_id(d)
                                from app.agents.irrigation_inputs import verified_configured_flow
                                device_records.append(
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

                        # 2. Conversation history (if not overridden and valid UUID session)
                        if db_history_override is None and session_id:
                            try:
                                UUID(str(session_id))
                                history_repo = ChatHistoryRepository(db)
                                db_history = await history_repo.get_session_history(str(session_id), user_id=str(user_id) if user_id else None)
                            except Exception:
                                db_history = []

                        # 3. Knowledge Base approved document scope
                        doc_rows = (
                            await db.execute(
                                select(KnowledgeDocument.id, KnowledgeDocument.title).filter(
                                    KnowledgeDocument.is_active == True,  # noqa: E712
                                    KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                                )
                            )
                        ).all()
                        total_approved_docs = len(doc_rows)
                        if pinned_docs:
                            pinned_norm = {p.lower() for p in pinned_docs}
                            for d_id, d_title in doc_rows:
                                title_str = str(d_title or "").strip()
                                if str(d_id).lower() in pinned_norm or title_str.lower() in pinned_norm:
                                    if title_str and title_str not in resolved_titles:
                                        resolved_titles.append(title_str)
            except Exception as exc:
                logger.debug("ExecutionContextBuilder DB load fallback (%s): %s", type(exc).__name__, exc)

        inventory = (
            inventory_override
            if inventory_override is not None
            else FarmDeviceInventory(farms=farm_records, devices=device_records)
        )

        # Build FarmExecutionContext
        active_name: Optional[str] = None
        active_loc: Optional[str] = None
        active_lat: Optional[float] = None
        active_lon: Optional[float] = None
        active_area: Optional[Any] = None
        active_crop: Optional[str] = None
        active_desc: Optional[str] = None
        formatted_profile = ""

        if active_farm_obj is not None:
            active_name = str(active_farm_obj.name or "")
            active_loc = str(active_farm_obj.location or "")
            active_lat = float(active_farm_obj.latitude) if getattr(active_farm_obj, "latitude", None) is not None else None
            active_lon = float(active_farm_obj.longitude) if getattr(active_farm_obj, "longitude", None) is not None else None
            active_area = getattr(active_farm_obj, "area_m2", getattr(active_farm_obj, "area", None))
            active_crop = str(getattr(active_farm_obj, "crop_type", "") or "") or None
            active_desc = str(getattr(active_farm_obj, "description", "") or "")
        elif active_farm_id:
            matched_rec = next((f for f in inventory.farms if f.id == active_farm_id), None)
            if matched_rec:
                active_name = matched_rec.name
                active_loc = matched_rec.location
                active_lat = getattr(matched_rec, "latitude", None)
                active_lon = getattr(matched_rec, "longitude", None)
                active_area = getattr(matched_rec, "area_m2", None)
                active_crop = getattr(matched_rec, "crop_type", None) or None

        if active_name:
            coords_label = (
                f"{active_lat}, {active_lon}"
                if active_lat is not None and active_lon is not None
                else "Chưa khai báo GPS (dùng vị trí vùng canh tác)"
            )
            formatted_profile = (
                f"THÔNG TIN NÔNG TRẠI ĐANG TRUY CẬP:\n"
                f"- Tên: {active_name}\n"
                f"- Vị trí: {active_loc or 'N/A'}\n"
                f"- Tọa độ GPS: {coords_label}\n"
                f"- Cây trồng: {active_crop or 'N/A'}\n"
                f"- Diện tích: {active_area if active_area is not None else 'N/A'} m2\n"
                f"- Mô tả: {active_desc or 'N/A'}\n\n"
            )

        stations: List[Dict[str, Any]] = []
        actuators: List[Dict[str, Any]] = []
        if active_farm_id:
            for dev in inventory.devices:
                if dev.farm_id != active_farm_id:
                    continue
                entry = {
                    "id": str(dev.id),
                    "name": dev.name,
                    "device_type": dev.device_type,
                    "status": dev.status,
                    "tb_configured": bool(dev.tb_id),
                }
                if dev.device_type.lower() in ("pump", "valve", "actuator", "relay", "fan"):
                    actuators.append(entry)
                else:
                    stations.append(entry)

        matched_farms: List[str] = []
        matched_devs: List[Dict[str, Any]] = []
        if query:
            f_mentions = EntityVerifier.match_mentioned_farms(query, inventory)
            matched_farms = [
                f"{f.name} ({'trong phạm vi' if f.id in allowed_farms else 'ngoài phạm vi'})"
                for f in f_mentions
            ]
            dev_cue = EntityVerifier.extract_device_mention(query)
            if not dev_cue and inventory.devices:
                q_low = query.lower()
                for inv_dev in inventory.devices:
                    if inv_dev.name and inv_dev.name.lower() in q_low:
                        dev_cue = inv_dev.name
                        break
            if dev_cue:
                scoped_matches = EntityVerifier.match_devices(dev_cue, inventory, farm_scope=allowed_farms)
                if scoped_matches:
                    for d in scoped_matches[:4]:
                        matched_devs.append({
                            "name": d.name,
                            "device_type": d.device_type,
                            "status": d.status,
                            "in_scope": True,
                        })
                else:
                    global_matches = EntityVerifier.match_devices(dev_cue, inventory, farm_scope=None)
                    if global_matches:
                        matched_devs.append({
                            "name": dev_cue,
                            "device_type": "unknown",
                            "status": "out_of_scope",
                            "in_scope": False,
                        })

        farm_ctx = FarmExecutionContext(
            active_farm_id=active_farm_id,
            active_farm_name=active_name,
            location=active_loc,
            latitude=active_lat,
            longitude=active_lon,
            area_m2=active_area,
            crop_type=active_crop,
            description=active_desc,
            stations=stations,
            actuators=actuators,
            matched_farm_mentions=matched_farms,
            matched_device_mentions=matched_devs,
            formatted_profile=formatted_profile,
            inventory=inventory,
        )

        if pinned_docs and not resolved_titles:
            resolved_titles = list(pinned_docs)

        kb_ctx = KnowledgeExecutionContext(
            scope_mode="selected_docs" if pinned_docs else "all_kb",
            total_approved_docs=total_approved_docs,
            selected_doc_ids=pinned_docs,
            resolved_doc_titles=resolved_titles,
        )

        return farm_ctx, db_history, kb_ctx
