"""
Tests for Conversation and Memory Isolation (AGT-06).
"""

import asyncio
import uuid
import pytest
from app.repositories.chat_history_repository import ChatHistoryRepository
from app.models.chat_history import ChatSession, ChatMessage
import pytest_asyncio

@pytest_asyncio.fixture
async def chat_repo(db_session):
    yield ChatHistoryRepository(db_session)

@pytest.mark.asyncio
async def test_memory_isolation_between_users(chat_repo):
    """User A cannot retrieve history of User B."""
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    session_id = uuid.uuid4()
    
    # Create history for User A
    await chat_repo.add_message(session_id, user_a, "user", "Hello from A")
    
    # User B tries to retrieve session
    with pytest.raises(ValueError, match="Forbidden: Session does not belong to the user"):
        await chat_repo.get_session_history(session_id, user_id=user_b)
        
    # User A can retrieve it
    history = await chat_repo.get_session_history(session_id, user_id=user_a)
    assert len(history) == 1
    assert history[0].content == "Hello from A"

@pytest.mark.asyncio
async def test_memory_isolation_between_conversations(chat_repo):
    """Conversation B of the same user does not receive conversation A's history."""
    user_id = uuid.uuid4()
    session_a = uuid.uuid4()
    session_b = uuid.uuid4()
    
    # Create history for Conversation A
    await chat_repo.add_message(session_a, user_id, "user", "Message in A")
    
    # Retrieve Conversation B
    history_b = await chat_repo.get_session_history(session_b, user_id=user_id)
    assert len(history_b) == 0

@pytest.mark.asyncio
async def test_memory_isolation_between_farms(db_session):
    """Context/memory only related to Farm A is not injected into Farm B."""
    from app.memory.models import AgentMemory
    from app.models.enums import MemoryStatus, MemoryType
    from app.memory.repository import MemoryRepository
    
    user_id = uuid.uuid4()
    farm_a = uuid.uuid4()
    farm_b = uuid.uuid4()
    
    # Create memory for farm A
    mem_a = AgentMemory(
        user_id=user_id,
        farm_id=farm_a,
        memory_type=MemoryType.FARM_FACT,
        subject="Crop",
        content="Growing tomatoes",
        status=MemoryStatus.ACTIVE,
        confidence=0.9
    )
    # Create global memory
    mem_global = AgentMemory(
        user_id=user_id,
        farm_id=None,
        memory_type=MemoryType.USER_PREFERENCE,
        subject="Language",
        content="Vietnamese",
        status=MemoryStatus.ACTIVE,
        confidence=0.9
    )
    
    async def mock_search(*args, **kwargs):
        user_id_arg = kwargs.get('user_id') or (args[0] if len(args) > 0 else None)
        farm_id_arg = kwargs.get('farm_id') or (args[1] if len(args) > 1 else None)
        
        results = []
        if str(user_id_arg) == str(user_id):
            results.append(mem_global) # Always returns global memory
            if str(farm_id_arg) == str(farm_a):
                results.append(mem_a)
        return results

    from unittest.mock import patch
    with patch.object(MemoryRepository, 'search', side_effect=mock_search):
        from app.memory.service import MemoryService
        
        # Test Farm B
        service = MemoryService()
        # Mock MemoryRetriever because it uses db_session internally via service
        from app.memory.retriever import MemoryRetriever
        from app.core.config import Settings
        retriever = MemoryRetriever(MemoryRepository(db_session), Settings())
        context_b = await retriever.retrieve_formatted(str(user_id), str(farm_b), "Crop Language")
                
        # Assert Farm A's memory is NOT there
        assert "tomatoes" not in context_b
        # Assert Global memory IS there
        assert "Vietnamese" in context_b
                
        # Test Farm A
        context_a = await retriever.retrieve_formatted(str(user_id), str(farm_a), "Crop Language")
        assert "tomatoes" in context_a
        assert "Vietnamese" in context_a
