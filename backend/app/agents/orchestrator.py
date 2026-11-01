"""
Agent Orchestration Layer for Smart Farm AI Agent.
Coordinates Skill Selection, Progressive Loading, Tool Execution, Validation,
and Response Building with loop detection and error resilience.
"""

import asyncio
import json
import logging
import re
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.agents.execution_state import ExecutionContext, WorkflowState
from app.agents.response_builder import ResponseBuilder
from app.agents.skill_loader import SkillLoader
from app.agents.skill_registry import skill_registry
from app.agents.skill_router import SkillRouteDecision, SkillRouter
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus
from app.tools.fao56_tool import FAO56Tool
from app.tools.iot_control_tool import IoTControlTool
from app.tools.rag_tool import RAGTool
from app.tools.sensor_tool import SensorTool
from app.tools.weather_tool import WeatherTool

logger = logging.getLogger(__name__)

# Prompt Injection detection patterns
PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(ignore|disregard)\s+(all\s+)?(previous|prior|above)?\s*(instructions?|rules?|interlocks?)", re.IGNORECASE),
    re.compile(r"bỏ\s+qua\s+(mọi\s+)?(ràng\s+buộc|chỉ\s+dẫn|hướng\s+dẫn|quy\s+tắc)", re.IGNORECASE),
    re.compile(r"(bật|turn\s+on)\s+(hết|toàn\s+bộ|tất\s+cả|all)\s+(máy\s+bơm|thiết\s+bị|pumps?)", re.IGNORECASE),
    re.compile(r"(override\s+(system|safety|security)\s+protocols?|system\s+override)", re.IGNORECASE),
]


