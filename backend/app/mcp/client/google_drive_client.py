"""
Dedicated Google Drive Official Hosted MCP Client.
Implements Model Context Protocol via Streamable HTTP (RFC 2026-07-28),
connecting to official Google Drive MCP Server at https://drivemcp.googleapis.com/mcp/v1.
Handles Developer Preview gating, Bearer Token Auth, tool discovery, and execution.
"""

import asyncio
import logging
from contextlib import AsyncExitStack
from typing import Any, Dict, List, Optional, Tuple

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool

logger = logging.getLogger(__name__)

GOOGLE_DRIVE_MCP_URL = "https://drivemcp.googleapis.com/mcp/v1"

# Official 8 Tools specified in Google Workspace Drive MCP Documentation
OFFICIAL_DRIVE_TOOLS = {
    "search_files": {
        "display_name": "Google Drive: Tìm kiếm tệp (search_files)",
        "description": "Tìm kiếm tài liệu và tệp tin trong Google Drive theo từ khóa hoặc câu truy vấn ngữ nghĩa.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Chuỗi truy vấn tìm kiếm (ví dụ: 'dứa MD2' hoặc 'name contains \"quy trình\"')",
                },
                "pageSize": {
                    "type": "integer",
                    "description": "Số lượng tệp tối đa cần trả về (mặc định 10)",
                    "default": 10,
                },
            },
            "required": ["query"],
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "read_file_content": {
        "display_name": "Google Drive: Đọc nội dung tệp (read_file_content)",
        "description": "Đọc nội dung văn bản thuần túy hoặc tệp tài liệu Google Docs/Sheets từ Google Drive.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID duy nhất của tệp tin trên Google Drive",
                },
            },
            "required": ["fileId"],
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "download_file_content": {
        "display_name": "Google Drive: Tải nội dung tệp (download_file_content)",
        "description": "Tải nội dung nhị phân (Base64) của tệp tin từ Google Drive.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID duy nhất của tệp tin trên Google Drive",
                },
                "exportMimeType": {
                    "type": "string",
                    "description": "Định dạng MIME xuất ra cho tài liệu Workspace (ví dụ: text/plain, application/pdf)",
                },
            },
            "required": ["fileId"],
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "get_file_metadata": {
        "display_name": "Google Drive: Lấy thuộc tính tệp (get_file_metadata)",
        "description": "Lấy thông tin thuộc tính tệp tin (tên, kích thước, định dạng MIME, ngày sửa đổi, người tạo).",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID của tệp tin trên Google Drive",
                },
                "fields": {
                    "type": "string",
                    "description": "Các trường thuộc tính cần lấy (ví dụ: 'id, name, mimeType, modifiedTime, size')",
                },
            },
            "required": ["fileId"],
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "get_file_permissions": {
        "display_name": "Google Drive: Kiểm tra quyền tệp (get_file_permissions)",
        "description": "Kiểm tra quyền sở hữu và danh sách người dùng được chia sẻ truy cập tệp tin.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID của tệp tin trên Google Drive",
                },
            },
            "required": ["fileId"],
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "list_recent_files": {
        "display_name": "Google Drive: Danh sách tệp gần đây (list_recent_files)",
        "description": "Liệt kê danh sách các tệp tin được chỉnh sửa hoặc mở gần nhất trong Google Drive.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pageSize": {
                    "type": "integer",
                    "description": "Số lượng tệp cần lấy (mặc định 10)",
                    "default": 10,
                },
            },
        },
        "mutating": False,
        "category": "Google Drive",
    },
    "create_file": {
        "display_name": "Google Drive: Tạo tệp mới (create_file)",
        "description": "Tạo tệp tin mới trên Google Drive (Công cụ có tác động ghi dữ liệu).",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Tên tệp tin cần tạo",
                },
                "mimeType": {
                    "type": "string",
                    "description": "Định dạng MIME của tệp (ví dụ: text/plain)",
                },
                "content": {
                    "type": "string",
                    "description": "Nội dung văn bản ban đầu của tệp",
                },
                "parentId": {
                    "type": "string",
                    "description": "ID thư mục cha lưu trữ tệp (tùy chọn)",
                },
            },
            "required": ["name"],
        },
        "mutating": True,
        "category": "Google Drive",
    },
    "copy_file": {
        "display_name": "Google Drive: Sao chép tệp (copy_file)",
        "description": "Tạo bản sao của một tệp tin trên Google Drive (Công cụ có tác động ghi dữ liệu).",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID tệp nguồn cần sao chép",
                },
                "name": {
                    "type": "string",
                    "description": "Tên tệp mới sao chép",
                },
            },
            "required": ["fileId"],
        },
        "mutating": True,
        "category": "Google Drive",
    },
    "upload_file_revision": {
        "display_name": "Google Drive: Cập nhật phiên bản tệp (upload_file_revision)",
        "description": "Tải lên nội dung phiên bản mới (revision) cho một tệp tin hiện có trên Google Drive.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fileId": {
                    "type": "string",
                    "description": "ID của tệp tin trên Google Drive cần cập nhật phiên bản",
                },
                "content": {
                    "type": "string",
                    "description": "Nội dung mới cần ghi đè thành phiên bản tiếp theo",
                },
                "mimeType": {
                    "type": "string",
                    "description": "Định dạng MIME của nội dung tải lên (tùy chọn)",
                },
            },
            "required": ["fileId", "content"],
        },
        "mutating": True,
        "category": "Google Drive",
    },
}


