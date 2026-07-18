"""
WebSocket connection manager for real-time communication.
"""

import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import WebSocket

from app.core.logging import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    """Manages WebSocket connections and message broadcasting."""

    def __init__(self) -> None:
        self._active_connections: Dict[str, List[WebSocket]] = {}
        self._user_connections: Dict[str, WebSocket] = {}

    async def connect(
        self,
        websocket: WebSocket,
        channel: str = "general",
        user_id: Optional[str] = None,
    ) -> None:
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        if channel not in self._active_connections:
            self._active_connections[channel] = []
        self._active_connections[channel].append(websocket)
        if user_id:
            self._user_connections[user_id] = websocket
        logger.info(
            "WebSocket connected",
            channel=channel,
            user_id=user_id,
        )

    def disconnect(
        self,
        websocket: WebSocket,
        channel: str = "general",
        user_id: Optional[str] = None,
    ) -> None:
        """Remove a WebSocket connection."""
        if channel in self._active_connections:
            if websocket in self._active_connections[channel]:
                self._active_connections[channel].remove(websocket)
        if user_id and user_id in self._user_connections:
            del self._user_connections[user_id]
        logger.info(
            "WebSocket disconnected",
            channel=channel,
            user_id=user_id,
        )

    async def send_personal(
        self, user_id: str, message: Dict[str, Any]
    ) -> None:
        """Send a message to a specific user."""
        websocket = self._user_connections.get(user_id)
        if websocket:
            try:
                await websocket.send_json(message)
            except Exception:
                self.disconnect(websocket, user_id=user_id)

    async def broadcast(
        self, channel: str, message: Dict[str, Any]
    ) -> None:
        """Broadcast a message to all connections in a channel."""
        connections = self._active_connections.get(channel, [])
        disconnected: List[WebSocket] = []
        for websocket in connections:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)
        for ws in disconnected:
            connections.remove(ws)

    async def broadcast_all(self, message: Dict[str, Any]) -> None:
        """Broadcast a message to all connected clients."""
        for channel in self._active_connections:
            await self.broadcast(channel, message)

    @property
    def active_count(self) -> int:
        """Total number of active connections."""
        return sum(len(conns) for conns in self._active_connections.values())


# Global connection manager instance
ws_manager = ConnectionManager()
