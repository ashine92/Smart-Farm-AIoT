"""
WebSocket connection manager with Redis Pub/Sub support for distributed broadcasting.
"""

import asyncio
import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import WebSocket
import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    """Manages WebSocket connections and distributed message broadcasting via Redis Pub/Sub."""

    def __init__(self) -> None:
        self._active_connections: Dict[str, List[WebSocket]] = {}
        self._user_connections: Dict[str, WebSocket] = {}
        self._redis: Optional[aioredis.Redis] = None
        self._pubsub: Optional[aioredis.client.PubSub] = None
        self._listener_task: Optional[asyncio.Task] = None
        self._is_running: bool = False

    async def start(self) -> None:
        """Initialize Redis connection and start Pub/Sub background listener."""
        settings = get_settings()
        self._is_running = True
        try:
            self._redis = aioredis.from_url(
                settings.effective_redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            # Test ping
            await self._redis.ping()
            self._pubsub = self._redis.pubsub()
            await self._pubsub.psubscribe("smartfarm:*")
            self._listener_task = asyncio.create_task(self._redis_listener())
            logger.info("WebSocket Redis Pub/Sub initialized successfully", url=settings.effective_redis_url)
        except Exception as e:
            logger.warning(
                "Redis Pub/Sub unavailable, falling back to in-memory WebSocket manager",
                error=str(e),
            )
            self._redis = None
            self._pubsub = None

    async def stop(self) -> None:
        """Gracefully stop Redis listener and close connections."""
        self._is_running = False
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        if self._pubsub:
            try:
                await self._pubsub.punsubscribe("smartfarm:*")
                await self._pubsub.close()
            except Exception:
                pass
        if self._redis:
            try:
                await self._redis.close()
            except Exception:
                pass
        logger.info("WebSocket connection manager stopped")

    async def _redis_listener(self) -> None:
        """Background task listening for Redis Pub/Sub messages."""
        while self._is_running and self._pubsub:
            try:
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=1.0
                )
                if message and message.get("type") == "pmessage":
                    raw_channel = message.get("channel", "")
                    # Extract channel name: smartfarm:telemetry:1 -> telemetry:1
                    channel = raw_channel.replace("smartfarm:", "", 1)
                    raw_data = message.get("data")
                    if raw_data:
                        try:
                            parsed_data = json.loads(raw_data)
                            await self._broadcast_local(channel, parsed_data)
                        except json.JSONDecodeError:
                            logger.warning("Received invalid JSON from Redis channel", channel=channel)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in Redis Pub/Sub listener loop", error=str(e))
                await asyncio.sleep(1)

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
        """Send a message to a specific user (local client or published via Redis)."""
        websocket = self._user_connections.get(user_id)
        if websocket:
            try:
                await websocket.send_json(message)
            except Exception:
                self.disconnect(websocket, user_id=user_id)
        elif self._redis:
            # If user is connected to another worker, publish to user channel
            try:
                await self._redis.publish(
                    f"smartfarm:user:{user_id}",
                    json.dumps(message),
                )
            except Exception as e:
                logger.error("Failed to publish user message to Redis", user_id=user_id, error=str(e))

    async def _broadcast_local(
        self, channel: str, message: Dict[str, Any]
    ) -> None:
        """Deliver a message to all locally connected WebSockets in a channel."""
        connections = self._active_connections.get(channel, [])
        disconnected: List[WebSocket] = []
        for websocket in list(connections):
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)
        for ws in disconnected:
            if ws in connections:
                connections.remove(ws)

    async def broadcast(
        self, channel: str, message: Dict[str, Any]
    ) -> None:
        """Broadcast a message across all workers via Redis Pub/Sub (or locally if Redis is off)."""
        if self._redis:
            try:
                await self._redis.publish(
                    f"smartfarm:{channel}",
                    json.dumps(message),
                )
                return
            except Exception as e:
                logger.warning("Redis publish failed, broadcasting locally", error=str(e))

        # Fallback local broadcast
        await self._broadcast_local(channel, message)

    async def broadcast_all(self, message: Dict[str, Any]) -> None:
        """Broadcast a message to all connected channels."""
        if self._redis:
            for channel in list(self._active_connections.keys()):
                await self.broadcast(channel, message)
        else:
            for channel in list(self._active_connections.keys()):
                await self._broadcast_local(channel, message)

    @property
    def active_count(self) -> int:
        """Total number of active connections on this worker."""
        return sum(len(conns) for conns in self._active_connections.values())


# Global connection manager instance
ws_manager = ConnectionManager()