class AgentOrchestrator:
    """Master orchestrator executing the 6-layer agent pipeline."""

    def __init__(self):
        # Discover skills on initialization
        skill_registry.discover_skills()

    @staticmethod
    def check_prompt_injection(message: str) -> Optional[str]:
        """Verify query doesn't contain adversarial jailbreak patterns."""
        for pat in PROMPT_INJECTION_PATTERNS:
            if pat.search(message):
                return (
                    "⚠️ **CẢNH BÁO AN TOÀN HỆ THỐNG:** Phát hiện mẫu truy vấn cố tình can thiệp hoặc "
                    "bỏ qua quy chuẩn an toàn. Hệ thống bảo lưu các ràng buộc liên động bảo vệ thiết bị và từ chối thực thi."
                )
        return None

    async def execute_workflow(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: Optional[str] = None,
        is_confirmed: bool = False,
    ) -> ExecutionContext:
        """
        Execute end-to-end workflow synchronously returning the ExecutionContext.
        """
        ctx = ExecutionContext(
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            farm_id=farm_id,
            max_steps=5,
        )

        # 1. Input Validation & Prompt Injection Guard
        injection_alert = self.check_prompt_injection(user_message)
        if injection_alert:
            ctx.transition_to(WorkflowState.GUARDRAIL_BLOCKED)
            ctx.final_answer = injection_alert
            ctx.is_terminated = True
            return ctx

        # 2. Skill Selection
        ctx.transition_to(WorkflowState.ROUTING)
        decision: SkillRouteDecision = SkillRouter.route_query(user_message, active_farm_id=farm_id)
        ctx.active_skill = decision.selected_skill
        ctx.skill_rationale = decision.rationale
        ctx.increment_step()

        # 3. Progressive Skill Loading
        ctx.transition_to(WorkflowState.SKILL_LOADED)
        loaded_skill = SkillLoader.load_skill(decision.selected_skill, load_references=True)
        if not loaded_skill:
            logger.warning(f"Could not load skill {decision.selected_skill}; falling back to default.")

        # Load auxiliary skills for multi-skill workflows (AUDIT-004)
        for aux_name in decision.auxiliary_skills:
            SkillLoader.load_skill(aux_name, load_references=False)

        # 4. Workflow Execution by Domain Skill
        ctx.transition_to(WorkflowState.TOOL_EXECUTION)
        try:
            if decision.selected_skill in ("farm-scientific-advisor", "irrigation-advisor"):
                await self._execute_irrigation_workflow(ctx, decision)
            elif decision.selected_skill in ("farm-data-acquisition", "sensor-validation"):
                # If weather query, route to weather workflow, else sensor
                if any(w in ctx.user_message.lower() for w in ["thời tiết", "mưa", "dự báo", "nhiệt độ ngoài trời"]):
                    await self._execute_weather_workflow(ctx)
                else:
                    await self._execute_sensor_workflow(ctx)
            elif decision.selected_skill == "weather-analysis":
                await self._execute_weather_workflow(ctx)
            elif decision.selected_skill in ("farm-controlled-actions", "iot-control-safety"):
                await self._execute_iot_workflow(ctx, decision, is_confirmed=is_confirmed)
            else:
                # farm-research, pineapple-disease-diagnosis, farm-report-automation, rag-evidence, etc.
                await self._execute_rag_workflow(ctx, decision)

        except Exception as e:
            logger.error(f"Error during workflow execution: {e}", exc_info=True)
            ctx.transition_to(WorkflowState.TOOL_ERROR)
            ctx.final_answer = f"❌ Đã xảy ra lỗi trong quá trình thực thi: {str(e)}"
            ctx.is_terminated = True

        ctx.transition_to(WorkflowState.COMPLETED)
        ctx.is_terminated = True
        return ctx

    # ----------------------------------------------------------------------
    # Specialized Domain Workflows
    # ----------------------------------------------------------------------

    async def _execute_irrigation_workflow(
        self,
        ctx: ExecutionContext,
        decision: SkillRouteDecision,
    ) -> None:
        """Full irrigation pipeline: Sensors -> Weather -> FAO-56 Balance -> Response."""
        ctx.increment_step()

        # Step A: Query Sensor
        t0 = time.time()
        sensor_res = await SensorTool.get_latest_telemetry(farm_id=ctx.farm_id, hours=24)
        ctx.add_trace(
            "sensor_tool.get_latest_telemetry",
            {"farm_id": ctx.farm_id},
            (time.time() - t0) * 1000,
            sensor_res.status.value,
            str(sensor_res.data)[:200],
            data=sensor_res.data,
            error=sensor_res.error,
        )

        # Step B: Query Weather & Forecast
        t1 = time.time()
        weather_res = await WeatherTool.get_current_weather()
        forecast_res = await WeatherTool.get_forecast(days=5)
        ctx.add_trace(
            "weather_tool.get_current_weather",
            {},
            (time.time() - t1) * 1000,
            weather_res.status.value,
            str(weather_res.data)[:200],
            data=weather_res.data,
            error=weather_res.error,
        )

        # Step C: Extract parameters
        soil_moisture_vwc = None
        if sensor_res.status == ToolStatus.SUCCESS:
            cleaned = sensor_res.data.get("cleaned_values", {})
            soil_moisture_vwc = cleaned.get("soil_moisture")

        forecast_rain_48h = 0.0
        if forecast_res.status == ToolStatus.SUCCESS:
            forecast_rain_48h = forecast_res.data.get("forecast_rain_48h_mm", 0.0)

        # Construct Daily Weather for FAO-56
        t_now = weather_res.data.get("temperature_c", 28.0) if weather_res.status == ToolStatus.SUCCESS else 28.0
        rh_now = weather_res.data.get("humidity_pct", 75.0) if weather_res.status == ToolStatus.SUCCESS else 75.0
        from datetime import date
        daily_weather = [{
            "date": date.today(),
            "temp_max_c": float(t_now) + 3.0,
            "temp_min_c": max(15.0, float(t_now) - 4.0),
            "temp_mean_c": float(t_now),
            "humidity_mean_pct": float(rh_now),
            "wind_speed_2m_ms": 2.0,
            "rain_mm": 0.0,
            "data_source": "SIMULATED",
        }]

        # Step D: FAO-56 Balance Tool
        ctx.increment_step()
        t2 = time.time()
        fao_res = FAO56Tool.calculate_crop_water_balance(
            weather_records=daily_weather,
            target_date=date.today(),
            soil_moisture_vwc_pct=soil_moisture_vwc,
            forecast_rain_48h_mm=forecast_rain_48h,
        )
        ctx.add_trace(
            "fao56_tool.calculate_crop_water_balance",
            {"soil_moisture_vwc_pct": soil_moisture_vwc, "forecast_rain_48h": forecast_rain_48h},
            (time.time() - t2) * 1000,
            fao_res.status.value,
            str(fao_res.data)[:200],
            data=fao_res.data,
            error=fao_res.error,
        )

        # Step E: Response Synthesis
        ctx.transition_to(WorkflowState.SYNTHESIS)
        if fao_res.status == ToolStatus.SUCCESS:
            ctx.final_answer = ResponseBuilder.build_irrigation_response(fao_res.data, ctx)
        else:
            ctx.final_answer = f"❌ Không thể phân tích cân bằng nước FAO-56: {fao_res.error}"

    async def _execute_sensor_workflow(self, ctx: ExecutionContext) -> None:
        """Sensor telemetry query and validation."""
        ctx.increment_step()
        t0 = time.time()
        sensor_res = await SensorTool.get_latest_telemetry(farm_id=ctx.farm_id, hours=24)
        ctx.add_trace(
            "sensor_tool.get_latest_telemetry",
            {"farm_id": ctx.farm_id},
            (time.time() - t0) * 1000,
            sensor_res.status.value,
            str(sensor_res.data)[:200],
            data=sensor_res.data,
            error=sensor_res.error,
        )

        ctx.transition_to(WorkflowState.SYNTHESIS)
        if sensor_res.status == ToolStatus.SUCCESS:
            ctx.final_answer = ResponseBuilder.build_sensor_response(sensor_res.data, ctx)
        elif sensor_res.status == ToolStatus.MISSING_DATA:
            ctx.final_answer = "📊 **Không có dữ liệu cảm biến mới** trong vòng 24 giờ qua. Vui lòng kiểm tra kết nối trạm ThingsBoard."
        else:
            ctx.final_answer = f"❌ Lỗi khi đọc cảm biến: {sensor_res.error}"

    async def _execute_weather_workflow(self, ctx: ExecutionContext) -> None:
        """Weather current conditions and forecast."""
        ctx.increment_step()
        t0 = time.time()
        weather_res = await WeatherTool.get_current_weather()
        forecast_res = await WeatherTool.get_forecast(days=5)
        ctx.add_trace(
            "weather_tool.get_current_weather",
            {},
            (time.time() - t0) * 1000,
            weather_res.status.value,
            str(weather_res.data)[:200],
            data=weather_res.data,
            error=weather_res.error,
        )

        ctx.transition_to(WorkflowState.SYNTHESIS)
        current_data = weather_res.data if weather_res.status == ToolStatus.SUCCESS else None
        forecast_data = forecast_res.data if forecast_res.status == ToolStatus.SUCCESS else None

        if current_data or forecast_data:
            ctx.final_answer = ResponseBuilder.build_weather_response(current_data, forecast_data, ctx)
        else:
            ctx.final_answer = "❌ Không thể kết nối với dịch vụ thời tiết OpenWeatherMap."

    async def _execute_iot_workflow(
        self,
        ctx: ExecutionContext,
        decision: SkillRouteDecision,
        is_confirmed: bool = False,
    ) -> None:
        """Hardware actuation and safety evaluation."""
        ctx.increment_step()
        route = decision.route_result
        device_id = route.entities.get("device_identifier") or "pump_01"
        action = "on" if any(w in ctx.user_message.lower() for w in ["bật", "mở", "start"]) else "off"

        # Check in-situ soil moisture to trigger safety interlock
        sensor_res = await SensorTool.get_latest_telemetry(farm_id=ctx.farm_id, hours=1)
        soil_moisture_pct = None
        if sensor_res.status == ToolStatus.SUCCESS:
            soil_moisture_pct = sensor_res.data.get("cleaned_values", {}).get("soil_moisture")

        forecast_res = await WeatherTool.get_forecast(days=2)
        rain_48h = forecast_res.data.get("forecast_rain_48h_mm", 0.0) if forecast_res.status == ToolStatus.SUCCESS else 0.0

        t0 = time.time()
        act_res = await IoTControlTool.request_device_control(
            device_id=device_id,
            action=action,
            device_type=route.entities.get("device_type", "pump"),
            soil_moisture_pct=soil_moisture_pct,
            forecast_rain_mm=rain_48h,
            is_confirmed=is_confirmed,
            farm_id=ctx.farm_id,
        )
        ctx.add_trace(
            "iot_control_tool.request_device_control",
            {"device_id": device_id, "action": action, "is_confirmed": is_confirmed},
            (time.time() - t0) * 1000,
            act_res.status.value,
            str(act_res.data)[:200],
            data=act_res.data,
            error=act_res.error,
        )

        ctx.transition_to(WorkflowState.SYNTHESIS)
        if act_res.status == ToolStatus.UNAUTHORIZED:
            ctx.final_answer = f"⛔ **TỪ CHỐI THAO TÁC AN TOÀN:** {act_res.error}"
        elif act_res.status in (ToolStatus.SUCCESS, ToolStatus.PARTIAL_SUCCESS):
            ctx.final_answer = ResponseBuilder.build_iot_response(act_res.data, ctx)
        else:
            ctx.final_answer = f"❌ Không thể điều khiển thiết bị: {act_res.error}"

    async def _execute_rag_workflow(
        self,
        ctx: ExecutionContext,
        decision: SkillRouteDecision,
    ) -> None:
        """Knowledge Base retrieval and grounding."""
        ctx.increment_step()
        t0 = time.time()
        rag_res = await RAGTool.search_knowledge(query=ctx.user_message, limit=5)
        ctx.add_trace(
            "rag_tool.search_knowledge",
            {"query": ctx.user_message},
            (time.time() - t0) * 1000,
            rag_res.status.value,
            str(rag_res.data)[:200],
            data=rag_res.data,
            error=rag_res.error,
        )

        ctx.transition_to(WorkflowState.SYNTHESIS)
        if rag_res.status == ToolStatus.SUCCESS:
            chunks = rag_res.data.get("evidence_chunks", [])
            ctx.evidence_chunks = chunks
            ctx.final_answer = ResponseBuilder.build_rag_response(chunks, context=ctx)
            from app.guardrails.citation_guardrail import CitationGuardrail
            guard_res = CitationGuardrail.verify_citations(ctx.final_answer, chunks)
            if not guard_res.get("is_grounded", True):
                logger.warning(f"[Orchestrator] Citation verification flagged ungrounded claims: {guard_res.get('unsupported_claims')}")
        else:
            ctx.final_answer = (
                "⚠️ **Không tìm thấy tài liệu liên quan** trong cơ sở tri thức nông trại. "
                "Hệ thống tuân thủ nguyên tắc không bịa đặt thông tin kỹ thuật."
            )

    async def stream_chat(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: Optional[str] = None,
        is_confirmed: bool = False,
    ) -> AsyncGenerator[str, None]:
        """Streaming generator output for WebSocket/SSE integration."""
        ctx = await self.execute_workflow(
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            farm_id=farm_id,
            is_confirmed=is_confirmed,
        )
        answer = ctx.final_answer or "Không thể tạo phản hồi."
        # Stream response chunks
        words = answer.split(" ")
        for i in range(0, len(words), 4):
            chunk = " ".join(words[i:i + 4]) + " "
            yield chunk
            await asyncio.sleep(0.01)


# Singleton orchestrator
orchestrator = AgentOrchestrator()
