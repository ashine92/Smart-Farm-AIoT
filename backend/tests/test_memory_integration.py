"""
Tests for memory retrieval, summarization and persistence logic using mocks.
"""

import pytest
import uuid
from unittest.mock import AsyncMock, patch, MagicMock

from app.memory.service import MemoryService
from app.memory.models import AgentMemory, SessionSummary
from app.memory.schemas import MemoryCandidate
from app.models.enums import MemoryType, MemoryStatus
from app.core.config import Settings
from app.models.chat_history import ChatMessage

@pytest.fixture
def mock_settings():
    settings = Settings()
    settings.memory_extraction_enabled = True
    settings.memory_summary_message_threshold = 2
    return settings


@pytest.mark.asyncio
async def test_session_summarization_incremental(mock_settings):
    """Test incremental session summary logic."""
    from app.memory.service import MemoryService
    service = MemoryService(mock_settings)
    
    # Mock dependencies
    msg1 = MagicMock(spec=ChatMessage)
    msg1.id = uuid.uuid4()
    msg1.role = "user"
    msg1.content = "msg1"

    msg2 = MagicMock(spec=ChatMessage)
    msg2.id = uuid.uuid4()
    msg2.role = "assistant"
    msg2.content = "msg2"

    msg3 = MagicMock(spec=ChatMessage)
    msg3.id = uuid.uuid4()
    msg3.role = "user"
    msg3.content = "msg3"
    
    db_history = [msg1, msg2, msg3]
    
    # We will mock the get_session_context context manager and repositories
    with patch("app.memory.service.get_session_context") as mock_ctx, \
         patch("app.memory.service.SessionSummaryRepository") as mock_repo_cls, \
         patch("app.memory.service.SessionSummarizer") as mock_summarizer_cls:
         
        mock_db = AsyncMock()
        mock_ctx.return_value.__aenter__.return_value = mock_db
        
        mock_repo = AsyncMock()
        mock_repo_cls.return_value = mock_repo
        
        # Existing summary
        existing = SessionSummary(
            session_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            summary_text="Old summary.",
            message_count=1,
            last_message_id=msg1.id
        )
        mock_repo.get_by_session.return_value = existing
        
        mock_summarizer = AsyncMock()
        mock_summarizer.summarize_incremental.return_value = "Old summary. Plus msg2."
        mock_summarizer_cls.return_value = mock_summarizer
        
        summary_text, recent = await service.get_session_context(
            session_id=str(uuid.uuid4()),
            db_history=db_history,
            recent_count=1
        )
        
        assert summary_text == "Old summary. Plus msg2."
        assert len(recent) == 1
        assert recent[0] == msg3
        mock_summarizer.summarize_incremental.assert_called_once()
        mock_repo.update.assert_called_once()

@pytest.mark.asyncio
async def test_memory_supersede_logic(mock_settings):
    """Test memory supersede for single-valued subjects."""
    service = MemoryService(mock_settings)
    
    cand = MemoryCandidate(
        memory_type=MemoryType.FARM_FACT,
        subject="farm.greenhouse.2.crop",
        content="Cà chua",
        confidence=0.9
    )
    
    with patch("app.memory.service.get_session_context") as mock_ctx, \
         patch("app.memory.service.MemoryRepository") as mock_repo_cls, \
         patch("app.memory.service.get_memory_extractor") as mock_extractor:
         
        mock_db = AsyncMock()
        mock_ctx.return_value.__aenter__.return_value = mock_db
        
        mock_repo = AsyncMock()
        mock_repo_cls.return_value = mock_repo
        
        # Existing memory
        old_mem = AgentMemory(
            id=uuid.uuid4(),
            status=MemoryStatus.ACTIVE,
            confidence=0.8,
            content="Dưa leo"
        )
        mock_repo.get_active_by_subject.return_value = [old_mem]
        
        extractor = AsyncMock()
        extractor.extract.return_value = [cand]
        mock_extractor.return_value = extractor
        
        await service.extract_and_persist(
            user_id=str(uuid.uuid4()),
            farm_id=str(uuid.uuid4()),
            session_id=str(uuid.uuid4()),
            user_message="Trồng cà chua ở nhà kính 2",
            assistant_response="OK"
        )
        
        # Old memory should be marked superseded
        assert old_mem.status == MemoryStatus.SUPERSEDED
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

@pytest.mark.asyncio
async def test_memory_multi_value_logic(mock_settings):
    """Test multi-valued subjects do not supersede."""
    service = MemoryService(mock_settings)
    
    cand = MemoryCandidate(
        memory_type=MemoryType.USER_PREFERENCE,
        subject="user.preference.notification.channels",
        content="Email",
        confidence=0.9
    )
    
    with patch("app.memory.service.get_session_context") as mock_ctx, \
         patch("app.memory.service.MemoryRepository") as mock_repo_cls, \
         patch("app.memory.service.get_memory_extractor") as mock_extractor:
         
        mock_db = AsyncMock()
        mock_ctx.return_value.__aenter__.return_value = mock_db
        mock_repo = AsyncMock()
        mock_repo_cls.return_value = mock_repo
        
        extractor = AsyncMock()
        extractor.extract.return_value = [cand]
        mock_extractor.return_value = extractor
        
        await service.extract_and_persist(
            user_id=str(uuid.uuid4()),
            farm_id=None,
            session_id=str(uuid.uuid4()),
            user_message="Gửi thông báo qua email",
            assistant_response="OK"
        )
        
        # Should not call get_active_by_subject for multi-value
        mock_repo.get_active_by_subject.assert_not_called()
        mock_db.add.assert_called_once()
