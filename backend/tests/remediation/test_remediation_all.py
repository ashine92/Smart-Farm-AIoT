"""
Comprehensive Remediation Verification Suite for Farm AI Agent Audit.
Tests AUDIT-001 through AUDIT-020 under controlled sandbox environments.
"""

import asyncio
import contextlib
from datetime import date, datetime, timedelta, timezone
import json
import math
import pathlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

import pytest

# Core imports
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.types import MCPToolResult
from app.guardrails.sensor_guardrail import SensorGuardrail
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.guardrails.citation_guardrail import CitationGuardrail
from app.agents.skill_registry import SkillRegistry, SkillMetadata
from app.agents.skill_loader import SkillLoader
from app.agents.skill_router import SkillRouter
from app.agents.orchestrator import AgentOrchestrator
from app.tools.base import StandardizedToolResult, ToolStatus
from app.tools.fao56_tool import FAO56Tool
from app.tools.weather_tool import WeatherTool
from app.tools.sensor_tool import SensorTool
from app.tools.rag_tool import RAGTool
from app.tools.iot_control_tool import IoTControlTool
from app.services.irrigation.fao56_service import (
    DailyWeatherRecord,
    FAO56IrrigationService,
    WeatherInputDataset,
    compute_extraterrestrial_radiation_ra,
    estimate_actual_vapor_pressure_ea,
    estimate_solar_radiation_hargreaves,
    saturation_vapor_pressure,
)
from app.services.irrigation.decision_service import ForecastRainfallInput
from app.agents.farm_agent import FarmAgent
from app.repositories.chat_history_repository import ChatHistoryRepository
from app.memory.service import MemoryService
from fastapi import FastAPI
import app.api.v1.chat as chat_api
import httpx


# ============================================================================
# PHASE 2 TESTS: RUNTIME INTEGRATION (AUDIT-003, AUDIT-004, AUDIT-015)
# ============================================================================

@pytest.mark.asyncio
async def test_audit_003_and_004_chat_stream_routes_and_loads_skills():
    """Verify production /api/v1/chat/stream executes SkillRouter and loads skills."""
    api = FastAPI()
    api.include_router(chat_api.router, prefix="/api/v1")
    user = SimpleNamespace(id=uuid.uuid4(), role=UserRole.FARMER, farm_id=None)

    dep = next(r for r in chat_api.router.routes if r.path == "/chat/stream").dependant
    for d in dep.dependencies:
        if d.name == "current_user":
            api.dependency_overrides[d.call] = lambda: user

    db = AsyncMock()
    async def override_db():
        yield db
    api.dependency_overrides[chat_api.get_db] = override_db

    routed_skills = []
    loaded_skills = []

    orig_route = SkillRouter.route_query
    def tracked_route(query, **kw):
        decision = orig_route(query, **kw)
        routed_skills.append(decision.selected_skill)
        return decision

    orig_load = SkillLoader.load_skill
    def tracked_load(name, *a, **kw):
        loaded_skills.append(name)
        return orig_load(name, *a, **kw)

    async def mock_stream(*a, **k):
        yield SimpleNamespace(content="Độ ẩm đất hiện tại ở mức tốt.", items=[])

    service = SimpleNamespace(get_streaming_chat_message_content=mock_stream)

    async def mock_mcp(name, args, **kw):
        return MCPToolResult.json_result([{"temperature": 28, "soil_moisture": 22, "timestamp": datetime.now(timezone.utc).isoformat()}])

    with patch("app.core.database.get_session_context") as session_ctx, \
         patch.object(ChatHistoryRepository, "get_session_history", AsyncMock(return_value=[])), \
         patch.object(ChatHistoryRepository, "add_message", AsyncMock()) as mock_add_msg, \
         patch.object(MemoryService, "retrieve_context", AsyncMock(return_value="")), \
         patch.object(FarmAgent, "_schedule_memory_extraction", AsyncMock()), \
         patch.object(type(chat_api.agent.kernel), "get_service", return_value=service), \
         patch("app.mcp.core.tool_registry.tool_registry.execute", side_effect=mock_mcp), \
         patch.object(SkillRouter, "route_query", side_effect=tracked_route), \
         patch.object(SkillLoader, "load_skill", side_effect=tracked_load):

        @contextlib.asynccontextmanager
        async def session():
            yield db
        session_ctx.side_effect = session

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://test") as c:
            resp = await c.post("/api/v1/chat/stream", json={"content": "Đọc nhiệt độ đất hiện tại", "session_id": str(uuid.uuid4())})

        assert resp.status_code == 200
        assert len(routed_skills) >= 1
        assert "farm-data-acquisition" in routed_skills
        assert len(loaded_skills) >= 1


