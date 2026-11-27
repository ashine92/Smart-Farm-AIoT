"""
Automated Verification Suite for the 3-Stage Agent Memory Architecture Upgrade:
- Stage 1: Token-Budget Optimization in Working Memory (`TokenBudgetManager`)
- Stage 2: Episodic Reflection & Experience Replay (`EpisodicReflectionEngine`, `AgentReflection`, `SkillRouter`)
- Stage 3: Hybrid Vector Search for Semantic Fact Memory (`FarmMemoryVectorStore`, `farm_memories`, BGE-M3 + PostgreSQL RRF)
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock
import uuid

import pytest

from app.agents.skill_router import SkillRouter
from app.core.config import get_settings
from app.memory.reflection_engine import (
    EpisodicReflectionEngine,
    _REFLECTION_MEMORY_CACHE,
)
from app.memory.retriever import MemoryRetriever
from app.memory.token_budget import TokenBudgetManager
from app.memory.vector_store import (
    FarmMemoryVectorStore,
    compute_semantic_concept_similarity,
)


def test_stage1_token_budget_allocation_and_pruning():
    """
    Stage 1 Verification:
    1. Exact BPE tokenization (`tiktoken`) replaces `len(text.split())`.
    2. Available Budget = Context Window Max - (System Prompt + Skills + Memory Facts + Safety Buffer).
    3. Automatically prunes RAG chunks and older chat history turns to fit the exact token budget.
    """
    sample_vi = "Quy trình tưới nhỏ giọt FAO-56 cho giống dứa MD2 giai đoạn phân hóa mầm hoa tại lô B2."
    bpe_tokens = TokenBudgetManager.count_tokens(sample_vi, model_name="gpt-4o")
    word_split_count = len(sample_vi.split())

    # Subword BPE tokenizer produces distinct token count vs naive whitespace split
    assert bpe_tokens > 0
    assert bpe_tokens != word_split_count

    system_prompt = "Bạn là Farm AI Agent chuyên gia nông học dứa MD2."
    skills_prompt = "Kỹ năng kích hoạt: farm-scientific-advisor (FAO-56)."
    tools_schemas = [
        {
            "name": "irrigation.calculate_water",
            "description": "Tính toán lượng nước tưới nhỏ giọt theo FAO-56",
            "inputSchema": {
                "type": "object",
                "properties": {"farm_id": {"type": "string"}, "growth_stage": {"type": "string"}},
                "required": ["farm_id"],
            },
        }
    ]
    memory_facts = "Sự thật: Lô B2 trồng giống dứa MD2 xuất khẩu."
    safety_buffer = 200
    context_window_max = 700

    alloc = TokenBudgetManager.allocate_budget(
        context_window_max=context_window_max,
        system_prompt=system_prompt,
        skills_prompt=skills_prompt,
        tools=tools_schemas,
        memory_facts=memory_facts,
        safety_buffer=safety_buffer,
        user_query="Cần tưới bao nhiêu lít nước cho lô B2 hôm nay?",
        model_name="gpt-4o",
    )

    assert alloc.tools_tokens > 0
    expected_available = context_window_max - (
        alloc.system_prompt_tokens
        + alloc.skills_tokens
        + alloc.tools_tokens
        + alloc.memory_facts_tokens
        + safety_buffer
    )
    assert alloc.available_budget == expected_available
    assert alloc.remaining_for_context == expected_available - alloc.user_query_tokens

    # Create large RAG chunks and 10 chat history turns that exceed the 700-token window
    rag_chunks = [
        f"Tài liệu RAG Chunk #{i}: Hướng dẫn tính hệ số cây trồng Kc giai đoạn {i} với công thức cân bằng ẩm đất và lượng bốc thoát hơi tham chiếu ETo chi tiết." * 3
        for i in range(1, 7)
    ]
    chat_history = [
        SimpleNamespace(
            role="user" if i % 2 == 0 else "assistant",
            content=f"Lượt hội thoại lịch sử thứ {i}: Thông tin độ ẩm đất trạm cảm biến số {i} là 32.5% và nhiệt độ là 27.4 độ C." * 2,
        )
        for i in range(1, 11)
    ]

    pruned = TokenBudgetManager.prune_working_memory(
        context_window_max=context_window_max,
        system_prompt=system_prompt,
        skills_prompt=skills_prompt,
        tools=tools_schemas,
        memory_facts=memory_facts,
        user_query="Cần tưới bao nhiêu lít nước cho lô B2 hôm nay?",
        rag_chunks=rag_chunks,
        chat_history=chat_history,
        safety_buffer=safety_buffer,
        model_name="gpt-4o",
    )

    # Verify pruning occurred and total used tokens strictly fit within remaining_for_context
    assert pruned.dropped_chunks_count > 0
    assert pruned.dropped_history_count > 0
    assert (pruned.used_evidence_tokens + pruned.used_history_tokens) <= pruned.allocation.remaining_for_context
    # Verify LIFO preservation: the most recent chat turn (turn 10) is kept while oldest turns are dropped
    if pruned.pruned_history:
        assert "Lượt hội thoại lịch sử thứ 10" in pruned.pruned_history[-1].content


@pytest.mark.asyncio
async def test_stage2_episodic_reflection_and_skill_router_few_shot_replay():
    """
    Stage 2 Verification:
    1. When Agent encounters a tool error or completes a complex task, triggers Self-Critique:
       Experience = <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>
    2. When `SkillRouter` routes a new similar query, it retrieves the past experience
       and formats it as Few-Shot In-Context Learning examples.
    """
    _REFLECTION_MEMORY_CACHE.clear()

    failed_tool_trace = [
        {
            "tool": "device.control",
            "args": {"device_id": "MD2_PUMP_01", "action": "on"},
            "status": "blocked",
            "error": "HIGH_SOIL_MOISTURE_LOCKOUT: Độ ẩm đất 41.2% >= 38.0%",
        }
    ]

    experience = await EpisodicReflectionEngine.reflect_and_store(
        user_message="Bật máy bơm tưới cho khu dứa MD2 ngay bây giờ",
        skill_name="farm-controlled-actions",
        tool_trace=failed_tool_trace,
        final_response="⛔ LỆNH BỊ CHẶN BỞI KHÓA AN TOÀN NÔNG HỌC (HIGH_SOIL_MOISTURE_LOCKOUT)",
        intent="device_control",
    )

    assert experience is not None
    assert experience.had_error is True
    assert "Bật máy bơm tưới" in experience.goal
    assert "device.control" in experience.plan
    assert "HIGH_SOIL_MOISTURE_LOCKOUT" in experience.error_encountered or "chặn" in experience.error_encountered
    assert "38%" in experience.lesson_learned or "độ ẩm" in experience.lesson_learned

    # Now send a new similar query through SkillRouter
    route_decision = SkillRouter.route_query(
        "Mở máy bơm tưới nước cho vườn dứa MD2",
        include_reflections=True,
    )

    assert route_decision.selected_skill == "farm-controlled-actions"
    assert len(route_decision.episodic_experiences) >= 1
    assert "BÀI HỌC KINH NGHIỆM TỪ QUÁ KHỨ" in route_decision.few_shot_reflection_prompt
    assert "Bài học kinh nghiệm (Áp dụng ngay):" in route_decision.few_shot_reflection_prompt


@pytest.mark.asyncio
async def test_stage3_hybrid_semantic_fact_memory_fuzzy_matching():
    """
    Stage 3 Verification:
    1. Store semantic fact: "lô B2 trồng giống dứa MD2 xuất khẩu" in `farm_memories` (BGE-M3 Hybrid Vector Store).
    2. Query with fuzzy phrasing: "khu dứa xuất khẩu" (note: "khu" != "lô B2").
    3. Verify that Hybrid Search matches and returns the stored fact about "lô B2 trồng giống dứa MD2 xuất khẩu".
    """
    vector_store = FarmMemoryVectorStore.get_instance()
    vector_store._memory_mirror.clear()

    user_id = str(uuid.uuid4())
    farm_id = str(uuid.uuid4())
    mem_id_b2 = str(uuid.uuid4())
    mem_id_other = str(uuid.uuid4())

    # Index target fact and a distractor fact
    await vector_store.upsert_memory(
        memory_id=mem_id_b2,
        user_id=user_id,
        farm_id=farm_id,
        memory_type="fact",
        subject="Phân khu canh tác lô B2",
        content="lô B2 trồng giống dứa MD2 xuất khẩu theo chuẩn GlobalGAP",
        confidence=0.95,
        status="active",
    )
    await vector_store.upsert_memory(
        memory_id=mem_id_other,
        user_id=user_id,
        farm_id=farm_id,
        memory_type="fact",
        subject="Kho vật tư nông nghiệp",
        content="Kho số 3 lưu trữ phân bón kali sunfat và vôi nông nghiệp",
        confidence=0.80,
        status="active",
    )

    # Fuzzy query: "khu dứa xuất khẩu"
    fuzzy_query = "khu dứa xuất khẩu"
    sim_score = compute_semantic_concept_similarity(
        fuzzy_query,
        "Phân khu canh tác lô B2: lô B2 trồng giống dứa MD2 xuất khẩu theo chuẩn GlobalGAP",
    )
    assert sim_score >= 0.75

    # Test via MemoryRetriever (combines Qdrant BGE-M3 `farm_memories` + PostgreSQL RRF)
    mock_repo = AsyncMock()
    # Simulate PostgreSQL strict TSVECTOR returning empty because "khu" != "lô"
    mock_repo.search = AsyncMock(return_value=[])

    retriever = MemoryRetriever(repository=mock_repo, settings=get_settings())
    formatted_context = await retriever.retrieve_formatted(
        user_id=user_id,
        farm_id=farm_id,
        query=fuzzy_query,
    )

    assert "lô B2 trồng giống dứa MD2 xuất khẩu" in formatted_context
    assert "Phân khu canh tác lô B2" in formatted_context
