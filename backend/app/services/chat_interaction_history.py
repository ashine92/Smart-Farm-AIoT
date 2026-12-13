"""Persist UI ownership/outcomes in existing message JSON, without recreating actions."""
import copy
import logging
from functools import wraps
import inspect
from uuid import UUID
from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.action_confirmation import get_pending_action, list_user_interactions, public_interaction, turn_owner
from app.models.chat_history import ChatMessage, ChatSession

logger = logging.getLogger(__name__)
ACTIVE = {"PENDING", "APPROVED", "CONSUMED", "EXECUTING", "SUBMITTING"}


def message_request(message):
    metrics = message.metrics or {}
    return (metrics.get("request_id") or ((metrics.get("execution_context") or {}).get("identity") or {}).get("request_id")
            or next((t.get("request_id") for t in (message.trace_data or []) if isinstance(t, dict) and t.get("request_id")), None))


def merge_by_action(items, incoming):
    values = copy.deepcopy(items or [])
    index = next((i for i, item in enumerate(values) if item.get("action_id") == incoming.get("action_id")), None)
    if index is None:
        values.append(copy.deepcopy(incoming))
    else:
        values[index] = {**values[index], **copy.deepcopy(incoming)}
    return values


def hydrate_messages(messages, user_id, session_id):
    live = list_user_interactions(user_id, session_id)
    for message in messages:
        if message.role != "assistant":
            continue
        request_id = message_request(message)
        metrics = copy.deepcopy(message.metrics or {})
        owned = list(metrics.get("interactions") or [])
        for item in live:
            if item.get("assistant_message_id") == str(message.id) or (request_id and item.get("request_id") == request_id):
                item = {**item, "assistant_message_id": str(message.id)}
                pending = get_pending_action(item["action_id"])
                pending.assistant_message_id = str(message.id)
                owned = merge_by_action(owned, item)
                outcome = getattr(pending, "ui_outcome", None)
                if outcome and outcome.get("message"):
                    metrics["continuations"] = merge_by_action(metrics.get("continuations"),
                        {"action_id": pending.action_id, **outcome})
        restored = []
        for item in owned:
            pending = get_pending_action(item.get("action_id"))
            valid = pending and pending.user_id == str(user_id) and pending.session_id == str(session_id)
            if valid:
                item = {**item, **public_interaction(pending), "assistant_message_id": str(message.id)}
            elif item.get("status") in ACTIVE:
                item = {**item, "status": "EXPIRED", "resumable": False,
                        "message": "Yêu cầu không còn khả năng tiếp tục an toàn. Hãy kiểm tra trạng thái thực tế và tạo yêu cầu mới."}
            restored.append(item)
        if restored:
            metrics["interactions"] = restored
            metrics["interaction_pending"] = any(item.get("status") in ACTIVE for item in restored)
            message.metrics = metrics
    return messages


async def save_action_outcome(db, pending, payload):
    """Update only the originating assistant row; a missing early row is saved later."""
    outcome = {k: copy.deepcopy(v) for k, v in payload.items()
               if k in {"message", "citations", "trace", "metrics"}}
    if outcome:
        pending.ui_outcome = {**getattr(pending, "ui_outcome", {}), **outcome}
    if not isinstance(db, AsyncSession):
        return
    rows = (await db.execute(select(ChatMessage).join(ChatSession, ChatSession.id == ChatMessage.session_id)
                            .where(ChatSession.id == UUID(pending.session_id), ChatSession.user_id == UUID(pending.user_id),
                                   ChatMessage.role == "assistant").with_for_update(of=ChatMessage)
                            .execution_options(populate_existing=True))).scalars().all()
    for message in rows:
        if str(message.id) != getattr(pending, "assistant_message_id", None) and not (
                getattr(pending, "request_key", None) and message_request(message) == pending.request_key):
            continue
        pending.assistant_message_id = str(message.id)
        metrics = copy.deepcopy(message.metrics or {})
        for item in list_user_interactions(pending.user_id, pending.session_id):
            if item.get("request_id") == getattr(pending, "request_key", None):
                metrics["interactions"] = merge_by_action(metrics.get("interactions"), item)
        if payload.get("message"):
            metrics["continuations"] = merge_by_action(metrics.get("continuations"),
                {"action_id": pending.action_id, **pending.ui_outcome})
        metrics["interaction_pending"] = any(item.get("status") in ACTIVE for item in metrics.get("interactions", []))
        message.metrics = metrics
        if isinstance(payload.get("trace"), list):
            message.trace_data = payload["trace"]
        await db.commit()
        return