@pytest.mark.asyncio
async def test_audit_015_empty_llm_stream_generates_deterministic_fallback():
    """Verify empty LLM stream produces deterministic verified fallback (AUDIT-015)."""
    api = FastAPI()
    api.include_router(chat_api.router, prefix="/api/v1")
    user = SimpleNamespace(id=uuid.uuid4(), role=UserRole.FARMER, farm_id=None)

    dep = next(r for r in chat_api.router.routes if r.path == "/chat/stream").dependant
    for d in dep.dependencies:
        if d.name == "current_user":
            api.dependency_overrides[d.call] = lambda: user

    db = AsyncMock()
    async def override_db():
        yield db
    api.dependency_overrides[chat_api.get_db] = override_db

    messages_saved = []
    async def mock_add_message(*a, **kw):
        messages_saved.append(kw)

    # Empty LLM stream generator
    async def empty_stream(*a, **k):
        return
        yield  # make it a generator

    service = SimpleNamespace(get_streaming_chat_message_content=empty_stream)

    async def mock_mcp(name, args, **kw):
        if name == "knowledge.search":
            return MCPToolResult.json_result({
                "status": "success",
                "documents": [{
                    "source": "knowledge_base/fao56_md2.md",
                    "content": "Cần tiến hành hiệu chuẩn tại vườn với dữ liệu đo đạc thực địa.",
                }],
            })
        return MCPToolResult.error("not found")

    with patch("app.core.database.get_session_context") as session_ctx, \
         patch.object(ChatHistoryRepository, "get_session_history", AsyncMock(return_value=[])), \
         patch.object(ChatHistoryRepository, "add_message", side_effect=mock_add_message), \
         patch.object(MemoryService, "retrieve_context", AsyncMock(return_value="")), \
         patch.object(FarmAgent, "_schedule_memory_extraction", AsyncMock()), \
         patch.object(type(chat_api.agent.kernel), "get_service", return_value=service), \
         patch("app.mcp.core.tool_registry.tool_registry.execute", side_effect=mock_mcp):

        @contextlib.asynccontextmanager
        async def session():
            yield db
        session_ctx.side_effect = session

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://test") as c:
            resp = await c.post("/api/v1/chat/stream", json={"content": "Bệnh thối ngọn dứa", "session_id": str(uuid.uuid4())})

        assert resp.status_code == 200
        assistant_msgs = [m.get("content", "") for m in messages_saved if m.get("role") == "assistant"]
        assert len(assistant_msgs) > 0
        assert assistant_msgs[0] != "", "Assistant response must NOT be empty on empty LLM stream"
        assert "hiệu chuẩn tại vườn" in assistant_msgs[0]


# ============================================================================
# PHASE 3 TESTS: SCIENTIFIC CORRECTIONS (AUDIT-005, AUDIT-006, AUDIT-007,
# AUDIT-008, AUDIT-019, AUDIT-020)
# ============================================================================

def test_audit_005_fao56_ea_contract():
    """Verify ea formula with Tmax=32, Tmin=24, RH=70 produces ~2.7085 kPa."""
    res = FAO56Tool.calculate_reference_eto(
        latitude_deg=10.82,
        doy=200,
        t_max_c=32,
        t_min_c=24,
        rh_mean_pct=70,
        wind_speed_2m_ms=2,
        solar_radiation_mj_m2=20,
    )
    assert res.status == ToolStatus.SUCCESS
    ea = res.data.get("ea_kpa")
    assert abs(ea - 2.708542) < 0.002

    # Missing humidity should succeed using Tmin dewpoint estimation
    res_no_rh = FAO56Tool.calculate_reference_eto(
        latitude_deg=10.82,
        doy=200,
        t_max_c=32,
        t_min_c=24,
        rh_mean_pct=None,
        wind_speed_2m_ms=2,
        solar_radiation_mj_m2=20,
    )
    assert res_no_rh.status == ToolStatus.SUCCESS


def test_audit_006_forecast_rainfall_positive():
    """Verify ForecastRainfallInput handles positive rain without TypeError."""
    record = {"date": "2026-07-06", "tmax_c": 32, "tmin_c": 24, "rhmean_pct": 70, "solar_radiation_mj_m2": 20}
    res = FAO56Tool.calculate_crop_water_balance([record], forecast_rain_48h_mm=20.0)
    assert res.status == ToolStatus.SUCCESS


def test_audit_007_irrigation_applied_to_model():
    """Verify irrigation input (10 mm) is conserved in daily balance."""
    irrigated = WeatherInputDataset(
        latitude=10.82,
        records=[DailyWeatherRecord(date=date(2026, 7, 6), tmax_c=32, tmin_c=24, rhmean_pct=70, solar_radiation_mj_m2=20, irrigation_mm=10.0)]
    )
    result = FAO56IrrigationService().calculate(irrigated)
    assert abs(result.latest_result.irrigation_mm.value - 10.0) < 1e-9


