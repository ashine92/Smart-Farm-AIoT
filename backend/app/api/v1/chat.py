"""
Chat API routes for AI conversations.
"""

import logging
from typing import List, Optional
from uuid import UUID
import json
import uuid as uuid_mod

from fastapi import APIRouter, Depends, Request, HTTPException
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.chat import (
    ChatMessageRequest,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionDetailResponse,
)
from app.repositories.chat_history_repository import ChatHistoryRepository
from app.agents.farm_agent import FarmAgent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat"])
agent = FarmAgent()


# ---------- Streaming Chat ----------
@router.post("/stream")
async def send_message_stream(
    req: Request,
    request: ChatMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
):
    """Send a message to the AI farm assistant and stream the response."""
    # Resolve active farm context
    active_farm_id = str(request.farm_id) if request.farm_id else (str(current_user.farm_id) if current_user.farm_id else None)
    
    # Enforce scope before proceeding
    if active_farm_id:
        await require_farm_access(active_farm_id, current_user, db)

    # Build ToolExecutionContext
    from app.mcp.core.context import ToolExecutionContext
    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.enums import UserRole
    import uuid as uuid_mod
    
    allowed_farms = set()
    from app.models.farm import Farm
    from sqlalchemy import select
    if current_user.role == UserRole.ADMIN:
        result = await db.execute(select(Farm.id))
        allowed_farms = set(result.scalars().all())
    elif current_user.role == UserRole.FARM_MANAGER:
        from app.repositories.farm_assignment_repository import FarmAssignmentRepository
        repo = FarmAssignmentRepository(db)
        allowed_farms = set(await repo.get_assigned_farm_ids(current_user.id))
    elif current_user.role == UserRole.FARMER and current_user.farm_id:
        allowed_farms.add(current_user.farm_id)

    if not allowed_farms:
        result = await db.execute(select(Farm.id))
        allowed_farms = set(result.scalars().all())

    if not active_farm_id or active_farm_id == "00000000-0000-0000-0000-000000000000":
        preferred_farm = uuid_mod.UUID("11497658-c7a1-43a8-a1f2-a973af70537a")
        if preferred_farm in allowed_farms:
            active_farm_id = str(preferred_farm)
        elif allowed_farms:
            active_farm_id = str(next(iter(allowed_farms)))
        
    session_id_str = str(request.session_id) if request.session_id else str(uuid_mod.uuid4())
        
    tool_context = ToolExecutionContext(
        user_id=current_user.id,
        user_role=current_user.role,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=uuid_mod.UUID(active_farm_id) if active_farm_id and active_farm_id != "00000000-0000-0000-0000-000000000000" else None,
        allowed_farm_ids=allowed_farms if allowed_farms else None,
        conversation_id=session_id_str,
    )

    from app.citations.manager import unpack_stream_chunk

    async def event_generator():
        try:
            async for chunk in agent.chat(
                user_message=request.content or request.message or "",
                session_id=session_id_str,
                user_id=str(current_user.id),
                farm_id=active_farm_id or "00000000-0000-0000-0000-000000000000",
                tool_context=tool_context,
                selected_doc_ids=request.selected_doc_ids,
                selected_tools=request.selected_tools,
                image_data=request.image_data,
            ):
                if await req.is_disconnected():
                    # Handle graceful disconnect
                    agent.request_stop(str(request.session_id))
                    break
                sse_payload = unpack_stream_chunk(chunk)
                if not sse_payload:
                    continue
                yield {
                    "event": "message",
                    "data": json.dumps(sse_payload, ensure_ascii=False)
                }
            yield {
                "event": "message",
                "data": "[DONE]"
            }
        except Exception as e:
            logger.error(f"Chat stream error: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": json.dumps({'error': str(e)})
            }

    return EventSourceResponse(event_generator())


# ---------- Stop Generation ----------
class StopRequest(BaseModel):
    session_id: str


