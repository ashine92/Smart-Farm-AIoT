"""
Service for Dynamic MCP Tool Discovery, Reconciliation, and Auto-Update.
Implements RFC 2026-07-28 / MCP Protocol tool synchronization:
- Automatically detects new tools from remote MCP servers
- Updates modified input/output schemas without wiping localized Vietnamese metadata
- Soft-deprecates removed tools (enabled=False, status='DEPRECATED') without breaking audit logs
- Incurs zero breaking changes to existing internal aliases
"""

import logging
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mcp_tool import McpTool

logger = logging.getLogger(__name__)

# Canonical 7 Notion Categories
NOTION_KNOWN_CATEGORIES: Dict[str, str] = {
    # 1. Search and read information
    "notion-search": "Search and read information",
    "notion_search": "Search and read information",
    "notion-fetch": "Search and read information",
    "notion_fetch": "Search and read information",
    "notion-list-recent-pages": "Search and read information",
    "notion_list_recent_pages": "Search and read information",
    "notion-list-favorite-pages": "Search and read information",
    "notion_list_favorite_pages": "Search and read information",
    "notion-list-shared-pages": "Search and read information",
    "notion_list_shared_pages": "Search and read information",
    "notion-list-private-pages": "Search and read information",
    "notion_list_private_pages": "Search and read information",
    "notion-list-page-backlinks": "Search and read information",
    "notion_list_page_backlinks": "Search and read information",
    "notion-query-meeting-notes": "Search and read information",
    "notion_query_meeting_notes": "Search and read information",
    "notion-get-self": "Search and read information",
    "notion_get_self": "Search and read information",
    "notion-get-teams": "Search and read information",
    "notion_get_teams": "Search and read information",
    "notion-get-groups": "Search and read information",
    "notion_get_groups": "Search and read information",
    "notion-get-users": "Search and read information",
    "notion_get_users": "Search and read information",
    "notion-get-tool-access": "Search and read information",
    "notion_get_tool_access": "Search and read information",
    "notion-connector-search": "Search and read information",
    "notion_connector_search": "Search and read information",
    # 2. Work together in Notion
    "notion-create-comment": "Work together in Notion",
    "notion_create_comment": "Work together in Notion",
    "notion-get-comments": "Work together in Notion",
    "notion_get_comments": "Work together in Notion",
    "notion-update-comment": "Work together in Notion",
    "notion_update_comment": "Work together in Notion",
    "notion-delete-comment": "Work together in Notion",
    "notion_delete_comment": "Work together in Notion",
    "notion-set-discussion-resolved": "Work together in Notion",
    "notion_set_discussion_resolved": "Work together in Notion",
    "notion-set-comment-reaction": "Work together in Notion",
    "notion_set_comment_reaction": "Work together in Notion",
    "notion-restore-pages": "Work together in Notion",
    "notion_restore_pages": "Work together in Notion",
    "notion-view-version": "Work together in Notion",
    "notion_view_version": "Work together in Notion",
    "notion-get-version-changes": "Work together in Notion",
    "notion_get_version_changes": "Work together in Notion",
    "notion-restore-version": "Work together in Notion",
    "notion_restore_version": "Work together in Notion",
    "notion-create-suggested-edit": "Work together in Notion",
    "notion_create_suggested_edit": "Work together in Notion",
    "notion-get-suggested-edit": "Work together in Notion",
    "notion_get_suggested_edit": "Work together in Notion",
    "notion-resolve-suggested-edit": "Work together in Notion",
    "notion_resolve_suggested_edit": "Work together in Notion",
    # 3. Create and organize pages
    "notion-create-pages": "Create and organize pages",
    "notion_create_pages": "Create and organize pages",
    "notion-update-page": "Create and organize pages",
    "notion_update_page": "Create and organize pages",
    "notion-move-pages": "Create and organize pages",
    "notion_move_pages": "Create and organize pages",
    "notion-duplicate-page": "Create and organize pages",
    "notion_duplicate_page": "Create and organize pages",
    "notion-delete-pages": "Create and organize pages",
    "notion_delete_pages": "Create and organize pages",
    "notion-get-async-task": "Create and organize pages",
    "notion_get_async_task": "Create and organize pages",
    "notion-create-meeting-note": "Create and organize pages",
    "notion_create_meeting_note": "Create and organize pages",
    "notion-link-meeting-note-to-calendar-event": "Create and organize pages",
    "notion_link_meeting_note_to_calendar_event": "Create and organize pages",
    # 4. Manage databases and views
    "notion-create-database": "Manage databases and views",
    "notion_create_database": "Manage databases and views",
    "notion-update-data-source": "Manage databases and views",
    "notion_update_data_source": "Manage databases and views",
    "notion-create-view": "Manage databases and views",
    "notion_create_view": "Manage databases and views",
    "notion-update-view": "Manage databases and views",
    "notion_update_view": "Manage databases and views",
    "notion-query-data-sources": "Manage databases and views",
    "notion_query_data_sources": "Manage databases and views",
    "notion-query-multiple-data-sources": "Manage databases and views",
    "notion_query_multiple_data_sources": "Manage databases and views",
    "notion-delete-databases": "Manage databases and views",
    "notion_delete_databases": "Manage databases and views",
    "notion-convert-to-meetings-database": "Manage databases and views",
    "notion_convert_to_meetings_database": "Manage databases and views",
    # 5. Work with files
    "notion-create-file-upload": "Work with files",
    "notion_create_file_upload": "Work with files",
    "notion-create-attachment": "Work with files",
    "notion_create_attachment": "Work with files",
    "notion-download-attachment": "Work with files",
    "notion_download_attachment": "Work with files",
    "notion-get-file-download-urls": "Work with files",
    "notion_get_file_download_urls": "Work with files",
    "notion-create-folder": "Work with files",
    "notion_create_folder": "Work with files",
    "notion-update-folder": "Work with files",
    "notion_update_folder": "Work with files",
    # 6. Reuse instructions and delegate work
    "notion-convert-page-to-skill": "Reuse instructions and delegate work",
    "notion_convert_page_to_skill": "Reuse instructions and delegate work",
    "notion-download-skill": "Reuse instructions and delegate work",
    "notion_download_skill": "Reuse instructions and delegate work",
    "notion-upload-skill": "Reuse instructions and delegate work",
    "notion_upload_skill": "Reuse instructions and delegate work",
    "notion-get-enabled-skills": "Reuse instructions and delegate work",
    "notion_get_enabled_skills": "Reuse instructions and delegate work",
    "notion-update-enabled-skills": "Reuse instructions and delegate work",
    "notion_update_enabled_skills": "Reuse instructions and delegate work",
    "notion-memory-search": "Reuse instructions and delegate work",
    "notion_memory_search": "Reuse instructions and delegate work",
    "notion-search-agents": "Reuse instructions and delegate work",
    "notion_search_agents": "Reuse instructions and delegate work",
    "notion-query-sessions": "Reuse instructions and delegate work",
    "notion_query_sessions": "Reuse instructions and delegate work",
    "notion-search-sessions": "Reuse instructions and delegate work",
    "notion_search_sessions": "Reuse instructions and delegate work",
    "notion-spawn-session": "Reuse instructions and delegate work",
    "notion_spawn_session": "Reuse instructions and delegate work",
    "notion-send-message-to-session": "Reuse instructions and delegate work",
    "notion_send_message_to_session": "Reuse instructions and delegate work",
    "notion-get-session-status": "Reuse instructions and delegate work",
    "notion_get_session_status": "Reuse instructions and delegate work",
    "notion-wait-session": "Reuse instructions and delegate work",
    "notion_wait_session": "Reuse instructions and delegate work",
    "notion-stop-session": "Reuse instructions and delegate work",
    "notion_stop_session": "Reuse instructions and delegate work",
    "notion-list-session-events": "Reuse instructions and delegate work",
    "notion_list_session_events": "Reuse instructions and delegate work",
    "notion-read-session-event": "Reuse instructions and delegate work",
    "notion_read_session_event": "Reuse instructions and delegate work",
    # 7. Manage your time
    "notion-calendar-list-calendars": "Manage your time",
    "notion_calendar_list_calendars": "Manage your time",
    "notion-calendar-list-events": "Manage your time",
    "notion_calendar_list_events": "Manage your time",
    "notion-calendar-list-coworkers-events": "Manage your time",
    "notion_calendar_list_coworkers_events": "Manage your time",
    "notion-calendar-list-calendar-resources": "Manage your time",
    "notion_calendar_list_calendar_resources": "Manage your time",
    "notion-calendar-list-contacts": "Manage your time",
    "notion_calendar_list_contacts": "Manage your time",
    "notion-calendar-create-events": "Manage your time",
    "notion_calendar_create_events": "Manage your time",
    "notion-calendar-update-events": "Manage your time",
    "notion_calendar_update_events": "Manage your time",
    "notion-calendar-cancel-events": "Manage your time",
    "notion_calendar_cancel_events": "Manage your time",
}


