"""
Memory Retrieval logic.
"""

import logging
import uuid
from typing import Optional, List

from app.core.config import Settings
from app.memory.repository import MemoryRepository
from app.models.enums import MemoryType

logger = logging.getLogger(__name__)


class MemoryRetriever:
    """Retrieves and formats context from agent memories."""

    def __init__(self, repository: MemoryRepository, settings: Settings):
        self.repository = repository
        self.settings = settings

    async def retrieve_formatted(
        self,
        user_id: str,
        farm_id: Optional[str],
        query: str,
    ) -> str:
        """
        Retrieves relevant memories and formats them into a context string
        for LLM prompt injection.
        """
        try:
            user_uuid = uuid.UUID(user_id)
            farm_uuid = uuid.UUID(farm_id) if farm_id else None
        except ValueError:
            logger.error("Invalid UUID provided to memory retrieval")
            return ""

        limit = getattr(self.settings, "memory_retrieval_limit", 5)

        try:
            memories = await self.repository.search(
                user_id=user_uuid,
                farm_id=farm_uuid,
                query=query,
                limit=limit
            )
            
            if not memories:
                return ""
                
            lines = ["## 🧠 Bộ nhớ ngữ cảnh (Memory)"]
            for m in memories:
                # Add source tag if needed, but keeping it simple for the prompt
                lines.append(f"- [{m.memory_type.value.upper()}] {m.subject}: {m.content} (Độ tin cậy: {m.confidence:.2f})")
                
            return "\n".join(lines)
            
        except Exception as e:
            logger.error(f"Memory retrieval failed: {e}")
            return ""
