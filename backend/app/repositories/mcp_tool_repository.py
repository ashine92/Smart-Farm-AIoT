"""
Repositories for MCP Tool Management.
"""

from typing import Optional, List, Tuple
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mcp_tool import McpTool, ToolExecution
from app.repositories.base import BaseRepository


class McpToolRepository(BaseRepository[McpTool]):
    model = McpTool
    
    def __init__(self, db: AsyncSession):
        super().__init__(db)
        
    async def get_by_name(self, name: str) -> Optional[McpTool]:
        stmt = select(McpTool).where(McpTool.name == name)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_tools(
        self,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        enabled: Optional[bool] = None,
    ) -> Tuple[List[McpTool], int]:
        stmt = select(McpTool)
        
        if search:
            stmt = stmt.where(McpTool.name.ilike(f"%{search}%") | McpTool.description.ilike(f"%{search}%"))
            
        if enabled is not None:
            stmt = stmt.where(McpTool.enabled == enabled)
            
        total_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self.db.scalar(total_stmt) or 0
        
        stmt = stmt.order_by(McpTool.name).offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        return list(result.scalars().all()), total


class ToolExecutionRepository(BaseRepository[ToolExecution]):
    model = ToolExecution
    
    def __init__(self, db: AsyncSession):
        super().__init__(db)

    async def list_executions(
        self,
        page: int = 1,
        page_size: int = 20,
        tool_name: Optional[str] = None,
        status: Optional[str] = None,
        user_id: Optional[str] = None,
        farm_id: Optional[str] = None,
    ) -> Tuple[List[ToolExecution], int]:
        stmt = select(ToolExecution)
        
        if tool_name:
            stmt = stmt.where(ToolExecution.tool_name == tool_name)
        if status:
            stmt = stmt.where(ToolExecution.status == status)
        if user_id:
            stmt = stmt.where(ToolExecution.user_id == user_id)
        if farm_id:
            stmt = stmt.where(ToolExecution.farm_id == farm_id)
            
        total_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self.db.scalar(total_stmt) or 0
        
        stmt = stmt.order_by(desc(ToolExecution.started_at)).offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        return list(result.scalars().all()), total
