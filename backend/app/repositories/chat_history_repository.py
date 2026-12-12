"""
Chat history repository – conversation session and message queries.
"""

import uuid
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.chat_history import ChatMessage, ChatSession
from app.repositories.base import BaseRepository


class ChatSessionRepository(BaseRepository[ChatSession]):
    """Repository for ChatSession model."""

    model = ChatSession

    async def get_by_user(
        self,
        user_id: uuid.UUID,
        *,
        active_only: bool = True,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[ChatSession]:
        """List sessions for a user, newest first."""
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)
        if active_only:
            stmt = stmt.where(ChatSession.is_active.is_(True))
        stmt = (
            stmt.order_by(ChatSession.updated_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_with_messages(
        self, session_id: uuid.UUID,
    ) -> Optional[ChatSession]:
        """Load a session along with its messages (eager via selectin)."""
        return await self.get_by_id(session_id)


class ChatMessageRepository(BaseRepository[ChatMessage]):
    """Repository for ChatMessage model."""

    model = ChatMessage

    async def get_by_session(
        self,
        session_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 200,
    ) -> Sequence[ChatMessage]:
        """Return messages for a session in chronological order."""
        result = await self.db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
            .offset(offset)
            .limit(limit),
        )
        return result.scalars().all()

    async def count_by_session(self, session_id: uuid.UUID) -> int:
        """Count messages in a session."""
        return await self.count(
            filters=[ChatMessage.session_id == session_id],
        )

    async def get_recent_context(
        self,
        session_id: uuid.UUID,
        *,
        max_messages: int = 20,
    ) -> Sequence[ChatMessage]:
        """Return the most recent N messages for context-window assembly."""
        result = await self.db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(max_messages),
        )
        messages = list(result.scalars().all())
        messages.reverse()  # return in chronological order
        return messages


class ChatHistoryRepository:
    """Unified repository to manage both ChatSessions and ChatMessages."""

    def __init__(self, db):
        self.db = db
        self.session_repo = ChatSessionRepository(db)
        self.message_repo = ChatMessageRepository(db)

    async def get_user_sessions(self, user_id):
        sessions = await self.session_repo.get_by_user(user_id)
        result = []
        for s in sessions:
            count = await self.message_repo.count_by_session(s.id)
            result.append({
                "id": s.id,
                "user_id": s.user_id,
                "title": s.title,
                "is_active": s.is_active,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
                "message_count": count,
            })
        return result

    async def get_session_history(self, session_id, user_id=None):
        import uuid
        if isinstance(session_id, str):
            session_id = uuid.UUID(session_id)
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        session = await self.session_repo.get_by_id(session_id)
        if not session:
            return []
            
        if user_id and session.user_id != user_id:
            raise ValueError("Forbidden: Session does not belong to the user")
            
        # get all messages for a session
        return await self.message_repo.get_by_session(session_id)

    async def delete_session(self, session_id):
        import uuid
        if isinstance(session_id, str):
            session_id = uuid.UUID(session_id)
        # Cascade should handle messages if configured, but let's just delete the session
        await self.session_repo.delete_by_id(session_id)

    async def add_message(
        self,
        session_id,
        user_id,
        role,
        content,
        tool_calls=None,
        trace_data=None,
        metrics=None,
        token_count=0,
        message_id=None,
    ):
        import uuid
        # Legacy/Azure agent paths also write directly through this repository.
        # Give those assistant replies the same owner metadata as SSE, while
        # leaving ordinary user/history writes unchanged.
        if role == "assistant" and not message_id:
            from app.mcp.core.context import current_tool_context
            ctx = current_tool_context.get()
            if ctx and ctx.request_id and str(ctx.conversation_id) == str(session_id):
                from app.services.chat_interaction_history import persist_assistant
                return await persist_assistant(self, session_id, user_id, content, trace_data, metrics or {}, token_count)
        if isinstance(session_id, str):
            session_id = uuid.UUID(session_id)
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        # Ensure session exists
        session = await self.session_repo.get_by_id(session_id)
        if not session:
            title = content.strip().split("\n")[0][:50] if role == "user" and content else "New Chat"
            new_session = ChatSession(id=session_id, user_id=user_id, title=title)
            await self.session_repo.create(new_session)
        elif session.title in ("New Chat", "New Conversation", "Cuộc trò chuyện mới", "") and role == "user" and content:
            session.title = content.strip().split("\n")[0][:50]
            await self.db.commit()
            
        new_msg = ChatMessage(
            **({"id": uuid.UUID(str(message_id))} if message_id else {}),
            session_id=session_id,
            role=role,
            content=content,
            tool_calls=tool_calls,
            trace_data=trace_data,
            metrics=metrics,
            token_count=token_count,
        )
        return await self.message_repo.create(new_msg)
