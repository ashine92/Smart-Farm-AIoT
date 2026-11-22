"""
Dedicated Notion MCP Client implementation.
Uses Official MCP Python SDK with Streamable HTTP primary transport
and automatic SSE fallback for compatibility.
"""

import asyncio
import logging
from contextlib import AsyncExitStack
from typing import Any, Dict, List, Optional, Tuple

import httpx
from mcp.client.session import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool

logger = logging.getLogger(__name__)

NOTION_STREAMABLE_HTTP_URL = "https://mcp.notion.com/mcp"
NOTION_SSE_URL = "https://mcp.notion.com/sse"
NOTION_SSE_FALLBACK_URL = NOTION_SSE_URL


class NotionMcpClient:
    """
    Manages connection and tool calling with official hosted Notion MCP Server.
    Supports Streamable HTTP transport with Bearer token authentication.
    """

    def __init__(
        self,
        access_token: str = "",
        endpoint_url: str = NOTION_STREAMABLE_HTTP_URL,
        sse_fallback_url: str = NOTION_SSE_URL,
        timeout: float = 30.0,
    ):
        self.access_token = access_token
        self.endpoint_url = endpoint_url
        self.sse_fallback_url = sse_fallback_url
        self.timeout = timeout
        
        self._exit_stack: Optional[AsyncExitStack] = None
        self._session: Optional[ClientSession] = None
        self._http_client: Optional[httpx.AsyncClient] = None
        self._active_transport: Optional[str] = None
        self._lock = asyncio.Lock()
        self._connected = False
        self._tools_cache: List[Tool] = []
        self._workspace_info: Dict[str, Any] = {}

    def _build_headers(self, token: Optional[str] = None) -> Dict[str, str]:
        t = token or self.access_token
        return {
            "Authorization": f"Bearer {t}" if t else "",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "Farm-AI-Notion-Client/1.0",
        }
        self._lock = asyncio.Lock()
        self._connected = False
        self._workspace_info: Dict[str, Any] = {}

    @property
    def is_connected(self) -> bool:
        return self._connected and self._session is not None

    @property
    def active_transport(self) -> Optional[str]:
        return self._active_transport

    async def connect(self, token: Optional[str] = None) -> bool:
        """
        Connect to Notion MCP server using Streamable HTTP.
        Falls back to SSE if transport fails on network/handshake (NOT on 401/403 auth errors).
        """
        async with self._lock:
            if token:
                self.access_token = token

            if self.is_connected:
                return True

            if not self.access_token:
                raise ValueError("Access token is required to connect to Notion MCP server.")

            # Create authenticated HTTP client
            headers = self._build_headers()
            
            # Try 1: Streamable HTTP
            try:
                logger.info(f"Connecting to Notion MCP via Streamable HTTP: {self.endpoint_url}")
                stack = AsyncExitStack()
                http_client = await stack.enter_async_context(
                    httpx.AsyncClient(headers=headers, timeout=self.timeout)
                )
                
                read_stream, write_stream, _ = await stack.enter_async_context(
                    streamable_http_client(self.endpoint_url, http_client=http_client)
                )
                session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
                await session.initialize()
                
                self._exit_stack = stack
                self._http_client = http_client
                self._session = session
                self._active_transport = "streamable_http"
                self._connected = True
                logger.info("Successfully connected to Notion MCP via Streamable HTTP.")
                return True
                
            except httpx.HTTPStatusError as hse:
                # Do NOT fallback to SSE on 401 Unauthorized or 403 Forbidden
                if hse.response.status_code in (401, 403):
                    logger.error(f"Notion MCP authentication failed ({hse.response.status_code}). Token expired or invalid.")
                    await stack.aclose()
                    raise
                logger.warning(f"Streamable HTTP returned status error {hse.response.status_code}, attempting SSE fallback.")
                await stack.aclose()
            except Exception as e:
                err_msg = str(e).lower()
                if "401" in err_msg or "403" in err_msg or "unauthorized" in err_msg or "forbidden" in err_msg:
                    logger.error(f"Notion MCP authentication/permission failed ({e}). Aborting without SSE fallback.")
                    if stack:
                        await stack.aclose()
                    raise
                logger.warning(f"Streamable HTTP connection failed ({e}), attempting SSE fallback.")
                if stack:
                    await stack.aclose()

            # Try 2: SSE Fallback
            try:
                logger.info(f"Connecting to Notion MCP via SSE fallback: {self.sse_fallback_url}")
                stack = AsyncExitStack()
                read_stream, write_stream = await stack.enter_async_context(
                    sse_client(self.sse_fallback_url, headers=headers)
                )
                session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
                await session.initialize()
                
                self._exit_stack = stack
                self._session = session
                self._active_transport = "sse"
                self._connected = True
                logger.info("Successfully connected to Notion MCP via SSE.")
                return True
                
            except Exception as sse_err:
                logger.error(f"All Notion MCP transports failed. SSE error: {sse_err}")
                if stack:
                    await stack.aclose()
                raise ConnectionError(f"Failed to connect to Notion MCP Server: {sse_err}")

    async def disconnect(self) -> None:
        """Gracefully disconnect and release resources."""
        async with self._lock:
            if self._exit_stack:
                try:
                    await self._exit_stack.aclose()
                except Exception as e:
                    logger.warning(f"Error while closing Notion MCP session: {e}")
            self._session = None
            self._exit_stack = None
            self._http_client = None
            self._connected = False
            self._active_transport = None
            logger.info("Notion MCP Client disconnected.")

    async def list_tools(self) -> List[Tool]:
        """Discover tools from Notion MCP server."""
        if not self.is_connected:
            await self.connect()

        async with self._lock:
            try:
                res = await asyncio.wait_for(self._session.list_tools(), timeout=self.timeout)
                return res.tools
            except Exception as e:
                logger.error(f"Failed to list Notion tools: {e}")
                raise

    async def call_tool(
        self,
        name: str,
        arguments: Dict[str, Any],
        timeout: Optional[float] = None,
        token: Optional[str] = None,
    ) -> CallToolResult:
        """Call a specific tool on Notion MCP server."""
        if token and token != self.access_token:
            self.access_token = token
            if self.is_connected:
                await self.disconnect()

        if not self.is_connected:
            await self.connect(token=token)

        call_timeout = timeout or self.timeout
        async with self._lock:
            try:
                # Sanitize arguments: remove nulls if necessary
                clean_args = {k: v for k, v in arguments.items() if v is not None}
                res = await asyncio.wait_for(
                    self._session.call_tool(name=name, arguments=clean_args),
                    timeout=call_timeout,
                )
                return res
            except Exception as e:
                logger.error(f"Failed to call Notion tool '{name}': {e}")
                raise

    async def get_self_identity(self, token: Optional[str] = None) -> Dict[str, Any]:
        """Fetch caller identity and workspace using notion-get-self if supported."""
        try:
            res = await self.call_tool("notion-get-self", {}, token=token)
            for item in res.content:
                if getattr(item, "type", "") == "text" or (isinstance(item, dict) and item.get("type") == "text"):
                    import json
                    text_val = getattr(item, "text", "") or (item.get("text") if isinstance(item, dict) else "")
                    try:
                        self._workspace_info = json.loads(text_val)
                        return self._workspace_info
                    except Exception:
                        return {"raw": text_val}
        except Exception as e:
            logger.warning(f"notion-get-self not available or failed: {e}")
        return self._workspace_info

    def get_connection_status(self) -> Dict[str, Any]:
        return {
            "connected": self.is_connected,
            "is_connected": self.is_connected,
            "transport": self._active_transport or "streamable_http",
            "endpoint": self.endpoint_url if (self._active_transport == "streamable_http" or not self._active_transport) else self.sse_fallback_url,
        }