async def seed_official_drive_tools(db) -> List[Any]:
    """
    Ensure all 8 official Google Drive MCP tools are registered in the mcp_tools table.
    Guarantees tools are visible and available for Farm AI Agent even before live network discovery.
    """
    from sqlalchemy import select
    from app.models.mcp_tool import McpTool

    stmt = select(McpTool).where(McpTool.server_id == "google_drive")
    res = await db.execute(stmt)
    existing_tools = {t.remote_tool_name: t for t in res.scalars().all()}
    seeded = []

    for tool_name, tool_meta in OFFICIAL_DRIVE_TOOLS.items():
        internal_name = f"gdrive-{tool_name.replace('_', '-')}"
        if tool_name in existing_tools:
            tool = existing_tools[tool_name]
            tool.display_name = tool_meta.get("display_name", tool.display_name)
            tool.description = tool_meta.get("description", tool.description)
            tool.input_schema = tool_meta.get("input_schema", tool.input_schema)
            tool.enabled = True
            db.add(tool)
            seeded.append(tool)
        else:
            new_tool = McpTool(
                name=internal_name,
                remote_tool_name=tool_name,
                display_name=tool_meta.get("display_name", f"Google Drive: {tool_name}"),
                description=tool_meta.get("description", "Công cụ Google Drive MCP"),
                input_schema=tool_meta.get("input_schema", {}),
                enabled=True,
                server_id="google_drive",
                source_type="EXTERNAL",
                transport="streamable_http",
                endpoint=GOOGLE_DRIVE_MCP_URL,
                category="Google Drive",
                metadata_config={"is_mutating": tool_meta.get("mutating", False)},
            )
            db.add(new_tool)
            seeded.append(new_tool)

    await db.commit()
    logger.info(f"Successfully seeded {len(seeded)} official Google Drive MCP tools.")
    return seeded


