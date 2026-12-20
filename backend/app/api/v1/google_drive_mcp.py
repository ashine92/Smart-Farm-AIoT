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

    # Auto-discover and reconcile tools from official Google Drive MCP Server
    from app.services.mcp_tool_sync_service import reconcile_mcp_tools
    drive_client = GoogleDriveMcpClient(timeout=15.0)
    reconcile_stats: Dict[str, Any] = {}
    token = oauth_svc.decrypt_token(conn.encrypted_access_token)

    if token:
        try:
            live_tools = await drive_client.list_tools(token=token)
            reconcile_stats = await reconcile_mcp_tools(
                db=db,
                server_id="google_drive",
                remote_tools=live_tools,
                endpoint_url=conn.drive_endpoint_url,
                default_category="Google Drive",
            )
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
        data={"connection": info, "sync_stats": reconcile_stats, "tools_count": info.get("drive_tools_count", len(OFFICIAL_DRIVE_TOOLS))},
        message="Kết nối và đồng bộ danh mục Google Drive MCP thành công"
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

    if payload.tool_name != 'tools/list' or payload.arguments:
        raise HTTPException(status_code=422, detail='HEALTH_DISCOVERY_ONLY: Chỉ dùng tools/list với arguments rỗng.')
    drive_client = GoogleDriveMcpClient(timeout=15.0)
    t0 = time.monotonic()
    try:
        discovered = await drive_client.list_tools(token=token)
        try: await oauth_svc.update_drive_status(current_user.id,'CONNECTED')
        except Exception: logger.warning('Could not persist Drive discovery health')
        return ApiResponse(data={'status':'PASS', 'phase':'discovery', 'transport':'streamable_http',
            'endpoint':drive_client.endpoint_url, 'method':'POST', 'rpc_method':'tools/list',
            'latency_ms':round((time.monotonic()-t0)*1000,1), 'tools_count':len(discovered)},
            message='Đã initialize và tools/list; chưa kiểm chứng quyền tools/call.')
    except Exception as error:
        from app.mcp.client.health import classify_mcp_failure
        code, message = classify_mcp_failure(error)
        try: await oauth_svc.update_drive_status(current_user.id,'ERROR',message)
        except Exception: logger.warning('Could not persist Drive discovery failure')
        return ApiResponse(data={'status':'FAIL', 'phase':'discovery', 'error_code':code,
            'endpoint':drive_client.endpoint_url, 'method':'POST', 'rpc_method':'tools/list',
            'latency_ms':round((time.monotonic()-t0)*1000,1), 'error':message},
            message=message)
    finally:
        await drive_client.disconnect()


@router.post("/sync", summary="Synchronize and Auto-Update Google Drive MCP Tools")
async def sync_google_drive(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Query live tools/list from drivemcp.googleapis.com and reconcile with database."""
    from app.services.mcp_tool_sync_service import sync_google_drive_tools
    oauth_svc = GoogleOAuthService(db)
    token = await oauth_svc.get_valid_token(current_user.id, service="drive")
    if not token:
        # Fallback to any valid token across workspace
        token = await oauth_svc.get_any_valid_token(service="drive")

    if not token:
        raise HTTPException(
            status_code=400,
            detail="Chưa có kết nối Google Drive MCP hoặc token đã hết hạn. Vui lòng kết nối tài khoản Google Drive trước."
        )

    try:
        sync_result = await sync_google_drive_tools(db, token=token)
        return ApiResponse(
            data=sync_result,
            message="Đồng bộ động danh mục công cụ Google Drive MCP thành công."
        )
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except Exception as e:
        logger.error(f"Error syncing Google Drive MCP tools: {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi đồng bộ Google Drive MCP: {str(e)}")

