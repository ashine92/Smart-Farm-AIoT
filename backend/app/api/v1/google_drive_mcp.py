"""
Dedicated API Router for Official Hosted Google Drive MCP Client.
Handles:
1. Google Drive MCP OAuth 2.0 Web Server Flow
2. Streamable HTTP Discovery (tools/list)
3. Direct Tool Execution (tools/call) & Mutating Safety Challenges
4. Connection status and Developer Preview state tracking
"""

import logging
import time
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_current_user
from app.core.permissions import require_permission
from app.models.mcp_tool import McpTool
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.google_oauth_service import GoogleOAuthService
from app.mcp.client.google_drive_client import GoogleDriveMcpClient, OFFICIAL_DRIVE_TOOLS, seed_official_drive_tools

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/mcp/google-drive", tags=["Google Drive MCP Client"])


# ── Pydantic Request Schemas ──────────────────────────────────────────────

class GoogleDriveAuthorizeRequest(BaseModel):
    redirect_uri: str = Field(..., description="Redirect URI configured in Google Cloud Console")


class GoogleDriveCallbackRequest(BaseModel):
    code: str = Field(..., description="Authorization code from Google OAuth")
    state: str = Field(..., description="CSRF state token with gauth_ prefix")


class GoogleDriveToolCallRequest(BaseModel):
    tool_name: str = Field(..., description="Google Drive MCP tool name (e.g. search_files, read_file_content)")
    arguments: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Input parameters")
    confirmed: bool = Field(False, description="Explicit confirmation for mutating tools (create_file, copy_file)")


# ── OAuth & Connection Endpoints ──────────────────────────────────────────