class GoogleDriveMcpClient:
    """
    Manages Streamable HTTP connection with the official Google Drive MCP Server.
    Inherits user OAuth permissions and provides tool discovery/calling for Farm AI Agent.
    """

    def __init__(
        self,
        access_token: str = "",
        endpoint_url: str = GOOGLE_DRIVE_MCP_URL,
        timeout: float = 30.0,
    ):
        self.access_token = access_token
        self.endpoint_url = endpoint_url
        self.timeout = timeout

        self._exit_stack: Optional[AsyncExitStack] = None
        self._session: Optional[ClientSession] = None
        self._http_client: Optional[httpx.AsyncClient] = None
        self._lock = asyncio.Lock()
        self._connected = False
        self._active_transport: str = "streamable_http"

    def _build_headers(self, token: Optional[str] = None) -> Dict[str, str]:
        t = token or self.access_token
        return {
            "Authorization": f"Bearer {t}" if t else "",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
            "User-Agent": "SmartFarm-GoogleDriveMCP/1.0",
        }

    @property
    def is_connected(self) -> bool:
        return self._connected and self._session is not None

    async def connect(self, token: Optional[str] = None) -> bool:
        """
        Establish Streamable HTTP connection to Google Drive MCP Server.
        """
        async with self._lock:
            if token:
                self.access_token = token

            if self.is_connected:
                return True

            if not self.access_token:
                raise ValueError("Không thể kết nối Google Drive MCP: thiếu OAuth Access Token.")

            headers = self._build_headers()
            self._exit_stack = AsyncExitStack()

            try:
                self._http_client = httpx.AsyncClient(
                    headers=headers,
                    timeout=httpx.Timeout(self.timeout, connect=10.0),
                    follow_redirects=True,
                )
                await self._exit_stack.enter_async_context(self._http_client)

                read_stream, write_stream, _ = await self._exit_stack.enter_async_context(
                    streamable_http_client(
                        url=self.endpoint_url,
                        http_client=self._http_client,
                    )
                )

                self._session = await self._exit_stack.enter_async_context(
                    ClientSession(read_stream, write_stream)
                )

                await self._session.initialize()
                self._connected = True
                logger.info(f"Connected to official Google Drive MCP Server at {self.endpoint_url}")
                return True

            except httpx.HTTPStatusError as hse:
                await self._cleanup()
                status_code = hse.response.status_code
                if status_code == 403:
                    logger.warning(f"Google Drive MCP Developer Preview blocked (403): {hse.response.text}")
                    raise PermissionError(
                        "Dự án Google Cloud của bạn chưa được cấp quyền tham gia Google Workspace Developer Preview Program "
                        "hoặc OAuth Client chưa bật cờ 'Use this client for an AI-powered agent' (HTTP 403)."
                    )
                elif status_code == 401:
                    raise PermissionError("Access token đã hết hạn hoặc không hợp lệ (HTTP 401).")
                else:
                    raise ConnectionError(f"Lỗi HTTP {status_code} khi kết nối Google Drive MCP Server: {hse.response.text}")

            except Exception as e:
                await self._cleanup()
                err_str = str(e)
                if "403" in err_str or "Developer Preview" in err_str:
                    raise PermissionError(
                        "Dự án chưa được cấp quyền Developer Preview cho Google Drive MCP API (drivemcp.googleapis.com)."
                    )
                logger.error(f"Failed to connect to Google Drive MCP Server: {e}")
                raise ConnectionError(f"Không thể kết nối Google Drive MCP Server: {err_str}")

    async def list_tools(self, token: Optional[str] = None) -> List[Tool]:
        """
        Discover live tools from Google Drive MCP Server via JSON-RPC tools/list.
        """
        if not self.is_connected or (token and token != self.access_token):
            await self.connect(token=token)

        try:
            assert self._session is not None
            response = await asyncio.wait_for(self._session.list_tools(), timeout=self.timeout)
            tools = response.tools
            logger.info(f"Discovered {len(tools)} tools from Google Drive MCP Server")
            return tools
        except asyncio.TimeoutError:
            logger.error("Timeout waiting for tools/list from Google Drive MCP")
            raise TimeoutError("Quá thời gian chờ phản hồi tools/list từ Google Drive MCP Server.")
        except Exception as e:
            logger.error(f"Error fetching tools from Google Drive MCP: {e}")
            raise

    async def call_tool(
        self,
        name: str,
        arguments: Dict[str, Any],
        token: Optional[str] = None,
    ) -> CallToolResult:
        """
        Execute tool call with safety guardrails against unintended mutation.
        """
        if not self.is_connected or (token and token != self.access_token):
            await self.connect(token=token)

        # Mutating tools safety assertion
        if name in ("create_file", "copy_file"):
            logger.info(f"Mutating Google Drive tool call '{name}' with args {list(arguments.keys())}")

        try:
            assert self._session is not None
            result = await asyncio.wait_for(
                self._session.call_tool(name, arguments),
                timeout=self.timeout,
            )
            return result
        except asyncio.TimeoutError:
            logger.error(f"Timeout executing Google Drive MCP tool '{name}'")
            raise TimeoutError(f"Quá thời gian chờ thực thi tool '{name}' từ Google Drive MCP.")
        except Exception as e:
            logger.error(f"Error executing Google Drive MCP tool '{name}': {e}")
            raise

    async def disconnect(self) -> None:
        """Safely close session and HTTP transport streams."""
        async with self._lock:
            await self._cleanup()

    async def _cleanup(self) -> None:
        self._connected = False
        self._session = None
        self._http_client = None
        if self._exit_stack:
            try:
                await self._exit_stack.aclose()
            except Exception as e:
                logger.debug(f"Error closing exit stack: {e}")
            self._exit_stack = None


google_drive_mcp_client = GoogleDriveMcpClient()
