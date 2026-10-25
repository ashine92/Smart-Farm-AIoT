"""
API Routes for MCP Tool Management & Monitoring.
"""

from typing import Any, Dict, List, Optional
import time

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
    tools, total = await service.list_tools(
        page=page,
        page_size=page_size,
        search=search,
        enabled=enabled,
    )
    items = [McpToolResponse.model_validate(t) for t in tools]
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
