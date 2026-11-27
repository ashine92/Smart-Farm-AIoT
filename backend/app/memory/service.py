"""
MemoryService facade orchestrating extraction, retrieval, and summarization.
"""

import logging
import uuid
from typing import Optional, Tuple, List

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.database import get_session_context
from app.memory.extractor import get_memory_extractor
from app.memory.models import AgentMemory, SessionSummary
from app.memory.policies import (
    is_single_value_subject,
    should_extract,
    validate_candidate,
)
from app.memory.repository import MemoryRepository, SessionSummaryRepository
from app.memory.retriever import MemoryRetriever
from app.memory.summarizer import SessionSummarizer
from app.models.chat_history import ChatMessage
from app.models.enums import MemoryStatus

logger = logging.getLogger(__name__)


class MemoryService:
    """Stateless orchestration facade for Agent Memory."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()

    async def retrieve_context(
        self, user_id: str, farm_id: Optional[str], query: str
    ) -> str:
        """Retrieves and formats memory context string."""
        async with get_session_context() as db:
            repo = MemoryRepository(db)
            retriever = MemoryRetriever(repo, self.settings)
            return await retriever.retrieve_formatted(
                user_id=user_id, farm_id=farm_id, query=query
            )

    async def get_session_context(
        self, session_id: str, db_history: List[ChatMessage], recent_count: int = 5
    ) -> Tuple[str, List[ChatMessage]]:
        """
        Returns (summary_text, recent_messages_list).
        Handles incremental summarization if needed.
        """
        try:
            sess_uuid = uuid.UUID(session_id)
        except ValueError:
            return "", db_history[-recent_count:]

        async with get_session_context() as db:
            summary_repo = SessionSummaryRepository(db)
            existing_summary = await summary_repo.get_by_session(sess_uuid)
            
            # Determine which messages are "new" to be summarized
            if existing_summary and existing_summary.last_message_id:
                # Find index of last summarized message
                last_idx = -1
                for i, msg in enumerate(db_history):
                    if msg.id == existing_summary.last_message_id:
                        last_idx = i
                        break
                new_msgs = db_history[last_idx + 1:] if last_idx != -1 else db_history
            else:
                new_msgs = db_history
                
            # Keep recent_count messages strictly raw, summarize the rest
            if len(new_msgs) <= recent_count:
                summary_text = existing_summary.summary_text if existing_summary else ""
                recent = db_history[-recent_count:] if len(db_history) >= recent_count else db_history
                return summary_text, recent
                
            msgs_to_summarize = new_msgs[:-recent_count]
            recent = new_msgs[-recent_count:]
            
            # Run summarizer
            summarizer = SessionSummarizer(self.settings)
            base_text = existing_summary.summary_text if existing_summary else ""
            new_text = await summarizer.summarize_incremental(base_text, msgs_to_summarize)
            
            # Save updated summary
            last_msg_summarized = msgs_to_summarize[-1]
            
            if existing_summary:
                existing_summary.summary_text = new_text
                existing_summary.last_message_id = last_msg_summarized.id
                existing_summary.message_count += len(msgs_to_summarize)
                await summary_repo.update(
                    existing_summary,
                    {"summary_text": new_text, "last_message_id": last_msg_summarized.id, "message_count": existing_summary.message_count}
                )
            else:
                user_id = db_history[0].session.user_id if db_history else None # Just fallback
                if not user_id:
                    # fetch session
                    from app.models.chat_history import ChatSession
                    sess = await db.execute(select(ChatSession).where(ChatSession.id == sess_uuid))
                    sess_obj = sess.scalars().first()
                    user_id = sess_obj.user_id if sess_obj else None
                    
                if user_id:
                    new_summary = SessionSummary(
                        session_id=sess_uuid,
                        user_id=user_id,
                        summary_text=new_text,
                        message_count=len(msgs_to_summarize),
                        last_message_id=last_msg_summarized.id,
                    )
                    await summary_repo.create(new_summary)
            
            return new_text, recent

    async def extract_and_persist(
        self,
        user_id: str,
        farm_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        message_id: Optional[str] = None,
    ) -> None:
        """Background extraction and persistence."""
        if not should_extract(user_message, assistant_response):
            return

        extractor = get_memory_extractor(self.settings)
        candidates = await extractor.extract(user_message, assistant_response)

        if not candidates:
            return

        try:
            u_id = uuid.UUID(user_id)
            f_id = uuid.UUID(farm_id) if farm_id and farm_id != "00000000-0000-0000-0000-000000000000" else None
            s_id = uuid.UUID(session_id)
            m_id = uuid.UUID(message_id) if message_id else None
        except ValueError:
            logger.error("Invalid UUIDs passed to extract_and_persist")
            return

        async with get_session_context() as db:
            repo = MemoryRepository(db)
            min_conf = getattr(self.settings, "memory_min_confidence", 0.7)

            for cand in candidates:
                # 1. Validation
                is_valid, reason = validate_candidate(cand, has_farm_id=bool(f_id), min_confidence=min_conf)
                if not is_valid:
                    logger.debug(f"Memory candidate rejected: {reason} - {cand.subject}")
                    continue

                # 2. Single/Multi value policy
                is_single = is_single_value_subject(cand.subject)
                
                # 3. Supersede logic
                supersedes_id = None
                if is_single:
                    existing = await repo.get_active_by_subject(u_id, f_id, cand.subject)
                    # Deduplication / Conflict resolution
                    if existing:
                        old_mem = existing[0] # Should only be one
                        # If exact match, skip
                        if old_mem.content == cand.content:
                            continue
                        # If new confidence >= old confidence, supersede
                        if cand.confidence >= old_mem.confidence:
                            old_mem.status = MemoryStatus.SUPERSEDED
                            supersedes_id = old_mem.id
                        else:
                            # Keep old memory
                            continue

                # 4. Create new memory
                new_mem = AgentMemory(
                    user_id=u_id,
                    farm_id=f_id,
                    memory_type=cand.memory_type,
                    subject=cand.subject,
                    content=cand.content,
                    status=MemoryStatus.ACTIVE,
                    confidence=cand.confidence,
                    source_session_id=s_id,
                    source_message_id=m_id,
                    source_excerpt=cand.source_excerpt[:200] if cand.source_excerpt else "",
                    supersedes_id=supersedes_id,
                    is_multi_value=not is_single,
                )
                
                db.add(new_mem)
                await db.flush() # flush to get new_mem.id
                
                if supersedes_id and is_single:
                    old_mem.superseded_by_id = new_mem.id
                    try:
                        from app.memory.vector_store import FarmMemoryVectorStore
                        await FarmMemoryVectorStore.get_instance().delete_memory(str(supersedes_id))
                    except Exception:
                        pass

                # Sync active memory fact into Qdrant `farm_memories` with BGE-M3 embedding
                try:
                    from app.memory.vector_store import FarmMemoryVectorStore
                    await FarmMemoryVectorStore.get_instance().upsert_memory(
                        memory_id=str(new_mem.id),
                        user_id=str(u_id),
                        farm_id=str(f_id) if f_id else None,
                        memory_type=cand.memory_type.value if hasattr(cand.memory_type, "value") else str(cand.memory_type),
                        subject=cand.subject,
                        content=cand.content,
                        confidence=cand.confidence,
                        status="active",
                    )
                except Exception as vec_sync_err:
                    logger.debug(f"Qdrant farm_memories sync deferred: {vec_sync_err}")
                    
            await db.commit()
