"""
Shared Pre-LLM Execution & Observability Engine for Qwen/Ollama and GPT/Azure OpenAI.

Executes `PreLLMRouteDecision` deterministically when `mode` is:
- `direct_response` (0 LLM calls)
- `clarify` (0 LLM calls)
- `deny` (0 LLM calls)
- `direct_tool` (0 LLM calls for selection; 0 LLM calls for simple telemetry/weather/device/alarm formatting; 1 bounded LLM call for RAG/analytical synthesis)
- `deterministic_workflow` (N deterministic tool steps + 1 bounded synthesis LLM call)

And records standardized, provider-agnostic observability metrics without ever substituting
estimated word/character counts for real provider token usage (`UNKNOWN` when omitted).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import TYPE_CHECKING, Any, AsyncGenerator, Dict, List, Optional

from semantic_kernel.contents.chat_history import ChatHistory

from app.agents.mcp_plugin import strip_identity_overrides
from app.agents.prompts import build_slim_knowledge_prompt, QWEN_KNOWLEDGE_PROMPT
from app.agents.skill_loader import SkillLoader
from app.agents.skill_router import SkillRouter
from app.agents.unified_router import PreLLMRouteDecision, RouteMode
from app.agents.workflows import WORKFLOW_REGISTRY, WorkflowRunner
from app.citations.manager import CentralizedCitationManager
from app.core.database import get_session_context
from app.mcp.core.tool_registry import tool_registry
from app.memory.token_budget import TokenBudgetManager
from app.repositories.chat_history_repository import ChatHistoryRepository
from app.sensors.sensor_registry import (
    build_sensor_ledger_payload,
    format_deterministic_sensor_response,
    format_projected_evidence_for_llm,
    is_analytical_sensor_query,
    project_sensor_results,
    validate_sensor_llm_response,
)

if TYPE_CHECKING:
    from app.agents.farm_agent import FarmAgent

logger = logging.getLogger(__name__)

LIVE_OPERATIONAL_TOOLS = frozenset({
    "database.query_sensors",
    "database.get_devices",
    "database.get_alarms",
    "pump.get_history",
    "weather.get_current",
    "weather.get_forecast",
    "irrigation.analyze_need",
    "device.control",
})


def format_applied_defaults_note(applied_defaults: List[str]) -> str:
    """Surface business defaults transparently when used in deterministic execution."""
    visible = [
        d for d in (applied_defaults or [])
        if any(k in d for k in ("hours=", "days=", "plot_id=", "inherited_from_verified"))
    ]
    if not visible:
        return ""
    return f"\n\n*(ℹ️ Tham số mặc định áp dụng: {'; '.join(visible)})*"


def format_simple_operational_tool_response(
    tool_name: str,
    parsed_res: Any,
    raw_text: str,
    applied_defaults: List[str],
    args=None,
) -> Optional[str]:
    """
    Deterministic zero-LLM formatter for straightforward operational lookups
    (`weather.get_current`, `weather.get_forecast`, `database.get_devices`, `database.get_alarms`).
    Returns `None` if specialized LLM synthesis should be used instead.
    """
    defaults_note = format_applied_defaults_note(applied_defaults)

    if tool_name == "weather.get_current" and isinstance(parsed_res, dict):
        cond = parsed_res.get("condition") or parsed_res.get("description") or "N/A"
        temp = parsed_res.get("temperature", "N/A")
        hum = parsed_res.get("humidity", "N/A")
        rain = parsed_res.get("rainfall", 0)
        wind = parsed_res.get("wind_speed", "N/A")
        farm_lbl = parsed_res.get("farm_name") or "Nông trại"
        return (
            f"### 🌤️ Thời tiết hiện tại — {farm_lbl}\n\n"
            f"| Chỉ số | Giá trị |\n|---|---|\n"
            f"| Trạng thái | {cond} |\n"
            f"| 🌡️ Nhiệt độ không khí | {temp}°C |\n"
            f"| 💧 Độ ẩm không khí | {hum}% |\n"
            f"| 🌧️ Lượng mưa | {rain} mm |\n"
            f"| 💨 Tốc độ gió | {wind} km/h |{defaults_note}\n\n"
            f"Thời điểm nguồn: {parsed_res.get('observed_at') or 'chưa được nguồn cung cấp'}. "
            f"Múi giờ: {parsed_res.get('timezone') or 'chưa được nguồn xác nhận'}. "
            f"Nguồn: {parsed_res.get('source') or 'chưa được xác nhận'}."
        )

    if tool_name == "weather.get_forecast" and isinstance(parsed_res, dict):
        if parsed_res.get("granularity") == "hourly":
            rows = [
                f"### 🌡️ Dự báo thời tiết theo giờ — {parsed_res.get('farm_name') or 'Nông trại'}\n",
                "Nguồn: Open-Meteo theo tọa độ GPS; đây là dự báo ngoài trời, không phải số đo bên trong nhà màng.\n",
                "| Thời điểm | Nhiệt độ (°C) | Độ ẩm (%) | Đánh giá |",
                "|---|---|---|---|",
            ]
            for item in parsed_res.get("forecast", [])[:72]:
                rows.append(f"| {item.get('datetime', 'N/A')} | {item.get('temperature', 'N/A')} | {item.get('humidity', 'N/A')} | {item.get('condition', 'N/A')} |")
            coverage = parsed_res.get('coverage') or {}
            note = f"\n\nMúi giờ: {parsed_res.get('timezone') or 'chưa được nguồn xác nhận'}. Nguồn: {parsed_res.get('source') or 'chưa xác nhận'}."
            if coverage.get('complete') is False:
                note += f" Chưa đủ độ phủ: có {coverage.get('returned')} / {coverage.get('requested')} mốc thời gian yêu cầu."
            return "\n".join(rows) + defaults_note + note
        days = parsed_res.get("forecast") or parsed_res.get("daily") or []
        if isinstance(days, list) and days:
            farm_lbl = parsed_res.get("farm_name") or "Nông trại"
            rows = [
                f"### 📅 Dự báo thời tiết — {farm_lbl}\n",
                "| Ngày | Nhiệt độ (°C) | Lượng mưa (mm) | Trạng thái |",
                "|---|---|---|---|",
            ]
            for d in days[:7]:
                if isinstance(d, dict):
                    dt = d.get("datetime") or d.get("day") or d.get("date") or d.get("dt_txt") or "N/A"
                    tmin = d.get("temp_min", d.get("temperature_min", "N/A"))
                    tmax = d.get("temp_max", d.get("temperature_max", d.get("temperature", "N/A")))
                    rain = d.get("rain_mm", d.get("rainfall", d.get("precipitation_sum", 0)))
                    cond = d.get("condition") or d.get("description") or "N/A"
                    rows.append(f"| {dt} | {tmin} – {tmax} | {rain} | {cond} |")
            coverage = parsed_res.get('coverage') or {}
            note = f"\n\nMúi giờ: {parsed_res.get('timezone') or 'chưa được nguồn xác nhận'}. Nguồn: {parsed_res.get('source') or 'chưa xác nhận'}."
            if coverage.get('complete') is False:
                note += f" Chưa đủ độ phủ: có {coverage.get('returned')} / {coverage.get('requested')} ngày yêu cầu."
            return "\n".join(rows) + defaults_note + note

    if tool_name == "database.get_devices" and isinstance(parsed_res, list):
        if not parsed_res:
            return (f"Không có thiết bị khớp bộ lọc status={args['status']}; chưa suy ra không có thiết bị đăng ký."
                    if args and args.get('status') else 'Chưa tìm thấy thiết bị trong kết quả truy vấn tại trang trại này.')
        rows = [
            "### 📡 Danh sách thiết bị IoT tại trang trại\n",
            "| Tên thiết bị | Loại | Trạng thái | Lần kết nối cuối |",
            "|---|---|---|---|",
        ]
        for dev in parsed_res[:20]:
            if isinstance(dev, dict):
                rows.append(
                    f"| `{dev.get('name', 'N/A')}` | {dev.get('device_type', 'N/A')} "
                    f"| {dev.get('status', 'N/A')} | {dev.get('last_seen') or 'Chưa ghi nhận'} |"
                )
        return "\n".join(rows) + defaults_note

    if tool_name == "database.get_alarms" and isinstance(parsed_res, list):
        if not parsed_res:
            return "✅ Hiện không có cảnh báo nào đang hoạt động tại trang trại."
        rows = [
            "### 🚨 Cảnh báo đang hoạt động tại trang trại\n",
            "| Thời điểm | Mức độ | Nội dung |",
            "|---|---|---|",
        ]
        for al in parsed_res[:15]:
            if isinstance(al, dict):
                rows.append(
                    f"| {al.get('triggered_at', 'N/A')} | **{al.get('severity', 'INFO')}** "
                    f"| {al.get('message') or al.get('title') or 'Cảnh báo hệ thống'} |"
                )
        return "\n".join(rows) + defaults_note

    return None


def build_standardized_observability_metrics(
    *,
    provider: str,
    model: str,
    pre_route: PreLLMRouteDecision,
    advertised_candidates: List[str],
    llm_calls: int,
    token_usage: Dict[str, Any],
    tool_trace: List[Dict[str, Any]],
    stage_latencies_ms: Dict[str, int],
    workflow_step_count: int = 0,
    confirmation_state: str = "NONE",
    selected_skill: str = "farm-research",
    citations: Optional[List[Dict[str, Any]]] = None,
    final_prompt_tokens: Optional[int] = None,
    execution_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Construct complete observability payload meeting all audit requirements."""
    tools_called_summary = [
        {
            "tool": t.get("tool") or t.get("tool_name"),
            "status": t.get("status"),
            "duration_ms": t.get("duration_ms"),
        }
        for t in (tool_trace or [])
        if isinstance(t, dict)
    ]
    total_sec = round((stage_latencies_ms.get("total_ms", 0) or 0) / 1000.0, 3)
    return {
        "provider": provider,
        "model": model,
        "route_mode": pre_route.mode.value,
        "reason_code": pre_route.reason_code,
        "intent": pre_route.intent,
        "workflow_id": pre_route.workflow_id,
        "workflow_step_count": workflow_step_count,
        "advertised_candidates": list(advertised_candidates),
        "candidate_tool_names": list(pre_route.candidate_tool_names),
        "applied_defaults": list(pre_route.applied_defaults),
        "llm_calls": int(llm_calls),
        "llm_invoked": bool(llm_calls > 0),
        "token_usage": token_usage,
        "final_prompt_tokens_budgeted": final_prompt_tokens,
        "max_output_tokens": {
            "tool_selection": 128,
            "synthesis": 768,
        },
        "tool_count": len(tools_called_summary),
        "tools_called": tools_called_summary,
        "confirmation_state": confirmation_state,
        "interaction_pending": bool(getattr(pre_route, 'interaction', None) or confirmation_state == "REQUESTED_PENDING_CONFIRMATION"),
        "stage_latencies_ms": stage_latencies_ms,
        "total_duration_seconds": total_sec,
        "selected_skill": selected_skill,
        "catalog_diagnostics": pre_route.catalog_diagnostics,
        "citations": citations or [],
        "execution_context": execution_context,
    }


