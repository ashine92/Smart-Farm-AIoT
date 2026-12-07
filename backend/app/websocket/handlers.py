"""
WebSocket event handlers for real-time features with FarmAgent streaming and Redis Pub/Sub.
"""

import asyncio
import json
import uuid as uuid_mod
from typing import Any, Dict, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.logging import get_logger
from app.websocket.manager import ws_manager

logger = get_logger(__name__)

ws_router = APIRouter()


@ws_router.websocket("/ws/telemetry")
async def telemetry_ws(
    websocket: WebSocket,
    farm_id: Optional[str] = None,
) -> None:
    """WebSocket endpoint for real-time telemetry data streaming."""
    channel = f"telemetry:{farm_id}" if farm_id else "telemetry:all"
    await ws_manager.connect(websocket, channel)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
            except json.JSONDecodeError:
                message = {"raw": data}

            # Broadcast telemetry updates to all subscribers across Redis
            await ws_manager.broadcast(channel, {
                "type": "telemetry",
                "farm_id": farm_id,
                "data": message,
            })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, channel)
    except Exception as e:
        logger.error("Telemetry WS error", error=str(e))
        ws_manager.disconnect(websocket, channel)


@ws_router.websocket("/ws/chat")
async def chat_ws(
    websocket: WebSocket,
    token: Optional[str] = None,
) -> None:
    """
    WebSocket endpoint for real-time bidirectional chat with AI assistant.
    Requires server-side token authentication.
    Supports streaming response chunks, tool trace events, and stop signals.
    """
    from app.agents.farm_agent import FarmAgent
    from app.core.security import decode_token
    from app.core.database import get_session_context
    from app.repositories.user_repository import UserRepository
    from app.models.enums import UserRole
    from app.core.permissions import ROLE_PERMISSIONS
    from app.mcp.core.context import ToolContext

    # 1. Mandatory WebSocket Authentication
    auth_token = token
    if not auth_token and websocket.headers:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            auth_token = auth_header.split(" ", 1)[1]

    if not auth_token:
        logger.warning("Rejected unauthenticated WebSocket connection to /ws/chat")
        await websocket.close(code=1008, reason="Authentication required")
        return

    # 2. Validate token credential
    try:
        payload = decode_token(auth_token)
        if payload.get("type") != "access":
            await websocket.close(code=1008, reason="Invalid token type")
            return
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=1008, reason="Invalid token subject")
            return
        token_role = payload.get("role")
    except Exception as e:
        logger.warning("Invalid or expired credential in WebSocket chat connection", error=str(e))
        await websocket.close(code=1008, reason="Invalid or expired credential")
        return

    # 3. Load role, permissions, and farm scope from server-side context
    user_role = "UNKNOWN"
    allowed_farm_id = None

    try:
        async with get_session_context() as db_session:
            user_repo = UserRepository(db_session)
            db_user = await user_repo.get_by_id(user_id)
            if not db_user:
                await websocket.close(code=1008, reason="Account not found")
                return
            if db_user:
                if not db_user.is_active:
                    await websocket.close(code=1008, reason="Account deactivated")
                    return
                user_role = db_user.role
                allowed_farm_id = str(db_user.farm_id) if db_user.farm_id else None
    except Exception as db_err:
        logger.warning("Could not verify current user role for WS", error=str(db_err))
        await websocket.close(code=1008, reason="Cannot verify current user role")
        return

    try:
        role_enum = UserRole(user_role)
    except Exception:
        await websocket.close(code=1008, reason="Invalid account role")
        return

    user_permissions = set(ROLE_PERMISSIONS.get(role_enum, set()))

    try:
        user_uuid = UUID(str(user_id))
    except Exception:
        user_uuid = uuid_mod.uuid4()

    try:
        farm_uuid = UUID(str(allowed_farm_id)) if allowed_farm_id else None
    except Exception:
        farm_uuid = None

    tool_context = ToolExecutionContext(
        user_id=user_uuid,
        user_role=role_enum.value,
        permissions=user_permissions,
        active_farm_id=farm_uuid,
        allowed_farm_ids={farm_uuid} if farm_uuid else None,
    )

    channel = f"chat:{user_id}"
    await ws_manager.connect(websocket, channel, user_id=user_id)

    # Initialize agent for this session connection
    agent = FarmAgent()

    try:
        while True:
            raw_data = await websocket.receive_text()
            try:
                msg_payload = json.loads(raw_data)
            except json.JSONDecodeError:
                msg_payload = {"content": raw_data}

            msg_type = msg_payload.get("type", "message")
            session_id = msg_payload.get("session_id") or str(uuid_mod.uuid4())
            requested_farm_id = msg_payload.get("farm_id")

            # Tenant isolation / farm scope check
            target_farm_id = allowed_farm_id or requested_farm_id
            if allowed_farm_id and requested_farm_id and requested_farm_id != allowed_farm_id and role_enum != UserRole.ADMIN:
                logger.warning("Tenant violation: User attempted to access unauthorized farm scope", user_id=user_id, requested_farm=requested_farm_id, allowed_farm=allowed_farm_id)
                await websocket.send_json({
                    "type": "error",
                    "session_id": session_id,
                    "error": "Forbidden: Farm scope unauthorized",
                })
                continue

            # Handle Stop Generation Signal
            if msg_type == "stop":
                target_session = msg_payload.get("session_id", session_id)
                agent.request_stop(target_session)
                await websocket.send_json({
                    "type": "stopped",
                    "session_id": target_session,
                })
                continue

            # Handle Ping/Heartbeat
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            # Handle Chat Message
            user_message = msg_payload.get("content") or msg_payload.get("message") or ""
            if not user_message.strip() and not msg_payload.get("image_data"):
                continue

            # Extract optional fields from payload (client-provided roles are ignored)
            image_data = msg_payload.get("image_data")
            selected_doc_ids = msg_payload.get("selected_doc_ids")
            selected_tools = msg_payload.get("selected_tools")

            # Send Typing Indicator ON
            await websocket.send_json({
                "type": "typing",
                "status": True,
                "session_id": session_id,
            })

            try:
                from app.citations.manager import unpack_stream_chunk

                # Stream responses from FarmAgent with server-side verified tool_context
                async for chunk in agent.chat(
                    user_message=user_message,
                    session_id=session_id,
                    user_id=user_id,
                    farm_id=target_farm_id or "00000000-0000-0000-0000-000000000000",
                    selected_doc_ids=selected_doc_ids,
                    selected_tools=selected_tools,
                    image_data=image_data,
                    tool_context=tool_context,
                ):
                    ws_payload = unpack_stream_chunk(chunk)
                    if not ws_payload:
                        continue
                    msg_out = {
                        "type": "chunk",
                        "session_id": session_id,
                        **ws_payload,
                    }
                    if "content" in msg_out or "citations" in msg_out or "sanitized_content" in msg_out:
                        await websocket.send_json(msg_out)

                # Stream complete
                await websocket.send_json({
                    "type": "done",
                    "session_id": session_id,
                })
            except Exception as chat_err:
                logger.error("Error during agent chat streaming in WS", error=str(chat_err))
                await websocket.send_json({
                    "type": "error",
                    "session_id": session_id,
                    "error": str(chat_err),
                })
            finally:
                # Send Typing Indicator OFF
                await websocket.send_json({
                    "type": "typing",
                    "status": False,
                    "session_id": session_id,
                })

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, channel, user_id=user_id)
    except Exception as e:
        logger.error("Chat WS connection error", error=str(e))
        ws_manager.disconnect(websocket, channel, user_id=user_id)


@ws_router.websocket("/ws/alerts")
async def alerts_ws(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time alert notifications."""
    await ws_manager.connect(websocket, "alerts")
    try:
        while True:
            data = await websocket.receive_text()
            try:
                alert_data = json.loads(data)
            except json.JSONDecodeError:
                alert_data = {"raw": data}
            await ws_manager.broadcast("alerts", {
                "type": "alert",
                "data": alert_data,
            })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, "alerts")
    except Exception as e:
        logger.error("Alerts WS error", error=str(e))
        ws_manager.disconnect(websocket, "alerts")

