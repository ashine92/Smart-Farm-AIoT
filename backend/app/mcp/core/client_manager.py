"""
MCP Client Manager for routing to external MCP Servers.
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List
from contextlib import AsyncExitStack

from mcp.client.session import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool
import httpx

from app.core.database import get_session_context
from app.services.mcp_server_service import McpServerService

logger = logging.getLogger(__name__)


class McpConnection:
    def __init__(self, server_id: str, session: ClientSession, exit_stack: AsyncExitStack):
        self.server_id = server_id
        self.session = session
        self.exit_stack = exit_stack
        self.lock = asyncio.Lock()
        
    async def close(self):
        await self.exit_stack.aclose()


class McpClientManager:
    """Manages connections to external MCP servers and routes tool execution."""
    
    def __init__(self):
        self._connections: Dict[str, McpConnection] = {}
        self._lock = asyncio.Lock()

    async def get_or_create_connection(self, server_id: str) -> McpConnection:
        async with self._lock:
            if server_id in self._connections:
                return self._connections[server_id]
                
            # Need to connect
            return await self._connect(server_id)
            
    async def _connect(self, server_id: str) -> McpConnection:
        async with get_session_context() as db:
            service = McpServerService(db)
            server = await service.get_server(server_id)
            
            if not server:
                raise ValueError(f"Server {server_id} not found")
                
            if not server.enabled:
                raise ValueError(f"Server {server_id} is disabled")
                
            exit_stack = AsyncExitStack()
            
            try:
                if server.transport == "stdio":
                    if not server.command:
                        raise ValueError(f"Server {server_id} transport is stdio but command is missing")
                        
                    params = StdioServerParameters(
                        command=server.command,
                        args=server.args or [],
                        env=server.env
                    )
                    
                    read_stream, write_stream = await exit_stack.enter_async_context(
                        stdio_client(params)
                    )
                elif server.transport == "sse":
                    if not server.endpoint_url:
                        raise ValueError(f"Server {server_id} transport is sse but endpoint_url is missing")
                        
                    read_stream, write_stream = await exit_stack.enter_async_context(
                        sse_client(server.endpoint_url)
                    )
                elif server.transport in ("streamable_http", "http"):
                    if not server.endpoint_url:
                        raise ValueError(f"Server {server_id} transport is {server.transport} but endpoint_url is missing")
                    
                    headers = {"User-Agent": "FarmAI-MCPClient/1.0"}
                    if server.env:
                        for k, v in server.env.items():
                            if k.upper() in ("AUTHORIZATION", "TOKEN", "BEARER_TOKEN", "NOTION_TOKEN"):
                                headers["Authorization"] = v if v.startswith("Bearer ") else f"Bearer {v}"
                            elif k.upper().startswith("HEADER_"):
                                headers[k[7:]] = v
                                
                    http_client = await exit_stack.enter_async_context(
                        httpx.AsyncClient(headers=headers, timeout=30.0)
                    )
                    read_stream, write_stream, _ = await exit_stack.enter_async_context(
                        streamable_http_client(server.endpoint_url, http_client=http_client)
                    )
                else:
                    raise ValueError(f"Unsupported transport: {server.transport}")
                    
                session = await exit_stack.enter_async_context(ClientSession(read_stream, write_stream))
                await session.initialize()
                
                conn = McpConnection(server_id, session, exit_stack)
                self._connections[server_id] = conn
                
                await service.update_connection_status(server_id, "CONNECTED")
                return conn
                
            except Exception as e:
                await exit_stack.aclose()
                logger.error(f"Failed to connect to MCP server {server.name}: {e}")
                await service.update_connection_status(server_id, "ERROR", error=str(e))
                raise

    async def discover_tools(self, server_id: str) -> List[Tool]:
        """Discover tools from an external server and sync to DB."""
        conn = await self.get_or_create_connection(server_id)
        
        async with conn.lock:
            try:
                # Need to add timeout here in production to prevent hanging
                result = await asyncio.wait_for(conn.session.list_tools(), timeout=10.0)
                tools = result.tools
                
                # Sync to DB
                async with get_session_context() as db:
                    from app.services.mcp_tool_service import McpToolService
                    from app.schemas.mcp_tool import McpToolCreate
                    from sqlalchemy import select
                    from app.models.mcp_tool import McpTool
                    
                    tool_service = McpToolService(db)
                    
                    # Fetch existing tools for this server
                    stmt = select(McpTool).where(McpTool.server_id == server_id)
                    existing_result = await db.execute(stmt)
                    existing_tools = {t.remote_tool_name: t for t in existing_result.scalars().all() if t.remote_tool_name}
                    
                    for t in tools:
                        if t.name in existing_tools:
                            # Update existing
                            db_tool = existing_tools[t.name]
                            db_tool.description = t.description or "No description"
                            db_tool.input_schema = t.inputSchema
                            db.add(db_tool)
                        else:
                            # Create new
                            # Map external name to an internal unique name to avoid collision
                            internal_name = f"ext_{server_id[:8]}_{t.name}"
                            new_tool = McpTool(
                                name=internal_name,
                                remote_tool_name=t.name,
                                display_name=t.name,
                                description=t.description or "No description",
                                input_schema=t.inputSchema,
                                enabled=False,  # default disabled for security
                                server_id=server_id,
                                source_type="EXTERNAL"
                            )
                            db.add(new_tool)
                            
                    await db.commit()
                    
                    # Update status
                    server_service = McpServerService(db)
                    await server_service.update_connection_status(server_id, "CONNECTED", discovered=True)
                    
                return tools
            except Exception as e:
                async with get_session_context() as db:
                    server_service = McpServerService(db)
                    await server_service.update_connection_status(server_id, "ERROR", error=str(e))
                raise

    async def call_tool(self, server_id: str, tool_name: str, arguments: Dict[str, Any], timeout: float = 30.0) -> CallToolResult:
        """Call a tool on the external server."""
        conn = await self.get_or_create_connection(server_id)
        
        async with conn.lock:
            try:
                result = await asyncio.wait_for(
                    conn.session.call_tool(tool_name, arguments),
                    timeout=timeout
                )
                return result
            except asyncio.TimeoutError:
                raise TimeoutError(f"Timeout executing remote tool {tool_name}")
            except Exception as e:
                # If connection dropped, we might want to evict it
                logger.error(f"Error calling remote tool {tool_name}: {e}")
                raise

    async def disconnect(self, server_id: str):
        """Disconnect and cleanup a connection."""
        async with self._lock:
            if server_id in self._connections:
                conn = self._connections.pop(server_id)
                await conn.close()
                async with get_session_context() as db:
                    service = McpServerService(db)
                    await service.update_connection_status(server_id, "DISCONNECTED")


# Global instance
mcp_client_manager = McpClientManager()