async def stream_bounded_synthesis(
    *,
    agent: "FarmAgent",
    evidence: str,
    user_message: str,
    chat_service: Any,
    stop_event: asyncio.Event,
    start_time: float,
    skills_prompt: str = "",
    memory_facts: str = "",
) -> tuple[str, Dict[str, Any], int, int]:
    """
    Run exactly ONE bounded synthesis LLM pass on the active provider (`ollama` or `azure`),
    enforcing final-prompt token budgeting and separate synthesis output limit (`768` tokens).
    Returns `(synthesized_text, real_token_usage, final_prompt_tokens, ttft_ms)`.
    """
    provider = agent.active_provider
    model_name = agent._get_active_model_name()
    ctx_max = (
        int(getattr(agent.settings, "azure_context_window_max", 16384) or 16384)
        if provider == "azure"
        else int(getattr(agent.settings, "ollama_num_ctx", 4096) or 4096)
    )
    max_synth_out = int(getattr(agent.settings, "llm_synthesis_max_tokens", 768) or 768)

    base_sys_template = QWEN_KNOWLEDGE_PROMPT.format(evidence="")
    pruned_mem = TokenBudgetManager.prune_working_memory(
        context_window_max=ctx_max,
        system_prompt=base_sys_template,
        skills_prompt=skills_prompt,
        tools=None,
        memory_facts=memory_facts,
        user_query=user_message,
        raw_evidence=evidence,
        chat_history=[],
        safety_buffer=max(512, max_synth_out),
        model_name=model_name,
    )

    system_prompt = build_slim_knowledge_prompt(pruned_mem.pruned_evidence or evidence)
    if memory_facts:
        system_prompt = f"{system_prompt}\n\nNGỮ CẢNH BỔ SUNG:\n{memory_facts[:600]}"

    history = ChatHistory(system_message=system_prompt)
    history.add_user_message(user_message)

    # Measure token budget on the ACTUAL final prompt sent to the provider
    final_prompt_str = f"{system_prompt}\n{user_message}"
    final_prompt_tokens = TokenBudgetManager.count_tokens(final_prompt_str, model_name=model_name)

    exec_settings = agent._get_exec_settings(
        enable_native_tools=False,
        max_output_tokens=max_synth_out,
    )

    t0 = time.perf_counter()
    ttft_ms = 0
    first_tok = True
    draft = ""
    real_usage: Dict[str, Any] = {
        "prompt_tokens": "UNKNOWN",
        "completion_tokens": "UNKNOWN",
        "total_tokens": "UNKNOWN",
        "source": "PROVIDER_STREAM_NO_USAGE_METADATA",
    }

    response_stream = chat_service.get_streaming_chat_message_content(
        chat_history=history,
        settings=exec_settings,
        kernel=agent.kernel,
    )
    async for chunk in response_stream:
        if stop_event.is_set():
            draft += "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
            break
        extracted = agent._extract_token_usage(chunk)
        if extracted.get("total_tokens") != "UNKNOWN":
            real_usage = extracted
        if chunk.content:
            if first_tok:
                ttft_ms = int((time.perf_counter() - t0) * 1000)
                first_tok = False
            c_str = chunk.content
            if "\\u" in c_str:
                try:
                    c_str = c_str.encode("utf-8").decode("unicode_escape")
                except Exception:
                    pass
            draft += c_str

    return draft, real_usage, final_prompt_tokens, ttft_ms


