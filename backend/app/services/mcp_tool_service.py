"""
MCP Tool Management Service.
"""

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from app.models.mcp_tool import McpTool, ToolExecution
from app.repositories.mcp_tool_repository import McpToolRepository, ToolExecutionRepository
from app.schemas.mcp_tool import McpToolCreate, McpToolUpdate


class McpToolService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.tool_repo = McpToolRepository(db)
        self.exec_repo = ToolExecutionRepository(db)

    async def sync_tools(self, code_tools: List[Dict[str, Any]]) -> None:
        """Sync tools from code to database on startup or registration."""
        for c_tool in code_tools:
            name = c_tool["name"]
            existing = await self.tool_repo.get_by_name(name)
            if not existing:
                await self.tool_repo.create(
                    McpTool(
                        name=name,
                        description=c_tool.get("description", ""),
                        input_schema=c_tool.get("inputSchema", {}),
                        enabled=True
                    )
                )

    async def list_tools(
        self,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        enabled: Optional[bool] = None,
    ) -> Tuple[List[McpTool], int]:
        return await self.tool_repo.list_tools(page, page_size, search, enabled)

    async def get_tool(self, tool_id: str) -> McpTool:
        tool = await self.tool_repo.get_by_id(tool_id)
        if not tool:
            raise HTTPException(status_code=404, detail="Tool not found")
        return tool

    async def create_tool(self, tool_data: McpToolCreate) -> McpTool:
        existing = await self.tool_repo.get_by_name(tool_data.name)
        if existing:
            raise HTTPException(status_code=409, detail=f"Tool with name '{tool_data.name}' already exists")
            
        return await self.tool_repo.create(McpTool(**tool_data.model_dump()))

    async def update_tool(self, tool_id: str, tool_data: McpToolUpdate) -> McpTool:
        tool = await self.get_tool(tool_id)
        return await self.tool_repo.update(tool, tool_data.model_dump(exclude_unset=True))

    async def get_execution(self, execution_id: str) -> ToolExecution:
        # Here we look up by our string execution_id, which is indexed
        from sqlalchemy import select
        stmt = select(ToolExecution).where(ToolExecution.execution_id == execution_id)
        result = await self.db.execute(stmt)
        exec = result.scalar_one_or_none()
        if not exec:
            raise HTTPException(status_code=404, detail="Execution not found")
        return exec

    async def list_executions(
        self,
        page: int = 1,
        page_size: int = 20,
        tool_name: Optional[str] = None,
        status: Optional[str] = None,
        user_id: Optional[str] = None,
        farm_id: Optional[str] = None,
    ) -> Tuple[List[ToolExecution], int]:
        return await self.exec_repo.list_executions(
            page, page_size, tool_name, status, user_id, farm_id
        )
