"""
WebSocket event handlers for real-time features.
"""

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_ws_user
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
            message = json.loads(data)
            # Echo telemetry updates to all subscribers
            await ws_manager.broadcast(channel, {
                "type": "telemetry",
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
    """WebSocket endpoint for real-time chat with AI assistant."""
    user_id = None
    if token:
        from app.core.security import verify_access_token
        user_id = verify_access_token(token)

    channel = f"chat:{user_id}" if user_id else "chat:anonymous"
    await ws_manager.connect(websocket, channel, user_id=user_id)

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)

            # Send typing indicator
            await ws_manager.send_personal(
                user_id or "anonymous",
                {"type": "typing", "status": True},
            )

            # Process through chat service (simplified for WS)
            response = {
                "type": "chat_response",
                "data": {
                    "content": f"Received: {message.get('content', '')}",
                    "agent": "farm_agent",
                },
            }

            await ws_manager.send_personal(
                user_id or "anonymous",
                {"type": "typing", "status": False},
            )
            await ws_manager.send_personal(
                user_id or "anonymous",
                response,
            )
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, channel, user_id=user_id)
    except Exception as e:
        logger.error("Chat WS error", error=str(e))
        ws_manager.disconnect(websocket, channel, user_id=user_id)


@ws_router.websocket("/ws/alerts")
async def alerts_ws(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time alert notifications."""
    await ws_manager.connect(websocket, "alerts")
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, "alerts")