async def execute_non_llm_or_deterministic_route(
    *,
    agent: "FarmAgent",
    pre_route: PreLLMRouteDecision,
    user_message: str,
    session_id: str,
    user_id: str,
    farm_id: str,
    chat_service: Any,
    db_history: list,
    stop_event: asyncio.Event,
    selected_doc_ids: Optional[list],
    start_time: float,
    routing_ms: int,
    memory_context: str,
    execution_context_summary: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[str, None]:
    """
    Unified execution handler for `direct_response`, `clarify`, `deny`,
    `direct_tool`, and `deterministic_workflow` across BOTH Qwen and Azure GPT.
    """
    provider = agent.active_provider
    model_name = agent._get_active_model_name()
    skill_decision = SkillRouter.route_query(user_message, active_farm_id=farm_id, include_reflections=False)
    loaded_skill = SkillLoader.load_skill(skill_decision.selected_skill, load_references=False)
    skills_prompt_text = loaded_skill.get_prompt_context(include_references=False) if loaded_skill else ""

    stage_latencies: Dict[str, int] = {
        "routing_ms": routing_ms,
        "tool_execution_ms": 0,
        "workflow_ms": 0,
        "llm_selection_ms": 0,
        "llm_synthesis_ms": 0,
        "total_ms": 0,
    }
    tool_trace: List[Dict[str, Any]] = []
    verified_citations: List[Dict[str, Any]] = []
    sanitized_override: Optional[str] = None
    final_response = ""
    llm_calls = 0
    workflow_steps = 0
    confirmation_state = "NONE"
    final_prompt_tokens: Optional[int] = None
    token_usage: Dict[str, Any] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "source": "NO_LLM_INVOKED",
    }

    # ── A. DIRECT_RESPONSE / CLARIFY / DENY (0 LLM turns, 0 tool calls) ──
    if pre_route.mode in (RouteMode.DIRECT_RESPONSE, RouteMode.CLARIFY, RouteMode.DENY):
        final_response = pre_route.response_message or "Yêu cầu đã được ghi nhận."
        yield final_response
        if pre_route.interaction:
            from app.agents.operational_requests import interaction_event
            yield interaction_event(pre_route.interaction)
        yield "\n\n[AGENT_CITATIONS][][/AGENT_CITATIONS]\n"

        stage_latencies["total_ms"] = int((time.time() - start_time) * 1000)
        obs_metrics = build_standardized_observability_metrics(
            provider=provider,
            model=model_name,
            pre_route=pre_route,
            advertised_candidates=[],
            llm_calls=0,
            token_usage=token_usage,
            tool_trace=[],
            stage_latencies_ms=stage_latencies,
            workflow_step_count=0,
            confirmation_state="NONE",
            selected_skill=skill_decision.selected_skill,
            citations=[],
            execution_context=execution_context_summary,
        )
        agent._log_observability(
            request_id=session_id,
            agent_phase="COMPLETED",
            **obs_metrics,
        )
        await _persist_turn_message(
            session_id=session_id,
            user_id=user_id,
            content=final_response,
            tool_trace=[],
            metrics=obs_metrics,
            token_count=0,
        )
        return

    # ── B. DETERMINISTIC_WORKFLOW (Multi-step registered sequence + 1 bounded synthesis) ──
    if pre_route.mode == RouteMode.DETERMINISTIC_WORKFLOW and pre_route.workflow_id in WORKFLOW_REGISTRY:
        wf_def = WORKFLOW_REGISTRY[pre_route.workflow_id]
        yield f"\n\n⚙️ **Đang thực thi quy trình nghiệp vụ `{wf_def.workflow_id}` ({len(wf_def.steps)} bước)...**\n\n"
        wf_res = await WorkflowRunner.execute(
            workflow=wf_def,
            base_args=pre_route.resolved_arguments,
            requested_metrics=pre_route.requested_metrics,
            stop_event=stop_event,
        )
        tool_trace = wf_res.tool_trace
        workflow_steps = wf_res.steps_executed
        stage_latencies["workflow_ms"] = wf_res.duration_ms
        stage_latencies["tool_execution_ms"] = wf_res.duration_ms

        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
        t_syn = time.perf_counter()
        try:
            llm_calls = 1
            draft, token_usage, final_prompt_tokens, _ttft = await stream_bounded_synthesis(
                agent=agent,
                evidence=wf_res.compact_evidence,
                user_message=user_message,
                chat_service=chat_service,
                stop_event=stop_event,
                start_time=start_time,
                skills_prompt=skills_prompt_text,
                memory_facts="",  # Never contaminate live workflow data with stale memory
            )
            stage_latencies["llm_synthesis_ms"] = int((time.perf_counter() - t_syn) * 1000)
            clean_draft = agent._clean_response_for_storage(draft) or wf_res.fallback_markdown
        except Exception as syn_err:
            logger.warning("Workflow synthesis fallback (%s): %s", type(syn_err).__name__, syn_err)
            stage_latencies["llm_synthesis_ms"] = int((time.perf_counter() - t_syn) * 1000)
            clean_draft = wf_res.fallback_markdown

        defaults_note = format_applied_defaults_note(pre_route.applied_defaults)
        if defaults_note:
            clean_draft = f"{clean_draft}{defaults_note}"

        c_val = CentralizedCitationManager.validate_and_map_citations(
            clean_draft, ev_cands, is_deterministic_response=False
        )
        final_response = c_val.sanitized_response or clean_draft
        sanitized_override = final_response
        verified_citations = c_val.to_public_citations()
        yield final_response

    # ── C. DIRECT_TOOL (Single verified tool, 0 LLM selection turns) ──
    elif pre_route.mode == RouteMode.DIRECT_TOOL and pre_route.primary_tool_name:
        chosen_tool = pre_route.primary_tool_name
        chosen_args = strip_identity_overrides(pre_route.resolved_arguments)

        # Pre-check agronomic safety interlock if explicit high soil moisture stated
        if chosen_tool == "device.control" and chosen_args.get("soil_moisture_pct") is not None and chosen_args.get("action") == "on":
            from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
            interlock_check = IoTSafetyInterlock.evaluate_control_request(
                device_id=str(chosen_args.get("device_id")),
                device_type="pump",
                action="on",
                soil_moisture_pct=float(chosen_args["soil_moisture_pct"]),
                is_confirmed=True,
            )
            if not interlock_check["allowed"] and interlock_check["status"] == "BLOCKED_INTERLOCK":
                confirmation_state = "BLOCKED_INTERLOCK"
                final_response = (
                    f"⛔ **LỆNH BỊ CHẶN BỞI KHÓA AN TOÀN NÔNG HỌC (HIGH_SOIL_MOISTURE_LOCKOUT)**\n\n"
                    f"- **Lý do:** Độ ẩm đất (`{chosen_args['soil_moisture_pct']:.1f}%` >= 38.0% ngưỡng khóa an toàn).\n"
                    f"- **Trạng thái vòng đời lệnh:** `BLOCKED` (chưa gửi yêu cầu xác nhận, chưa phát lệnh phần cứng)."
                )
                tool_trace.append({
                    "tool": chosen_tool,
                    "args": tool_registry._redact_sensitive(chosen_args),
                    "arguments": tool_registry._redact_sensitive(chosen_args),
                    "duration_ms": 1,
                    "status": "blocked",
                    "source": "shared_pre_llm_router",
                })
                yield final_response

        if not final_response:
            yield 'Đang xử lý yêu cầu…\n\n' if chosen_tool in ('device.control','farm_location_update','pump.get_history','irrigation.analyze_need','classify_pineapple_disease') else f"\n\n⚙️ **Thực thi trực tiếp công cụ đã xác minh: `{chosen_tool}` (`direct_tool`)...**\n\n"
            t_tool = time.perf_counter()
            t_timeout = 60.0 if chosen_tool in ("knowledge.search", "kb.search") else 30.0
            farm_target_source = None
            if chosen_tool in ("farm.list", "farm.get"):
                from app.agents.farm_lookup import execute_farm_lookup
                tool_res, chosen_args, farm_target_source = await execute_farm_lookup(
                    chosen_tool, chosen_args, user_message, tool_registry, t_timeout,
                )
            else:
                tool_res = await tool_registry.execute(chosen_tool, chosen_args, timeout=t_timeout)
            tool_dur_ms = int((time.perf_counter() - t_tool) * 1000)
            stage_latencies["tool_execution_ms"] = tool_dur_ms

            evidence_text = (
                "\n".join([it.get("text", "") for it in tool_res.content if isinstance(it, dict) and "text" in it])
                if hasattr(tool_res, "content") and isinstance(tool_res.content, list)
                else str(tool_res)
            )
            try:
                parsed_res = json.loads(evidence_text)
            except Exception:
                parsed_res = None

            tool_trace.append({
                "tool": chosen_tool,
                "args": tool_registry._redact_sensitive(chosen_args),
                "arguments": tool_registry._redact_sensitive(chosen_args),
                "duration": round(tool_dur_ms / 1000.0, 3),
                "duration_ms": tool_dur_ms,
                "status": "error" if getattr(tool_res, "isError", False) else "success",
                "source": "shared_direct_tool",
                "provenance": getattr(tool_res, 'provenance', None),
                "farm_id_source": farm_target_source,
                "result_preview": json.dumps(tool_registry._redact_sensitive(parsed_res), ensure_ascii=False)[:4000] if parsed_res is not None else evidence_text[:4000],
                "response": tool_registry._redact_sensitive(parsed_res) if parsed_res is not None else evidence_text[:4000],
                "output_data": tool_registry._redact_sensitive(parsed_res) if parsed_res is not None else evidence_text[:4000],
            })

            from app.agents.knowledge_fallback import maybe_fallback_to_web, parse_tool_result
            eff_tool, eff_args, eff_res = await maybe_fallback_to_web(
                chosen_tool, chosen_args, tool_res, tool_trace, stop_event=stop_event,
            )
            if eff_tool != chosen_tool:
                stage_latencies["tool_execution_ms"] += int(tool_trace[-1].get("duration_ms", 0))
                yield "🔎 Tài liệu nội bộ chưa đủ bằng chứng; đang đối chiếu nguồn web bổ sung.\n\n"
                chosen_tool, chosen_args, tool_res = eff_tool, eff_args, eff_res
                evidence_text, parsed_res = parse_tool_result(tool_res)

            # 1. Human-in-the-Loop Confirmation Required (`requested`, NOT `acknowledged` or `observed`)
            if isinstance(parsed_res, dict) and parsed_res.get("status") == "pending_confirmation":
                confirmation_state = "REQUESTED_PENDING_CONFIRMATION"
                from app.agents.operational_requests import interaction_event
                final_response = 'Yêu cầu chưa được thực hiện. Vui lòng xem thông tin và xác nhận hoặc từ chối ngay trong chat.'
                yield final_response
                yield interaction_event(parsed_res.get('interaction') or {'kind':'approval', 'action_id':parsed_res['action_id'], 'title':'Xác nhận thao tác', 'status':'PENDING'})

            elif chosen_tool == 'classify_pineapple_disease':
                from app.agents.operational_results import diagnose_with_evidence
                final_response, verified_citations = await diagnose_with_evidence(tool_res, user_message, tool_registry, tool_trace)
                sanitized_override = final_response
                yield final_response
            elif chosen_tool in ('pump.get_history', 'device.control', 'farm_location_update', 'irrigation.analyze_need'):
                from app.agents.operational_results import render_operation
                final_response = render_operation(chosen_tool, tool_res)
                sanitized_override = final_response
                yield final_response
                if getattr(tool_res, 'isError', False):
                    yield '[CHAT_DEBUG]' + json.dumps({'tool':chosen_tool, 'error_code':parsed_res.get('error_code') if isinstance(parsed_res, dict) else 'TOOL_ERROR', 'request_id':(parsed_res or {}).get('request_id') if isinstance(parsed_res, dict) else None}) + '[/CHAT_DEBUG]'

            # 2. Sensor Telemetry Grounding Pipeline
            elif chosen_tool in ("farm.list", "farm.get"):
                from app.agents.farm_lookup import render_farm_result
                final_response = render_farm_result(chosen_tool, tool_res, chosen_args, farm_target_source)
                sanitized_override = final_response
                yield final_response
            elif chosen_tool == "database.query_sensors":
                is_err = bool(getattr(tool_res, "isError", False)) or (
                    isinstance(parsed_res, dict) and parsed_res.get("isError")
                )
                if is_err or parsed_res is None:
                    final_response = (
                        f"❌ **Không thể truy xuất dữ liệu cảm biến (`{chosen_tool}`):**\n\n"
                        f"- **Chi tiết:** `{evidence_text[:300] or 'Lỗi kết nối ThingsBoard / CSDL'}`"
                    )
                    yield final_response
                else:
                    projection = project_sensor_results(
                        raw_tool_output=parsed_res,
                        requested_metrics=pre_route.requested_metrics,
                        hours_requested=int(chosen_args.get("hours") or 24),
                        target_station=pre_route.target_station_name or chosen_args.get("device_id"),
                        farm_id=str(chosen_args.get("farm_id") or farm_id or ""),
                    )
                    tool_trace[-1]["requested_metrics"] = projection.get("requested_metrics")
                    tool_trace[-1]["temporal_status"] = projection.get("overall_temporal_status")
                    tool_trace[-1]["sensor_ledger"] = build_sensor_ledger_payload(projection)

                    if not is_analytical_sensor_query(user_message):
                        raw_det = format_deterministic_sensor_response(projection, user_query=user_message)
                        defaults_note = format_applied_defaults_note(pre_route.applied_defaults)
                        if defaults_note:
                            raw_det = f"{raw_det}{defaults_note}"
                        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(
                            tool_trace, default_query_timestamp=projection.get("query_timestamp")
                        )
                        c_val = CentralizedCitationManager.validate_and_map_citations(
                            raw_det, ev_cands, is_deterministic_response=True
                        )
                        final_response = c_val.sanitized_response
                        sanitized_override = final_response
                        verified_citations = c_val.to_public_citations()
                        yield final_response
                    else:
                        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(
                            tool_trace, default_query_timestamp=projection.get("query_timestamp")
                        )
                        sensor_ev = format_projected_evidence_for_llm(projection)
                        t_syn = time.perf_counter()
                        llm_calls = 1
                        draft, token_usage, final_prompt_tokens, _ttft = await stream_bounded_synthesis(
                            agent=agent,
                            evidence=sensor_ev,
                            user_message=user_message,
                            chat_service=chat_service,
                            stop_event=stop_event,
                            start_time=start_time,
                            skills_prompt=skills_prompt_text,
                            memory_facts="",  # Isolate live sensor analysis from stale memory
                        )
                        stage_latencies["llm_synthesis_ms"] = int((time.perf_counter() - t_syn) * 1000)
                        guard_ok = validate_sensor_llm_response(draft, projection)
                        if guard_ok.get("passed"):
                            clean_d = agent._clean_response_for_storage(draft)
                            c_val = CentralizedCitationManager.validate_and_map_citations(
                                clean_d, ev_cands, is_deterministic_response=False
                            )
                            final_response = c_val.sanitized_response
                        else:
                            raw_det = format_deterministic_sensor_response(projection, user_query=user_message)
                            c_val = CentralizedCitationManager.validate_and_map_citations(
                                raw_det, ev_cands, is_deterministic_response=True
                            )
                            final_response = c_val.sanitized_response
                        sanitized_override = final_response
                        verified_citations = c_val.to_public_citations()
                        yield final_response

            # 3. Simple Operational Tools (Weather / Devices / Alarms -> 0 LLM calls when non-analytical)
            elif not getattr(tool_res, "isError", False) and chosen_tool in (
                "weather.get_current", "weather.get_forecast", "database.get_devices", "database.get_alarms"
            ):
                simple_md = format_simple_operational_tool_response(
                    chosen_tool, parsed_res, evidence_text, pre_route.applied_defaults
                )
                if simple_md:
                    final_response = simple_md
                    sanitized_override = final_response
                    yield final_response

            # 4. Knowledge RAG / FAO-56 / Vision / Web Synthesis (1 bounded LLM call)
            if not final_response:
                is_empty_rag = (
                    chosen_tool in ("knowledge.search", "kb.search")
                    and (
                        getattr(tool_res, "isError", False)
                        or (
                            isinstance(parsed_res, dict)
                            and (
                                parsed_res.get("has_sufficient_evidence") is False
                                or not (parsed_res.get("documents") or parsed_res.get("evidence"))
                            )
                        )
                    )
                )
                if is_empty_rag:
                    final_response = (
                        "Dữ liệu hiện có chưa đề cập đến vấn đề này: Không tìm thấy đoạn tài liệu nào đạt ngưỡng tin cậy "
                        "trong Cơ sở tri thức đã thẩm định cho câu hỏi trên. Hệ thống không tự suy diễn ngoài tài liệu gốc."
                    )
                    sanitized_override = final_response
                    yield final_response
                elif getattr(tool_res, "isError", False):
                    final_response = f"❌ **Không thể thực thi `{chosen_tool}`:** {evidence_text[:400]}"
                    sanitized_override = final_response
                    yield final_response
                else:
                    ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
                    formatted_primary = agent._format_tool_evidence_for_qwen(chosen_tool, evidence_text, parsed_res)
                    if ev_cands and chosen_tool == "irrigation.analyze_need":
                        compact_ev = f"{formatted_primary}\n\nTÀI LIỆU ĐỐI CHỨNG:\n{CentralizedCitationManager.format_evidence_for_llm(ev_cands)}"
                    elif ev_cands:
                        compact_ev = CentralizedCitationManager.format_evidence_for_llm(ev_cands)
                    else:
                        compact_ev = formatted_primary

                    mem_for_synth = "" if chosen_tool in LIVE_OPERATIONAL_TOOLS else memory_context
                    t_syn = time.perf_counter()
                    llm_calls = 1
                    draft, token_usage, final_prompt_tokens, _ttft = await stream_bounded_synthesis(
                        agent=agent,
                        evidence=compact_ev,
                        user_message=user_message,
                        chat_service=chat_service,
                        stop_event=stop_event,
                        start_time=start_time,
                        skills_prompt=skills_prompt_text,
                        memory_facts=mem_for_synth,
                    )
                    stage_latencies["llm_synthesis_ms"] = int((time.perf_counter() - t_syn) * 1000)
                    clean_d = agent._clean_response_for_storage(draft)
                    defaults_note = format_applied_defaults_note(pre_route.applied_defaults)
                    if defaults_note:
                        clean_d = f"{clean_d}{defaults_note}"
                    c_val = CentralizedCitationManager.validate_and_map_citations(
                        clean_d, ev_cands, is_deterministic_response=False
                    )
                    final_response = c_val.sanitized_response or clean_d
                    sanitized_override = final_response
                    verified_citations = c_val.to_public_citations()
                    yield final_response

    # Emit standardized SSE footers
    if sanitized_override is not None:
        yield f"\n\n[AGENT_SANITIZED_CONTENT]{json.dumps(sanitized_override, ensure_ascii=False)}[/AGENT_SANITIZED_CONTENT]\n"
    yield f"\n\n[AGENT_CITATIONS]{json.dumps(verified_citations, ensure_ascii=False)}[/AGENT_CITATIONS]\n"
    if tool_trace:
        yield f"\n\n[AGENT_TRACE]{json.dumps(tool_trace, ensure_ascii=False)}[/AGENT_TRACE]\n"

    stage_latencies["total_ms"] = int((time.time() - start_time) * 1000)
    obs_metrics = build_standardized_observability_metrics(
        provider=provider,
        model=model_name,
        pre_route=pre_route,
        advertised_candidates=[],  # Pre-LLM deterministic execution advertised 0 schemas for tool selection
        llm_calls=llm_calls,
        token_usage=token_usage,
        tool_trace=tool_trace,
        stage_latencies_ms=stage_latencies,
        workflow_step_count=workflow_steps,
        confirmation_state=confirmation_state,
        selected_skill=skill_decision.selected_skill,
        citations=verified_citations,
        final_prompt_tokens=final_prompt_tokens,
        execution_context=execution_context_summary,
    )
    agent._log_observability(
        request_id=session_id,
        agent_phase="COMPLETED",
        **obs_metrics,
    )

    stored_text = sanitized_override or agent._clean_response_for_storage(final_response) or "Phản hồi đã xử lý hoàn tất."
    real_tok = token_usage.get("total_tokens")
    await _persist_turn_message(
        session_id=session_id,
        user_id=user_id,
        content=stored_text,
        tool_trace=tool_trace,
        metrics=obs_metrics,
        token_count=real_tok if isinstance(real_tok, int) and llm_calls > 0 else None,
    )


async def _persist_turn_message(
    *,
    session_id: str,
    user_id: str,
    content: str,
    tool_trace: List[Dict[str, Any]],
    metrics: Dict[str, Any],
    token_count: Optional[int],
) -> None:
    try:
        async with get_session_context() as db_session:
            repo = ChatHistoryRepository(db_session)
            from app.services.chat_interaction_history import persist_assistant
            await persist_assistant(repo, session_id, user_id, content, tool_trace, metrics, token_count)
            await db_session.commit()
    except Exception as save_err:
        logger.exception("Failed to persist assistant reply for session %s", session_id)
        raise RuntimeError("Không thể lưu câu trả lời vào lịch sử hội thoại. Vui lòng thử lại.") from save_err
