"""Hybrid ranking, RBAC, cache invalidation and bounded embedding work."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.types import MCPTool
from app.mcp.search.search_service import ToolSearchService
from app.mcp.search.semantic_index import ToolSemanticIndex


def farmer():
    return ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"})


@pytest.mark.asyncio
async def test_semantics_recovers_lexical_miss_without_exposing_restricted_tools():
    tools = [
        MCPTool(name="manual.lookup", description="Hướng dẫn", required_permission="kb.view"),
        MCPTool(name="sensor.read", description="Check field readings"),
        MCPTool(name="secret.delete", description="Check field", required_permission="admin.only"),
        MCPTool(name="system.search_tools", description="Check field", pin=True),
    ]
    semantic = SimpleNamespace(rank=AsyncMock(return_value={
        "manual.lookup": .9, "sensor.read": .1, "secret.delete": 1.0, "system.search_tools": 1.0,
    }))
    service = ToolSearchService(semantic_index=semantic)
    ranked, meta = await service.search_tools_hybrid("when to replace dead plants", tools, farmer())
    assert [t.name for t in ranked] == ["manual.lookup"]
    assert meta["retrieval_method"] == "hybrid_rrf"
    assert "secret.delete" not in meta["semantic_scores"]
    assert all(t.name != "system.search_tools" for t in semantic.rank.call_args.args[1])


@pytest.mark.asyncio
async def test_rrf_rewards_agreement_and_limits_shortlist():
    tools = [MCPTool(name=f"tool.{i}", description="advice") for i in range(5)]
    semantic = SimpleNamespace(rank=AsyncMock(return_value={f"tool.{i}": .9 - i * .01 for i in range(5)}))
    service = ToolSearchService(semantic_index=semantic)
    with patch.object(service, "search_tools", return_value=([tools[1], tools[2], tools[0]], {})):
        ranked, _ = await service.search_tools_hybrid("advice", tools, farmer(), top_k=3)
    assert len(ranked) == 3
    assert ranked[0].name in {"tool.0", "tool.1"}
    assert {t.name for t in ranked} == {"tool.0", "tool.1", "tool.2"}


@pytest.mark.asyncio
async def test_embedding_failure_keeps_bm25_and_permissions():
    tools = [MCPTool(name="read", description="sensor temperature"),
             MCPTool(name="restricted", description="sensor temperature", required_permission="admin.only")]
    service = ToolSearchService(semantic_index=SimpleNamespace(rank=AsyncMock(side_effect=RuntimeError("offline"))))
    ranked, meta = await service.search_tools_hybrid("temperature", tools, farmer())
    assert [t.name for t in ranked] == ["read"]
    assert meta["semantic_fallback"] == "RuntimeError"
    assert meta["retrieval_method"] == "bm25"


def test_lexical_index_refreshes_for_changed_and_removed_tools():
    service = ToolSearchService()
    old = MCPTool(name="old", description="obsolete")
    service.search_tools("obsolete", [old])
    new = MCPTool(name="new", description="fresh")
    assert service.search_tools("fresh", [new])[0] == [new]
    new.description = "replacement"
    assert service.search_tools("replacement", [new])[0] == [new]
    assert service.search_tools("fresh", [new])[0] == []
    assert service.search_tools("replacement", [])[0] == []


@pytest.mark.asyncio
async def test_request_never_builds_cold_catalog_and_reuses_warm_subset():
    model = SimpleNamespace(model_name="test", encode_dense=AsyncMock(side_effect=lambda texts:[[1.,0.] for _ in texts]))
    index = ToolSemanticIndex(model)
    tools = [MCPTool(name="one",description="first"),MCPTool(name="two",description="second")]
    with pytest.raises(RuntimeError,match="warmup"):
        await index.rank("query", tools, ready_only=True)
    assert model.encode_dense.await_count == 0
    await index.rank(None,tools)
    await index.rank("query",tools[:1],ready_only=True)
    await index.rank("query",tools[1:],ready_only=True)
    assert model.encode_dense.await_count == 2  # one catalog, one query
    tools[0].inputSchema.properties["changed"]={"type":"string"}
    with pytest.raises(RuntimeError,match="warmup"):
        await index.rank("query",tools,ready_only=True)
    assert model.encode_dense.await_count == 2


@pytest.mark.asyncio
async def test_vector_cache_survives_restart_and_invalidates_changed_descriptions(tmp_path):
    model = SimpleNamespace(model_name="test", encode_dense=AsyncMock(side_effect=lambda texts: [[1., 0.] for _ in texts]))
    tools = [MCPTool(name="manual", description="Vietnamese and English advice")]
    path = tmp_path / "vectors.json"
    index = ToolSemanticIndex(model, path)
    await index.rank("first question", tools)
    await index.rank("first question", tools)
    assert model.encode_dense.await_count == 2  # catalog + one query
    restarted = ToolSemanticIndex(model, path)
    await restarted.rank(None, tools)
    assert model.encode_dense.await_count == 2  # catalog restored from disk
    tools[0].description = "Updated advice"
    await restarted.rank(None, tools)
    assert model.encode_dense.await_count == 3
    model.model_name = "new-model"
    await restarted.rank(None, tools)
    assert model.encode_dense.await_count == 4


@pytest.mark.asyncio
async def test_corrupt_cache_is_rebuilt_and_empty_catalog_needs_no_model(tmp_path):
    path = tmp_path / "vectors.json"
    path.write_text('["corrupt cache"]')
    model = SimpleNamespace(model_name="test", encode_dense=AsyncMock(return_value=[[1., 0.]]))
    index = ToolSemanticIndex(model, path)
    assert await index.rank("question", []) == {}
    model.encode_dense.assert_not_awaited()
    await index.rank(None, [MCPTool(name="manual", description="advice")])
    model.encode_dense.assert_awaited_once()


@pytest.mark.asyncio
async def test_slow_embeddings_do_not_spawn_repeated_workers():
    entered = asyncio.Event()
    release = asyncio.Event()

    async def slow_encode(texts):
        entered.set()
        await release.wait()
        return [[1., 0.] for _ in texts]

    model = SimpleNamespace(model_name="test", encode_dense=AsyncMock(side_effect=slow_encode))
    index = ToolSemanticIndex(model)
    tools = [MCPTool(name="manual", description="advice")]
    request = asyncio.create_task(index.rank("question", tools))
    await entered.wait()
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    with pytest.raises(RuntimeError, match="busy"):
        await index.rank("different question", tools)
    assert model.encode_dense.await_count == 1
    release.set()
    assert await index.rank("question", tools) == {"manual": 1.0}


@pytest.mark.asyncio
async def test_timeout_returns_lexical_results():
    semantic = SimpleNamespace(rank=AsyncMock(side_effect=TimeoutError))
    service = ToolSearchService(semantic_index=semantic)
    ranked, meta = await service.search_tools_hybrid("temperature", [MCPTool(name="read", description="temperature")])
    assert [t.name for t in ranked] == ["read"]
    assert meta["semantic_fallback"] == "TimeoutError"
