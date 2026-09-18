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
    Supports streaming response chunks, tool trace events, and stop signals.
    """
    from app.agents.farm_agent import FarmAgent

    user_id = None
    if token:
        try:
            from app.core.security import decode_token
            payload = decode_token(token)
            user_id = payload.get("sub")
        except Exception:
            logger.warning("Invalid token provided in WebSocket chat connection")

    effective_user_id = user_id or f"anon_{uuid_mod.uuid4().hex[:8]}"
    channel = f"chat:{effective_user_id}"
    await ws_manager.connect(websocket, channel, user_id=effective_user_id)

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
            farm_id = msg_payload.get("farm_id") or "00000000-0000-0000-0000-000000000000"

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

            # Extract optional fields from payload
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
                # Stream responses from FarmAgent
                async for chunk in agent.chat(
                    user_message=user_message,
                    session_id=session_id,
                    user_id=effective_user_id,
                    farm_id=farm_id,
                    selected_doc_ids=selected_doc_ids,
                    selected_tools=selected_tools,
                    image_data=image_data,
                ):
                    await websocket.send_json({
                        "type": "chunk",
                        "session_id": session_id,
                        "content": chunk,
                    })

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
        ws_manager.disconnect(websocket, channel, user_id=effective_user_id)
    except Exception as e:
        logger.error("Chat WS connection error", error=str(e))
        ws_manager.disconnect(websocket, channel, user_id=effective_user_id)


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