async def persist_assistant(repo, session_id, user_id, content, trace, metrics, token_count):
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    request_id = (metrics.get("request_id") or ((metrics.get("execution_context") or {}).get("identity") or {}).get("request_id")
                  or next((t.get("request_id") for t in (trace or []) if isinstance(t, dict) and t.get("request_id")), None)
                  or getattr(ctx, "request_id", None))
    owner = turn_owner(session_id, request_id)
    resumed = get_pending_action(metrics.get("resume_action_id")) if metrics.get("resume_action_id") else None
    persisted_id = metrics.get("assistant_message_id") or getattr(resumed, "assistant_message_id", None)
    if persisted_id:
        owner["assistant_message_id"] = str(persisted_id)
    stored = {**metrics, **owner}
    interactions = [item for item in list_user_interactions(user_id, session_id) if item.get("request_id") == request_id] if request_id else []
    if interactions:
        stored["interactions"] = interactions
    message_id = owner.get("assistant_message_id")
    existing = await repo.message_repo.get_by_id(message_id) if message_id else None
    if existing and str(existing.session_id) != str(session_id):
        raise ValueError("Assistant owner/session mismatch")
    if existing:
        # A resumed workflow belongs to its original group, even if turn B was
        # persisted meanwhile. Keep the original explanation and creation order.
        prior = copy.deepcopy(existing.metrics or {})
        if not metrics.get("resume_action_id"):
            existing.content = content
        for item in interactions:
            prior["interactions"] = merge_by_action(prior.get("interactions"), item)
        existing.metrics = {**prior, **{k: v for k, v in stored.items() if k != "interactions"},
                            "interactions": prior.get("interactions", [])}
        existing.trace_data = trace or existing.trace_data
        return existing
    message = await repo.add_message(session_id=session_id, user_id=user_id, role="assistant", content=content,
                                     trace_data=trace or None, metrics=stored, token_count=token_count, message_id=message_id)
    # Approval can finish before the initial SSE stream finishes persisting.
    for item in interactions:
        pending = get_pending_action(item["action_id"])
        outcome = getattr(pending, "ui_outcome", None)
        if outcome:
            message.metrics = {**message.metrics, "continuations": merge_by_action(
                message.metrics.get("continuations"), {"action_id": item["action_id"], **outcome})}
    return message


def record_action_response(function):
    """Keep the existing authorization/atomic-consumption path, recording only UI state."""
    @wraps(function)
    async def wrapped(*args, **kwargs):
        bound = inspect.signature(function).bind_partial(*args, **kwargs).arguments
        request, user, db = bound.get("request"), bound.get("current_user"), bound.get("db")
        pending = get_pending_action(getattr(request, "action_id", None))
        owned = (pending and user and pending.user_id == str(user.id)
                 and (not getattr(request, "session_id", None) or request.session_id == pending.session_id))
        try:
            payload = await function(*args, **kwargs)
        except Exception as error:
            if owned:
                if isinstance(error, HTTPException):
                    error.chat_action = public_interaction(pending)
                try:
                    await save_action_outcome(db, pending, {})
                except Exception:
                    logger.exception("Could not persist action state")
            raise
        if not owned or not isinstance(payload, dict):
            return payload
        if str(payload.get("status", "")).upper() == "FAILED" and pending.status == "PENDING":
            from app.core.action_confirmation import update_action_status
            update_action_status(pending.action_id, "CANCELLED")
        action = public_interaction(pending)
        payload = {**payload, **turn_owner(pending.session_id, getattr(pending, "request_key", None)),
                   "assistant_message_id": getattr(pending, "assistant_message_id", None),
                   "action_id": pending.action_id, "action": action}
        child = payload.get("interaction")
        if isinstance(child, dict):
            next_pending = get_pending_action(child.get("action_id"))
            if next_pending and next_pending.user_id == pending.user_id and next_pending.session_id == pending.session_id:
                next_pending.request_key = getattr(pending, "request_key", None)
                next_pending.assistant_message_id = getattr(pending, "assistant_message_id", None)
                payload["interaction"] = {**child, **public_interaction(next_pending)}
        try:
            await save_action_outcome(db, pending, payload)
        except Exception:
            logger.exception("Could not persist action outcome")
        return payload
    return wrapped
