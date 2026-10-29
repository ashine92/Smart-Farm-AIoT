"""
CRUD Service for MCP Servers.
"""

from typing import List, Tuple, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mcp_server import McpServer
import ipaddress
from urllib.parse import urlparse
from pydantic import BaseModel

class McpServerCreate(BaseModel):
    name: str
    description: Optional[str] = None
    transport: str
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[list] = None
    env: Optional[dict] = None

class McpServerUpdate(BaseModel):
    description: Optional[str] = None
    transport: Optional[str] = None
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[list] = None
    env: Optional[dict] = None
    enabled: Optional[bool] = None

TRUSTED_STDIO_SERVERS = {
    "node": {
        "command": "node",
        "allowed_args_prefixes": ["/opt/mcp/", "./scripts/"],
        "allowed": True
    },
    "python": {
        "command": "python",
        "allowed_args_prefixes": ["/opt/mcp/", "./scripts/", "-m", "mcp_server"],
        "allowed": True
    },
    "npx": {
        "command": "npx",
        "allowed_args_prefixes": ["-y", "@modelcontextprotocol/"],
        "allowed": True
    }
}

def validate_stdio_command(command: str, args: list):
    """Validate STDIO command against allowlist to prevent arbitrary execution."""
    if not command:
        return
    if command not in TRUSTED_STDIO_SERVERS:
        raise ValueError(f"Command '{command}' is not in the trusted allowlist.")
        
    config = TRUSTED_STDIO_SERVERS[command]
    if not config.get("allowed", False):
        raise ValueError(f"Command '{command}' is disabled.")
        
    allowed_prefixes = config.get("allowed_args_prefixes", [])
    if allowed_prefixes and args:
        for arg in args:
            if arg.startswith("-") and arg not in ["-y", "-m"]: # basic flags
                continue
            is_valid = any(arg.startswith(prefix) for prefix in allowed_prefixes)
            if not is_valid:
                raise ValueError(f"Argument '{arg}' is not allowed for command '{command}'.")

def validate_ssrf_url(url_str: str):
    """Basic SSRF protection for endpoint URLs."""
    if not url_str:
        return
    parsed = urlparse(url_str)
    if parsed.scheme not in ["http", "https"]:
        raise ValueError("Only HTTP/HTTPS schemes are allowed.")
        
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Invalid URL.")
        
    # Prevent localhost/loopback
    if hostname in ["localhost", "127.0.0.1", "0.0.0.0", "::1"]:
        raise ValueError("Localhost and loopback addresses are blocked for external connections.")
        
    # Prevent metadata endpoints (169.254.169.254)
    if hostname == "169.254.169.254":
        raise ValueError("Cloud metadata endpoints are blocked.")
        
    is_ip = False
    try:
        ip = ipaddress.ip_address(hostname)
        is_ip = True
    except ValueError:
        # Not an IP, it's a domain name. Domain name resolution validation 
        # should ideally be done at connection time to prevent DNS rebinding, 
        # but we do basic checks here.
        pass
        
    if is_ip:
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            raise ValueError(f"IP address {hostname} is blocked by SSRF policy.")

class McpServerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_servers(self, page: int = 1, page_size: int = 20) -> Tuple[List[McpServer], int]:
        offset = (page - 1) * page_size
        stmt = select(McpServer).order_by(McpServer.created_at.desc()).offset(offset).limit(page_size)
        total_stmt = select(func.count(McpServer.id))
        
        result = await self.db.execute(stmt)
        total = await self.db.scalar(total_stmt)
        return list(result.scalars().all()), total or 0

    async def get_server(self, server_id: str) -> Optional[McpServer]:
        stmt = select(McpServer).where(McpServer.id == UUID(server_id))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_server(self, data: McpServerCreate) -> McpServer:
        if data.transport == "stdio":
            validate_stdio_command(data.command, data.args)
        elif data.transport in ("sse", "streamable_http", "http"):
            validate_ssrf_url(data.endpoint_url)
            
        server = McpServer(
            name=data.name,
            description=data.description,
            transport=data.transport,
            endpoint_url=data.endpoint_url,
            command=data.command,
            args=data.args,
            env=data.env,
            enabled=True,
            connection_status="DISCONNECTED"
        )
        self.db.add(server)
        await self.db.commit()
        await self.db.refresh(server)
        return server

    async def update_server(self, server_id: str, data: McpServerUpdate) -> McpServer:
        server = await self.get_server(server_id)
        if not server:
            raise ValueError("Server not found")
            
        update_data = data.model_dump(exclude_unset=True)
        
        # Validation
        transport = update_data.get("transport", server.transport)
        if transport == "stdio":
            command = update_data.get("command", server.command)
            args = update_data.get("args", server.args)
            validate_stdio_command(command, args)
        elif transport in ("sse", "streamable_http", "http"):
            endpoint = update_data.get("endpoint_url", server.endpoint_url)
            validate_ssrf_url(endpoint)
            
        for key, value in update_data.items():
            setattr(server, key, value)
            
        self.db.add(server)
        await self.db.commit()
        await self.db.refresh(server)
        return server

    async def update_connection_status(self, server_id: str, status: str, error: Optional[str] = None, discovered: bool = False):
        server = await self.get_server(server_id)
        if server:
            server.connection_status = status
            server.last_error = error
            now = datetime.utcnow()
            if status == "CONNECTED":
                server.last_connected_at = now
            if discovered:
                server.last_discovered_at = now
            self.db.add(server)
            await self.db.commit()
