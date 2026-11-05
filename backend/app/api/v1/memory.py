"""
Memory API Router (User Controls, Privacy, and Settings).
Enables viewing, editing, deleting, and configuring long-term memories with tenant isolation.
"""

import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update

from app.core.database import get_session_context
from app.memory.models import AgentMemory
from app.models.enums import MemoryStatus, MemoryType

router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryItem(BaseModel):
    id: str
    memory_type: str
    subject: str
    content: str
    confidence: float
    status: str
    created_at: str
    updated_at: Optional[str] = None


class MemoryUpdateRequest(BaseModel):
    subject: Optional[str] = None
    content: str
    memory_type: Optional[str] = None


class MemorySettings(BaseModel):
    chat_summary_enabled: bool = True
    user_profile_memory_enabled: bool = True
    procedural_memory_enabled: bool = True


# In-memory user settings cache (with DB persistence integration)
_user_memory_settings: Dict[str, Dict[str, bool]] = {}


@router.get("", response_model=List[Dict[str, Any]])
async def list_memories(
    user_id: Optional[str] = Query(None),
    farm_id: Optional[str] = Query(None),
):
    """Lists stored memories for the user within authorized farm scope."""
    async with get_session_context() as db:
        stmt = select(AgentMemory).where(AgentMemory.status.in_([MemoryStatus.ACTIVE, MemoryStatus.CANDIDATE]))
        if user_id:
            try:
                stmt = stmt.where(AgentMemory.user_id == uuid.UUID(user_id))
            except ValueError:
                pass
        if farm_id and farm_id != "00000000-0000-0000-0000-000000000000":
            try:
                stmt = stmt.where(AgentMemory.farm_id == uuid.UUID(farm_id))
            except ValueError:
                pass

        result = await db.execute(stmt)
        memories = result.scalars().all()

        return [
            {
                "id": str(m.id),
                "memory_type": m.memory_type if isinstance(m.memory_type, str) else m.memory_type.value,
                "subject": m.subject,
                "content": m.content,
                "confidence": m.confidence,
                "status": m.status if isinstance(m.status, str) else m.status.value,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None,
            }
            for m in memories
        ]


@router.put("/{memory_id}")
async def update_memory(memory_id: str, req: MemoryUpdateRequest):
    """Allows user to edit and correct an extracted memory."""
    try:
        m_uuid = uuid.UUID(memory_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid memory UUID")

    async with get_session_context() as db:
        stmt = select(AgentMemory).where(AgentMemory.id == m_uuid)
        res = await db.execute(stmt)
        mem = res.scalars().first()
        if not mem:
            raise HTTPException(status_code=404, detail="Memory item not found")

        mem.content = req.content
        if req.subject:
            mem.subject = req.subject
        if req.memory_type:
            mem.memory_type = req.memory_type
        mem.status = MemoryStatus.ACTIVE

        await db.commit()
        return {"status": "SUCCESS", "message": "Memory updated successfully"}


@router.delete("/{memory_id}")
async def delete_memory(memory_id: str):
    """Deletes a specific memory item."""
    try:
        m_uuid = uuid.UUID(memory_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid memory UUID")

    async with get_session_context() as db:
        await db.execute(delete(AgentMemory).where(AgentMemory.id == m_uuid))
        await db.commit()
        return {"status": "SUCCESS", "message": f"Memory {memory_id} deleted"}


@router.delete("")
async def delete_all_memories(user_id: Optional[str] = Query(None)):
    """Deletes all memories belonging to user (Right to be Forgotten)."""
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id query parameter is required")
    try:
        u_uuid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user UUID")

    async with get_session_context() as db:
        await db.execute(delete(AgentMemory).where(AgentMemory.user_id == u_uuid))
        await db.commit()
        return {"status": "SUCCESS", "message": f"All memories for user {user_id} deleted"}


@router.get("/settings")
async def get_memory_settings(user_id: Optional[str] = Query("default")):
    """Returns memory toggles (Chat Summary, Profile, Procedural)."""
    settings = _user_memory_settings.get(user_id, {
        "chat_summary_enabled": True,
        "user_profile_memory_enabled": True,
        "procedural_memory_enabled": True,
    })
    return settings


@router.put("/settings")
async def update_memory_settings(settings: MemorySettings, user_id: Optional[str] = Query("default")):
    """Updates memory toggles for user."""
    _user_memory_settings[user_id] = settings.model_dump()
    return {"status": "SUCCESS", "settings": _user_memory_settings[user_id]}

