"""
Unified Internal & External MCP Tool Catalog.

Distinguishes strictly between:
1. Stored in DB (`mcp_tools` table rows, Internal + External)
2. Enabled (`mcp_tools.enabled == True` and not disabled in `CapabilityRegistry`)
3. Agent-visible (`INTERNAL` runtime handler registered, or `EXTERNAL` tool with a known, registered server/connector)
4. User-usable (User holds `required_permission` AND External OAuth / MCP Server connection is active & healthy)

Guarantees:
- Canonical tool naming and deterministic mapping to `(source_type, server_id, remote_tool_name)`.
- Zero leakage of OAuth tokens, API keys, secrets, or raw credentials into advertised tool schemas/descriptions.
- Explicit diagnostic state for External tools that exist in DB (`mcp_tools`) but are not yet registered/connected in the active catalog.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from uuid import UUID

from app.agents.capability_registry import CAPABILITIES, CapabilityStatus
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.types import MCPTool, RiskLevel, ToolInputSchema

logger = logging.getLogger(__name__)


class CatalogUnavailableError(RuntimeError):
    """Availability cannot be verified; never advertise a permissive fallback."""

# Internal meta-tools never advertised directly as general LLM callable functions
HIDDEN_SYSTEM_TOOLS: Set[str] = {
    "system.request_tool_creation",
    # Continuation-only: exact preview + execution grant are supplied by the
    # authenticated approval endpoint, never invented by a model decision.
    "vietgap.confirm_record",
}

# Secret/credential field patterns stripped from any external DB schema before advertising to LLMs
SECRET_SCHEMA_KEYS: Set[str] = {
    "access_token",
    "refresh_token",
    "encrypted_access_token",
    "encrypted_refresh_token",
    "api_key",
    "apikey",
    "authorization",
    "bearer_token",
    "client_secret",
    "password",
    "secret",
    "token",
    "thingsboard_access_token",
}

NOTION_MUTATING_REMOTE_NAMES: Set[str] = {
    "notion-create-pages", "notion-update-page", "notion-create-comment",
    "notion-update-comment", "notion-create-database", "notion-create-view",
    "notion-update-view", "notion-move-pages", "notion-create-folder",
    "notion-update-folder", "notion-calendar-create-events",
    "notion-calendar-update-events", "notion-spawn-session",
    "notion-send-message-to-session", "notion-upload-skill",
    "notion-convert-page-to-skill", "notion-create-attachment",
    "notion-create-file-upload", "notion-restore-pages",
    "notion-delete-pages", "notion-delete-databases", "notion-delete-comment",
    "notion-calendar-cancel-events", "notion-stop-session",
    "notion-update-data-source", "notion-update-enabled-skills",
}

GDRIVE_MUTATING_REMOTE_NAMES: Set[str] = {
    "create_file", "update_file", "copy_file", "upload_file_revision",
}


class CatalogToolState(str, Enum):
    READY = "READY"                                      # Enabled, in catalog, permitted, and connected
    DISABLED = "DISABLED"                                # Disabled in DB or CapabilityRegistry
    UNAUTHORIZED = "UNAUTHORIZED"                        # User lacks required RBAC permission
    DISCONNECTED_AUTH = "DISCONNECTED_AUTH"              # Known OAuth connector (Notion/GDrive), user not connected/expired
    NOT_IN_ACTIVE_CATALOG = "NOT_IN_ACTIVE_CATALOG"      # Stored in DB (EXTERNAL) but server/adapter not registered/connected
    HIDDEN_INTERNAL = "HIDDEN_INTERNAL"                  # Internal system tool hidden from general advertisement


@dataclass
class CatalogEntry:
    canonical_name: str
    tool: MCPTool
    source_type: str  # "INTERNAL" | "EXTERNAL"
    in_database: bool
    enabled: bool
    in_active_catalog: bool
    agent_visible: bool
    user_authorized: bool
    connection_ready: bool
    state: CatalogToolState
    server_id: Optional[str] = None
    remote_tool_name: Optional[str] = None
    reason: Optional[str] = None


@dataclass
class CatalogSnapshot:
    entries: Dict[str, CatalogEntry] = field(default_factory=dict)
    alias_map: Dict[str, str] = field(default_factory=dict)
    db_tool_count: int = 0
    enabled_count: int = 0
    agent_visible_count: int = 0
    usable_count: int = 0

    def get_usable_tools(self, include_system_search: bool = False) -> List[MCPTool]:
        tools: List[MCPTool] = []
        for entry in self.entries.values():
            if entry.state != CatalogToolState.READY:
                continue
            if not include_system_search and entry.canonical_name == "system.search_tools":
                continue
            tools.append(entry.tool)
        return tools

    def resolve(self, name: str) -> Optional[CatalogEntry]:
        if not name:
            return None
        norm = normalize_external_or_internal_name(name)
        canonical = self.alias_map.get(name) or self.alias_map.get(norm) or name
        return self.entries.get(canonical)

    def to_diagnostics(self) -> Dict[str, Any]:
        by_state: Dict[str, int] = {}
        for e in self.entries.values():
            by_state[e.state.value] = by_state.get(e.state.value, 0) + 1
        return {
            "db_stored_count": self.db_tool_count,
            "enabled_count": self.enabled_count,
            "agent_visible_count": self.agent_visible_count,
            "user_usable_count": self.usable_count,
            "by_state": by_state,
        }


def normalize_external_or_internal_name(name: str) -> str:
    """Normalize hyphen/underscore variations for external & internal tool lookup."""
    raw = (name or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    if low in ("notion-query-database-view", "notion_query_database_view"):
        return "notion_query_data_sources"
    if low.startswith("notion-"):
        return low.replace("-", "_")
    if low.startswith("gdrive_"):
        return "gdrive-" + low[len("gdrive_"):].replace("_", "-")
    return raw


def sanitize_external_schema(raw_schema: Any) -> ToolInputSchema:
    """Strip any credential/token parameters and scrub secret patterns from descriptions."""
    if not isinstance(raw_schema, dict):
        return ToolInputSchema()
    raw_props = raw_schema.get("properties")
    props: Dict[str, Any] = {}
    if isinstance(raw_props, dict):
        for k, v in raw_props.items():
            if str(k).strip().lower() in SECRET_SCHEMA_KEYS:
                continue
            if isinstance(v, dict):
                cleaned_v = dict(v)
                if "description" in cleaned_v and isinstance(cleaned_v["description"], str):
                    cleaned_v["description"] = scrub_secrets_from_text(cleaned_v["description"])
                props[k] = cleaned_v
            else:
                props[k] = v
    raw_req = raw_schema.get("required")
    req = [
        f for f in (raw_req if isinstance(raw_req, list) else [])
        if isinstance(f, str) and f.strip().lower() not in SECRET_SCHEMA_KEYS and f in props
    ]
    return ToolInputSchema(type="object", properties=props, required=req)


def scrub_secrets_from_text(text: str) -> str:
    """Remove accidental bearer tokens, API keys, or secret literals from descriptions."""
    if not text:
        return ""
    scrubbed = re.sub(r"\b(?:ntn_[A-Za-z0-9]+|secret_[A-Za-z0-9]+|ya29\.[A-Za-z0-9._-]+|sk-[A-Za-z0-9]{16,})\b", "[REDACTED]", text)
    return scrubbed


def _disabled_tools_from_capabilities() -> Set[str]:
    disabled: Set[str] = set()
    for cap_key, cap in CAPABILITIES.items():
        if cap.status in (CapabilityStatus.DISABLED, CapabilityStatus.SCAFFOLD):
            disabled.update(cap.tools)
            if "." in cap_key and not cap.tools:
                disabled.add(cap_key)
    return disabled


def _infer_external_governance(server_id: Optional[str], remote_tool_name: Optional[str], name: str) -> Tuple[str, bool, RiskLevel]:
    """Return `(required_permission, requires_confirmation, risk_level)` for external tools."""
    srv = (server_id or "").lower()
    rem = (remote_tool_name or "").lower().replace("_", "-")
    nm = (name or "").lower()

    if srv == "notion" or nm.startswith("notion_") or nm.startswith("notion-"):
        is_mut = rem in NOTION_MUTATING_REMOTE_NAMES or any(
            w in rem for w in ("create", "update", "delete", "cancel", "move", "restore", "upload")
        )
        return ("ai.assistant.use", is_mut, RiskLevel.L2 if is_mut else RiskLevel.L0)

    if srv == "google_drive" or nm.startswith("gdrive-") or nm.startswith("gdrive_"):
        rem_u = (remote_tool_name or "").lower()
        is_mut = rem_u in GDRIVE_MUTATING_REMOTE_NAMES or any(
            w in rem_u for w in ("create", "update", "copy", "upload", "delete")
        )
        return ("ai.assistant.use", is_mut, RiskLevel.L2 if is_mut else RiskLevel.L0)

    # Generic external MCP server requires explicit admin/assistant permission
    is_mut = any(w in rem for w in ("create", "update", "delete", "write", "send", "execute"))
    return ("mcp.manage", is_mut, RiskLevel.L2 if is_mut else RiskLevel.L1)


def _check_rbac(required_permission: Optional[str], context: Optional[ToolExecutionContext]) -> bool:
    if not required_permission:
        return True
    if not context:
        return False
    role_str = str(getattr(context, "user_role", "") or "").lower()
    if role_str in ("admin", "userrole.admin"):
        # Respect explicit permission set when test contexts override permissions to empty set
        perms = getattr(context, "permissions", None)
        if perms is not None and len(perms) == 0:
            return False
        return True
    user_perms = set(getattr(context, "permissions", None) or set())
    return required_permission in user_perms


class UnifiedToolCatalog:
    """
    Single unified catalog over in-memory `ToolRegistry` (INTERNAL) and PostgreSQL
    `mcp_tools` / `mcp_servers` / per-user OAuth connections (EXTERNAL).
    """

    BUILTIN_OAUTH_SERVERS: Set[str] = {"notion", "google_drive"}

    async def build_snapshot(
        self,
        context: Optional[ToolExecutionContext],
        registry: Optional[Any] = None,
        db_tools_override: Optional[List[Any]] = None,
        connected_servers_override: Optional[Set[str]] = None,
        oauth_state_override: Optional[Dict[str, bool]] = None,
        db_session: Optional[Any] = None,
        include_schemas: bool = True,
    ) -> CatalogSnapshot:
        from app.mcp.core.tool_registry import tool_registry as default_registry

        reg = registry or default_registry
        internal_tools: Dict[str, MCPTool] = {t.name: t for t in reg.list_tools()}
        disabled_by_capability = _disabled_tools_from_capabilities()

        db_rows: List[Any] = []
        connected_mcp_servers: Set[str] = set()
        oauth_ready: Dict[str, bool] = {"notion": False, "google_drive": False}

        if db_tools_override is not None:
            db_rows = list(db_tools_override)
        if connected_servers_override is not None:
            connected_mcp_servers = set(connected_servers_override)
        if oauth_state_override is not None:
            oauth_ready.update(oauth_state_override)

        if db_tools_override is None or (
            connected_servers_override is None and oauth_state_override is None
        ):
            db_loaded, srv_loaded, oauth_loaded = await (
                self._load_runtime_db_state(context, db_session=db_session, include_schemas=include_schemas)
                if db_session is not None or not include_schemas else self._load_runtime_db_state(context, runtime_names=set(internal_tools))
            )
            if db_tools_override is None:
                db_rows = db_loaded
            if connected_servers_override is None:
                connected_mcp_servers = srv_loaded
            if oauth_state_override is None:
                oauth_ready = oauth_loaded

        snapshot = CatalogSnapshot()
        for alias, target in getattr(reg, "_aliases", {}).items():
            snapshot.alias_map[alias] = target

        db_by_name: Dict[str, Any] = {}
        for row in db_rows:
            r_name = getattr(row, "name", None)
            if r_name:
                db_by_name[r_name] = row

        snapshot.db_tool_count = len(db_by_name)

        # 1. Process all INTERNAL tools registered in Python runtime
        for name, tool in internal_tools.items():
            db_row = db_by_name.get(name)
            in_db = db_row is not None
            db_enabled = bool(getattr(db_row, "enabled", True)) if db_row is not None else True
            cap_enabled = name not in disabled_by_capability
            enabled = db_enabled and cap_enabled
            is_hidden = name in HIDDEN_SYSTEM_TOOLS
            agent_visible = enabled and not is_hidden
            authorized = _check_rbac(tool.required_permission, context)

            if not enabled:
                state = CatalogToolState.DISABLED
                reason = "Công cụ đang bị vô hiệu hóa trong cấu hình hệ thống."
            elif is_hidden:
                state = CatalogToolState.HIDDEN_INTERNAL
                reason = "Công cụ nội bộ hệ thống không quảng bá trực tiếp."
            elif not authorized:
                state = CatalogToolState.UNAUTHORIZED
                reason = f"Thiếu quyền '{tool.required_permission}'."
            else:
                state = CatalogToolState.READY
                reason = None

            enriched_tool = tool.model_copy(
                update={
                    "canonical_name": name,
                    "source_type": "INTERNAL",
                    "availability_status": state.value,
                }
            )
            snapshot.entries[name] = CatalogEntry(
                canonical_name=name,
                tool=enriched_tool,
                source_type="INTERNAL",
                in_database=in_db,
                enabled=enabled,
                in_active_catalog=True,
                agent_visible=agent_visible,
                user_authorized=authorized,
                connection_ready=True,
                state=state,
                reason=reason,
            )
            snapshot.alias_map[name] = name
            snapshot.alias_map[name.replace(".", "_")] = name

        # 2. Process EXTERNAL (and any DB-only) rows stored in `mcp_tools`
        for r_name, row in db_by_name.items():
            if r_name in snapshot.entries:
                continue
            resolved_existing = reg.resolve_name(r_name)
            if resolved_existing in snapshot.entries:
                snapshot.alias_map[r_name] = resolved_existing
                continue

            source_type = str(getattr(row, "source_type", "EXTERNAL") or "EXTERNAL").upper()
            server_id = getattr(row, "server_id", None)
            remote_name = getattr(row, "remote_tool_name", None)
            db_enabled = bool(getattr(row, "enabled", True))
            canonical_name = normalize_external_or_internal_name(r_name)

            req_perm, req_confirm, risk_lvl = _infer_external_governance(server_id, remote_name, canonical_name)
            clean_desc = scrub_secrets_from_text(str(getattr(row, "description", "") or f"External tool {canonical_name}"))
            clean_schema = sanitize_external_schema(getattr(row, "input_schema", None))

            # Determine catalog registration & live connection readiness
            srv_norm = (server_id or "").strip().lower()
            has_valid_mapping = bool(srv_norm and remote_name)
            if not has_valid_mapping:
                in_active_catalog = False
                connection_ready = False
                unready_reason = f"Công cụ ngoại vi '{r_name}' thiếu ánh xạ server_id hoặc remote_tool_name."
            elif srv_norm in self.BUILTIN_OAUTH_SERVERS:
                in_active_catalog = True
                connection_ready = bool(oauth_ready.get(srv_norm, False))
                unready_reason = (
                    None
                    if connection_ready
                    else f"Tài khoản {srv_norm} chưa được kết nối OAuth hoặc phiên kết nối đã hết hạn."
                )
            elif srv_norm in connected_mcp_servers or (server_id in connected_mcp_servers):
                in_active_catalog = True
                connection_ready = True
                unready_reason = None
            else:
                # External tool row exists in DB (`mcp_tools`), but its MCP server is NOT in active/connected catalog!
                in_active_catalog = False
                connection_ready = False
                unready_reason = (
                    f"Công cụ ngoại vi '{canonical_name}' (server='{server_id}') có trong CSDL "
                    f"nhưng máy chủ MCP chưa được đăng ký hoặc chưa kết nối vào catalog hoạt động."
                )

            authorized = _check_rbac(req_perm, context)
            agent_visible = db_enabled and in_active_catalog and connection_ready

            if not db_enabled:
                state = CatalogToolState.DISABLED
                reason = f"Công cụ '{canonical_name}' đang bị tắt (enabled=False)."
            elif not in_active_catalog:
                state = CatalogToolState.NOT_IN_ACTIVE_CATALOG
                reason = unready_reason
            elif not authorized:
                state = CatalogToolState.UNAUTHORIZED
                reason = f"Thiếu quyền '{req_perm}'."
            elif not connection_ready:
                state = CatalogToolState.DISCONNECTED_AUTH
                reason = unready_reason
            else:
                state = CatalogToolState.READY
                reason = None

            ext_tool = MCPTool(
                name=canonical_name,
                canonical_name=canonical_name,
                description=clean_desc,
                inputSchema=clean_schema,
                required_permission=req_perm,
                side_effect=req_confirm,
                requires_confirmation=req_confirm,
                risk_level=risk_lvl,
                category=str(getattr(row, "category", None) or srv_norm or "external"),
                aliases=[a for a in {r_name, remote_name or ""} if a and a != canonical_name],
                source_type=source_type,
                server_id=server_id,
                remote_tool_name=remote_name,
                availability_status=state.value,
            )

            snapshot.entries[canonical_name] = CatalogEntry(
                canonical_name=canonical_name,
                tool=ext_tool,
                source_type=source_type,
                in_database=True,
                enabled=db_enabled,
                in_active_catalog=in_active_catalog,
                agent_visible=agent_visible,
                user_authorized=authorized,
                connection_ready=connection_ready,
                state=state,
                server_id=server_id,
                remote_tool_name=remote_name,
                reason=reason,
            )
            snapshot.alias_map[canonical_name] = canonical_name
            snapshot.alias_map[r_name] = canonical_name
            if remote_name:
                snapshot.alias_map[remote_name] = canonical_name
                snapshot.alias_map[remote_name.replace("-", "_")] = canonical_name

        # Compute summary counts
        snapshot.enabled_count = sum(1 for e in snapshot.entries.values() if e.enabled)
        snapshot.agent_visible_count = sum(1 for e in snapshot.entries.values() if e.agent_visible)
        snapshot.usable_count = sum(1 for e in snapshot.entries.values() if e.state == CatalogToolState.READY)
        return snapshot

    async def _load_runtime_db_state(
        self, context: Optional[ToolExecutionContext], db_session: Optional[Any] = None,
        include_schemas: bool = True,
        runtime_names: Optional[Set[str]] = None,
    ) -> Tuple[List[Any], Set[str], Dict[str, bool]]:
        import asyncio
        import os

        if os.environ.get("SKIP_DB_LOGGING") == "1":
            return [], set(), {"notion": False, "google_drive": False}

        from contextlib import nullcontext
        from sqlalchemy import select, or_, func, literal, true, case
        from types import SimpleNamespace
        from time import perf_counter
        from app.core.database import get_session_context
        from app.models.mcp_tool import McpTool
        from app.models.mcp_server import McpServer
        from app.models.user_notion_connection import UserNotionConnection
        from app.models.user_google_connection import UserGoogleConnection

        db_rows: List[Any] = []
        connected_servers: Set[str] = set()
        oauth_ready: Dict[str, bool] = {"notion": False, "google_drive": False}

        started=perf_counter()
        phase='tools_oauth'
        try:
            async with asyncio.timeout(1.5):
                async with (nullcontext(db_session) if db_session is not None else get_session_context()) as db:
                    uid: Optional[UUID] = getattr(context, "user_id", None) if context else None
                    n_ready=g_ready=literal(False)
                    if uid:
                        now = datetime.now(timezone.utc)
                        # Only two readiness booleans are needed. Full ORM
                        # connection loads eagerly joined users (incl. hashes)
                        # and selected encrypted credentials on every refresh.
                        n_ready = select(UserNotionConnection.id).where(
                            UserNotionConnection.user_id == uid,
                            func.upper(UserNotionConnection.connection_status) == 'CONNECTED',
                            or_(UserNotionConnection.token_expires_at.is_(None),
                                UserNotionConnection.token_expires_at > now,
                                func.length(UserNotionConnection.encrypted_refresh_token) > 0),
                        ).exists()
                        g_ready = select(UserGoogleConnection.id).where(
                            UserGoogleConnection.user_id == uid,
                            UserGoogleConnection.has_drive_access.is_(True),
                            func.upper(UserGoogleConnection.drive_status) == 'CONNECTED',
                            or_(UserGoogleConnection.token_expires_at.is_(None),
                                UserGoogleConnection.token_expires_at > now,
                                func.length(UserGoogleConnection.encrypted_refresh_token) > 0),
                        ).exists()
                    # Chat's selector needs metadata, not schemas/output blobs.
                    # Agent callers retain complete input schemas by default.
                    columns=[McpTool.name,McpTool.description,McpTool.enabled,McpTool.source_type,
                             McpTool.server_id,McpTool.remote_tool_name,McpTool.category]
                    if include_schemas:
                        # Registered handlers own their live schemas. DB schemas
                        # are needed only for DB-only/external catalog entries;
                        # still read every enabled flag freshly on each build.
                        columns.append(case((McpTool.name.in_(runtime_names), None),
                            else_=McpTool.input_schema).label('input_schema') if runtime_names else McpTool.input_schema)
                    seed=select(literal(1).label('anchor')).subquery()
                    query=select(*columns,n_ready.label('_notion_ready'),g_ready.label('_google_ready')).select_from(seed.outerjoin(McpTool,true()))
                    for row in (await db.execute(query)).mappings().all():
                        oauth_ready.update(notion=bool(row['_notion_ready']),google_drive=bool(row['_google_ready']))
                        if row['name'] is not None:
                            db_rows.append(SimpleNamespace(**{key:value for key,value in row.items() if not key.startswith('_')}))
                    phase='servers'
                    srv_res = await db.execute(select(McpServer.id, McpServer.name, McpServer.connection_status).where(McpServer.enabled == True))
                    for srv in srv_res.all():
                        if str(srv.connection_status or '').upper() in ('CONNECTED','READY','ACTIVE'):
                            connected_servers.add(str(srv.id))
                            if srv.name:connected_servers.add(str(srv.name).lower())
        except Exception as exc:
            from app.core.turn_trace import emit
            emit('catalog',status='failed',stage=phase,error_type=type(exc).__name__,
                 duration_ms=round((perf_counter()-started)*1000,3))
            logger.warning("Cannot verify MCP tool availability: %s phase=%s elapsed_ms=%.1f", type(exc).__name__,phase,(perf_counter()-started)*1000)
            raise CatalogUnavailableError('CATALOG_UNAVAILABLE') from exc

        from app.core.turn_trace import emit
        emit('catalog',status='completed',stage='availability',tool_count=len(db_rows),
             duration_ms=round((perf_counter()-started)*1000,3))
        return db_rows, connected_servers, oauth_ready


unified_tool_catalog = UnifiedToolCatalog()
