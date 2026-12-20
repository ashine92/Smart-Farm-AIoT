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


async def _resolve_allowed_farm_ids(current_user: User, db: AsyncSession) -> set[UUID]:
    """Resolve all farm IDs authorized for current_user across ADMIN, FARM_MANAGER, AGRICULTURAL_EXPERT, and FARMER."""
    from sqlalchemy import select
    from app.models.enums import UserRole
    from app.models.farm import Farm

    if current_user.role == UserRole.ADMIN:
        result = await db.execute(select(Farm.id))
        return set(result.scalars().all())
    if current_user.role in (UserRole.FARM_MANAGER, UserRole.AGRICULTURAL_EXPERT):
        from app.repositories.farm_assignment_repository import FarmAssignmentRepository
        repo = FarmAssignmentRepository(db)
        allowed = set(await repo.get_assigned_farm_ids(current_user.id))
        if current_user.farm_id:
            allowed.add(current_user.farm_id)
        return allowed
    if current_user.farm_id:
        return {current_user.farm_id}
    return set()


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

    # Build complete 7-layer Execution Context BEFORE dispatching to Farm AI Agent
    from app.agents.execution_context import ExecutionContextBuilder
    from app.core.permissions import ROLE_PERMISSIONS
    import uuid as uuid_mod

    allowed_farms = await _resolve_allowed_farm_ids(current_user, db)

    session_id_str = str(request.session_id) if request.session_id else str(uuid_mod.uuid4())
    if request.session_id:
        # The repository raises ValueError when the session belongs to another user.
        try:
            await ChatHistoryRepository(db).get_session_history(session_id_str, user_id=current_user.id)
        except ValueError:
            raise HTTPException(status_code=403, detail="Cuộc trò chuyện không thuộc người dùng này.") from None
    raw_user_text = request.content or request.message or ""

    execution_context = await ExecutionContextBuilder.build(
        user_id=current_user.id,
        user_role=current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
        session_id=session_id_str,
        request_id=str(request.request_id) if request.request_id else None,
        user_message=raw_user_text,
        requested_farm_id=active_farm_id,
        allowed_farm_ids=allowed_farms,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        username=getattr(current_user, "username", None) or getattr(current_user, "email", None),
        full_name=getattr(current_user, "full_name", None),
        selected_doc_ids=request.selected_doc_ids,
        selected_tools=request.selected_tools,
        image_data=request.image_data,
        input_modality=request.input_modality,
        voice_transcript=request.voice_transcript,
        stt_provider=request.stt_provider,
    )
    tool_context = execution_context.to_tool_context()
    tool_context.selected_device_id = request.selected_device_id
    resolved_farm_str = (
        str(execution_context.farm_context.active_farm_id)
        if execution_context.farm_context.active_farm_id
        else "00000000-0000-0000-0000-000000000000"
    )

    from app.citations.manager import unpack_stream_chunk

    async def event_generator():
        sequence = 0
        stream_provider = getattr(agent, "active_provider", "unknown")
        captured_trace = []

        def sse(payload, phase):
            nonlocal sequence
            sequence += 1
            event_id = f"{execution_context.identity.request_id}:sse:{sequence}"
            trace = payload.get("trace_event") or payload.get("tool_event") or payload.get("progress") or {}
            from app.core.action_confirmation import turn_owner
            envelope = {**turn_owner(session_id_str, execution_context.identity.request_id),
                        "request_id": execution_context.identity.request_id,
                        "event_id": event_id, "phase": phase, **payload}
            logger.info("chat_sse %s", json.dumps({
                "request_id": execution_context.identity.request_id, "phase": phase,
                "event_id": event_id, "source_event_id": trace.get("event_id"),
                "tool_call_id": trace.get("tool_call_id"),
            }))
            return {"id": event_id, "event": "message", "data": json.dumps(envelope, ensure_ascii=False)}

        try:
            # Emit pre-agent verified 7-layer Execution Context immediately on stream open
            yield sse({"execution_context": execution_context.to_public_ui_summary()}, "context")
            async for chunk in agent.chat(
                user_message=raw_user_text,
                session_id=session_id_str,
                user_id=str(current_user.id),
                farm_id=resolved_farm_str,
                tool_context=tool_context,
                selected_doc_ids=request.selected_doc_ids,
                selected_tools=request.selected_tools,
                image_data=request.image_data,
                execution_context=execution_context,
            ):
                if await req.is_disconnected():
                    # Handle graceful disconnect
                    agent.request_stop(session_id_str, execution_context.identity.request_id)
                    break
                sse_payload = unpack_stream_chunk(chunk)
                if not sse_payload:
                    continue
                source = sse_payload.get("trace_event") or sse_payload.get("tool_event") or sse_payload.get("progress") or {}
                if source:
                    captured_trace.append(source)
                content = sse_payload.get("content", "")
                phase = source.get("phase") or ("trace_snapshot" if content.startswith("[AGENT_TRACE]") else "answer")
                yield sse(sse_payload, phase)
            done_id = f"{execution_context.identity.request_id}:sse:{sequence + 1}"
            logger.info("chat_sse %s", json.dumps({"request_id": execution_context.identity.request_id,
                        "phase": "completed", "event_id": done_id}))
            yield {
                "id": done_id,
                "event": "message",
                "data": "[DONE]"
            }
        except Exception as e:
            from app.services.chat_stream_failure import failure_receipt, persist_failure
            receipt = failure_receipt(e, provider=stream_provider, session_id=session_id_str,
                                      request_id=execution_context.identity.request_id)
            logger.error("Chat stream failed code=%s request_id=%s type=%s", receipt["error_code"], execution_context.identity.request_id, type(e).__name__)
            try:
                await persist_failure(receipt, user_id=current_user.id,
                    execution_context=execution_context.to_public_ui_summary(), trace=captured_trace)
            except Exception as save_error:
                logger.error("Chat failure receipt persistence failed type=%s request_id=%s", type(save_error).__name__, execution_context.identity.request_id)
            packet = sse(receipt, "error")
            packet["event"] = "error"
            yield packet

    return EventSourceResponse(event_generator())


