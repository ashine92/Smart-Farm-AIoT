"""
Deterministic Business Workflows for Multi-Step Farm Operations.

Represents well-known multi-step domain sequences with explicit step IDs,
tool bindings, parameter resolution, step dependencies (`depends_on`), and
compact grounded evidence assembly for single-pass synthesis.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any, Callable, Dict, List, Optional

from app.citations.manager import CentralizedCitationManager
from app.mcp.core.tool_registry import tool_registry
from app.sensors.sensor_registry import (
    build_sensor_ledger_payload,
    format_projected_evidence_for_llm,
    project_sensor_results,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkflowStepSpec:
    step_id: str
    tool_name: str
    description_vi: str
    depends_on: List[str] = field(default_factory=list)
    arg_builder: Optional[Callable[[Dict[str, Any], Dict[str, Any]], Dict[str, Any]]] = None


@dataclass(frozen=True)
class WorkflowDefinition:
    workflow_id: str
    name_vi: str
    description_vi: str
    required_sub_intents: frozenset[str]
    steps: List[WorkflowStepSpec]

    @property
    def required_tools(self) -> List[str]:
        return [s.tool_name for s in self.steps]


@dataclass
class WorkflowExecutionResult:
    workflow_id: str
    steps_executed: int
    all_succeeded: bool
    tool_trace: List[Dict[str, Any]]
    compact_evidence: str
    fallback_markdown: str
    verified_citations: List[Dict[str, Any]]
    duration_ms: int


def _args_stations_telemetry(base_args: Dict[str, Any], _prior: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "farm_id": base_args["farm_id"],
        "device_id": base_args.get("device_id") or "ALL",
        "hours": int(base_args.get("hours") or 24),
    }


def _args_rain_forecast(base_args: Dict[str, Any], _prior: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "farm_id": base_args["farm_id"],
        "days": int(base_args.get("days") or 3),
    }


def _args_irrigation_fao56(base_args: Dict[str, Any], _prior: Dict[str, Any]) -> Dict[str, Any]:
    args: Dict[str, Any] = {
        "farm_id": base_args["farm_id"],
        "include_forecast": True,
    }
    if base_args.get("plot_id"):
        args["plot_id"] = base_args["plot_id"]
    return args


def _args_observed_sensor(base_args: Dict[str, Any], _prior: Dict[str, Any]) -> Dict[str, Any]:
    args: Dict[str, Any] = {
        "farm_id": base_args["farm_id"],
        "hours": int(base_args.get("hours") or 24),
    }
    if base_args.get("device_id"):
        args["device_id"] = base_args["device_id"]
    return args


def _args_agronomic_standard(base_args: Dict[str, Any], _prior: Dict[str, Any]) -> Dict[str, Any]:
    args: Dict[str, Any] = {
        "query": str(base_args.get("query") or ""),
        "limit": 3,
    }
    if base_args.get("doc_ids"):
        args["doc_ids"] = base_args["doc_ids"]
    return args


WORKFLOW_REGISTRY: Dict[str, WorkflowDefinition] = {
    "wf.irrigation_decision_bundle": WorkflowDefinition(
        workflow_id="wf.irrigation_decision_bundle",
        name_vi="So sánh trạm quan trắc, dự báo mưa & phân tích nhu cầu tưới FAO-56",
        description_vi=(
            "Chuỗi nghiệp vụ 3 bước: (1) Lấy số đo từ các trạm quan trắc trong nông trại, "
            "(2) Xem dự báo lượng mưa sắp tới, (3) Phân tích cân bằng nước vùng rễ FAO-56."
        ),
        required_sub_intents=frozenset({"telemetry", "weather_forecast", "irrigation_analysis"}),
        steps=[
            WorkflowStepSpec(
                step_id="stations_telemetry",
                tool_name="database.query_sensors",
                description_vi="Truy xuất số đo các trạm cảm biến trong nông trại",
                depends_on=[],
                arg_builder=_args_stations_telemetry,
            ),
            WorkflowStepSpec(
                step_id="rain_forecast",
                tool_name="weather.get_forecast",
                description_vi="Truy xuất dự báo thời tiết và lượng mưa",
                depends_on=[],
                arg_builder=_args_rain_forecast,
            ),
            WorkflowStepSpec(
                step_id="irrigation_fao56",
                tool_name="irrigation.analyze_need",
                description_vi="Tính toán cân bằng nước vùng rễ FAO-56 kết hợp dự báo mưa",
                depends_on=["stations_telemetry", "rain_forecast"],
                arg_builder=_args_irrigation_fao56,
            ),
        ],
    ),
    "wf.sensor_vs_agronomic_standard": WorkflowDefinition(
        workflow_id="wf.sensor_vs_agronomic_standard",
        name_vi="Đối chiếu số đo cảm biến thực địa với ngưỡng khuyến nghị nông học",
        description_vi=(
            "Chuỗi nghiệp vụ 2 bước: (1) Đọc số đo thực tế tại trạm cảm biến, "
            "(2) Tra cứu ngưỡng canh tác khuyến nghị từ Cơ sở tri thức RAG."
        ),
        required_sub_intents=frozenset({"telemetry", "knowledge_search"}),
        steps=[
            WorkflowStepSpec(
                step_id="observed_sensor",
                tool_name="database.query_sensors",
                description_vi="Đọc số đo thực địa từ trạm cảm biến",
                depends_on=[],
                arg_builder=_args_observed_sensor,
            ),
            WorkflowStepSpec(
                step_id="agronomic_standard",
                tool_name="knowledge.search",
                description_vi="Tra cứu ngưỡng kỹ thuật khuyến nghị từ tài liệu thẩm định",
                depends_on=[],
                arg_builder=_args_agronomic_standard,
            ),
        ],
    ),
}


def match_registered_workflow(sub_intents: set[str]) -> Optional[WorkflowDefinition]:
    """Return a registered workflow if `sub_intents` exactly matches its required domain steps."""
    if not sub_intents or len(sub_intents) < 2:
        return None
    frozen = frozenset(sub_intents)
    for wf in WORKFLOW_REGISTRY.values():
        if wf.required_sub_intents == frozen:
            return wf
    return None


def _summarize_forecast_for_workflow(parsed_forecast: Any) -> str:
    if not isinstance(parsed_forecast, dict):
        return str(parsed_forecast)[:500]
    days = parsed_forecast.get("forecast") or parsed_forecast.get("daily") or []
    lines = [f"DỰ BÁO THỜI TIẾT & LƯỢNG MƯA ({parsed_forecast.get('farm_name', 'Nông trại')}):"]
    for item in days[:5]:
        if isinstance(item, dict):
            dt = item.get("date") or item.get("dt_txt") or "N/A"
            rain = item.get("rainfall") if item.get("rainfall") is not None else item.get("precipitation_sum", 0)
            t_min = item.get("temp_min", item.get("temperature_min", "N/A"))
            t_max = item.get("temp_max", item.get("temperature_max", "N/A"))
            cond = item.get("condition") or item.get("description") or ""
            lines.append(f"- Ngày {dt}: Mưa dự báo {rain} mm | Nhiệt độ {t_min}–{t_max}°C {f'({cond})' if cond else ''}")
    return "\n".join(lines)


class WorkflowRunner:
    """Executes a verified deterministic workflow with dependency tracking and compact evidence projection."""

    @staticmethod
    async def execute(
        workflow: WorkflowDefinition,
        base_args: Dict[str, Any],
        requested_metrics: Optional[List[str]] = None,
        stop_event: Optional[asyncio.Event] = None,
    ) -> WorkflowExecutionResult:
        t_wf_start = time.time()
        prior_outputs: Dict[str, Any] = {}
        tool_trace: List[Dict[str, Any]] = []
        evidence_blocks: List[str] = []
        all_ok = True

        for idx, step in enumerate(workflow.steps, start=1):
            if stop_event and stop_event.is_set():
                all_ok = False
                break

            # Verify upstream dependencies completed
            missing_deps = [dep for dep in step.depends_on if dep not in prior_outputs]
            if missing_deps:
                all_ok = False
                tool_trace.append({
                    "workflow_id": workflow.workflow_id,
                    "step_id": step.step_id,
                    "step_index": idx,
                    "depends_on": list(step.depends_on),
                    "tool": step.tool_name,
                    "args": {},
                    "duration_ms": 0,
                    "status": "SKIPPED_DEPENDENCY_FAILED",
                    "result_preview": f"Skipped due to missing upstream steps: {missing_deps}",
                })
                continue

            step_args = step.arg_builder(base_args, prior_outputs) if step.arg_builder else dict(base_args)
            timeout_s = 60.0 if step.tool_name == "knowledge.search" else 30.0
            t0 = time.time()
            res = await tool_registry.execute(step.tool_name, step_args, timeout=timeout_s)
            dur_ms = int((time.time() - t0) * 1000)

            raw_txt = (
                "\n".join([it.get("text", "") for it in res.content if isinstance(it, dict) and "text" in it])
                if hasattr(res, "content") and isinstance(res.content, list)
                else str(res)
            )
            try:
                parsed = json.loads(raw_txt)
            except Exception:
                parsed = None

            is_err = bool(getattr(res, "isError", False))
            if is_err:
                all_ok = False

            trace_entry: Dict[str, Any] = {
                "workflow_id": workflow.workflow_id,
                "step_id": step.step_id,
                "step_index": idx,
                "depends_on": list(step.depends_on),
                "tool": step.tool_name,
                "args": step_args,
                "arguments": step_args,
                "duration": round(dur_ms / 1000.0, 3),
                "duration_ms": dur_ms,
                "status": "error" if is_err else "success",
                "source": "deterministic_workflow",
                "result_preview": raw_txt[:4000],
                "response": parsed if parsed is not None else raw_txt[:4000],
                "output_data": parsed if parsed is not None else raw_txt[:4000],
            }

            if not is_err:
                prior_outputs[step.step_id] = parsed if parsed is not None else raw_txt
                if step.tool_name == "database.query_sensors" and isinstance(parsed, (list, dict)) and parsed:
                    proj = project_sensor_results(
                        raw_tool_output=parsed,
                        requested_metrics=requested_metrics,
                        hours_requested=int(step_args.get("hours") or 24),
                        target_station=(
                            step_args.get("device_id")
                            if step_args.get("device_id") and step_args.get("device_id") != "ALL"
                            else None
                        ),
                        farm_id=str(step_args.get("farm_id") or ""),
                    )
                    trace_entry["sensor_ledger"] = build_sensor_ledger_payload(proj)
                    evidence_blocks.append(format_projected_evidence_for_llm(proj))
                elif step.tool_name == "weather.get_forecast":
                    evidence_blocks.append(_summarize_forecast_for_workflow(parsed))
                elif step.tool_name == "irrigation.analyze_need" and isinstance(parsed, dict):
                    from app.agents.farm_agent import FarmAgent
                    evidence_blocks.append(
                        FarmAgent._format_tool_evidence_for_qwen("irrigation.analyze_need", raw_txt, parsed)
                    )
            else:
                evidence_blocks.append(f"[Bước {idx} - {step.tool_name} gặp lỗi]: {raw_txt[:300]}")

            tool_trace.append(trace_entry)

        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
        if ev_cands:
            numbered_ev = CentralizedCitationManager.format_evidence_for_llm(ev_cands)
            evidence_blocks.append(f"BẰNG CHỨNG ĐỐI CHỨNG ĐÁNH SỐ:\n{numbered_ev}")

        compact_evidence = "\n\n".join(b for b in evidence_blocks if b)
        fallback_md = f"### 📋 Kết quả thực thi quy trình: {workflow.name_vi}\n\n{compact_evidence}"
        total_ms = int((time.time() - t_wf_start) * 1000)

        return WorkflowExecutionResult(
            workflow_id=workflow.workflow_id,
            steps_executed=len(tool_trace),
            all_succeeded=all_ok,
            tool_trace=tool_trace,
            compact_evidence=compact_evidence,
            fallback_markdown=fallback_md,
            verified_citations=[],
            duration_ms=total_ms,
        )