def infer_notion_category(tool_name: str) -> str:
    """Infer the official Notion category for a tool."""
    norm = tool_name.replace("_", "-")
    if norm in NOTION_KNOWN_CATEGORIES:
        return NOTION_KNOWN_CATEGORIES[norm]

    # Heuristic category fallback based on functional keywords
    t_lower = tool_name.lower().replace("_", "-")
    if any(k in t_lower for k in ("calendar", "schedule", "reminder")):
        return "Manage your time"
    if any(k in t_lower for k in ("file", "attachment", "folder", "upload-file", "download-file")):
        return "Work with files"
    if any(k in t_lower for k in ("database", "data_source", "data-source", "view")):
        return "Manage databases and views"
    if any(k in t_lower for k in ("comment", "discussion", "reaction", "version", "suggested", "collaborat", "whiteboard", "share")):
        return "Work together in Notion"
    if any(k in t_lower for k in ("skill", "agent", "session", "memory", "instruction", "delegate", "prompt")):
        return "Reuse instructions and delegate work"
    if any(k in t_lower for k in ("page", "wiki", "note")) or any(k in t_lower for k in ("create-", "duplicate-", "move-", "delete-")):
        return "Create and organize pages"
    return "Search and read information"


def infer_risk_metadata(server_id: str, tool_name: str, annotations: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Determine safety parameters and risk classification (L0/L1/L2) for an MCP tool.
    Respects upstream MCP protocol annotations when available.
    """
    annotations = annotations or {}
    read_only = annotations.get("readOnlyHint")
    destructive = annotations.get("destructiveHint")

    if destructive is True:
        return {
            "is_mutating": True,
            "destructive": True,
            "risk_level": "L2",
            "priority": "RESTRICTED",
            "requires_confirmation": True,
        }

    if read_only is True:
        return {
            "is_mutating": False,
            "destructive": False,
            "risk_level": "L0",
            "priority": "CORE" if any(k in tool_name for k in ("search", "read", "fetch", "list")) else "OPTIONAL",
            "requires_confirmation": False,
        }

    # Keyword-based heuristics when annotations are omitted by server (e.g. Notion MCP)
    t_lower = tool_name.lower().replace("_", "-")
    destructive_keywords = ("delete", "cancel", "stop-session", "remove", "drop", "restore-version")
    mutating_keywords = (
        "create", "update", "move", "duplicate", "restore", "upload",
        "spawn", "send-message", "set-", "convert", "apply"
    )

    if any(k in t_lower for k in destructive_keywords):
        return {
            "is_mutating": True,
            "destructive": True,
            "risk_level": "L2",
            "priority": "RESTRICTED",
            "requires_confirmation": True,
        }
    elif any(k in t_lower for k in mutating_keywords):
        return {
            "is_mutating": True,
            "destructive": False,
            "risk_level": "L1",
            "priority": "RESTRICTED",
            "requires_confirmation": True,
        }
    else:
        is_core = any(k in t_lower for k in ("search", "fetch", "read", "metadata", "recent", "self", "calendars", "events"))
        return {
            "is_mutating": False,
            "destructive": False,
            "risk_level": "L0",
            "priority": "CORE" if is_core else "OPTIONAL",
            "requires_confirmation": False,
        }


async def reconcile_mcp_tools(
    db: AsyncSession,
    server_id: str,
    remote_tools: List[Any],
    endpoint_url: str = "",
    default_category: Optional[str] = None,
    transport: str = "streamable_http",
) -> Dict[str, Any]:
    """
    Core reconciliation algorithm:
    - Compares remote tools (from live tools/list) against current database records
    - Adds new tools with inferred category and safety policy
    - Updates modified input/output schemas, preserving localized Vietnamese metadata
    - Soft-deprecates missing tools (enabled=False, status='DEPRECATED')
    """
    results: Dict[str, Any] = {
        "server_id": server_id,
        "total_remote": len(remote_tools),
        "added": [],
        "updated": [],
        "deprecated": [],
        "unchanged": [],
    }

    # Normalize remote tools into standard dict format
    remote_map: Dict[str, Dict[str, Any]] = {}
    for t in remote_tools:
        if isinstance(t, dict):
            name = t.get("name")
            desc = t.get("description", "")
            in_schema = t.get("inputSchema") or t.get("input_schema") or {}
            out_schema = t.get("outputSchema") or t.get("output_schema") or {}
            ann = t.get("annotations") or {}
        else:
            name = getattr(t, "name", "")
            desc = getattr(t, "description", "") or ""
            in_schema = getattr(t, "inputSchema", None) or getattr(t, "input_schema", {})
            out_schema = getattr(t, "outputSchema", None) or getattr(t, "output_schema", {})
            ann = getattr(t, "annotations", {}) or {}

        if hasattr(in_schema, "model_dump"):
            in_schema = in_schema.model_dump()
        elif not isinstance(in_schema, dict):
            in_schema = {}

        if hasattr(out_schema, "model_dump"):
            out_schema = out_schema.model_dump()
        elif not isinstance(out_schema, dict):
            out_schema = {}

        if hasattr(ann, "model_dump"):
            ann = ann.model_dump()
        elif not isinstance(ann, dict):
            ann = {}

        if name:
            remote_map[name] = {
                "name": name,
                "description": desc,
                "input_schema": in_schema,
                "output_schema": out_schema,
                "annotations": ann,
            }

    # Fetch existing tools in DB for this server
    stmt = select(McpTool).where(McpTool.server_id == server_id)
    res = await db.execute(stmt)
    existing_tools = res.scalars().all()
    existing_map = {t.remote_tool_name: t for t in existing_tools if t.remote_tool_name}

    # Also map by name if remote_tool_name was unset
    for t in existing_tools:
        if t.name and t.name not in existing_map:
            existing_map[t.name] = t

    # 1. Process Remote Tools: Add new or Update existing
    for r_name, r_meta in remote_map.items():
        category = default_category or (infer_notion_category(r_name) if server_id == "notion" else "Google Drive")
        risk_meta = infer_risk_metadata(server_id, r_name, r_meta.get("annotations"))

        if r_name in existing_map:
            tool = existing_map[r_name]
            schema_changed = (tool.input_schema != r_meta["input_schema"])
            out_schema_changed = (r_meta["output_schema"] and tool.output_schema != r_meta["output_schema"])
            # Discovery must preserve an administrator's disabled setting.
            reactivated = not tool.enabled and (tool.metadata_config or {}).get("status") == "DEPRECATED"

            if schema_changed or out_schema_changed or reactivated:
                tool.input_schema = r_meta["input_schema"]
                if r_meta["output_schema"]:
                    tool.output_schema = r_meta["output_schema"]

                if reactivated:
                    tool.enabled = True
                tool.version = (tool.version or 1) + (1 if schema_changed else 0)
                tool.category = category
                tool.endpoint = endpoint_url or tool.endpoint
                tool.transport = tool.transport or "streamable_http"

                # Update metadata_config while preserving existing customizations
                current_meta = tool.metadata_config or {}
                current_meta.update(risk_meta)
                current_meta.pop("status", None) # clear DEPRECATED if reactivated
                tool.metadata_config = current_meta

                # Keep existing localized description if already filled; only fallback if empty
                if not tool.description:
                    tool.description = r_meta["description"] or f"Công cụ {server_id}: {r_name}"

                db.add(tool)
                results["updated"].append({
                    "name": tool.name,
                    "remote_tool_name": r_name,
                    "schema_changed": schema_changed,
                    "reactivated": reactivated,
                    "version": tool.version,
                })
            else:
                results["unchanged"].append(r_name)
        else:
            # New tool discovered on remote server!
            internal_name = f"gdrive-{r_name.replace('_', '-')}" if server_id == "google_drive" else r_name.replace("-", "_")
            new_tool = McpTool(
                name=internal_name,
                remote_tool_name=r_name,
                display_name=f"{server_id.title()}: {r_name}",
                description=r_meta["description"] or f"Công cụ {server_id}: {r_name}",
                input_schema=r_meta["input_schema"],
                output_schema=r_meta["output_schema"],
                enabled=True,
                version=1,
                server_id=server_id,
                source_type="EXTERNAL",
                transport=transport,
                endpoint=endpoint_url,
                category=category,
                metadata_config=risk_meta,
            )
            db.add(new_tool)
            results["added"].append({
                "name": internal_name,
                "remote_tool_name": r_name,
                "category": category,
                "risk_level": risk_meta.get("risk_level"),
            })

    # 2. Process Missing Tools: Soft-deprecate
    for db_tool in existing_tools:
        is_exposed = (
            (db_tool.remote_tool_name and db_tool.remote_tool_name in remote_map)
            or (db_tool.name in remote_map)
        )
        if not is_exposed and db_tool.enabled:
            logger.warning(f"MCP Tool '{db_tool.name}' ({db_tool.remote_tool_name}) no longer exposed by {server_id}. Marking as DEPRECATED.")
            db_tool.enabled = False
            cur_meta = dict(db_tool.metadata_config or {})
            cur_meta["status"] = "DEPRECATED"
            db_tool.metadata_config = cur_meta
            db.add(db_tool)
            results["deprecated"].append({
                "name": db_tool.name,
                "remote_tool_name": db_tool.remote_tool_name or db_tool.name,
            })

    await db.commit()
    logger.info(
        f"MCP Tool Reconciliation finished for '{server_id}': "
        f"{len(results['added'])} added, {len(results['updated'])} updated, "
        f"{len(results['deprecated'])} deprecated, {len(results['unchanged'])} unchanged."
    )
    return results


async def sync_google_drive_tools(db: AsyncSession, token: Optional[str] = None) -> Dict[str, Any]:
    """Query live tools/list from Google Drive MCP Server and reconcile."""
    from app.mcp.client.google_drive_client import google_drive_mcp_client, GOOGLE_DRIVE_MCP_URL
    from app.services.google_oauth_service import GoogleOAuthService

    effective_token = token
    if not effective_token:
        oauth_svc = GoogleOAuthService(db)
        # Try finding any valid drive connection
        effective_token = await oauth_svc.get_any_valid_token(service="drive")

    if not effective_token:
        raise ValueError("Không thể đồng bộ Google Drive MCP: Chưa có OAuth access token hợp lệ.")

    live_tools = await google_drive_mcp_client.list_tools(token=effective_token)
    return await reconcile_mcp_tools(
        db=db,
        server_id="google_drive",
        remote_tools=live_tools,
        endpoint_url=GOOGLE_DRIVE_MCP_URL,
        default_category="Google Drive",
    )


async def sync_notion_tools(
    db: AsyncSession,
    token: Optional[str] = None,
    endpoint_url: str = "https://mcp.notion.com/mcp",
) -> Dict[str, Any]:
    """Query live tools/list from Notion MCP Server and reconcile."""
    from app.mcp.client.notion_client import NotionMcpClient
    from app.services.notion_oauth_service import NotionOAuthService

    effective_token = token
    if not effective_token:
        oauth_svc = NotionOAuthService(db)
        effective_token = await oauth_svc.get_any_valid_token()

    if not effective_token:
        raise ValueError("Không thể đồng bộ Notion MCP: Chưa có OAuth access token hợp lệ.")

    client = NotionMcpClient(access_token=effective_token, endpoint_url=endpoint_url)
    try:
        live_tools = await client.list_tools()
        return await reconcile_mcp_tools(
            db=db,
            server_id="notion",
            remote_tools=live_tools,
            endpoint_url=endpoint_url,
            transport="streamable_http",
        )
    finally:
        await client.disconnect()


class McpToolSyncService:
    """Service wrapper for dependency injection and endpoint usage."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def reconcile_mcp_tools(
        self,
        server_id: str,
        remote_tools: List[Any],
        endpoint_url: str = "",
        default_category: Optional[str] = None,
        transport: str = "streamable_http",
    ) -> Dict[str, Any]:
        return await reconcile_mcp_tools(
            db=self.db,
            server_id=server_id,
            remote_tools=remote_tools,
            endpoint_url=endpoint_url,
            default_category=default_category,
            transport=transport,
        )

    async def sync_google_drive(self, token: Optional[str] = None) -> Dict[str, Any]:
        return await sync_google_drive_tools(self.db, token=token)

    async def sync_notion(
        self,
        token: Optional[str] = None,
        endpoint_url: str = "https://mcp.notion.com/mcp",
    ) -> Dict[str, Any]:
        return await sync_notion_tools(self.db, token=token, endpoint_url=endpoint_url)