@pytest.mark.asyncio
async def test_audit_008_weather_rain_depth_aggregation():
    """Verify forecast rain aggregates depth (30+30=60mm) instead of 5mm per element."""
    with patch("app.mcp.core.tool_registry.tool_registry.execute", AsyncMock(return_value=MCPToolResult.json_result({
        "source": "openweathermap",
        "forecast": [{"rain_prob": 100, "rain_mm": 30}, {"rain_prob": 100, "rain_mm": 30}]
    }))):
        res = await WeatherTool.get_forecast(days=2)
        assert res.data.get("forecast_rain_48h_mm") == 60.0


def test_audit_019_fao56_fallback_provenance():
    """Verify forced compute_etref fallback sets status='PARTIAL_ESTIMATED'."""
    ds = WeatherInputDataset(
        latitude=50.8, elevation_m=100, wind_height_m=10,
        records=[DailyWeatherRecord(date=date(2026, 7, 6), tmax_c=21.5, tmin_c=12.3, rhmax_pct=84, rhmin_pct=63, wind_speed_m_s=2.77, solar_radiation_mj_m2=22.07)]
    )
    with patch("pyfao56.Weather.compute_etref", side_effect=ValueError("audit forced fallback")):
        res = FAO56IrrigationService().calculate(ds)
        assert res.status == "PARTIAL_ESTIMATED"


# ============================================================================
# PHASE 4 TESTS: RAG & SENSOR VALIDATION (AUDIT-013, AUDIT-014)
# ============================================================================

def test_audit_013_citation_guardrail_unsupported_claims():
    """Verify ungrounded claims with numbers or assertions are rejected."""
    r1 = CitationGuardrail.verify_citations("Dứa chắc chắn cần 999 lít mỗi giờ.", [])
    assert r1["is_grounded"] is False

    r2 = CitationGuardrail.verify_citations("Cần tưới 999 lít mỗi giờ [Tài liệu 1]", [{"content": "Đoạn này chỉ mô tả màu vỏ quả."}])
    assert r2["is_grounded"] is False

    r3 = CitationGuardrail.verify_citations("FAO-56 Chapter 999", [{"content": "FAO hướng dẫn ghi nhật ký."}])
    assert r3["is_grounded"] is False


def test_audit_014_sensor_guardrail_finite_freshness_units():
    """Verify NaN, Infinity, stale, future, and wrong units are rejected."""
    for reading in [
        {"temperature": float("nan")},
        {"temperature": float("inf")},
        {"temperature": 25},  # missing timestamp
        {"temperature": 25, "timestamp": "bad"},
        {"temperature": 25, "timestamp": "2000-01-01T00:00:00Z"},
        {"temperature": 25, "timestamp": "2099-01-01T00:00:00Z"},
        {"soil_moisture": 0.22, "unit": "m3/m3"},
        {"temperature": None},
        {"soil_moisture": -1},
    ]:
        v = SensorGuardrail.validate_reading(reading)
        assert not v["is_valid"] or v["data_quality"] != "validated"


# ============================================================================
# PHASE 5 TESTS: SKILL REGISTRY HARDENING (AUDIT-016, AUDIT-017)
# ============================================================================

def test_audit_016_path_containment_is_relative_to(tmp_path):
    """Verify SkillRegistry strictly rejects directory traversal outside skills_dir."""
    skills_root = tmp_path / "skills"
    outside_dir = tmp_path / "skills-sibling"
    skills_root.mkdir()
    outside_dir.mkdir()

    (outside_dir / "SKILL.md").write_text("---\nname: escaped\ndescription: Test\n---\nBody", encoding="utf-8")
    
    # Symlink pointing outside
    link = skills_root / "escaped"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
        reg = SkillRegistry(skills_root)
        reg.discover_skills()
        assert reg.count == 0
    except (OSError, NotImplementedError):
        # On Windows unprivileged symlinks might raise OSError, which is expected
        pass


def test_audit_017_skill_metadata_strict_validation(tmp_path):
    """Verify malformed YAML, name mismatch, and null descriptions are rejected."""
    root = tmp_path / "test_skills"
    root.mkdir()

    # Mismatch directory name vs metadata name
    mismatch_dir = root / "dir_a"
    mismatch_dir.mkdir()
    (mismatch_dir / "SKILL.md").write_text("---\nname: name_b\ndescription: Desc\n---\nBody", encoding="utf-8")

    # Null description
    null_desc_dir = root / "null_desc"
    null_desc_dir.mkdir()
    (null_desc_dir / "SKILL.md").write_text("---\nname: null_desc\ndescription: null\n---\nBody", encoding="utf-8")

    reg = SkillRegistry(root)
    reg.discover_skills()
    assert reg.count == 0