@router.post("/authorize", summary="Initiate Google Drive MCP OAuth Flow")
async def authorize_google_drive(
    payload: GoogleDriveAuthorizeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Generate authorization URL with Google Drive scopes and Streamable HTTP support."""
    oauth_svc = GoogleOAuthService(db)
    try:
        res = await oauth_svc.create_authorization_url(
            user_id=current_user.id,
            redirect_uri=payload.redirect_uri,
            requested_scopes=[
                "https://www.googleapis.com/auth/drive.readonly",
                "https://www.googleapis.com/auth/drive.file",
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/userinfo.profile",
                "openid",
            ],
        )
        return ApiResponse(data=res, message="Khởi tạo phiên Google Drive MCP OAuth thành công")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/callback", summary="Handle Google Drive MCP OAuth Callback")
async def callback_google_drive(
    payload: GoogleDriveCallbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Exchange authorization code and discover official tools from drivemcp.googleapis.com."""
    oauth_svc = GoogleOAuthService(db)
    try:
        conn = await oauth_svc.handle_callback_and_exchange(
            code=payload.code,
            state=payload.state,
            user_id=current_user.id,
        )
    except ValueError as ve:
        # Idempotency guard: If this is a replay/duplicate callback (e.g. React StrictMode or fast refresh)
        # and the user already has connected Google Drive, return the active connection gracefully.
        safe_info = await oauth_svc.get_connection_info(current_user.id)
        if safe_info and safe_info.get("has_drive_access"):
            logger.info("Google Drive callback replayed for already connected session; returning active connection.")
            return ApiResponse(
                data={"connection": safe_info, "tools_count": safe_info.get("drive_tools_count", 8), "tools": []},
                message="Kết nối Google Drive MCP thành công"
            )
        raise HTTPException(status_code=400, detail=str(ve))

    # Seed official tools first to ensure tools are immediately available
    await seed_official_drive_tools(db)

    # Auto-discover tools from official Google Drive MCP Server
    drive_client = GoogleDriveMcpClient(timeout=15.0)
    discovered_tools = []
    token = oauth_svc.decrypt_token(conn.encrypted_access_token)

    if token:
        try:
            live_tools = await drive_client.list_tools(token=token)
            stmt = select(McpTool).where(McpTool.server_id == "google_drive")
            existing_tools_res = await db.execute(stmt)
            existing_map = {t.remote_tool_name: t for t in existing_tools_res.scalars().all()}

            for t in live_tools:
                internal_name = f"gdrive-{t.name.replace('_', '-')}"
                is_mutating = t.name in ("create_file", "copy_file", "update_file")
                schema_dict = t.inputSchema.model_dump() if hasattr(t.inputSchema, "model_dump") else getattr(t, "inputSchema", {})

                if t.name in existing_map:
                    db_tool = existing_map[t.name]
                    db_tool.description = t.description or OFFICIAL_DRIVE_TOOLS.get(t.name, {}).get("description", "Công cụ Google Drive MCP")
                    db_tool.input_schema = schema_dict
                    db_tool.transport = "streamable_http"
                    db_tool.endpoint = conn.drive_endpoint_url
                    db.add(db_tool)
                else:
                    db_tool = McpTool(
                        name=internal_name,
                        remote_tool_name=t.name,
                        display_name=f"Google Drive: {t.name}",
                        description=t.description or OFFICIAL_DRIVE_TOOLS.get(t.name, {}).get("description", "Công cụ Google Drive MCP"),
                        input_schema=schema_dict,
                        enabled=True,
                        server_id="google_drive",
                        source_type="EXTERNAL",
                        transport="streamable_http",
                        endpoint=conn.drive_endpoint_url,
                        category="Google Drive",
                        metadata_config={"is_mutating": is_mutating},
                    )
                    db.add(db_tool)
                discovered_tools.append({"name": t.name, "description": t.description, "mutating": is_mutating})

            await db.commit()
            await oauth_svc.update_drive_status(current_user.id, "CONNECTED")
        except PermissionError as pe:
            await oauth_svc.update_drive_status(current_user.id, "BLOCKED_PREVIEW", str(pe))
            logger.warning(f"Google Drive MCP Developer Preview blocked: {pe}")
        except Exception as ex:
            await oauth_svc.update_drive_status(current_user.id, "ERROR", str(ex))
            logger.warning(f"Error discovering Drive MCP tools: {ex}")
        finally:
            await drive_client.disconnect()

    info = await oauth_svc.get_connection_info(current_user.id)
    return ApiResponse(
        data={"connection": info, "tools_count": info.get("drive_tools_count", len(OFFICIAL_DRIVE_TOOLS)), "tools": discovered_tools},
        message="Kết nối Google Drive MCP thành công"
    )


@router.get("/status", summary="Get Google Drive MCP Status")
async def get_google_drive_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Get active connection status for Google Drive MCP Server."""
    oauth_svc = GoogleOAuthService(db)
    info = await oauth_svc.get_connection_info(current_user.id)
    if not info or not info.get("has_drive_access"):
        return ApiResponse(
            data={
                "connected": False,
                "drive_status": "DISCONNECTED",
                "transport": "streamable_http",
                "endpoint": "https://drivemcp.googleapis.com/mcp/v1",
            },
            message="Chưa kết nối Google Drive MCP"
        )
    if info.get("drive_tools_count", 0) == 0:
        await seed_official_drive_tools(db)
        info = await oauth_svc.get_connection_info(current_user.id)
    return ApiResponse(data=info, message="Trạng thái kết nối Google Drive MCP")


@router.post("/disconnect", summary="Disconnect Google Drive MCP")
async def disconnect_google_drive(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, bool]]:
    """Revoke tokens and disconnect Google Drive MCP."""
    oauth_svc = GoogleOAuthService(db)
    success = await oauth_svc.disconnect(current_user.id)
    return ApiResponse(data={"disconnected": success}, message="Đã ngắt kết nối Google Drive MCP")


# ── Tool Exploration & Execution Endpoints ────────────────────────────────

@router.get("/tools", summary="List Google Drive MCP Tools")
async def list_google_drive_tools(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[List[Dict[str, Any]]]:
    """Retrieve all Google Drive MCP tools with schemas."""
    stmt = select(McpTool).where(McpTool.server_id == "google_drive")
    res = await db.execute(stmt)
    tools = res.scalars().all()

    if not tools:
        tools = await seed_official_drive_tools(db)

    tools_data = [
        {
            "name": t.name,
            "remote_tool_name": t.remote_tool_name,
            "display_name": t.display_name,
            "description": t.description,
            "input_schema": t.input_schema,
            "transport": t.transport,
            "endpoint": t.endpoint,
            "enabled": t.enabled,
            "is_mutating": (t.metadata_config or {}).get("is_mutating", False),
        }
        for t in tools
    ]
    return ApiResponse(data=tools_data, message=f"Danh sách {len(tools_data)} công cụ Google Drive MCP")


@router.post("/test", summary="Test Google Drive MCP Connection")
async def test_google_drive_connection(
    payload: GoogleDriveToolCallRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Execute live read-only tool test against drivemcp.googleapis.com."""
    oauth_svc = GoogleOAuthService(db)
    token = await oauth_svc.get_valid_access_token(current_user.id, service="drive")
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Tài khoản chưa được kết nối Google Drive MCP hoặc token đã hết hạn."
        )

    drive_client = GoogleDriveMcpClient(timeout=15.0)
    t0 = time.time()
    try:
        res = await drive_client.call_tool(payload.tool_name, payload.arguments or {}, token=token)
        latency_ms = round((time.time() - t0) * 1000, 1)

        # Convert CallToolResult to serializable dict
        res_dump = res.model_dump() if hasattr(res, "model_dump") else getattr(res, "__dict__", str(res))

        # Check if MCP tool returned an error (e.g. caller does not have permission)
        is_error = getattr(res, "isError", False)
        error_text = ""
        if is_error and hasattr(res, "content") and res.content:
            text_parts = [getattr(c, "text", "") for c in res.content if hasattr(c, "text")]
            error_text = " ".join(text_parts).strip()

        if is_error:
            if "permission" in error_text.lower() or "developer preview" in error_text.lower() or "403" in error_text:
                try:
                    await oauth_svc.update_drive_status(current_user.id, "BLOCKED_PREVIEW", error_text)
                except Exception as dbe:
                    logger.debug(f"Could not update drive status: {dbe}")
                return ApiResponse(
                    data={
                        "status": "BLOCKED_PREVIEW",
                        "latency_ms": latency_ms,
                        "error": error_text or "The caller does not have permission (Developer Preview required)",
                        "preview_status_message": "Dự án Google Cloud cần được cấp quyền Developer Preview Early Access.",
                        "preview_url": "https://developers.google.com/workspace/preview",
                        "result": res_dump,
                        "tool": payload.tool_name,
                    },
                    message="Google Drive MCP Server yêu cầu quyền Developer Preview (HTTP 403)"
                )
            else:
                try:
                    await oauth_svc.update_drive_status(current_user.id, "ERROR", error_text)
                except Exception as dbe:
                    logger.debug(f"Could not update drive status: {dbe}")
                return ApiResponse(
                    data={
                        "status": "FAIL",
                        "latency_ms": latency_ms,
                        "error": error_text or "Lỗi thực thi công cụ Google Drive",
                        "result": res_dump,
                        "tool": payload.tool_name,
                    },
                    message=f"Kiểm thử Google Drive MCP thất bại: {error_text}"
                )

        try:
            await oauth_svc.update_drive_status(current_user.id, "CONNECTED")
        except Exception as dbe:
            logger.debug(f"Could not update drive status: {dbe}")

        return ApiResponse(
            data={"status": "PASS", "latency_ms": latency_ms, "result": res_dump, "tool": payload.tool_name},
            message="Kiểm thử Google Drive MCP thành công"
        )
    except PermissionError as pe:
        latency_ms = round((time.time() - t0) * 1000, 1)
        try:
            await oauth_svc.update_drive_status(current_user.id, "BLOCKED_PREVIEW", str(pe))
        except Exception as dbe:
            logger.debug(f"Could not update drive status: {dbe}")
        return ApiResponse(
            data={
                "status": "BLOCKED_PREVIEW",
                "latency_ms": latency_ms,
                "error": str(pe),
                "preview_status_message": "Dự án Google Cloud cần được cấp quyền Developer Preview Early Access.",
                "preview_url": "https://developers.google.com/workspace/preview",
            },
            message="Google Drive MCP Server yêu cầu quyền Developer Preview (HTTP 403)"
        )
    except Exception as e:
        latency_ms = round((time.time() - t0) * 1000, 1)
        err_msg = str(e)
        target_status = "BLOCKED_PREVIEW" if ("preview" in err_msg.lower() or "403" in err_msg) else "ERROR"
        try:
            await oauth_svc.update_drive_status(current_user.id, target_status, err_msg)
        except Exception as dbe:
            logger.debug(f"Could not update drive status: {dbe}")
        return ApiResponse(
            data={"status": target_status, "latency_ms": latency_ms, "error": err_msg},
            message=f"Kiểm thử Google Drive MCP thất bại: {err_msg}"
        )
    finally:
        await drive_client.disconnect()
