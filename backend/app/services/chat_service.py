"""
Service for AI conversation management.
"""

from datetime import datetime, timezone
from typing import List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from app.models.conversation import Conversation
from app.schemas.conversation import ChatRequest, ChatResponse, ConversationResponse

# Import LangGraph
from ai_agents.graph.orchestrator import app as langgraph_app
from ai_agents.graph.state import AgentState
from langchain_core.messages import HumanMessage, AIMessage

class ChatService:
    """Service for managing user conversations with the AI assistant."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_conversations(self, user_id: UUID) -> List[ConversationResponse]:
        result = await self.db.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )
        conversations = result.scalars().all()
        return [
            ConversationResponse(
                id=c.id,
                title=c.title,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in conversations
        ]

    async def get_conversation(self, conv_id: UUID) -> ConversationResponse:
        result = await self.db.execute(
            select(Conversation).where(Conversation.id == conv_id)
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
            
        return ConversationResponse(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )

    async def delete_conversation(self, conv_id: UUID) -> None:
        result = await self.db.execute(
            select(Conversation).where(Conversation.id == conv_id)
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
            
        await self.db.delete(conversation)
        await self.db.commit()

    async def process_message(self, user_id: UUID, request: ChatRequest) -> ChatResponse:
        # Retrieve or create conversation
        if request.conversation_id:
            result = await self.db.execute(
                select(Conversation).where(
                    Conversation.id == request.conversation_id,
                    Conversation.user_id == user_id,
                )
            )
            conversation = result.scalar_one_or_none()
            if not conversation:
                raise HTTPException(status_code=404, detail="Conversation not found")
        else:
            conversation = Conversation(
                user_id=user_id,
                title=request.message[:50] + "..." if len(request.message) > 50 else request.message,
            )
            self.db.add(conversation)
            await self.db.flush()

        # Save user message to JSONB array
        messages = list(conversation.messages) if conversation.messages else []
        messages.append({
            "role": "user",
            "content": request.message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        conversation.messages = messages
        await self.db.flush()
        
        # We don't fetch full history here for simplicity, but we could
        # For LangGraph, we just start with the new message
        initial_state: AgentState = {
            "messages": [HumanMessage(content=request.message)],
            "next_agent": "",
            "sender": "user",
            "metadata": {"user_id": str(user_id)}
        }
        
        # Run LangGraph Orchestrator
        try:
            # invoke() runs the graph synchronously/asynchronously until END
            result = await langgraph_app.ainvoke(initial_state)
            
            ai_messages = result.get("messages", [])
            if ai_messages:
                final_content = ai_messages[-1].content
            else:
                final_content = "Sorry, I could not process your request."
                
        except Exception as e:
            final_content = f"An error occurred in the AI graph: {str(e)}"

        # Save AI message to JSONB array
        messages = list(conversation.messages)
        messages.append({
            "role": "assistant",
            "content": final_content,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        conversation.messages = messages
        
        await self.db.commit()
        
        return ChatResponse(
            conversation_id=conversation.id,
            response=final_content,
            agent="farm_agent"
        )