# ---------- Stop Generation ----------
class StopRequest(BaseModel):
    session_id: str
    request_id: Optional[str] = None


async def _owned_session(db: AsyncSession, session_id, current_user, *, missing_status: int = 404):
    """Return the chat session only if it belongs to current_user (403 otherwise)."""
    try:
        session_uuid = session_id if isinstance(session_id, UUID) else UUID(str(session_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="Mã cuộc trò chuyện không hợp lệ.") from None
    session = await ChatHistoryRepository(db).session_repo.get_by_id(session_uuid)
    if not session:
        raise HTTPException(status_code=missing_status,
                            detail="Session not found" if missing_status == 404 else "Session does not belong to the user")
    if str(session.user_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Session does not belong to the user")
    return session


@router.post("/stop")
async def stop_generation(
    request: StopRequest,
    current_user: User = Depends(require_permission("ai.assistant.use")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Stop the AI from generating further response for a session."""
    await _owned_session(db, request.session_id, current_user, missing_status=403)
    agent.request_stop(request.session_id, request.request_id)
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
    session = await _owned_session(db, session_id, current_user)
    messages = await repo.get_session_history(str(session_id), user_id=current_user.id)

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
    session = await _owned_session(db, session_id, current_user)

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
    await _owned_session(db, session_id, current_user)
    await repo.delete_session(str(session_id))
    await db.commit()


@router.get("/actions")
async def get_chat_interactions(session_id: str, current_user: User = Depends(require_permission("ai.assistant.use"))):
    from app.core.action_confirmation import list_user_interactions
    return {"interactions":list_user_interactions(current_user.id, session_id)}


class SelectionRequest(BaseModel):
    model_config = {"extra": "forbid"}
    action_id: str
    choice_id: str
    session_id: Optional[str] = None
    selected_farm_id: Optional[str] = None


@router.post("/actions/select")
async def select_chat_target(request: SelectionRequest, current_user: User = Depends(require_permission("ai.assistant.use")), db: AsyncSession = Depends(get_db)):
    from app.core.action_confirmation import get_pending_action, update_action_status
    from app.agents.operational_requests import resolve_target
    from app.agents.unified_router import EntityVerifier
    from app.agents.operational_results import render_operation
    from app.agents.knowledge_fallback import parse_tool_result
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    from app.mcp.core.tool_registry import tool_registry
    from app.core.permissions import ROLE_PERMISSIONS

    pending = get_pending_action(request.action_id)
    if not pending or pending.user_id != str(current_user.id) or (request.session_id and pending.session_id and pending.session_id != request.session_id):
        raise HTTPException(403, 'Lựa chọn không thuộc cuộc trò chuyện hoặc người dùng này.')
    interaction = getattr(pending, 'interaction', {}) or {}
    if interaction.get('kind') not in ('selection', 'input') or pending.status != 'PENDING':
        raise HTTPException(409, 'Lựa chọn đã hết hạn hoặc đã được xử lý. Vui lòng tạo yêu cầu mới.')
    choice = next((item for item in interaction.get('choices', []) if item['id'] == request.choice_id), None)
    if interaction.get('kind') == 'selection' and not choice:
        raise HTTPException(400, 'Lựa chọn không hợp lệ.')

    expected_farm = getattr(pending, 'origin_farm_id', None) or getattr(pending, 'farm_id', None)
    if (
        request.selected_farm_id
        and expected_farm
        and interaction.get('field') != 'farm_id'
        and str(request.selected_farm_id) != str(expected_farm)
    ):
        raise HTTPException(409, 'Trang trại đang chọn đã thay đổi. Vui lòng tạo yêu cầu mới.')

    allowed = await _resolve_allowed_farm_ids(current_user, db)
    origin_farm = getattr(pending, 'origin_farm_id', None) or getattr(pending, 'farm_id', None)
    if origin_farm and UUID(str(origin_farm)) not in allowed:
        raise HTTPException(403, 'Bạn không còn quyền truy cập ngữ cảnh trang trại ban đầu.')

    active_farm_uuid = None
    if interaction.get('kind') == 'selection' and interaction.get('field') == 'farm_id' and choice:
        try:
            cand_uuid = UUID(str(choice['id']))
            if cand_uuid in allowed:
                active_farm_uuid = cand_uuid
        except ValueError:
            pass
    if active_farm_uuid is None and origin_farm:
        active_farm_uuid = UUID(str(origin_farm))

    role_val = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=role_val,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        allowed_farm_ids=allowed,
        active_farm_id=active_farm_uuid,
        conversation_id=pending.session_id,
        request_id=getattr(pending, 'request_key', None) or str(uuid_mod.uuid4()),
    )
    ctx._target_request = {**(getattr(pending, 'target_resolution', None) or {}), 'selection_resolved': True}
    ctx._previous_target = dict(getattr(pending, 'previous_target', None) or {})

    args = dict(pending.arguments)
    input_claimed = False
    if interaction.get('kind') == 'input':
        from app.agents.irrigation_inputs import accept
        try:
            args = accept(pending, request.choice_id, ctx)
        except ValueError as error:
            raise HTTPException(400, str(error))
    else:
        args[interaction['field']] = choice['id']

    inventory = await EntityVerifier.load_inventory()
    if not inventory.farms and not inventory.devices:
        turn_inv = getattr(getattr(getattr(pending, 'qwen_turn', None), 'execution_context', None), 'farm_context', None)
        if getattr(turn_inv, 'inventory', None) is not None:
            inventory = turn_inv.inventory

    if interaction.get('kind') == 'input':
        if not update_action_status(pending.action_id, 'EXECUTING'):
            raise HTTPException(409, 'Đầu vào đã được tiếp nhận. Không gửi lại.')
        input_claimed = True

    selection_context = current_tool_context.set(ctx)
    try:
        if pending.tool_name == 'pump.get_history':
            from app.services.pump_sources import prepare_history_inventory
            await prepare_history_inventory(inventory, ctx)
        args, next_selection, error = resolve_target(
            pending.tool_name,
            args,
            ctx,
            inventory,
            require_selection=bool(getattr(pending, 'qwen_turn', None)),
        )
        if not error and not next_selection and pending.tool_name == 'irrigation.analyze_need':
            from app.agents.irrigation_inputs import bind, request_missing, needs_irrigation_volume_or_duration
            turn = getattr(pending, 'qwen_turn', None)
            ctx._original_request = turn.state.original if turn else ''
            args = bind(args, ctx._original_request, ctx, inventory)
            is_multi = bool(turn and len(getattr(turn, 'requested_parts', {})) > 1)
            if needs_irrigation_volume_or_duration(ctx._original_request, is_multi_part=is_multi):
                next_selection = request_missing(args, ctx)
    except Exception:
        if input_claimed:
            update_action_status(pending.action_id, 'FAILED')
        raise
    finally:
        current_tool_context.reset(selection_context)

    if error:
        if input_claimed:
            update_action_status(pending.action_id, 'FAILED')
        err_code = getattr(error, 'code', '')
        status_code = (
            403 if err_code in {'FORBIDDEN_PERMISSION', 'FORBIDDEN_SCOPE', 'DEVICE_FARM_MISMATCH'}
            else 503 if err_code == 'TELEMETRY_SERVICE_UNAVAILABLE'
            else 400 if err_code in {'INVALID_TARGET', 'INVALID_CHANNEL'}
            else 409
        )
        raise HTTPException(status_code, str(error))

    import hashlib
    if hashlib.sha256(json.dumps(pending.arguments, sort_keys=True, default=str).encode()).hexdigest() != pending.param_hash:
        if input_claimed:
            update_action_status(pending.action_id, 'FAILED')
        raise HTTPException(409, 'Tham số đã thay đổi. Vui lòng tạo yêu cầu mới.')
    if not input_claimed and not update_action_status(pending.action_id, 'EXECUTING'):
        raise HTTPException(409, 'Lựa chọn đã được xử lý.')

    if next_selection:
        update_action_status(pending.action_id, 'EXECUTED')
        from app.agents.qwen_loop import continue_pending
        continuation = await continue_pending(pending, args=args, next_interaction=next_selection)
        if continuation:
            return {'status': 'EXECUTED', **continuation}
        return {
            'status': 'EXECUTED',
            'message': 'Vui lòng chọn bơm để tiếp tục yêu cầu ban đầu.',
            'interaction': next_selection,
            'metrics': {
                'interaction_pending': True,
                'stop_reason': 'WAITING_USER',
                'request_id': ctx.request_id,
                'resume_action_id': pending.action_id,
            },
        }

    token = current_tool_context.set(ctx)
    try:
        from app.agents.qwen_loop import validate_pending_selection, execute_pending_call, continue_pending
        try:
            await validate_pending_selection(pending, args)
        except ValueError as error:
            update_action_status(pending.action_id, 'FAILED')
            raise HTTPException(409, str(error))
        result = await execute_pending_call(pending, tool_registry.execute(pending.tool_name, args), args=args)
        _, payload = parse_tool_result(result)
        exec_status = 'FAILED' if result.isError else 'EXECUTED'
        update_action_status(pending.action_id, exec_status)
        continuation = await continue_pending(pending, result=result, args=args)
        if continuation:
            return {'status': exec_status, **continuation}
        next_inter = payload.get('interaction') if isinstance(payload, dict) else None
        rendered_msg = (
            'Vui lòng xác nhận thông tin trước khi thực hiện.'
            if isinstance(payload, dict) and payload.get('status') == 'pending_confirmation'
            else render_operation(pending.tool_name, result, args=args)
        )
        direct_trace = [{
            'phase': 'execution',
            'tool': pending.tool_name,
            'status': 'error' if result.isError else ('pending_confirmation' if next_inter else 'returned'),
            'arguments': args,
            'provenance': getattr(result, 'provenance', None),
            'request_id': ctx.request_id,
            'resumed': True,
        }]
        direct_metrics = {
            'interaction_pending': bool(next_inter),
            'stop_reason': 'WAITING_USER' if next_inter else ('FAILED' if result.isError else 'ANSWER'),
            'terminal_status': 'WAITING_USER' if next_inter else ('FAILED' if result.isError else 'COMPLETED'),
            'request_id': ctx.request_id,
            'resume_action_id': pending.action_id,
        }
        return {
            'status': exec_status,
            'message': rendered_msg,
            'interaction': next_inter,
            'trace': direct_trace,
            'metrics': direct_metrics,
        }
    finally:
        current_tool_context.reset(token)


# ---------- Action Confirmation (AGT-05) ----------
class ActionConfirmRequest(BaseModel):
    model_config = {"extra": "forbid"}
    action_id: str
    reason: Optional[str] = None
    session_id: Optional[str] = None
    selected_farm_id: Optional[str] = None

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
            status_code=409,
            detail="Yêu cầu đã hết hạn hoặc đã được xử lý. Vui lòng tạo yêu cầu mới."
        )
    
    if str(current_user.id) != action.user_id:
        raise HTTPException(status_code=403, detail="Not authorized to confirm this action")
    if request.session_id and request.session_id != action.session_id:
        raise HTTPException(status_code=409, detail="Yêu cầu không thuộc cuộc trò chuyện này.")
    expected_confirm_farm = getattr(action, 'origin_farm_id', None) or action.farm_id
    if request.selected_farm_id and expected_confirm_farm and str(request.selected_farm_id) != str(expected_confirm_farm):
        raise HTTPException(status_code=409, detail="Trang trại đang chọn đã thay đổi. Vui lòng tạo yêu cầu mới.")

    from app.core.permissions import ROLE_PERMISSIONS
    allowed_farms = await _resolve_allowed_farm_ids(current_user, db)

    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=current_user.role,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=uuid_mod.UUID(action.farm_id) if action.farm_id else None,
        allowed_farm_ids=allowed_farms,
        conversation_id=action.session_id,
        request_id=str(uuid_mod.uuid4()),
    )
    
    token = current_tool_context.set(ctx)
    try:
        qwen_turn = getattr(action, 'qwen_turn', None)
        if qwen_turn:
            if getattr(action, 'qwen_resume_claimed', False) or qwen_turn.stop.is_set() or (qwen_turn.state.remaining is not None and qwen_turn.state.remaining <= 0):
                raise HTTPException(409, 'Lượt xử lý đã được tiếp tục hoặc đã dừng. Vui lòng tạo yêu cầu mới.')
            action.qwen_resume_claimed = True
        from app.agents.qwen_loop import execute_pending_call
        result = await execute_pending_call(action, tool_registry.confirm_and_execute(request.action_id, "confirm"))
        if qwen_turn and result.isError and action.status == 'PENDING':
            from app.core.action_confirmation import update_action_status
            update_action_status(action.action_id, 'CANCELLED')
        from app.agents.operational_results import render_operation
        from app.agents.knowledge_fallback import parse_tool_result
        _, parsed = parse_tool_result(result)
        from app.agents.qwen_loop import continue_pending
        continuation = await continue_pending(action, result=result)
        if continuation:
            return {"status": "FAILED" if result.isError else "EXECUTED", **continuation}
        return {"status": "FAILED" if result.isError else "EXECUTED", "message":render_operation(action.tool_name, result) or 'Yêu cầu đã được xử lý.', "debug":{'request_id':ctx.request_id,'error_code':parsed.get('error_code') if isinstance(parsed, dict) else None}, "result":result.model_dump()}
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
        
    if str(current_user.id) != action.user_id:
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
        if result.isError:
            raise HTTPException(409, 'Yêu cầu đã hết hiệu lực hoặc đã được xử lý.')
        return {
            "status": "declined",
            "action_id": request.action_id,
            "message": "Đã hủy yêu cầu. Không thực hiện thay đổi hoặc gửi lệnh điều khiển.",
            "reason": reject_reason,
        }
    finally:
        current_tool_context.reset(token)


# ---------- Execution Context Live Preview API ----------

@router.get("/context-preview", response_model=ApiResponse[dict])
async def get_execution_context_preview(
    farm_id: Optional[str] = None,
    session_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("ai.assistant.use")),
) -> ApiResponse[dict]:
    """Return a sanitized 7-layer Execution Context snapshot for the active Chat session strip."""
    from app.agents.execution_context import ExecutionContextBuilder
    from app.core.permissions import ROLE_PERMISSIONS

    allowed_farms = await _resolve_allowed_farm_ids(current_user, db)

    req_farm = farm_id or (str(current_user.farm_id) if current_user.farm_id else None)
    exec_ctx = await ExecutionContextBuilder.build(
        user_id=current_user.id,
        user_role=current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
        session_id=session_id or "preview",
        user_message="",
        requested_farm_id=req_farm,
        allowed_farm_ids=allowed_farms,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        username=getattr(current_user, "username", None) or getattr(current_user, "email", None),
        full_name=getattr(current_user, "full_name", None),
    )
    return ApiResponse(data=exec_ctx.to_public_ui_summary())


# ---------- Tool Listing & Generation API ----------

@router.get("/tools", response_model=ApiResponse[List[dict]])
async def list_tools(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[dict]]:
    """List enabled, authorized, and connected tools in the unified catalog for the logged-in user's role."""
    from app.agents.execution_context import ROLE_LABELS_VI
    from app.mcp.core.catalog import unified_tool_catalog
    from app.mcp.core.context import ToolExecutionContext
    from app.core.permissions import ROLE_PERMISSIONS
    from app.services.mcp_tool_service import McpToolService


    role_str = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    unavailable = HTTPException(503, detail={'code': 'CATALOG_UNAVAILABLE',
        'message': 'Tạm thời chưa xác minh được danh mục công cụ. Vui lòng thử lại sau.'}, headers={'Retry-After': '1'})
    try:
        allowed_tool_farms = await _resolve_allowed_farm_ids(current_user, db)
    except TimeoutError:
        # A slow scope lookup is not an empty (permissive) catalog and not a 500.
        raise unavailable from None
    ctx = ToolExecutionContext(
        user_id=current_user.id,
        user_role=role_str,
        permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        active_farm_id=current_user.farm_id,
        allowed_farm_ids=allowed_tool_farms,
    )
    from app.mcp.core.catalog import CatalogUnavailableError
    try:
        snap = await unified_tool_catalog.build_snapshot(context=ctx,db_session=db,include_schemas=False)
    except CatalogUnavailableError:
        raise unavailable from None
    tools = snap.get_usable_tools(include_system_search=False)
    role_label = ROLE_LABELS_VI.get(role_str, role_str)

    tool_list = [
        {
            "name": t.name,
            "description": t.description,
            "source_type": getattr(t, "source_type", "INTERNAL"),
            "category": t.category,
            "requires_confirmation": bool(getattr(t, "requires_confirmation", False)),
            "side_effect": bool(getattr(t, "side_effect", False)),
            "risk_level": getattr(getattr(t, "risk_level", None), "value", str(getattr(t, "risk_level", "L0"))),
            "required_permission": getattr(t, "required_permission", None),
            "user_role": role_str,
            "role_label": role_label,
        }
        for t in tools
        if t.name not in ("system.request_tool_creation", "system.search_tools")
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