@router.post("/stop")
async def stop_generation(
    request: StopRequest,
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> dict:
    """Stop the AI from generating further response for a session."""
    agent.request_stop(request.session_id)
    return {"status": "stopped", "session_id": request.session_id}


# ---------- Session CRUD ----------
@router.post("/sessions", response_model=ApiResponse[ChatSessionResponse])
async def create_session(
    body: Optional[ChatSessionCreate] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> ApiResponse[ChatSessionResponse]:
    """Create a new chat session (persisted in DB)."""
    from app.models.chat_history import ChatSession

    title = body.title if body and body.title else "New Conversation"
    new_session = ChatSession(
        user_id=current_user.id,
        title=title,
    )
    db.add(new_session)
    await db.commit()
    await db.refresh(new_session)

    return ApiResponse(data=ChatSessionResponse(
        id=new_session.id,
        user_id=new_session.user_id,
        title=new_session.title,
        is_active=new_session.is_active,
        created_at=new_session.created_at,
        updated_at=new_session.updated_at,
    ))


@router.get("/sessions", response_model=ApiResponse[List[ChatSessionResponse]])
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> ApiResponse[List[ChatSessionResponse]]:
    """List user's chat sessions."""
    repo = ChatHistoryRepository(db)
    sessions = await repo.get_user_sessions(current_user.id)
    return ApiResponse(data=[ChatSessionResponse(**s) for s in sessions])


@router.get("/sessions/{session_id}", response_model=ApiResponse[ChatSessionDetailResponse])
async def get_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> ApiResponse[ChatSessionDetailResponse]:
    """Get a specific chat session with messages."""
    repo = ChatHistoryRepository(db)
    session = await repo.session_repo.get_by_id(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = await repo.get_session_history(str(session_id))

    return ApiResponse(data=ChatSessionDetailResponse(
        id=session.id,
        user_id=session.user_id,
        title=session.title,
        is_active=session.is_active,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=messages,
    ))


class UpdateSessionRequest(BaseModel):
    title: str


@router.patch("/sessions/{session_id}", response_model=ApiResponse[ChatSessionResponse])
async def update_session(
    session_id: UUID,
    body: UpdateSessionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> ApiResponse[ChatSessionResponse]:
    """Update a chat session (e.g., rename title)."""
    repo = ChatHistoryRepository(db)
    session = await repo.session_repo.get_by_id(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.title = body.title
    await db.commit()
    await db.refresh(session)

    return ApiResponse(data=ChatSessionResponse(
        id=session.id,
        user_id=session.user_id,
        title=session.title,
        is_active=session.is_active,
        created_at=session.created_at,
        updated_at=session.updated_at,
    ))


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> None:
    """Delete a chat session."""
    repo = ChatHistoryRepository(db)
    await repo.delete_session(str(session_id))
    await db.commit()


# ---------- Action Confirmation (AGT-05) ----------
class ActionConfirmRequest(BaseModel):
    action_id: str
    reason: Optional[str] = None

@router.post("/actions/confirm")
async def confirm_action(
    request: ActionConfirmRequest,
    current_user: User = Depends(require_permission("ai.assistant.use")),
    db: AsyncSession = Depends(get_db),
):
    from app.mcp.core.tool_registry import tool_registry
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    from app.core.action_confirmation import get_pending_action
    
    action = get_pending_action(request.action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action not found or expired")
    
    if action.status == "DECLINED":
        raise HTTPException(
            status_code=400,
            detail=f"Thao tác đã bị từ chối trước đó (Lý do: {action.decline_reason or 'Không có'}). Không thể thực thi."
        )

    if action.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail=f"Thao tác không ở trạng thái chờ duyệt (Trạng thái hiện tại: {action.status})."
        )
    
    if str(current_user.id) != action.user_id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to confirm this action")

    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.enums import UserRole
    allowed_farms = set()
    if current_user.role == UserRole.ADMIN:
        from app.models.farm import Farm
        from sqlalchemy import select
        result = await db.execute(select(Farm.id))
        allowed_farms = set(result.scalars().all())
    elif current_user.role == UserRole.FARM_MANAGER:
        from app.repositories.farm_assignment_repository import FarmAssignmentRepository
        repo = FarmAssignmentRepository(db)
        allowed_farms = set(await repo.get_assigned_farm_ids(current_user.id))
    elif current_user.role == UserRole.FARMER and current_user.farm_id:
        allowed_farms.add(current_user.farm_id)

    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=current_user.role,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=uuid_mod.UUID(action.farm_id) if action.farm_id else None,
        allowed_farm_ids=allowed_farms if allowed_farms else None,
        conversation_id=str(uuid_mod.uuid4()),
        request_id=str(uuid_mod.uuid4()),
    )
    
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.confirm_and_execute(request.action_id, "confirm")
        if result.isError:
            raise HTTPException(status_code=400, detail=result.content)
        return {"status": "success", "result": result.model_dump()}
    finally:
        current_tool_context.reset(token)

@router.post("/actions/reject")
async def reject_action(
    request: ActionConfirmRequest,
    current_user: User = Depends(require_permission("ai.assistant.use")),
):
    from app.mcp.core.tool_registry import tool_registry
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    from app.core.action_confirmation import get_pending_action
    
    action = get_pending_action(request.action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action not found or expired")
        
    if str(current_user.id) != action.user_id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to reject this action")
        
    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=current_user.role,
        permissions=set(),
        active_farm_id=None,
        allowed_farm_ids=[],
        conversation_id=str(uuid_mod.uuid4()),
        request_id=str(uuid_mod.uuid4()),
    )
    
    token = current_tool_context.set(ctx)
    try:
        reject_reason = request.reason or "Người dùng từ chối thao tác."
        result = await tool_registry.confirm_and_execute(request.action_id, "reject", reason=reject_reason)
        return {
            "status": "declined",
            "action_id": request.action_id,
            "message": "Action rejected and safely blocked",
            "reason": reject_reason,
        }
    finally:
        current_tool_context.reset(token)


# ---------- Tool Listing & Generation API ----------

@router.get("/tools", response_model=ApiResponse[List[dict]])
async def list_tools(
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[dict]]:
    """List all available tools in the registry for user selection."""
    from app.mcp.core.tool_registry import tool_registry
    
    tools = tool_registry.list_tools()
    tool_list = [
        {
            "name": t.name,
            "description": t.description,
        }
        for t in tools
        if t.name != "system.request_tool_creation"  # Hide internal system tools
    ]
    
    return ApiResponse(data=tool_list)

class ToolGenerateRequest(BaseModel):
    task: str

@router.post("/tools/generate")
async def generate_tool(
    request: ToolGenerateRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Trigger the tool builder agent to generate tool code."""
    from app.agents.tool_builder import generate_tool_code
    try:
        tool_name, code = await generate_tool_code(request.task)
        return {"tool_name": tool_name, "code": code}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ToolApproveRequest(BaseModel):
    tool_name: str
    code: str

@router.post("/tools/approve")
async def approve_tool(
    request: ToolApproveRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Approve and dynamically load the generated tool."""
    import os
    import importlib.util
    from app.mcp.core.tool_registry import tool_registry

    # Save to dynamic_tools directory
    base_dir = os.path.dirname(os.path.dirname(__file__))
    dynamic_dir = os.path.join(base_dir, "mcp", "tools", "dynamic_tools")
    os.makedirs(dynamic_dir, exist_ok=True)
    
    # Init file for the directory
    init_file = os.path.join(dynamic_dir, "__init__.py")
    if not os.path.exists(init_file):
        with open(init_file, "w") as f:
            f.write("# Dynamic tools\n")
            
    # Clean tool name for filename
    safe_name = request.tool_name.replace(".", "_")
    file_path = os.path.join(dynamic_dir, f"{safe_name}.py")
    
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(request.code)
        
    try:
        # Dynamically load the module
        spec = importlib.util.spec_from_file_location(safe_name, file_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Call register function
        if hasattr(module, "register_dynamic_tool"):
            module.register_dynamic_tool()
            return {"status": "success", "message": f"Tool '{request.tool_name}' registered successfully"}
        else:
            raise ValueError("Module is missing 'register_dynamic_tool' function")
    except Exception as e:
        # Remove file on failure to prevent corrupted loads
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=400, detail=f"Failed to load tool: {e}")
