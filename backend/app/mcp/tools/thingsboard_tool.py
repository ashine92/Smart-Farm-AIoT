"""
ThingsBoard Tool - IoT platform integration through MCP.
"""

import logging
from typing import Any, Dict, Optional

import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class ThingsBoardClient:
    """ThingsBoard REST API client."""

    def __init__(self) -> None:
        settings = get_settings()
        self.host = settings.thingsboard_host
        self.port = settings.thingsboard_port
        self.username = settings.thingsboard_username
        self.password = settings.thingsboard_password
        self.base_url = f"http://{self.host}:{self.port}"
        self._token: Optional[str] = None

    async def _get_token(self) -> str:
        """Authenticate and get JWT token."""
        if self._token:
            return self._token
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self.base_url}/api/auth/login",
                json={"username": self.username, "password": self.password},
            )
            response.raise_for_status()
            self._token = response.json()["token"]
        return self._token

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Make authenticated request to ThingsBoard."""
        token = await self._get_token()
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.request(
                method,
                f"{self.base_url}{path}",
                headers={"X-Authorization": f"Bearer {token}"},
                **kwargs,
            )
            response.raise_for_status()
            return response.json() if response.content else None


_tb_client = ThingsBoardClient()


async def get_telemetry(
    device_id: str,
    keys: Optional[str] = None,
) -> MCPToolResult:
    """Get latest device telemetry from ThingsBoard."""
    try:
        params: Dict[str, str] = {}
        if keys:
            params["keys"] = keys

        data = await _tb_client._request(
            "GET",
            f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries",
            params=params,
        )
        return MCPToolResult.json_result(data)
    except Exception as e:
        logger.error(f"ThingsBoard telemetry error: {e}")
        return MCPToolResult.error(f"ThingsBoard error: {str(e)}")


async def send_command(
    device_id: str,
    command: str,
    params: Optional[Dict[str, Any]] = None,
) -> MCPToolResult:
    """Send RPC command to a device via ThingsBoard."""
    try:
        data = await _tb_client._request(
            "POST",
            f"/api/rpc/oneway/{device_id}",
            json={"method": command, "params": params or {}},
        )
        return MCPToolResult.json_result({"status": "sent", "command": command})
    except Exception as e:
        logger.error(f"ThingsBoard command error: {e}")
        return MCPToolResult.error(f"Command failed: {str(e)}")


async def get_devices_tb() -> MCPToolResult:
    """Get all devices from ThingsBoard."""
    try:
        data = await _tb_client._request(
            "GET",
            "/api/tenant/devices",
            params={"pageSize": 100, "page": 0},
        )
        return MCPToolResult.json_result(data)
    except Exception as e:
        return MCPToolResult.error(f"ThingsBoard error: {str(e)}")


def register_thingsboard_tools() -> None:
    """Register ThingsBoard tools."""
    tool_registry.register(
        name="thingsboard.get_telemetry",
        description="Get device telemetry from ThingsBoard IoT platform",
        handler=get_telemetry,
        input_schema=ToolInputSchema(
            properties={
                "device_id": {"type": "string", "description": "ThingsBoard device ID"},
                "keys": {"type": "string", "description": "Telemetry keys (comma-separated)"},
            },
            required=["device_id"],
        ),
    )
    tool_registry.register(
        name="thingsboard.send_command",
        description="Send a control command to an IoT device via ThingsBoard",
        handler=send_command,
        input_schema=ToolInputSchema(
            properties={
                "device_id": {"type": "string", "description": "Device ID"},
                "command": {"type": "string", "description": "Command name"},
                "params": {"type": "object", "description": "Command parameters"},
            },
            required=["device_id", "command"],
        ),
    )
    tool_registry.register(
        name="thingsboard.get_devices",
        description="List all devices on the ThingsBoard platform",
        handler=get_devices_tb,
        input_schema=ToolInputSchema(),
    )
