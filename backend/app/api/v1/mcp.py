"""
API Routes for MCP Tool Management & Monitoring.
"""

from typing import Any, Dict, List, Optional
import logging
import time

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedResponse
from app.schemas.mcp_tool import (
    McpToolCreate,
    McpToolUpdate,
    McpToolResponse,
    ToolExecutionResponse,
)
from app.services.mcp_tool_service import McpToolService
from app.schemas.mcp_server import McpServerCreate, McpServerUpdate, McpServerResponse
from app.services.mcp_server_service import McpServerService
from app.mcp.core.client_manager import mcp_client_manager

router = APIRouter(prefix="/mcp", tags=["MCP Administration"])

# --- Servers API ---

@router.get(
    "/servers",
    response_model=PaginatedResponse[McpServerResponse],
    summary="List MCP Servers",
)
async def list_mcp_servers(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> PaginatedResponse[McpServerResponse]:
    """List all registered MCP servers (Admin only)."""
    service = McpServerService(db)
    servers, total = await service.list_servers(page=page, page_size=page_size)
    items = [McpServerResponse.model_validate(s) for s in servers]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/servers",
    response_model=ApiResponse[McpServerResponse],
    status_code=201,
    summary="Register new Server",
)
async def create_mcp_server(
    server_data: McpServerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[McpServerResponse]:
    """Register a new MCP server."""
    service = McpServerService(db)
    server = await service.create_server(server_data)
    return ApiResponse(data=McpServerResponse.model_validate(server), message="Server registered successfully")


@router.patch(
    "/servers/{server_id}",
    response_model=ApiResponse[McpServerResponse],
    summary="Update Server configuration",
)
async def update_mcp_server(
    server_id: str,
    server_data: McpServerUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[McpServerResponse]:
    """Update an existing server."""
    service = McpServerService(db)
    server = await service.update_server(server_id, server_data)
    return ApiResponse(data=McpServerResponse.model_validate(server), message="Server updated successfully")


@router.post(
    "/servers/{server_id}/discover",
    response_model=ApiResponse[list],
    summary="Discover Tools from Server",
)
async def discover_server_tools(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[list]:
    """Connect to external MCP server and discover tools."""
    tools = await mcp_client_manager.discover_tools(server_id)
    return ApiResponse(data=[{"name": t.name, "description": t.description} for t in tools], message="Tools discovered successfully")


# --- Tools API ---

@router.get(
    "/tools",
    response_model=PaginatedResponse[McpToolResponse],
    summary="List MCP Tools",
)
async def list_mcp_tools(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by name or description"),
    enabled: Optional[bool] = Query(None, description="Filter by active status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> PaginatedResponse[McpToolResponse]:
    """List all registered MCP tools (Admin only)."""
    service = McpToolService(db)
    if page == 1:
        await service.sync_registered_tools()
    tools, total = await service.list_tools(
        page=page,
        page_size=page_size,
        search=search,
        enabled=enabled,
    )
    from app.mcp.core.context import ToolExecutionContext
    from app.mcp.core.tool_registry import tool_registry
    from app.core.permissions import ROLE_PERMISSIONS
    context = ToolExecutionContext(
        user_id=current_user.id, user_role=current_user.role,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=current_user.farm_id,
        allowed_farm_ids={current_user.farm_id} if current_user.farm_id else set(),
    )
    snapshot = await tool_registry.get_catalog_snapshot(context=context)
    usable_names = {tool.name for tool in snapshot.get_usable_tools()}
    items = []
    for tool in tools:
        item = McpToolResponse.model_validate(tool)
        entry = snapshot.resolve(tool.name)
        item.agent_available = bool(entry and entry.canonical_name in usable_names)
        item.availability_status = entry.state.value if entry else "NOT_IN_ACTIVE_CATALOG"
        item.availability_reason = (entry.reason if entry else "Chưa đăng ký trong hệ thống đang chạy.")
        if entry and not item.agent_available and not item.availability_reason:
            item.availability_reason = "Công cụ điều phối nội bộ."
        items.append(item)
    return PaginatedResponse.create(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/tools/{tool_id}",
    response_model=ApiResponse[McpToolResponse],
    summary="Get Tool details",
)
async def get_mcp_tool(
    tool_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[McpToolResponse]:
    """Get a single tool configuration."""
    service = McpToolService(db)
    tool = await service.get_tool(tool_id)
    return ApiResponse(data=McpToolResponse.model_validate(tool))


@router.post(
    "/tools",
    response_model=ApiResponse[McpToolResponse],
    status_code=201,
    summary="Register new Tool",
)
async def create_mcp_tool(
    tool_data: McpToolCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[McpToolResponse]:
    """Register a new MCP tool manually."""
    service = McpToolService(db)
    tool = await service.create_tool(tool_data)
    return ApiResponse(
        data=McpToolResponse.model_validate(tool),
        message="Tool registered successfully",
    )


@router.patch(
    "/tools/{tool_id}",
    response_model=ApiResponse[McpToolResponse],
    summary="Update Tool configuration",
)
async def update_mcp_tool(
    tool_id: str,
    tool_data: McpToolUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[McpToolResponse]:
    """Update an existing tool (including enable/disable)."""
    service = McpToolService(db)
    tool = await service.update_tool(tool_id, tool_data)
    return ApiResponse(
        data=McpToolResponse.model_validate(tool),
        message="Tool updated successfully",
    )


@router.get(
    "/executions",
    response_model=PaginatedResponse[ToolExecutionResponse],
    summary="List Tool Executions",
)
async def list_tool_executions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    tool_name: Optional[str] = Query(None, description="Filter by tool name"),
    status: Optional[str] = Query(None, description="Filter by status (SUCCESS, FAILED, etc)"),
    user_id: Optional[str] = Query(None, description="Filter by user"),
    farm_id: Optional[str] = Query(None, description="Filter by farm"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.audit")),
) -> PaginatedResponse[ToolExecutionResponse]:
    """View tool execution logs (Audit)."""
    service = McpToolService(db)
    executions, total = await service.list_executions(
        page=page,
        page_size=page_size,
        tool_name=tool_name,
        status=status,
        user_id=user_id,
        farm_id=farm_id,
    )
    items = [ToolExecutionResponse.model_validate(e) for e in executions]
    return PaginatedResponse.create(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/executions/{execution_id}",
    response_model=ApiResponse[ToolExecutionResponse],
    summary="Get Tool Execution Details",
)
async def get_tool_execution(
    execution_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.audit")),
) -> ApiResponse[ToolExecutionResponse]:
    """Get details of a specific tool execution."""
    service = McpToolService(db)
    exec = await service.get_execution(execution_id)
    return ApiResponse(data=ToolExecutionResponse.model_validate(exec))


# --- Tool Execution Console Endpoint ---

class ToolExecuteRequest(BaseModel):
    arguments: Dict[str, Any] = Field(default_factory=dict)
    farm_id: Optional[str] = None


class ToolExecuteResult(BaseModel):
    tool_name: str
    status: str
    is_error: bool
    content: List[Dict[str, Any]]
    duration_ms: float
    message: Optional[str] = None


@router.post(
    "/tools/{tool_name}/execute",
    response_model=ApiResponse[ToolExecuteResult],
    summary="Execute tool via MCP Console",
)
async def execute_tool_from_console(
    tool_name: str,
    payload: ToolExecuteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[ToolExecuteResult]:
    """
    Execute tool from MCP Management Console.
    Requires 'mcp.manage' permission.
    Sets ToolExecutionContext and enforces safety checks.
    """
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    from app.core.permissions import ROLE_PERMISSIONS
    from app.mcp.core.tool_registry import tool_registry
    import uuid as uuid_mod

    tool_def = tool_registry.get_tool(tool_name)
    if not tool_def:
        raise HTTPException(status_code=404, detail=f"Công cụ '{tool_name}' không tồn tại trong registry.")

    active_farm = None
    if payload.farm_id:
        try:
            active_farm = uuid_mod.UUID(payload.farm_id)
        except ValueError:
            pass
    elif current_user.farm_id:
        active_farm = current_user.farm_id

    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=current_user.role,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=active_farm,
        allowed_farm_ids={active_farm} if active_farm else None,
        conversation_id="mcp-console-execution",
    )
    token = current_tool_context.set(ctx)

    start_time = time.time()
    try:
        result = await tool_registry.execute(tool_name, payload.arguments, timeout=20.0)
        duration_ms = round((time.time() - start_time) * 1000, 2)
        resp = ToolExecuteResult(
            tool_name=tool_name,
            status="SUCCESS" if not result.isError else "FAILED",
            is_error=result.isError,
            content=result.content,
            duration_ms=duration_ms,
            message="Thực thi hoàn tất." if not result.isError else "Thực thi thất bại.",
        )
        return ApiResponse(data=resp, message="Tool executed successfully")
    finally:
        current_tool_context.reset(token)


# --- Notion MCP Client & OAuth Endpoints ---

class NotionAuthorizeRequest(BaseModel):
    redirect_uri: str = Field(..., description="Callback URL after user authorizes in Notion")
    mcp_server_url: Optional[str] = Field("https://mcp.notion.com/mcp", description="Notion MCP Server URL")


class NotionCallbackRequest(BaseModel):
    code: str = Field(..., description="Authorization code from Notion")
    state: str = Field(..., description="CSRF state parameter")


class NotionConnectTokenRequest(BaseModel):
    token: str = Field(..., description="Notion Integration Secret (ntn_... or secret_...)")
    workspace_name: Optional[str] = Field(None, description="Optional workspace name")


class NotionTestRequest(BaseModel):
    tool_name: Optional[str] = Field("notion-get-self", description="Tool to test")
    arguments: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Test tool arguments")


@router.get(
    "/notion/status",
    summary="Get Notion MCP Connection Status",
)
async def get_notion_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Retrieve connection status, workspace metadata, and active transport for current user."""
    from app.services.notion_oauth_service import NotionOAuthService
    oauth_svc = NotionOAuthService(db)
    info = await oauth_svc.get_connection_info(current_user.id)
    if not info:
        return ApiResponse(
            data={"connected": False, "connection_status": "DISCONNECTED", "provider": "notion"},
            message="Chưa kết nối tài khoản Notion"
        )
    return ApiResponse(data=info, message="Trạng thái kết nối Notion")


@router.post(
    "/notion/authorize",
    summary="Initiate Notion OAuth PKCE Flow",
)
async def authorize_notion(
    payload: NotionAuthorizeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Discover metadata, generate PKCE code verifier/challenge, and return authorization URL."""
    from app.services.notion_oauth_service import NotionOAuthService
    oauth_svc = NotionOAuthService(db)
    try:
        result = await oauth_svc.create_authorization_url(
            user_id=current_user.id,
            redirect_uri=payload.redirect_uri,
            mcp_server_url=payload.mcp_server_url or "https://mcp.notion.com/mcp",
        )
        return ApiResponse(data=result, message="Khởi tạo phiên OAuth PKCE thành công")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi khởi tạo OAuth: {str(e)}")


@router.post(
    "/notion/callback",
    summary="Handle Notion OAuth Callback & Sync Tools",
)
async def callback_notion(
    payload: NotionCallbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Exchange code for tokens, encrypt credentials, and discover tools from Notion MCP server."""
    from app.services.notion_oauth_service import NotionOAuthService
    from app.mcp.client.notion_client import NotionMcpClient
    from app.models.mcp_tool import McpTool
    from sqlalchemy import select

    oauth_svc = NotionOAuthService(db)
    try:
        conn = await oauth_svc.handle_callback_and_exchange(
            code=payload.code,
            state=payload.state,
            user_id=current_user.id,
        )
    except ValueError as ve:
        # Idempotency guard: If this is a replay/duplicate callback (e.g. React StrictMode or page reload)
        # and the user already successfully connected Notion, return the active connection gracefully.
        safe_info = await oauth_svc.get_connection_info(current_user.id)
        if safe_info and safe_info.get("connected"):
            logger.info("Notion callback replayed for already connected session; returning active connection.")
            return ApiResponse(
                data={"connection": safe_info, "tools_count": 0, "tools": []},
                message="Tài khoản Notion Workspace đã được kết nối thành công"
            )
        logger.warning(f"Notion OAuth validation error: {ve}")
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Notion OAuth exchange error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Lỗi trao đổi mã OAuth với Notion: {str(e)}")

    # Automatically discover and reconcile tools upon successful OAuth connection
    from app.services.mcp_tool_sync_service import reconcile_mcp_tools
    token = oauth_svc.decrypt_token(conn.encrypted_access_token)
    notion_client = NotionMcpClient(access_token=token, endpoint_url=conn.endpoint_url)
    
    reconcile_stats: Dict[str, Any] = {}
    try:
        tools = await notion_client.list_tools()
        reconcile_stats = await reconcile_mcp_tools(
            db=db,
            server_id="notion",
            remote_tools=tools,
            endpoint_url=conn.endpoint_url,
        )
    except Exception as e:
        logger.warning(f"Could not discover Notion tools immediately: {e}")
    finally:
        await notion_client.disconnect()

    safe_info = await oauth_svc.get_connection_info(current_user.id)
    return ApiResponse(
        data={"connection": safe_info, "sync_stats": reconcile_stats, "tools_count": reconcile_stats.get("total_remote", 0)},
        message="Kết nối và đồng bộ danh mục Notion MCP Server thành công"
    )


@router.post(
    "/notion/connect-token",
    summary="Connect Notion directly using Integration Token",
)
async def connect_notion_token(
    payload: NotionConnectTokenRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Connect Notion via Integration Secret (ntn_... or secret_...) and discover tools."""
    from app.services.notion_oauth_service import NotionOAuthService
    from app.mcp.client.notion_client import NotionMcpClient
    from app.models.mcp_tool import McpTool
    from sqlalchemy import select

    oauth_svc = NotionOAuthService(db)
    try:
        conn = await oauth_svc.connect_with_token(
            token=payload.token,
            user_id=current_user.id,
            workspace_name=payload.workspace_name,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Connect token error: {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi kết nối token: {str(e)}")

    token = oauth_svc.decrypt_token(conn.encrypted_access_token)
    notion_client = NotionMcpClient(access_token=token, endpoint_url=conn.endpoint_url)

    discovered_tools = []
    sync_summary = {}
    try:
        tools = await notion_client.list_tools()
        from app.services.mcp_tool_sync_service import McpToolSyncService
        sync_svc = McpToolSyncService(db)
        sync_summary = await sync_svc.reconcile_mcp_tools(
            server_id="notion",
            remote_tools=tools,
            endpoint=conn.endpoint_url,
            transport="streamable_http",
        )
        discovered_tools = [{"name": t.name, "description": t.description} for t in tools]
    except Exception as e:
        logger.warning(f"Could not discover Notion tools immediately: {e}")
    finally:
        await notion_client.disconnect()

    safe_info = await oauth_svc.get_connection_info(current_user.id)
    return ApiResponse(
        data={"connection": safe_info, "sync_summary": sync_summary, "tools_count": len(discovered_tools), "tools": discovered_tools},
        message="Kết nối Notion Workspace thành công qua Token và đã đồng bộ tools"
    )



@router.post(
    "/notion/disconnect",
    summary="Disconnect Notion MCP Connection",
)
async def disconnect_notion(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, bool]]:
    """Revoke and delete user Notion connection credentials."""
    from app.services.notion_oauth_service import NotionOAuthService
    oauth_svc = NotionOAuthService(db)
    success = await oauth_svc.disconnect(current_user.id)
    return ApiResponse(data={"disconnected": success}, message="Đã ngắt kết nối Notion Workspace")


@router.post(
    "/notion/test",
    summary="Test Live Notion MCP Connection & Tools",
)
async def test_notion_connection(
    payload: NotionTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Execute live test call to Notion MCP Server via Streamable HTTP."""
    from app.services.notion_oauth_service import NotionOAuthService
    from app.mcp.client.notion_client import NotionMcpClient

    oauth_svc = NotionOAuthService(db)
    token = await oauth_svc.get_valid_access_token(current_user.id)
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Tài khoản chưa kết nối Notion hoặc token đã hết hạn. Vui lòng kết nối qua OAuth trước."
        )

    # Safe test execution check: disallow unconfirmed mutation tests
    tool_to_call = payload.tool_name or "notion-get-self"
    if tool_to_call in ("notion-create-pages", "notion-update-page", "notion-create-comment"):
        raise HTTPException(
            status_code=400,
            detail=f"Công cụ '{tool_to_call}' có tác động ghi dữ liệu. Không cho phép chạy thử tùy tiện qua test connection."
        )

    notion_client = NotionMcpClient(access_token=token)
    start_time = time.time()
    try:
        await notion_client.connect()
        call_res = await notion_client.call_tool(tool_to_call, payload.arguments or {})
        duration_ms = round((time.time() - start_time) * 1000, 2)
        
        contents = []
        for c in call_res.content:
            if getattr(c, "type", "") == "text":
                contents.append(c.text)
                
        # Record health check in DB
        await oauth_svc.update_connection_health(
            user_id=current_user.id,
            status="CONNECTED" if not call_res.isError else "ERROR",
            error=None if not call_res.isError else "Tool execution returned error",
        )
        updated_info = await oauth_svc.get_connection_info(current_user.id)

        return ApiResponse(
            data={
                "status": "PASS" if not call_res.isError else "FAIL",
                "transport": notion_client.active_transport,
                "endpoint": notion_client.endpoint_url,
                "tool_called": tool_to_call,
                "latency_ms": duration_ms,
                "result": "\n".join(contents),
                "is_error": call_res.isError,
                "connection": updated_info,
            },
            message=f"Kiểm thử kết nối Notion MCP thành công qua {notion_client.active_transport}"
        )
    except Exception as e:
        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.error(f"Notion test execution failed: {e}")
        await oauth_svc.update_connection_health(
            user_id=current_user.id,
            status="ERROR",
            error=str(e),
        )
        updated_info = await oauth_svc.get_connection_info(current_user.id)
        return ApiResponse(
            data={
                "status": "FAIL",
                "tool_called": tool_to_call,
                "latency_ms": duration_ms,
                "error": str(e),
                "connection": updated_info,
            },
            message=f"Kiểm thử kết nối Notion thất bại: {str(e)}"
        )
    finally:
        await notion_client.disconnect()


@router.get(
    "/notion/tools",
    summary="List Real Tools Discovered from Notion MCP Server",
)
async def list_notion_tools(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[List[Dict[str, Any]]]:
    """Discover real-time tools published by Notion MCP Server."""
    from app.services.notion_oauth_service import NotionOAuthService
    from app.mcp.client.notion_client import NotionMcpClient

    oauth_svc = NotionOAuthService(db)
    token = await oauth_svc.get_valid_access_token(current_user.id)
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Chưa kết nối tài khoản Notion. Vui lòng kết nối để khám phá công cụ."
        )

    notion_client = NotionMcpClient(access_token=token)
    try:
        tools = await notion_client.list_tools()
        result = []
        for t in tools:
            schema_dict = t.inputSchema.model_dump() if hasattr(t.inputSchema, "model_dump") else (t.inputSchema if isinstance(t.inputSchema, dict) else {})
            is_mutating = t.name in ("notion-create-pages", "notion-update-page", "notion-create-comment")
            result.append({
                "name": t.name,
                "description": t.description,
                "input_schema": schema_dict,
                "is_mutating": is_mutating,
                "availability": "AVAILABLE",
            })
        return ApiResponse(data=result, message=f"Đã phát hiện {len(result)} công cụ Notion thực tế")
    except Exception as e:
        logger.error(f"Failed to fetch Notion tools: {e}")
        raise HTTPException(status_code=502, detail=f"Không thể lấy danh sách tools từ Notion MCP: {str(e)}")
    finally:
        await notion_client.disconnect()


@router.post(
    "/notion/sync",
    summary="Synchronize and Auto-Update Notion MCP Tools",
)
async def sync_notion(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Query live tools/list from Notion MCP Server and reconcile with database."""
    from app.services.mcp_tool_sync_service import sync_notion_tools
    from app.services.notion_oauth_service import NotionOAuthService

    oauth_svc = NotionOAuthService(db)
    token = await oauth_svc.get_valid_access_token(current_user.id)
    endpoint = None
    if not token:
        # Fallback to any valid connection across workspace
        conn = await oauth_svc.get_any_valid_connection()
        if conn:
            token = oauth_svc.decrypt_token(conn.encrypted_access_token)
            endpoint = conn.endpoint_url

    if not token:
        raise HTTPException(
            status_code=400,
            detail="Chưa có kết nối Notion Workspace hoặc token đã hết hạn. Vui lòng kết nối Notion trước."
        )

    try:
        sync_result = await sync_notion_tools(db, token=token, endpoint_url=endpoint)
        return ApiResponse(
            data=sync_result,
            message="Đồng bộ động danh mục công cụ Notion MCP thành công."
        )
    except Exception as e:
        logger.error(f"Error syncing Notion MCP tools: {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi đồng bộ Notion MCP: {str(e)}")


@router.post(
    "/tools/sync-external",
    summary="Synchronize All External MCP Providers (Notion & Google Drive)",
)
async def sync_all_external_tools(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Reconcile all external MCP providers against live upstream servers."""
    from app.services.mcp_tool_sync_service import sync_notion_tools, sync_google_drive_tools
    from app.services.notion_oauth_service import NotionOAuthService
    from app.services.google_oauth_service import GoogleOAuthService

    results = {}
    errors = {}

    # 1. Notion sync
    try:
        notion_oauth = NotionOAuthService(db)
        notion_token = await notion_oauth.get_valid_access_token(current_user.id)
        endpoint = None
        if not notion_token:
            conn = await notion_oauth.get_any_valid_connection()
            if conn:
                notion_token = notion_oauth.decrypt_token(conn.encrypted_access_token)
                endpoint = conn.endpoint_url

        if notion_token:
            results["notion"] = await sync_notion_tools(db, token=notion_token, endpoint_url=endpoint)
        else:
            results["notion"] = {"status": "SKIPPED", "reason": "No active Notion connection found"}
    except Exception as e:
        logger.error(f"External sync failed for Notion: {e}")
        errors["notion"] = str(e)

    # 2. Google Drive sync
    try:
        google_oauth = GoogleOAuthService(db)
        g_token = await google_oauth.get_valid_token(current_user.id, service="drive")
        if not g_token:
            g_token = await google_oauth.get_any_valid_token(service="drive")

        if g_token:
            results["google_drive"] = await sync_google_drive_tools(db, token=g_token)
        else:
            results["google_drive"] = {"status": "SKIPPED", "reason": "No active Google Drive connection found"}
    except Exception as e:
        logger.error(f"External sync failed for Google Drive: {e}")
        errors["google_drive"] = str(e)

    return ApiResponse(
        data={"results": results, "errors": errors},
        message="Hoàn tất chu kỳ kiểm tra và đồng bộ công cụ MCP External."
    )
