"""
FarmAgent using Microsoft Semantic Kernel.
Supports Azure OpenAI (primary) and Ollama (local fallback).

Architecture (Qwen2.5 1.5B path):
  User → Deterministic Router → Lane dispatch:
    - Simple:    Tool → Template (no LLM, <2s)
    - Knowledge: RAG → Qwen NLG (summarize, <10s)
    - Complex:   Qwen + ReAct tool loop (max 2 iterations)
    - Chat:      Qwen direct (minimal prompt)
  
  GPT-5/Azure path: Full 4-Phase Agentic RAG (unchanged).
"""

import asyncio
from enum import Enum
import json
import logging
import re
import time
from typing import TYPE_CHECKING, Any, AsyncGenerator, Dict, List, Optional

from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.chat_completion_client_base import ChatCompletionClientBase
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from semantic_kernel.contents.chat_history import ChatHistory

from app.core.config import get_settings
from app.mcp.core.tool_registry import tool_registry

if TYPE_CHECKING:
    from app.mcp.core.context import ToolExecutionContext

logger = logging.getLogger(__name__)


class AgentState(str, Enum):
    INIT = "INIT"
    PLANNING = "PLANNING"
    RETRIEVAL = "RETRIEVAL"
    VALIDATION = "VALIDATION"
    SYNTHESIS = "SYNTHESIS"
    FINAL_RESPONSE = "FINAL_RESPONSE"
    COMPLETED = "COMPLETED"

    # Error and edge states
    TOOL_ERROR = "TOOL_ERROR"
    RETRIEVAL_EMPTY = "RETRIEVAL_EMPTY"
    MODEL_ERROR = "MODEL_ERROR"
    MAX_ITERATIONS_REACHED = "MAX_ITERATIONS_REACHED"
    RESPONSE_GENERATION_FAILED = "RESPONSE_GENERATION_FAILED"


class FarmAgent:
    """The central AI Agent for Smart Farm using Semantic Kernel."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.kernel = Kernel()
        self.active_provider: str = getattr(self.settings, "default_llm_provider", "ollama")
        self._stop_events: Dict[str, asyncio.Event] = {}
        self._memory_tasks: set[asyncio.Task] = set()
        self._setup_services()
        self._setup_plugins()

    # ------------------------------------------------------------------
    # Service Setup
    # ------------------------------------------------------------------
    def _setup_services(self) -> None:
        """Register both Ollama and Azure OpenAI services."""
        # Always register Ollama (local fallback)
        try:
            model_id = (getattr(self.settings, "ollama_model", "") or "").strip() or "qwen2.5:1.5b"
            ollama_service = OllamaChatCompletion(
                ai_model_id=model_id,
                host=self.settings.ollama_host,
                service_id="ollama",
            )
            self.kernel.add_service(ollama_service)
            logger.info(f"Registered Ollama service: {model_id}")
        except Exception as e:
            logger.warning(f"Failed to register Ollama: {e}")

        # Try to register Azure OpenAI
        azure_key = getattr(self.settings, "azure_openai_api_key", "")
        azure_endpoint = getattr(self.settings, "azure_openai_endpoint", "")
        azure_model = getattr(self.settings, "azure_openai_model", "gpt-5")

        if azure_key and azure_endpoint:
            try:
                from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion

                azure_service = AzureChatCompletion(
                    deployment_name=azure_model,
                    endpoint=azure_endpoint,
                    api_key=azure_key,
                    api_version=getattr(self.settings, "azure_openai_api_version", "2024-12-01-preview"),
                    service_id="azure",
                )
                self.kernel.add_service(azure_service)
                logger.info(f"Registered Azure OpenAI service: {azure_model}")
            except Exception as e:
                logger.warning(f"Failed to register Azure OpenAI: {e}")
                if self.active_provider == "azure":
                    self.active_provider = "ollama"
                    logger.warning("Falling back to Ollama as default provider")
        else:
            if self.active_provider == "azure":
                self.active_provider = "ollama"
                logger.warning("No Azure credentials, using Ollama")

    def _setup_plugins(self) -> None:
        """Bridge MCP Tools into Semantic Kernel Plugins with API-native function calling."""
        from app.mcp.tools import register_all_tools
        register_all_tools()
        from app.agents.mcp_plugin import build_native_mcp_plugin, MCPBridgePlugin
        try:
            native_plugin = build_native_mcp_plugin(plugin_name="MCPTools")
            self.kernel.add_plugin(native_plugin)
            logger.info(f"Registered MCPTools native plugin with {len(native_plugin.functions)} functions")
        except Exception as e:
            logger.warning(f"Failed to register native MCP plugin: {e}, falling back to bridge")
            self.kernel.add_plugin(MCPBridgePlugin(), plugin_name="MCPTools")

    # ------------------------------------------------------------------
    # Provider Management
    # ------------------------------------------------------------------
    def switch_provider(self, provider: str) -> dict:
        """Switch the active LLM provider. Returns status info."""
        if provider not in ("azure", "ollama"):
            raise ValueError(f"Unknown provider: {provider}")

        # Verify the service exists
        try:
            self.kernel.get_service(service_id=provider)
        except Exception:
            raise ValueError(f"Service '{provider}' is not registered. Check credentials.")

        self.active_provider = provider
        model = self._get_active_model_name()
        logger.info(f"Switched LLM provider to: {provider} ({model})")
        return {"provider": provider, "model": model}

    def get_status(self) -> dict:
        """Return current LLM provider and model info."""
        return {
            "provider": self.active_provider,
            "model": self._get_active_model_name(),
            "available_providers": self._get_available_providers(),
        }

    def _get_active_model_name(self) -> str:
        if self.active_provider == "azure":
            return getattr(self.settings, "azure_openai_model", "gpt-5")
        return self.settings.ollama_model

    def _get_available_providers(self) -> list:
        providers = []
        try:
            self.kernel.get_service(service_id="ollama")
            providers.append("ollama")
        except Exception:
            pass
        try:
            self.kernel.get_service(service_id="azure")
            providers.append("azure")
        except Exception:
            pass
        return providers

    # ------------------------------------------------------------------
    # Stop Control
    # ------------------------------------------------------------------
    def request_stop(self, session_id: str) -> None:
        """Signal the agent to stop generating for a given session."""
        if session_id in self._stop_events:
            self._stop_events[session_id].set()
            logger.info(f"Stop requested for session {session_id}")

    def _is_stopped(self, session_id: str) -> bool:
        event = self._stop_events.get(session_id)
        return event is not None and event.is_set()

    # ------------------------------------------------------------------
    # Observability Logging
    # ------------------------------------------------------------------
    def _log_observability(
        self,
        request_id: str,
        provider: str,
        model: str,
        agent_phase: str,
        iteration: int = 1,
        tool_name: Optional[str] = None,
        tool_call_id: Optional[str] = None,
        tool_status: Optional[str] = None,
        tool_duration_ms: Optional[float] = None,
        retrieval_query: Optional[str] = None,
        retrieval_candidate_count: Optional[int] = None,
        retrieval_accepted_count: Optional[int] = None,
        retrieval_threshold: Optional[float] = None,
        retrieval_score_type: Optional[str] = None,
        model_response_status: Optional[str] = None,
        final_answer_length: Optional[int] = None,
        stream_status: Optional[str] = None,
        error_type: Optional[str] = None,
        **extra: Any,
    ) -> None:
        """Structured observability logging for agent phases, tools, and retrievals."""
        obs_payload: Dict[str, Any] = {
            "timestamp": time.time(),
            "request_id": request_id,
            "provider": provider,
            "model": model,
            "agent_phase": agent_phase,
            "iteration": iteration,
        }
        if tool_name is not None:
            obs_payload["tool_name"] = tool_name
        if tool_call_id is not None:
            obs_payload["tool_call_id"] = tool_call_id
        if tool_status is not None:
            obs_payload["tool_status"] = tool_status
        if tool_duration_ms is not None:
            obs_payload["tool_duration_ms"] = round(tool_duration_ms, 2)
        if retrieval_query is not None:
            obs_payload["retrieval_query"] = retrieval_query
        if retrieval_candidate_count is not None:
            obs_payload["retrieval_candidate_count"] = retrieval_candidate_count
        if retrieval_accepted_count is not None:
            obs_payload["retrieval_accepted_count"] = retrieval_accepted_count
        if retrieval_threshold is not None:
            obs_payload["retrieval_threshold"] = retrieval_threshold
        if retrieval_score_type is not None:
            obs_payload["retrieval_score_type"] = retrieval_score_type
        if model_response_status is not None:
            obs_payload["model_response_status"] = model_response_status
        if final_answer_length is not None:
            obs_payload["final_answer_length"] = final_answer_length
        if stream_status is not None:
            obs_payload["stream_status"] = stream_status
        if error_type is not None:
            obs_payload["error_type"] = error_type
        if extra:
            obs_payload.update(extra)

        logger.info(f"[AgentObservability] {json.dumps(obs_payload, ensure_ascii=False)}")

    # ------------------------------------------------------------------
    # GPT-5/Azure: Full Agentic RAG (unchanged logic)
    # ------------------------------------------------------------------
    # Parse Tool Calls from LLM output (Multi-Strategy with <think> stripping)
    # Used by GPT-5/Azure path and complex Qwen queries.
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_tool_call(text: str) -> Optional[dict]:
        """
        Extract and normalize tool calls from diverse LLM response formats:
        - Strips <think>...</think> reasoning blocks (Qwen/DeepSeek thinking models)
        - Handles ```tool_call, ```json, or untagged code blocks
        - Handles raw JSON objects
        - Normalizes alternative schemas ({name, arguments}, {tool, params}, {function, args}, etc.)
        """
        if not text:
            return None

        # Strip reasoning tags
        cleaned_text = re.sub(r'<think>[\s\S]*?</think>', '', text).strip()

        def normalize(data: Any) -> Optional[dict]:
            if not isinstance(data, dict):
                return None
            
            tool_name = (
                data.get("tool")
                or data.get("name")
                or data.get("tool_name")
                or (data.get("function", {}).get("name") if isinstance(data.get("function"), dict) else None)
            )
            if not tool_name or not isinstance(tool_name, str):
                return None
            
            args = (
                data.get("arguments")
                or data.get("args")
                or data.get("parameters")
                or data.get("params")
                or (data.get("function", {}).get("arguments") if isinstance(data.get("function"), dict) else {})
                or {}
            )
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            if not isinstance(args, dict):
                args = {}

            return {"tool": tool_name.strip(), "arguments": args}

        # Strategy 1: Markdown fenced code blocks (```tool_call, ```json, or ```)
        blocks = re.findall(r'```(?:tool_call|json)?\s*([\s\S]*?)\s*```', cleaned_text)
        for block in blocks:
            try:
                parsed = json.loads(block.strip())
                norm = normalize(parsed)
                if norm:
                    return norm
            except (json.JSONDecodeError, ValueError):
                pass

        # Strategy 2: Bracket matching for JSON objects
        json_candidates = re.findall(r'(\{(?:[^{}]|(?:\{[^{}]*\}))*\})', cleaned_text)
        for candidate in json_candidates:
            try:
                parsed = json.loads(candidate.strip())
                norm = normalize(parsed)
                if norm:
                    return norm
            except (json.JSONDecodeError, ValueError):
                pass

        return None

    # ------------------------------------------------------------------
    # Main Chat Loop — 3-Lane Dispatch (Qwen 1.5B) / Full Agentic (GPT-5)
    # ------------------------------------------------------------------
    async def chat(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: str,
        tool_context: Optional["ToolExecutionContext"] = None,
        selected_doc_ids: Optional[list] = None,
        selected_tools: Optional[list] = None,
        image_data: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Process a user message. 
        - Ollama/Qwen path: Deterministic Router → 3-lane dispatch.
        - Azure/GPT-5 path: Full 4-Phase Agentic RAG.
        """
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context
        from app.mcp.core.context import ToolExecutionContext, current_tool_context

        # Setup stop event for this session
        stop_event = asyncio.Event()
        self._stop_events[session_id] = stop_event

        try:
            chat_service: ChatCompletionClientBase = self.kernel.get_service(
                service_id=self.active_provider
            )
        except Exception:
            logger.warning(f"Provider '{self.active_provider}' not available, falling back to ollama")
            chat_service = self.kernel.get_service(service_id="ollama")

        db_history = []
        try:
            import os
            if os.environ.get("EVALUATION_MODE") != "1":
                async with asyncio.timeout(3.0):
                    async with get_session_context() as db_session:
                        history_repo = ChatHistoryRepository(db_session)
                        db_history = await history_repo.get_session_history(session_id)
        except Exception as db_init_err:
            logger.debug(f"DB session history lookup bypassed: {db_init_err}")
            db_history = []

        # ── 1. PERSIST CURRENT USER MESSAGE TO DATABASE IMMEDIATELY ──
        try:
            import os
            if os.environ.get("EVALUATION_MODE") != "1":
                async with get_session_context() as save_user_session:
                    save_repo = ChatHistoryRepository(save_user_session)
                    await save_repo.add_message(
                        session_id=session_id,
                        user_id=user_id,
                        role="user",
                        content=user_message,
                        token_count=len(user_message.split()),
                    )
                    logger.info(f"[FarmAgent] Persisted user message for session {session_id}")
        except Exception as e:
            logger.error(f"[FarmAgent] Failed to persist user message: {e}")

        if True: # preserve block indentation structure

            start_time = time.time()

            # ── GUARDRAILS INPUT VALIDATION ──
            from app.guardrails.guardrails_engine import guardrails_engine
            user_role = getattr(tool_context, "user_role", "VIEWER") if tool_context else "VIEWER"
            input_guard_res = guardrails_engine.validate_input(user_message, user_role)
            if not input_guard_res.passed:
                yield f"🛡️ **[CẢNH BÁO AN TOÀN - GUARDRAILS]**: {input_guard_res.reason}\n\n"
                return

            # Retrieve memory context
            memory_context = ""
            try:
                from app.memory.service import MemoryService
                memory_service = MemoryService(self.settings)
                memory_context = await memory_service.retrieve_context(
                    user_id=user_id, farm_id=farm_id, query=user_message
                )
            except Exception as e:
                logger.warning(f"Memory retrieval failed: {e}")
                
            # Load farm profile (AGT-07)
            try:
                from app.models.farm import Farm
                from sqlalchemy import select
                import uuid
                
                if farm_id and farm_id != "00000000-0000-0000-0000-000000000000":
                    f_id = uuid.UUID(farm_id)
                    async with get_session_context() as farm_db_session:
                        result = await farm_db_session.execute(select(Farm).filter(Farm.id == f_id))
                        farm = result.scalars().first()
                        if farm:
                            farm_area = getattr(farm, "area_m2", getattr(farm, "area", "N/A"))
                            farm_profile = f"THÔNG TIN NÔNG TRẠI ĐANG TRUY CẬP:\n- Tên: {farm.name}\n- Vị trí: {farm.location}\n- Diện tích: {farm_area} m2\n- Mô tả: {farm.description}\n\n"
                            memory_context = farm_profile + memory_context
            except Exception as e:
                logger.warning(f"Failed to load farm profile for agent: {e}")

            # ============================================================
            # ROUTE: Choose execution path based on provider
            # ============================================================
            from app.mcp.core.context import current_tool_context, ToolExecutionContext
            from app.core.permissions import ROLE_PERMISSIONS
            from app.models.enums import UserRole
            import uuid as uuid_mod

            if not tool_context:
                try:
                    u_id = uuid_mod.UUID(user_id) if user_id else uuid_mod.uuid4()
                except Exception:
                    u_id = uuid_mod.uuid4()
                try:
                    f_id = uuid_mod.UUID(farm_id) if farm_id and farm_id != "00000000-0000-0000-0000-000000000000" else None
                except Exception:
                    f_id = None
                tool_context = ToolExecutionContext(
                    user_id=u_id,
                    user_role=UserRole.VIEWER.value,
                    permissions=ROLE_PERMISSIONS.get(UserRole.VIEWER, set()),
                    active_farm_id=f_id,
                    allowed_farm_ids={f_id} if f_id else set(),
                    conversation_id=session_id,
                )
            token_ctx = current_tool_context.set(tool_context)
            
            try:
                if self.active_provider == "ollama":
                    # ── QWEN 1.5B PATH: Deterministic Router ──
                    # Qwen uses IntentRouter -> Python calls tools -> Slim Prompt summarizes
                    async for chunk in self._ollama_deterministic_chat(
                        user_message=user_message,
                        session_id=session_id,
                        user_id=user_id,
                        farm_id=farm_id,
                        chat_service=chat_service,
                        db_history=db_history,
                        stop_event=stop_event,
                        selected_doc_ids=selected_doc_ids,
                        selected_tools=selected_tools,
                        image_data=image_data,
                        start_time=start_time,
                        memory_context=memory_context,
                    ):
                        yield chunk
                else:
                    # ── GPT-5 / AZURE PATH: Full Agentic RAG ──
                    # GPT-5 bypasses IntentRouter, acts as independent Planner & Tool Caller
                    async for chunk in self._azure_agentic_chat(
                        user_message=user_message,
                        session_id=session_id,
                        user_id=user_id,
                        farm_id=farm_id,
                        chat_service=chat_service,
                        db_history=db_history,
                        stop_event=stop_event,
                        selected_doc_ids=selected_doc_ids,
                        selected_tools=selected_tools,
                        image_data=image_data,
                        start_time=start_time,
                        memory_context=memory_context,
                        tool_context=tool_context,
                    ):
                        yield chunk
            finally:
                if tool_context and token_ctx:
                    try:
                        current_tool_context.reset(token_ctx)
                    except Exception:
                        pass
                self._stop_events.pop(session_id, None)

    # ==================================================================
    # OLLAMA PATH: Deterministic Router → 3-Lane Dispatch
    # ==================================================================
    async def _ollama_deterministic_chat(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: str,
        chat_service: ChatCompletionClientBase,
        db_history: list,
        stop_event: asyncio.Event,
        selected_doc_ids: Optional[list] = None,
        selected_tools: Optional[list] = None,
        image_data: Optional[str] = None,
        start_time: float = 0,
        memory_context: str = "",
    ) -> AsyncGenerator[str, None]:
        """Qwen2.5 1.5B execution path with deterministic routing."""
        from app.agents.intent_router import IntentRouter, Lane, Intent
        from app.agents import handlers
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context

        # 1. Deterministic Skill Routing & Progressive Disclosure (AUDIT-003, AUDIT-004)
        route_start = time.time()
        from app.agents.skill_router import SkillRouter
        from app.agents.skill_loader import SkillLoader
        from app.agents.skill_registry import skill_registry

        # Execute SkillRouter to select skill and trigger intent classification
        skill_decision = SkillRouter.route_query(user_message, active_farm_id=farm_id)
        primary_skill = SkillLoader.load_skill(skill_decision.selected_skill, load_references=True)
        auxiliary_skills = []
        for aux_name in skill_decision.auxiliary_skills:
            aux_loaded = SkillLoader.load_skill(aux_name, load_references=False)
            if aux_loaded:
                auxiliary_skills.append(aux_loaded)

        skill_instructions = primary_skill.instructions if primary_skill else ""

        # If image is provided, force IMAGE_ANALYSIS intent (text router can't detect images)
        if image_data:
            from app.agents.intent_router import RouteResult, Lane
            route = RouteResult(
                intent=Intent.IMAGE_ANALYSIS,
                lane=Lane.SIMPLE,
                entities={},
                confidence="high",
                raw_query=user_message,
            )
            logger.info(f"[Ollama] Image detected → forced IMAGE_ANALYSIS intent")
        else:
            route = skill_decision.route_result
            # If user replies with confirmation ("có", "ok", "đồng ý", "xem đi") after an empty-station confirmation prompt
            if route.intent not in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY) and db_history:
                msg_clean = user_message.strip().lower().rstrip(".!?")
                if msg_clean in ("có", "co", "ok", "đồng ý", "dong y", "xem", "cho xem", "xem đi", "vâng", "vang", "ừ", "yes", "có xem"):
                    for prev_msg in reversed(db_history):
                        prev_role = getattr(prev_msg, "role", None) or (prev_msg.get("role") if isinstance(prev_msg, dict) else None)
                        prev_content = getattr(prev_msg, "content", None) or (prev_msg.get("content") if isinstance(prev_msg, dict) else "")
                        if prev_role == "assistant" and "[TELEMETRY_SELECTOR]" in (prev_content or ""):
                            sel_m = re.search(r"\[TELEMETRY_SELECTOR\]\s*(\{[\s\S]*?\})\s*\[/TELEMETRY_SELECTOR\]", prev_content)
                            if sel_m:
                                try:
                                    sel_obj = json.loads(sel_m.group(1))
                                    suggested = sel_obj.get("suggested_stations") or []
                                    if suggested and sel_obj.get("preselected_farm_id"):
                                        from app.agents.intent_router import RouteResult, Lane
                                        st0 = suggested[0]
                                        route = RouteResult(
                                            intent=Intent.LATEST_TELEMETRY,
                                            lane=Lane.SIMPLE,
                                            entities={
                                                "hours": int(sel_obj.get("hours") or 6),
                                                "selected_farm_id": sel_obj.get("preselected_farm_id"),
                                                "selected_device_id": st0.get("tb_id") or st0.get("device_id"),
                                                "selected_station_name": st0.get("name"),
                                            },
                                            confidence="high",
                                            raw_query=user_message,
                                        )
                                except Exception:
                                    pass
                            break

        route_duration = round(time.time() - route_start, 4)

        logger.info(
            f"[Ollama] Skill: '{skill_decision.selected_skill}' | Route: '{user_message[:50]}' → {route.intent.value} "
            f"(lane={route.lane.value}, entities={route.entities}, {route_duration}s)"
        )

        tool_trace: List[dict] = []
        final_response = ""
        
        # Performance tracking
        timing = {
            "routing_ms": int(route_duration * 1000),
            "tool_execution_ms": 0,
            "rag_retrieval_ms": 0,
            "llm_ttft_ms": 0,
            "llm_total_ms": 0
        }

        # 2. Safety Interlock & Interactive Parameter Selector Check
        import os
        is_safety_critical = route.intent in (Intent.DEVICE_CONTROL, Intent.IMAGE_ANALYSIS) or (
            os.environ.get("EVALUATION_MODE") != "1"
            and route.intent not in (Intent.UNSUPPORTED, Intent.GENERAL_CHAT)
            and route.intent in handlers.HANDLER_MAP
        )
        
        # 3. Model-Guided Tool Selection (Qwen Hybrid Orchestrator)
        qwen_tool_decision = None
        if not is_safety_critical and not stop_event.is_set():
            try:
                qwen_tool_decision = await self._qwen_model_guided_tool_selection(
                    user_message=user_message,
                    chat_service=chat_service,
                    stop_event=stop_event,
                )
            except Exception as e:
                logger.debug(f"[Qwen] Model-guided tool selection bypassed: {e}")

        # If Qwen autonomously selected a registered tool, check DB parameters first, then execute and synthesize
        if qwen_tool_decision and qwen_tool_decision.get("action") == "call_tool":
            chosen_tool = qwen_tool_decision.get("tool_name", "")
            chosen_args = qwen_tool_decision.get("arguments", {}) or {}
            if not isinstance(chosen_args, dict):
                chosen_args = {}
            if tool_registry.has_tool(chosen_tool):
                tool_def = tool_registry.get_tool(chosen_tool)
                schema_props = (
                    tool_def.inputSchema.properties
                    if tool_def and hasattr(tool_def, "inputSchema") and hasattr(tool_def.inputSchema, "properties")
                    else {}
                )
                if (
                    tool_def
                    and "farm_id" in (schema_props or {})
                    and "farm_id" not in chosen_args
                    and farm_id
                ):
                    chosen_args["farm_id"] = farm_id

                # Check if required DB parameters (farm_id, device_id, document_id, user_id) are missing or zero-UUID
                missing_param_prompt = await handlers.check_and_prompt_missing_tool_params(
                    tool_name=chosen_tool,
                    tool_args=chosen_args,
                    user_message=user_message,
                    farm_id=farm_id,
                    entities=route.entities,
                )
                if missing_param_prompt is not None:
                    final_response = missing_param_prompt.response
                    tool_trace = missing_param_prompt.trace or []
                    yield final_response
                    if tool_trace:
                        trace_json = json.dumps(tool_trace, ensure_ascii=False)
                        yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"
                    try:
                        async with get_session_context() as db_session:
                            repo = ChatHistoryRepository(db_session)
                            clean_response = self._clean_response_for_storage(final_response)
                            await repo.add_message(
                                session_id=session_id,
                                user_id=user_id,
                                role="assistant",
                                content=clean_response or "Vui lòng chọn tham số từ cơ sở dữ liệu.",
                                trace_data=tool_trace if tool_trace else None,
                            )
                            await db_session.commit()
                    except Exception as save_err:
                        logger.debug(f"Save message skipped: {save_err}")
                    return
                selection_mode = qwen_tool_decision.get("selection_mode", "baseline_static_8")
                shortlist_meta = qwen_tool_decision.get("shortlist_metadata", {})
                token_meta = qwen_tool_decision.get("token_usage", {
                    "prompt_tokens": "UNKNOWN",
                    "completion_tokens": "UNKNOWN",
                    "total_tokens": "UNKNOWN",
                })
                yield f"\n\n⚙️ **Qwen đã chọn công cụ: `{chosen_tool}` (Model-Guided Tool Selection [{selection_mode}])...**\n\n"
                t_tool_start = time.time()
                tool_res = await tool_registry.execute(chosen_tool, chosen_args)
                tool_duration_ms = int((time.time() - t_tool_start) * 1000)
                timing["tool_execution_ms"] = tool_duration_ms
                
                evidence_text = ""
                if hasattr(tool_res, "content") and isinstance(tool_res.content, list):
                    evidence_text = "\n".join([item.get("text", "") for item in tool_res.content if isinstance(item, dict) and "text" in item])
                else:
                    evidence_text = str(tool_res)
                    
                tool_trace.append({
                    "tool": chosen_tool,
                    "args": chosen_args,
                    "duration": round(tool_duration_ms / 1000.0, 3),
                    "status": "success" if not getattr(tool_res, "isError", False) else "error",
                    "source": "qwen_model_guided",
                    "selection_mode": selection_mode,
                    "shortlist_metadata": shortlist_meta,
                    "token_usage": token_meta,
                })
                
                yield f"✅ **Đã có dữ liệu từ `{chosen_tool}`, Qwen đang phân tích...**\n\n"
                t_llm_start = time.time()
                first_token = True
                async for chunk in self._qwen_summarize(
                    evidence=evidence_text,
                    user_message=user_message,
                    chat_service=chat_service,
                    stop_event=stop_event,
                    start_time=start_time,
                ):
                    if first_token:
                        timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                        first_token = False
                    final_response += chunk
                    yield chunk
                timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)
                
                # Yield trace before saving & returning
                if tool_trace:
                    trace_json = json.dumps(tool_trace, ensure_ascii=False)
                    yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

                # Save assistant response
                try:
                    async with get_session_context() as db_session:
                        repo = ChatHistoryRepository(db_session)
                        clean_response = self._clean_response_for_storage(final_response)
                        total_duration = round(time.time() - start_time, 2)
                        real_total_tokens = token_meta.get("total_tokens")
                        await repo.add_message(
                            session_id=session_id,
                            user_id=user_id,
                            role="assistant",
                            content=clean_response or "Phản hồi đã xử lý thành công.",
                            trace_data=tool_trace if tool_trace else None,
                            metrics={
                                "total_duration_seconds": total_duration,
                                "selected_skill": skill_decision.selected_skill,
                                "routing_strategy": "MODEL_GUIDED_HYBRID",
                                "tool_selection_source": "qwen_model_guided",
                                "tool_selection_mode": selection_mode,
                                "shortlist_metadata": shortlist_meta,
                                "token_usage": token_meta,
                                "provider": "ollama",
                                "tool_count": len(tool_trace),
                            },
                            token_count=real_total_tokens if isinstance(real_total_tokens, int) else None,
                        )
                        await db_session.commit()
                except Exception as save_err:
                    logger.debug(f"Save message skipped: {save_err}")
                return

        # 4. Deterministic / Hybrid Fallback Dispatch
        if route.lane == Lane.SIMPLE:
            # ── SIMPLE LANE: Tool → Template (or Qwen if comparison/summary requested) ──
            t_tool_start = time.time()
            handler_result = await handlers.dispatch(
                route=route, farm_id=farm_id, selected_doc_ids=selected_doc_ids,
                image_data=image_data, user_id=user_id,
            )
            timing["tool_execution_ms"] = int((time.time() - t_tool_start) * 1000)
            
            tool_trace = handler_result.trace

            total = round(time.time() - start_time, 2)
            yield f"\n*(⏱️ {total}s | Tool: {timing['tool_execution_ms']}ms)*\n\n"

            if handler_result.needs_llm and handler_result.evidence:
                if handler_result.trace:
                    tool_names = [t["tool"] for t in handler_result.trace]
                    yield f"✅ **Đã có kết quả từ {', '.join(tool_names)}, đang tổng hợp phân tích...**\n\n"

                t_llm_start = time.time()
                first_token = True
                async for chunk in self._qwen_summarize(
                    evidence=handler_result.evidence,
                    user_message=user_message,
                    chat_service=chat_service,
                    stop_event=stop_event,
                    start_time=start_time,
                ):
                    if first_token:
                        timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                        first_token = False
                    final_response += chunk
                    yield chunk
                timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)
                if not final_response.strip():
                    fallback_text = handler_result.evidence.strip()
                    final_response = fallback_text
                    yield fallback_text
            else:
                final_response = handler_result.response
                yield final_response

        elif route.lane == Lane.KNOWLEDGE:
            # ── KNOWLEDGE LANE: RAG → Qwen NLG ──
            yield "\n\n⚙️ **Đang gọi: `knowledge.search`...**\n"
            t_rag_start = time.time()
            handler_result = await handlers.dispatch(
                route=route, farm_id=farm_id, selected_doc_ids=selected_doc_ids,
                user_id=user_id,
            )
            timing["rag_retrieval_ms"] = int((time.time() - t_rag_start) * 1000)
            
            tool_trace = handler_result.trace

            if handler_result.needs_llm and handler_result.evidence:
                # Feed evidence to Qwen for summarization
                if handler_result.trace:
                    tool_names = [t["tool"] for t in handler_result.trace]
                    yield f"✅ **Đã có kết quả từ {', '.join(tool_names)}, đang phân tích...**\n\n"

                t_llm_start = time.time()
                first_token = True
                async for chunk in self._qwen_summarize(
                    evidence=handler_result.evidence,
                    user_message=user_message,
                    chat_service=chat_service,
                    stop_event=stop_event,
                    start_time=start_time,
                ):
                    if first_token:
                        timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                        first_token = False
                    final_response += chunk
                    yield chunk
                timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)

                # AUDIT-015: Enforce terminal response invariant
                # If LLM stream was empty despite tool success and evidence, provide deterministic verified fallback!
                if not final_response.strip() and handler_result.evidence:
                    logger.warning("[FarmAgent] LLM stream produced empty output after tool success. Emitting deterministic evidence fallback.")
                    evidence_clean = handler_result.evidence.strip()
                    fallback_text = (
                        f"📚 **Kết quả trích xuất từ cơ sở tri thức:**\n\n"
                        f"{evidence_clean}\n\n"
                        f"*(Lưu ý: Phản hồi được trích xuất trực tiếp từ tài liệu đã kiểm chứng)*"
                    )
                    final_response = fallback_text
                    yield fallback_text
            else:
                # RAG returned direct answer (no results, or error)
                final_response = handler_result.response
                yield final_response

        elif route.lane == Lane.CHAT:
            # ── CHAT LANE: Qwen direct, minimal prompt ──
            t_llm_start = time.time()
            first_token = True
            async for chunk in self._qwen_general_chat(
                user_message=user_message,
                chat_service=chat_service,
                db_history=db_history,
                stop_event=stop_event,
                start_time=start_time,
                memory_context=memory_context,
                session_id=session_id,
            ):
                if first_token:
                    timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                    first_token = False
                final_response += chunk
                yield chunk
            timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)

        else:
            # ── COMPLEX LANE (future): Qwen + ReAct ──
            # For now, route to knowledge or chat
            t_llm_start = time.time()
            first_token = True
            async for chunk in self._qwen_general_chat(
                user_message=user_message,
                chat_service=chat_service,
                db_history=db_history,
                stop_event=stop_event,
                start_time=start_time,
            ):
                if first_token:
                    timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                    first_token = False
                final_response += chunk
                yield chunk
            timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)

        # Invariant: Ensure final_response is never completely blank
        if not final_response.strip():
            final_response = "Đã hoàn thành xử lý nhưng hệ thống không nhận được nội dung phản hồi. Vui lòng thử lại."
            yield final_response
            
        # Log timing info instead of appending to trace to prevent breaking frontend parser
        if timing["llm_total_ms"] > 0 or timing["tool_execution_ms"] > 0 or timing["rag_retrieval_ms"] > 0:
            logger.info(f"Session {session_id} Profiling: {timing}")

        # 3. Emit trace
        if tool_trace:
            trace_json = json.dumps(tool_trace, ensure_ascii=False)
            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

        # 4. Save assistant response
        try:
            async with get_session_context() as db_session:
                repo = ChatHistoryRepository(db_session)
                clean_response = self._clean_response_for_storage(final_response)
                if not clean_response.strip():
                    clean_response = final_response.strip() or "Phản hồi đã xử lý thành công."
                total_duration = round(time.time() - start_time, 2)
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=clean_response,
                    trace_data=tool_trace if tool_trace else None,
                    metrics={
                        "total_duration_seconds": total_duration,
                        "selected_skill": skill_decision.selected_skill,
                        "intent": route.intent.value,
                        "lane": route.lane.value,
                        "provider": "ollama",
                        "tool_count": len(tool_trace),
                        "token_usage": {
                            "prompt_tokens": "UNKNOWN",
                            "completion_tokens": "UNKNOWN",
                            "total_tokens": "UNKNOWN",
                            "source": "PROVIDER_STREAM_NO_USAGE_METADATA",
                        },
                    },
                    token_count=None,
                )
                await db_session.commit()
                
                # Schedule non-blocking background memory extraction
                await self._schedule_memory_extraction(
                    user_id=user_id, farm_id=farm_id, session_id=session_id,
                    user_message=user_message, assistant_response=clean_response,
                )
        except Exception as e:
            logger.error(f"Failed to save assistant message: {e}")


    @staticmethod
    def _extract_token_usage(response_obj: Any) -> Dict[str, Any]:
        """
        Extract real token counts from provider metadata (OpenAI/Azure Usage or Ollama eval counts).
        Never return hardcoded constants or word counts; return 'UNKNOWN' if unavailable.
        """
        meta = getattr(response_obj, "metadata", None) or {}
        if isinstance(meta, dict):
            usage = meta.get("usage")
            if usage is not None:
                p_tok = getattr(usage, "prompt_tokens", None)
                c_tok = getattr(usage, "completion_tokens", None)
                t_tok = getattr(usage, "total_tokens", None)
                if isinstance(usage, dict):
                    p_tok = usage.get("prompt_tokens", p_tok)
                    c_tok = usage.get("completion_tokens", c_tok)
                    t_tok = usage.get("total_tokens", t_tok)
                if p_tok is not None or c_tok is not None:
                    total = t_tok if t_tok is not None else ((p_tok or 0) + (c_tok or 0))
                    return {
                        "prompt_tokens": int(p_tok) if p_tok is not None else "UNKNOWN",
                        "completion_tokens": int(c_tok) if c_tok is not None else "UNKNOWN",
                        "total_tokens": int(total),
                        "source": "PROVIDER_USAGE_METADATA",
                    }
            # Check Ollama-specific eval counts in metadata or inner_content
            inner = getattr(response_obj, "inner_content", None)
            if isinstance(inner, dict):
                p_eval = inner.get("prompt_eval_count")
                c_eval = inner.get("eval_count")
                if p_eval is not None or c_eval is not None:
                    return {
                        "prompt_tokens": int(p_eval) if p_eval is not None else "UNKNOWN",
                        "completion_tokens": int(c_eval) if c_eval is not None else "UNKNOWN",
                        "total_tokens": int((p_eval or 0) + (c_eval or 0)),
                        "source": "OLLAMA_EVAL_METADATA",
                    }
        return {
            "prompt_tokens": "UNKNOWN",
            "completion_tokens": "UNKNOWN",
            "total_tokens": "UNKNOWN",
            "source": "PROVIDER_UNAVAILABLE",
        }

    # ------------------------------------------------------------------
    # Qwen Model-Guided Tool Selection (Hybrid Agentic Orchestration)
    # ------------------------------------------------------------------
    async def _qwen_model_guided_tool_selection(
        self,
        user_message: str,
        chat_service: ChatCompletionClientBase,
        stop_event: asyncio.Event,
    ) -> Optional[dict]:
        """
        Prompt Qwen2.5-1.5B with a lightweight, structured JSON decision prompt to select
        an appropriate tool and parameters autonomously.

        Supports two explicit modes for Ablation Study (Task 2.5 & Task 6):
        - `baseline_static_8` (default Pipeline B): Hardcoded 8 core tools prompt.
        - `dynamic_bm25_shortlist` (improved Pipeline C): Dynamic BM25 + Synonym + RBAC Top-K shortlist
          over all 39 registered tools via `ToolShortlistBuilder`.
        """
        import os
        selection_mode = os.getenv(
            "QWEN_TOOL_SELECTION_MODE",
            getattr(self.settings, "qwen_tool_selection_mode", "baseline_static_8"),
        )
        shortlist_meta: Dict[str, Any] = {
            "mode": selection_mode,
            "candidates": [],
        }

        if selection_mode == "dynamic_bm25_shortlist":
            from app.mcp.search import tool_shortlist_builder, ToolSearchMode
            from app.mcp.core.context import current_tool_context

            active_ctx = current_tool_context.get()
            top_k = int(os.getenv("QWEN_SHORTLIST_TOP_K", "6"))
            ranked_tools, search_meta = tool_shortlist_builder.get_shortlist(
                query=user_message,
                context=active_ctx,
                mode=ToolSearchMode.PRE_ROUTED,
                top_k=top_k,
            )
            shortlist_meta = {
                "mode": "dynamic_bm25_shortlist",
                "candidates": [t.name for t in ranked_tools],
                "candidates_count": len(ranked_tools),
                "search_meta": search_meta,
            }
            tool_lines = []
            for idx, t in enumerate(ranked_tools, start=1):
                props = getattr(t.inputSchema, "properties", {}) if hasattr(t, "inputSchema") else {}
                req = getattr(t.inputSchema, "required", []) if hasattr(t, "inputSchema") else []
                param_desc = ", ".join(
                    f'"{k}": <{v.get("type", "any") if isinstance(v, dict) else "any"}>{" (bắt buộc)" if k in req else ""}'
                    for k, v in props.items()
                    if k != "farm_id"
                )
                tool_lines.append(
                    f"{idx}. `{t.name}`: {t.description} (tham số: {{{param_desc}}})"
                )
            catalog_block = "\n".join(tool_lines) if tool_lines else "Không có công cụ khả dụng."
            tool_prompt = (
                "Bạn là Bộ điều phối công cụ Farm AI Agent (Farm AI Tool Orchestrator - Dynamic BM25 Shortlist).\n"
                "Dựa trên câu hỏi của người dùng, hãy chọn chính xác công cụ phù hợp nhất từ danh sách rút gọn dưới đây.\n\n"
                "Danh sách công cụ khả dụng (Top-K BM25 Shortlist):\n"
                f"{catalog_block}\n\n"
                "QUY TẮC PHẢN HỒI (CHỈ XUẤT JSON HỢP LỆ, KHÔNG KÈM GIẢI THÍCH):\n"
                "Nếu cần công cụ, xuất:\n"
                "```json\n"
                "{\n"
                '  "action": "call_tool",\n'
                '  "tool_name": "tên_công_cụ_chính_xác",\n'
                '  "arguments": { "tham_số": "giá_trị" },\n'
                '  "reason_code": "LÝ_DO_GỌI_CÔNG_CỤ"\n'
                "}\n"
                "```\n"
                "Nếu chỉ là câu hỏi chào hỏi hoặc không có công cụ phù hợp, xuất:\n"
                "```json\n"
                '{\n  "action": "direct_answer"\n}\n'
                "```"
            )
        else:
            shortlist_meta = {
                "mode": "baseline_static_8",
                "candidates": [
                    "database.query_sensors",
                    "database.get_devices",
                    "database.get_alarms",
                    "knowledge.search",
                    "weather.get_current",
                    "weather.get_forecast",
                    "irrigation.analyze_need",
                    "vietgap.get_form",
                ],
                "candidates_count": 8,
            }
            tool_prompt = (
                "Bạn là Bộ điều phối công cụ Farm AI Agent (Farm AI Tool Orchestrator).\n"
                "Dựa trên câu hỏi của người dùng, hãy xác định xem có cần gọi công cụ để lấy dữ liệu thực tế hay không.\n\n"
                "Danh sách công cụ khả dụng:\n"
                "1. `database.query_sensors`: Truy vấn cảm biến đất, ẩm độ, nhiệt độ, pH, EC, NPK (tham số: {\"hours\": 1..24, \"sensor_type\": \"soil_moisture\"|\"all\"}).\n"
                "2. `database.get_devices`: Tra cứu danh sách, trạng thái thiết bị trong trang trại (tham số: {\"status\": \"ONLINE\"|\"OFFLINE\"|\"all\"}).\n"
                "3. `database.get_alarms`: Tra cứu cảnh báo kỹ thuật và vượt ngưỡng an toàn (tham số: {\"severity\": \"HIGH\"|\"WARNING\"|\"all\"}).\n"
                "4. `knowledge.search`: Tra cứu tài liệu kỹ thuật nông học dứa MD2, sâu bệnh, TCVN VietGAP (tham số: {\"query\": \"từ khóa\"}).\n"
                "5. `weather.get_current`: Tra cứu thời tiết hiện tại (tham số: {}).\n"
                "6. `weather.get_forecast`: Tra cứu dự báo thời tiết (tham số: {\"days\": 1..7}).\n"
                "7. `irrigation.analyze_need`: Tính toán cân bằng ẩm và nhu cầu tưới FAO-56 (tham số: {}).\n"
                "8. `vietgap.get_form`: Tra cứu hồ sơ biểu mẫu VietGAP C1, C2, C3, C4 (tham số: {\"form_code\": \"C1\"|\"C2\"|\"C3\"|\"C4\"}).\n\n"
                "QUY TẮC PHẢN HỒI (CHỈ XUẤT JSON HỢP LỆ, KHÔNG KÈM GIẢI THÍCH):\n"
                "Nếu cần công cụ, xuất:\n"
                "```json\n"
                "{\n"
                '  "action": "call_tool",\n'
                '  "tool_name": "tên_công_cụ_chính_xác",\n'
                '  "arguments": { "tham_số": "giá_trị" },\n'
                '  "reason_code": "LÝ_DO_GỌI_CÔNG_CỤ"\n'
                "}\n"
                "```\n"
                "Nếu chỉ là câu hỏi chào hỏi hoặc không cần dữ liệu hệ thống, xuất:\n"
                "```json\n"
                '{\n  "action": "direct_answer"\n}\n'
                "```"
            )
        history = ChatHistory(system_message=tool_prompt)
        history.add_user_message(f"Câu hỏi người dùng: {user_message}\nHãy xuất quyết định công cụ dạng JSON:")
        
        exec_settings = self._get_exec_settings(enable_native_tools=False)
        try:
            async with asyncio.timeout(8.0):
                response = await chat_service.get_chat_message_content(
                    chat_history=history,
                    settings=exec_settings,
                    kernel=self.kernel,
                )
            token_usage = self._extract_token_usage(response)
            raw_text = str(response.content if hasattr(response, "content") else response)
            
            cleaned = raw_text.strip()
            match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1)
            else:
                obj_match = re.search(r'(\{[\s\S]*\})', cleaned)
                if obj_match:
                    cleaned = obj_match.group(1)
            
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and "action" in parsed:
                parsed["selection_mode"] = selection_mode
                parsed["shortlist_metadata"] = shortlist_meta
                parsed["token_usage"] = token_usage
                parsed["raw_model_output"] = raw_text
                return parsed
        except Exception as e:
            logger.debug(f"[Qwen] Tool selection parsing failed: {e}")
        return None

    # ------------------------------------------------------------------
    # Qwen Summarization (Knowledge lane)
    # ------------------------------------------------------------------
    async def _qwen_summarize(
        self,
        evidence: str,
        user_message: str,
        chat_service: ChatCompletionClientBase,
        stop_event: asyncio.Event,
        start_time: float,
    ) -> AsyncGenerator[str, None]:
        """Use Qwen to summarize RAG evidence. Slim prompt, single pass."""
        from app.agents.prompts import build_slim_knowledge_prompt

        system_prompt = build_slim_knowledge_prompt(evidence)
        history = ChatHistory(system_message=system_prompt)
        history.add_user_message(user_message)

        exec_settings = self._get_exec_settings()

        try:
            response_stream = chat_service.get_streaming_chat_message_content(
                chat_history=history,
                settings=exec_settings,
                kernel=self.kernel,
            )

            first_token = True
            async for chunk in response_stream:
                if stop_event.is_set():
                    yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                    break
                if chunk.content:
                    if first_token:
                        ttf = round(time.time() - start_time, 1)
                        yield f"\n\n*(⏱️ TTFT: {ttf}s | RAG + Qwen)*\n\n"
                        first_token = False
                        
                    content_str = chunk.content
                    try:
                        # Normalize unicode escapes if model generated \uXXXX instead of raw chars
                        if "\\u" in content_str:
                            content_str = content_str.encode('utf-8').decode('unicode_escape')
                    except Exception:
                        pass
                        
                    yield content_str

        except Exception as e:
            logger.error(f"Qwen summarize error: {e}", exc_info=True)
            yield f"\n\n❌ Lỗi khi tổng hợp tài liệu: {str(e)}"

    # ------------------------------------------------------------------
    # Qwen General Chat (Chat lane)
    # ------------------------------------------------------------------
    async def _qwen_general_chat(
        self,
        user_message: str,
        chat_service: ChatCompletionClientBase,
        db_history: list,
        stop_event: asyncio.Event,
        start_time: float,
        memory_context: str = "",
        session_id: str = "",
    ) -> AsyncGenerator[str, None]:
        """Use Qwen for general conversation. Minimal prompt, limited history."""
        from app.agents.prompts import QWEN_CHAT_PROMPT

        prompt = QWEN_CHAT_PROMPT.format(memory_context=memory_context)
        history = ChatHistory(system_message=prompt)

        # Get session context (summarized)
        try:
            from app.memory.service import MemoryService
            memory_service = MemoryService(self.settings)
            summary_text, recent = await memory_service.get_session_context(
                session_id=session_id, 
                db_history=db_history, 
                recent_count=getattr(self.settings, 'memory_summary_message_threshold', 5)
            )
        except Exception as e:
            logger.warning(f"Memory get_session_context failed: {e}")
            summary_text = ""
            recent = db_history[-3:] if len(db_history) > 3 else db_history

        if summary_text:
            history.add_system_message(f"Tóm tắt các tin nhắn cũ:\n{summary_text}")

        for msg in recent:
            if msg.role == "user":
                history.add_user_message(msg.content)
            elif msg.role == "assistant":
                # Only add a short summary, not full response
                content = msg.content[:200] if msg.content else ""
                history.add_assistant_message(content)

        history.add_user_message(user_message)

        exec_settings = self._get_exec_settings()

        try:
            response_stream = chat_service.get_streaming_chat_message_content(
                chat_history=history,
                settings=exec_settings,
                kernel=self.kernel,
            )

            first_token = True
            async for chunk in response_stream:
                if stop_event.is_set():
                    yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                    break
                if chunk.content:
                    if first_token:
                        ttf = round(time.time() - start_time, 1)
                        yield f"\n\n*(⏱️ TTFT: {ttf}s | Chat)*\n\n"
                        first_token = False
                        
                    content_str = chunk.content
                    try:
                        # Normalize unicode escapes
                        if "\\u" in content_str:
                            content_str = content_str.encode('utf-8').decode('unicode_escape')
                    except Exception:
                        pass
                        
                    yield content_str

        except Exception as e:
            logger.error(f"Qwen chat error: {e}", exc_info=True)
            yield f"\n\n❌ Lỗi: {str(e)}"

    # ==================================================================
    # AZURE/GPT-5 PATH: Full API-Native Function Calling
    # ==================================================================
    async def _azure_agentic_chat(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: str,
        chat_service: ChatCompletionClientBase,
        db_history: list,
        stop_event: asyncio.Event,
        selected_doc_ids: Optional[list] = None,
        selected_tools: Optional[list] = None,
        image_data: Optional[str] = None,
        start_time: float = 0,
        memory_context: str = "",
        tool_context: Optional["ToolExecutionContext"] = None,
    ) -> AsyncGenerator[str, None]:
        """
        GPT-5 / Azure Path: API-Native Function Calling (Primary).
        Delegates to _azure_legacy_react_chat only if configured with azure_tool_calling_mode='prompt_react'.
        """
        mode = getattr(self.settings, "azure_tool_calling_mode", "native_api")
        if mode == "prompt_react":
            async for chunk in self._azure_legacy_react_chat(
                user_message=user_message,
                session_id=session_id,
                user_id=user_id,
                farm_id=farm_id,
                chat_service=chat_service,
                db_history=db_history,
                stop_event=stop_event,
                selected_doc_ids=selected_doc_ids,
                selected_tools=selected_tools,
                image_data=image_data,
                start_time=start_time,
                memory_context=memory_context,
            ):
                yield chunk
            return

        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context
        from app.agents.mcp_plugin import build_native_mcp_plugin, current_native_tool_traces
        from app.agents.prompts import build_native_agent_system_prompt
        from app.mcp.core.context import current_tool_context

        active_tool_context = tool_context or current_tool_context.get()

        # 1. Prepare active tools and update native MCP plugin on kernel
        active_tools = await tool_registry.get_active_tools()
        if selected_tools:
            active_tools = [t for t in active_tools if t.name in selected_tools or t.name == "knowledge.search"]
        elif getattr(self.settings, "dynamic_tool_search_enabled", True) and active_tool_context:
            from app.mcp.search import tool_shortlist_builder, ToolSearchMode
            search_mode = ToolSearchMode(getattr(self.settings, "tool_search_mode", "pre_routed"))
            active_tools, search_meta = tool_shortlist_builder.get_shortlist(
                query=user_message,
                context=active_tool_context,
                mode=search_mode,
                top_k=getattr(self.settings, "tool_search_top_k", 5),
                all_tools=active_tools,
            )
            logger.info(f"[Dynamic Tool Search] {search_mode.value}: shortlisted {len(active_tools)} tools ({search_meta.get('token_savings_pct')}%% tokens saved in schema)")

        try:
            native_plugin = build_native_mcp_plugin(plugin_name="MCPTools", active_tools=active_tools)
            self.kernel.plugins["MCPTools"] = native_plugin
        except Exception as plug_err:
            logger.warning(f"Failed to update native MCP plugin on kernel: {plug_err}")

        # 2. Build system prompt for API-native tool calling
        system_prompt = build_native_agent_system_prompt(farm_id=farm_id, memory_context=memory_context)
        history = ChatHistory(system_message=system_prompt)

        # 3. Add memory summary & recent history
        try:
            from app.memory.service import MemoryService
            memory_service = MemoryService(self.settings)
            summary_text, recent_history = await memory_service.get_session_context(
                session_id=session_id,
                db_history=db_history,
                recent_count=getattr(self.settings, "memory_summary_message_threshold", 10),
            )
        except Exception as e:
            logger.warning(f"Memory get_session_context failed: {e}")
            summary_text = ""
            recent_history = db_history[-10:] if len(db_history) > 10 else db_history

        if summary_text:
            history.add_system_message(f"Tóm tắt các tin nhắn cũ:\n{summary_text}")
        for msg in recent_history:
            if msg.role == "user":
                history.add_user_message(msg.content)
            elif msg.role == "assistant":
                history.add_assistant_message(msg.content)
            elif msg.role == "system":
                history.add_system_message(msg.content)

        history.add_user_message(user_message)

        # 4. Configure execution settings with API-native function calling
        exec_settings = self._get_exec_settings(enable_native_tools=True)

        tool_trace: List[dict] = []
        trace_token = current_native_tool_traces.set(tool_trace)

        # 5. Observability logging
        request_id = session_id
        self._log_observability(
            request_id=request_id,
            provider=self.active_provider,
            model=self._get_active_model_name(),
            agent_phase=AgentState.PLANNING.value,
            tool_calling_mode="native_api",
        )

        iter_start = time.time()
        first_token_time = None
        full_response = ""
        azure_token_usage = {
            "prompt_tokens": "UNKNOWN",
            "completion_tokens": "UNKNOWN",
            "total_tokens": "UNKNOWN",
            "source": "PROVIDER_UNAVAILABLE",
        }

        try:
            response_stream = chat_service.get_streaming_chat_message_content(
                chat_history=history,
                settings=exec_settings,
                kernel=self.kernel,
            )

            async for chunk in response_stream:
                if stop_event.is_set():
                    yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                    break
                extracted_tok = self._extract_token_usage(chunk)
                if extracted_tok.get("total_tokens") != "UNKNOWN":
                    azure_token_usage = extracted_tok
                if chunk.content:
                    if first_token_time is None:
                        first_token_time = time.time()
                        ttf = first_token_time - iter_start
                        yield f"\n\n*(⏱️ TTFT: {ttf:.1f}s | Azure OpenAI Native Tools)*\n\n"
                    full_response += chunk.content
                    yield chunk.content

        except Exception as cloud_err:
            logger.error(f"[Azure] Native tool calling failure: {cloud_err}", exc_info=True)
            self._log_observability(
                request_id=request_id,
                provider=self.active_provider,
                model=self._get_active_model_name(),
                agent_phase=AgentState.MODEL_ERROR.value,
                error_status=str(cloud_err),
            )
            yield f"\n\n❌ **Lỗi kết nối Azure OpenAI API:** `{str(cloud_err)}`"
            full_response = f"Lỗi thực thi Azure OpenAI API: {str(cloud_err)}"
        finally:
            current_native_tool_traces.reset(trace_token)

        # 6. Emit agent trace for frontend & benchmark verification
        if tool_trace:
            trace_json = json.dumps(tool_trace, ensure_ascii=False)
            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

        total_time = round(time.time() - iter_start, 2)

        # 7. Persist assistant response with execution metrics
        try:
            async with get_session_context() as db_session:
                repo = ChatHistoryRepository(db_session)
                clean_response = self._clean_response_for_storage(full_response)
                real_total = azure_token_usage.get("total_tokens")
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=clean_response or "Phản hồi đã xử lý hoàn tất.",
                    trace_data=tool_trace if tool_trace else None,
                    metrics={
                        "total_duration_seconds": total_time,
                        "routing_strategy": "NATIVE_AGENTIC_TOOLS",
                        "tool_calling_mode": "native_api",
                        "provider": "azure",
                        "tool_count": len(tool_trace),
                        "llm_invoked": True,
                        "token_usage": azure_token_usage,
                    },
                    token_count=real_total if isinstance(real_total, int) else None,
                )
                await db_session.commit()
        except Exception as save_err:
            logger.debug(f"Save message skipped: {save_err}")

    # ==================================================================
    # LEGACY AZURE/GPT-5 PATH: Prompt-Based ReAct Loop (Fallback Adapter)
    # ==================================================================
    async def _azure_legacy_react_chat(

        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: str,
        chat_service: ChatCompletionClientBase,
        db_history: list,
        stop_event: asyncio.Event,
        selected_doc_ids: Optional[list] = None,
        selected_tools: Optional[list] = None,
        image_data: Optional[str] = None,
        start_time: float = 0,
        memory_context: str = "",
    ) -> AsyncGenerator[str, None]:
        """GPT-5/Azure path: Full Agentic RAG with tool calling (unchanged logic)."""
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context

        # LLM tự động nhận biết câu hỏi và chọn tools (loại bỏ bộ lọc từ khóa)
        active_tools = await tool_registry.get_active_tools()
        if selected_tools:
            tools_to_inject = [t for t in active_tools if t.name in selected_tools]
            # Luôn đính kèm system.request_tool_creation
            sys_req = next((t for t in active_tools if t.name == "system.request_tool_creation"), None)
            if sys_req and "system.request_tool_creation" not in selected_tools:
                tools_to_inject.append(sys_req)
        else:
            tools_to_inject = active_tools
            
        logger.info(f"[Azure] Injecting {len(tools_to_inject)} tools for autonomous selection: {[t.name for t in tools_to_inject]}")

        # Build chat history with full system prompt
        system_prompt = self._build_system_prompt(farm_id, tools_to_inject, memory_context)
        history = ChatHistory(system_message=system_prompt)

        # Get session context (summarized)
        try:
            from app.memory.service import MemoryService
            memory_service = MemoryService(self.settings)
            summary_text, recent_history = await memory_service.get_session_context(
                session_id=session_id, 
                db_history=db_history, 
                recent_count=getattr(self.settings, 'memory_summary_message_threshold', 10)
            )
        except Exception as e:
            logger.warning(f"Memory get_session_context failed: {e}")
            summary_text = ""
            recent_history = db_history[-10:] if len(db_history) > 10 else db_history

        if summary_text:
            history.add_system_message(f"Tóm tắt các tin nhắn cũ:\n{summary_text}")
        for msg in recent_history:
            if msg.role == "user":
                history.add_user_message(msg.content)
            elif msg.role == "assistant":
                history.add_assistant_message(msg.content)
            elif msg.role == "system":
                history.add_system_message(msg.content)

        history.add_user_message(user_message)

        # Execution settings
        exec_settings = self._get_exec_settings()

        # Correlation context for Observability
        request_id = session_id
        current_state = AgentState.INIT
        self._log_observability(
            request_id=request_id,
            provider=self.active_provider,
            model=self._get_active_model_name(),
            agent_phase=current_state.value,
        )

        try:
            MAX_ITERATIONS = 4
            final_response = ""
            last_tool_call_key = None
            tool_trace: List[dict] = []
            has_final_answer = False
            retrieval_count = 0

            for iteration in range(MAX_ITERATIONS):
                if stop_event.is_set():
                    yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                    break

                iter_start = time.time()
                first_token_time = None
                current_state = AgentState.PLANNING

                self._log_observability(
                    request_id=request_id,
                    provider=self.active_provider,
                    model=self._get_active_model_name(),
                    agent_phase=current_state.value,
                    iteration=iteration + 1,
                )

                try:
                    response_stream = chat_service.get_streaming_chat_message_content(
                        chat_history=history,
                        settings=exec_settings,
                        kernel=self.kernel,
                    )

                    # Wrap the response stream to yield heartbeats during long reasoning pauses
                    async def stream_with_heartbeat(stream):
                        import asyncio
                        queue = asyncio.Queue()

                        async def worker():
                            try:
                                async for c in stream:
                                    await queue.put(c)
                            except Exception as e:
                                await queue.put(e)
                            finally:
                                await queue.put(None)  # EOF indicator

                        worker_task = asyncio.create_task(worker())

                        while True:
                            try:
                                item = await asyncio.wait_for(queue.get(), timeout=2.0)
                                if item is None:
                                    break
                                if isinstance(item, Exception):
                                    raise item
                                yield item
                            except asyncio.TimeoutError:
                                class DummyChunk:
                                    content = None
                                yield DummyChunk()

                    full_response = ""
                    last_heartbeat = time.time()
                    async for chunk in stream_with_heartbeat(response_stream):
                        if stop_event.is_set():
                            yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                            break
                        if chunk.content:
                            if first_token_time is None:
                                first_token_time = time.time()
                                ttf = first_token_time - iter_start
                                yield f"\n\n*(⏱️ TTFT: {ttf:.1f}s | Vòng {iteration + 1}/{MAX_ITERATIONS})*\n\n"
                            full_response += chunk.content
                            yield chunk.content
                        else:
                            # Send heartbeat for reasoning models (gpt-5/o1) which can be silent for 10+ seconds
                            current_time = time.time()
                            if first_token_time is None and (current_time - last_heartbeat > 3.0):
                                last_heartbeat = current_time
                                yield "<!-- heartbeat -->"

                except Exception as cloud_err:
                    if self.active_provider != "azure":
                        raise cloud_err

                    logger.error(f"Cloud LLM failed: {cloud_err}. Falling back to Ollama.")
                    yield "\n\n⚠️ **Mất kết nối Cloud LLM. Đang chuyển sang Local AI (Ollama)...**\n\n"
                    
                    chat_service = self.kernel.get_service(service_id="ollama")
                    from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings
                    exec_settings = OllamaPromptExecutionSettings(temperature=0.7)
                    
                    response_stream = chat_service.get_streaming_chat_message_content(
                        chat_history=history,
                        settings=exec_settings,
                        kernel=self.kernel,
                    )
                    
                    full_response = ""
                    first_token_time = None
                    async for chunk in response_stream:
                        if stop_event.is_set():
                            yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                            break
                        if chunk.content:
                            if first_token_time is None:
                                first_token_time = time.time()
                                ttf = first_token_time - iter_start
                                yield f"\n\n*(⏱️ TTFT: {ttf:.1f}s | Vòng {iteration + 1}/{MAX_ITERATIONS}) [Local Fallback]*\n\n"
                            full_response += chunk.content
                            yield chunk.content

                if stop_event.is_set():
                    final_response += full_response
                    break

                total_time = time.time() - iter_start
                yield f"\n\n*(⏱️ Tổng: {total_time:.1f}s)*\n\n"

                history.add_assistant_message(full_response)

                # --- Tool Call Detection ---
                tool_call = self._extract_tool_call(full_response)

                if tool_call is None:
                    # Model produced direct text output without calling tools
                    clean_check = self._clean_response_for_storage(full_response).strip()
                    if clean_check:
                        final_response += full_response
                        has_final_answer = True
                        current_state = AgentState.FINAL_RESPONSE
                        break
                    else:
                        # Empty output without tool call, continue or synthesize
                        continue

                tool_name = tool_call.get("tool", "")
                tool_args = tool_call.get("arguments", {})

                # Duplicate tool call detection (prevent looping on identical queries)
                current_key = f"{tool_name}:{json.dumps(tool_args, sort_keys=True)}"
                if current_key == last_tool_call_key:
                    yield "\n\n⚠️ **Phát hiện lặp công cụ với cùng tham số. Dừng vòng lặp để tổng hợp.**\n"
                    history.add_system_message(
                        "DỪNG LẠI: Bạn đã gọi công cụ này với cùng tham số ở lượt trước. "
                        "Hãy dựa trên các dữ liệu đã thu thập để đưa ra câu trả lời cuối cùng."
                    )
                    current_state = AgentState.MAX_ITERATIONS_REACHED
                    break
                last_tool_call_key = current_key

                # Limit repeated retrieval attempts (Self-Correction constraint)
                if tool_name == "knowledge.search":
                    retrieval_count += 1
                    if retrieval_count > 2:
                        yield "\n\n⚠️ **Đã đạt giới hạn số lần tra cứu tài liệu (2 lần). Chuyển sang tổng hợp.**\n"
                        history.add_system_message(
                            "Đã đạt giới hạn tra cứu cơ sở tri thức. Dừng gọi công cụ và trả lời dựa trên những gì đã có, hoặc thông báo rõ ràng."
                        )
                        break

                # Execute tool
                if tool_registry.has_tool(tool_name):
                    current_state = AgentState.RETRIEVAL if tool_name == "knowledge.search" else AgentState.PLANNING

                    if tool_name == "system.request_tool_creation":
                        task_desc = tool_args.get("task", "")
                        yield f"\n\n[ACTION_REQUIRED] {json.dumps({'type': 'tool_creation', 'task': task_desc})}\n\n"
                        final_response += f"\n[Agent requested tool creation for: {task_desc}]"
                        has_final_answer = True
                        break

                    # Human-in-the-loop Tool Approval
                    if selected_tools is not None and tool_name not in selected_tools and tool_name != "knowledge.search":
                        req_json = json.dumps({"type": "tool_approval", "tool": tool_name, "args": tool_args})
                        yield f"\n\n[ACTION_REQUIRED] {req_json}\n\n"
                        final_response += f"\n[Xin phép người dùng sử dụng công cụ: {tool_name}]"
                        has_final_answer = True
                        break

                    if tool_name == "knowledge.search" and selected_doc_ids:
                        if "doc_ids" not in tool_args or not tool_args["doc_ids"]:
                            tool_args["doc_ids"] = selected_doc_ids

                    yield f"\n\n⚙️ **Đang gọi: `{tool_name}`...**\n"
                    tool_start = time.time()
                    try:
                        exec_timeout = 90.0 if tool_name == "knowledge.search" else 15.0
                        result = await tool_registry.execute(tool_name, tool_args, timeout=exec_timeout)
                        tool_duration = round(time.time() - tool_start, 2)

                        if hasattr(result, "content") and isinstance(result.content, list):
                            result_str = "\n".join([
                                item.get("text", "") for item in result.content if isinstance(item, dict) and "text" in item
                            ])
                        else:
                            result_str = str(result)
                            
                        # Intercept pending_confirmation (AGT-05)
                        is_pending = False
                        if getattr(result, "isError", False) is False and hasattr(result, "content") and isinstance(result.content, list):
                            for item in result.content:
                                if isinstance(item, dict) and item.get("text"):
                                    try:
                                        parsed = json.loads(item["text"])
                                        if isinstance(parsed, dict) and parsed.get("status") == "pending_confirmation":
                                            is_pending = True
                                            req_json = json.dumps({
                                                "type": "action_confirmation",
                                                "action_id": parsed.get("action_id"),
                                                "tool": parsed.get("tool"),
                                                "message": parsed.get("message"),
                                                "args": parsed.get("arguments"),
                                                "risk_level": parsed.get("risk_level", "HIGH"),
                                                "target": parsed.get("target"),
                                                "reason": parsed.get("reason"),
                                                "impact": parsed.get("impact"),
                                                "explanation": parsed.get("explanation"),
                                                "workflow_id": parsed.get("workflow_id"),
                                            }, ensure_ascii=False)
                                            yield f"\n\n[ACTION_REQUIRED] {req_json}\n\n"
                                            break
                                    except:
                                        pass
                                        
                        if is_pending:
                            final_response += f"\n[Yêu cầu xác nhận hành động: {tool_name}]"
                            has_final_answer = True
                            break

                        is_err = getattr(result, "isError", False)
                        
                        from app.agents.handlers import _infer_data_source
                        trace_entry = {
                            "tool": tool_name,
                            "tool_name": tool_name,
                            "args": tool_args,
                            "duration": tool_duration,
                            "duration_ms": int(round(tool_duration * 1000)),
                            "status": "FAIL" if is_err else "PASS",
                            "data_source": _infer_data_source(tool_name),
                            "result_preview": result_str[:250],
                        }
                        
                        if tool_name == "knowledge.search":
                            filenames = list(set(re.findall(r'([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))', result_str, re.IGNORECASE)))
                            if filenames:
                                trace_entry["citations"] = filenames

                        tool_trace.append(trace_entry)
                        current_state = AgentState.VALIDATION

                        self._log_observability(
                            request_id=request_id,
                            provider=self.active_provider,
                            model=self._get_active_model_name(),
                            agent_phase=current_state.value,
                            iteration=iteration + 1,
                            tool_name=tool_name,
                            tool_status="error" if is_err else "success",
                            tool_duration_ms=tool_duration * 1000,
                            retrieval_query=tool_args.get("query") if tool_name == "knowledge.search" else None,
                        )

                    except Exception as e:
                        result_str = f"Error executing tool: {str(e)}"
                        tool_duration = round(time.time() - tool_start, 2)
                        tool_trace.append({
                            "tool": tool_name, "args": tool_args,
                            "duration": tool_duration, "status": "error", "error": str(e),
                        })
                        logger.error(f"Tool execution error: {e}", exc_info=True)
                        current_state = AgentState.TOOL_ERROR

                    # Structured feedback into chat history
                    if tool_name == "knowledge.search":
                        feedback_prompt = (
                            f"Kết quả từ cơ sở tri thức [{tool_name}]:\n{result_str}\n\n"
                            "HƯỚNG DẪN XỬ LÝ (RAG-FIRST & WEB FALLBACK):\n"
                            "1. Nếu kết quả chứa tài liệu và nội dung phù hợp, DỮ LIỆU ĐÃ ĐỦ. "
                            "Hãy lập tức chuyển sang bước tổng hợp câu trả lời chi tiết bằng Tiếng Việt kèm mục '📚 Nguồn trích dẫn' ở cuối. TUYỆT ĐỐI KHÔNG gọi lại công cụ này và KHÔNG gọi web.search.\n"
                            "2. NẾU kết quả thông báo KHÔNG TÌM THẤY tài liệu hoặc dưới ngưỡng threshold (below_threshold / db_no_documents / không có dữ liệu): "
                            "Hãy GỌI CÔNG CỤ `web.search` để tra cứu thông tin liên quan trên Internet nhằm trả lời cho người dùng."
                        )
                    elif tool_name == "web.search":
                        feedback_prompt = (
                            f"Kết quả tra cứu Internet [{tool_name}]:\n{result_str}\n\n"
                            "HƯỚNG DẪN XỬ LÝ (TỔNG HỢP KẾT QUẢ TỪ WEB SEARCH):\n"
                            "1. Đã hoàn thành tra cứu web bổ sung cho thông tin không có trong cơ sở tri thức. "
                            "Hãy tổng hợp câu trả lời chi tiết, khoa học bằng Tiếng Việt (Vietnamese).\n"
                            "2. Nêu rõ thông tin này được tham khảo từ Web do cơ sở tri thức nội bộ chưa có, và trích dẫn các liên kết (URL) hoặc tiêu đề nguồn tìm kiếm ở mục '📚 Nguồn trích dẫn / Tham khảo Web' ở cuối."
                        )
                    else:
                        feedback_prompt = (
                            f"Kết quả từ công cụ [{tool_name}]:\n{result_str}\n\n"
                            "NHIỆM VỤ TIẾP THEO:\n"
                            "1. Phân tích kết quả dữ liệu trên bằng Tiếng Việt (Vietnamese).\n"
                            "2. Nếu đã đủ dữ liệu, đưa ra câu trả lời hoàn chỉnh kèm khuyến nghị cụ thể. "
                            "Nếu cần thêm công cụ khác, tiếp tục gọi công cụ."
                        )

                    history.add_system_message(feedback_prompt)
                    yield f"✅ **Đã có kết quả, đang phân tích...**\n\n"
                else:
                    available = [t.name for t in tools_to_inject]
                    error_msg = (
                        f"Công cụ '{tool_name}' không tồn tại. "
                        f"Các công cụ khả dụng: {', '.join(available)}. "
                        "Hãy dùng đúng tên công cụ hoặc trả lời trực tiếp."
                    )
                    history.add_system_message(error_msg)
                    yield f"\n\n⚠️ **Công cụ `{tool_name}` không tìm thấy. AI đang thử lại...**\n\n"

            # ==========================================================
            # GUARANTEED SYNTHESIS PHASE
            # If loop ended after tool calls without producing a natural language answer,
            # force a final synthesis step so the user NEVER receives a blank response.
            # ==========================================================
            clean_check = self._clean_response_for_storage(final_response).strip()
            if (not has_final_answer or not clean_check) and not stop_event.is_set():
                current_state = AgentState.SYNTHESIS
                self._log_observability(
                    request_id=request_id,
                    provider=self.active_provider,
                    model=self._get_active_model_name(),
                    agent_phase=current_state.value,
                )

                yield "\n\n🧠 **Đang kiểm chứng & tổng hợp phản hồi hoàn chỉnh...**\n\n"

                history.add_system_message(
                    "CHỈ THỊ BẮT BUỘC (FINAL SYNTHESIS):\n"
                    "Đã hoàn thành toàn bộ quá trình thu thập thông tin và công cụ. "
                    "TUYỆT ĐỐI KHÔNG xuất thêm bất kỳ khối `tool_call` hay JSON công cụ nào nữa.\n"
                    "Dựa trên tất cả các dữ liệu đã thu thập được ở trên, hãy đưa ra câu trả lời chi tiết, khoa học và hoàn chỉnh nhất cho người quản lý nông trại bằng Tiếng Việt (Vietnamese).\n"
                    "Cấu trúc phản hồi:\n"
                    "- 📋 Tóm tắt & Chẩn đoán / Giải thích triệu chứng kỹ thuật.\n"
                    "- 💡 Khuyến nghị & Phác đồ xử lý cụ thể.\n"
                    "- 📚 Nguồn trích dẫn / Tài liệu tham khảo (liệt kê tên tài liệu đã sử dụng).\n"
                    "Nếu dữ liệu tra cứu chưa tìm thấy đầy đủ, hãy thông báo minh bạch cho người dùng, tuyệt đối không bịa đặt."
                )

                synthesis_response = ""
                try:
                    synth_stream = chat_service.get_streaming_chat_message_content(
                        chat_history=history,
                        settings=exec_settings,
                        kernel=self.kernel,
                    )
                    async for chunk in synth_stream:
                        if stop_event.is_set():
                            break
                        if chunk.content:
                            content_str = chunk.content
                            if "\\u" in content_str:
                                try:
                                    content_str = content_str.encode('utf-8').decode('unicode_escape')
                                except Exception:
                                    pass
                            synthesis_response += content_str
                            yield content_str

                except Exception as synth_err:
                    logger.error(f"Final synthesis streaming failed: {synth_err}", exc_info=True)
                    current_state = AgentState.MODEL_ERROR

                synth_clean = self._clean_response_for_storage(synthesis_response).strip()
                synth_tool = self._extract_tool_call(synthesis_response)

                if synth_clean and not synth_tool:
                    final_response += ("\n\n" + synthesis_response)
                    has_final_answer = True
                    current_state = AgentState.FINAL_RESPONSE
                else:
                    # Model failed to synthesize or emitted tool syntax: use grounded fallback from tool trace
                    current_state = AgentState.RESPONSE_GENERATION_FAILED
                    fallback_text = self._build_grounded_fallback_from_trace(tool_trace, user_message)
                    final_response += ("\n\n" + fallback_text)
                    has_final_answer = True
                    yield f"\n\n{fallback_text}\n\n"

            # Yield agent trace for frontend reasoning visualization
            if tool_trace:
                trace_json = json.dumps(tool_trace, ensure_ascii=False)
                yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

            # Final validation: final response must never be empty or whitespace only
            clean_response = self._clean_response_for_storage(final_response)
            if not clean_response.strip():
                clean_response = self._build_grounded_fallback_from_trace(tool_trace, user_message)
                yield f"\n\n{clean_response}\n\n"

            current_state = AgentState.COMPLETED
            total_duration = round(time.time() - start_time, 2)

            self._log_observability(
                request_id=request_id,
                provider=self.active_provider,
                model=self._get_active_model_name(),
                agent_phase=current_state.value,
                final_answer_length=len(clean_response),
                stream_status="completed",
            )
            
            try:
                async with get_session_context() as save_session:
                    save_repo = ChatHistoryRepository(save_session)
                    await save_repo.add_message(
                        session_id=session_id,
                        user_id=user_id,
                        role="assistant",
                        content=clean_response,
                        trace_data=tool_trace if tool_trace else None,
                        metrics={
                            "total_duration_seconds": total_duration,
                            "iterations": iteration + 1,
                            "provider": self.active_provider,
                            "tool_count": len(tool_trace),
                            "final_state": current_state.value,
                        },
                        token_count=len(clean_response.split()),
                    )
                    await save_session.commit()
                    
                    # Schedule non-blocking background memory extraction
                    await self._schedule_memory_extraction(
                        user_id=user_id, farm_id=farm_id, session_id=session_id,
                        user_message=user_message, assistant_response=clean_response,
                    )
            except Exception as e:
                logger.error(f"Failed to save assistant message: {e}")

        except Exception as e:
            logger.error(f"Agent chat error: {e}", exc_info=True)
            self._log_observability(
                request_id=session_id,
                provider=self.active_provider,
                model=self._get_active_model_name(),
                agent_phase="ERROR",
                error_type=type(e).__name__,
                stream_status="failed",
            )
            yield f"\n\n❌ Lỗi: {str(e)}"

    # ------------------------------------------------------------------
    # Build System Prompt (for GPT-5/Azure path)
    # ------------------------------------------------------------------
    @staticmethod
    def _build_system_prompt(farm_id: str, tools: list, memory_context: str = "") -> str:
        from app.agents.prompts import build_system_prompt
        return build_system_prompt(farm_id=farm_id, tools=tools, memory_context=memory_context)

    # ------------------------------------------------------------------
    # Execution Settings per Provider
    # ------------------------------------------------------------------
    def _get_exec_settings(self, enable_native_tools: bool = True):
        if self.active_provider == "azure":
            from semantic_kernel.connectors.ai.open_ai import OpenAIChatPromptExecutionSettings
            from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior
            settings = OpenAIChatPromptExecutionSettings(temperature=1.0)
            if enable_native_tools:
                try:
                    settings.function_choice_behavior = FunctionChoiceBehavior.Auto(auto_invoke_kernel_functions=True)
                except Exception as e:
                    logger.warning(f"FunctionChoiceBehavior.Auto config notice: {e}")
            return settings
        else:
            from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings
            return OllamaPromptExecutionSettings(
                temperature=0.1,  # Very low for factual grounding
                top_p=0.9,
                options={
                    "num_ctx": getattr(self.settings, "ollama_num_ctx", 4096),
                },
            )

    # ------------------------------------------------------------------
    # Grounded Fallback Synthesizer
    # ------------------------------------------------------------------
    @staticmethod
    def _build_grounded_fallback_from_trace(tool_trace: list, user_message: str) -> str:
        """Construct grounded, factual response from tool evidence when LLM synthesis fails or exhausts iterations."""
        evidence_snippets = []
        citations = set()

        has_web = any(t.get("tool") == "web.search" for t in tool_trace if isinstance(t, dict))
        has_rag = any(t.get("tool") == "knowledge.search" for t in tool_trace if isinstance(t, dict))

        for t in tool_trace:
            if not isinstance(t, dict):
                continue
            if t.get("citations"):
                for c in t["citations"]:
                    citations.add(c)
            preview = t.get("result_preview") or ""
            if preview and t.get("tool") == "knowledge.search":
                cleaned_preview = preview.replace("\\n", "\n").replace('\\"', '"')
                evidence_snippets.append(cleaned_preview)
            elif preview and t.get("tool") == "web.search":
                cleaned_preview = preview.replace("\\n", "\n").replace('\\"', '"')
                evidence_snippets.append(f"[Tra cứu Web]: {cleaned_preview[:300]}")
                web_urls = re.findall(r'https?://[^\s)\]]+', preview)
                for u in web_urls[:2]:
                    citations.add(u)
            elif preview and t.get("tool") != "system.request_tool_creation":
                evidence_snippets.append(f"[{t.get('tool')}]: {preview[:200]}")

        citations_list = sorted(list(citations))
        default_citation = "- Tìm kiếm Internet qua Web Search" if has_web and not has_rag else "- Cơ sở tri thức SATY Farm"
        citations_md = "\n".join([f"- 📚 {c}" for c in citations_list]) if citations_list else default_citation

        header_title = "### 📋 Tổng hợp thông tin từ Cơ sở Tri thức & Web Search\n\n" if has_web else "### 📋 Tổng hợp chẩn đoán & thông tin từ Cơ sở Tri thức\n\n"

        if evidence_snippets:
            body = "\n\n".join(evidence_snippets[:3])
            return (
                f"{header_title}"
                f"{body}\n\n"
                f"### 📚 Nguồn trích dẫn:\n"
                f"{citations_md}"
            )
        else:
            return (
                "⚠️ Hệ thống đã hoàn tất quy trình tra cứu nhưng không tìm thấy đủ dữ kiện tin cậy "
                "hoặc mô hình gặp sự cố trong quá trình tổng hợp. Vui lòng cung cấp thêm chi tiết để được hỗ trợ."
            )

    # ------------------------------------------------------------------
    # Clean response for storage (strip internal noise)
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_response_for_storage(text: str) -> str:
        """Remove tool_call blocks, timing metadata, and status messages
        so that only the natural-language answer is stored in the DB."""
        if not text:
            return ""

        # Remove ```tool_call ... ``` blocks
        text = re.sub(r'```(?:tool_call|json)\s*[\s\S]*?```', '', text)

        # Remove raw JSON tool calls  {"tool": "...", ...}
        text = re.sub(r'\{[^{}]*"tool"\s*:\s*"[^"]*"[^{}]*\}', '', text)

        # Remove standalone "arguments": {} fragments
        text = re.sub(r'"arguments"\s*:\s*\{[^}]*\}', '', text)

        # Remove timing metadata   *(⏱️ ...)*
        text = re.sub(r'\*?\(⏱️[^)]*\)\*?', '', text)

        # Remove routing info
        text = re.sub(r'🔀\s*\*\*Intent:.*?\*\*.*?\n', '', text)

        # Remove internal status lines
        text = re.sub(r'⚙️\s*\*\*Đang gọi:.*?\*\*', '', text)
        text = re.sub(r'⚙️\s*\*\*Đã truy xuất:.*?\*\*', '', text)
        text = re.sub(r'✅\s*\*\*Đã có kết quả.*?\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*', '', text)
        text = re.sub(r'⏹\s*\*\*Đã dừng suy luận.*?\*\*', '', text)
        text = re.sub(r'\[Agent requested tool creation for:.*?\]', '', text)
        text = re.sub(r'\[ACTION_REQUIRED\]:[^\n]*', '', text)
        text = re.sub(r'\[AGENT_TRACE\][\s\S]*?\[/AGENT_TRACE\]', '', text)

        # Collapse excessive blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)

        return text.strip()

    # ------------------------------------------------------------------
    # Memory Management
    # ------------------------------------------------------------------
    async def _schedule_memory_extraction(
        self,
        user_id: str,
        farm_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        message_id: Optional[str] = None,
    ) -> None:
        """Fire-and-forget background memory extraction."""
        if not getattr(self.settings, "memory_extraction_enabled", False):
            return

        async def _safe_extract():
            try:
                from app.memory.service import MemoryService
                memory_service = MemoryService(self.settings)
                await memory_service.extract_and_persist(
                    user_id=user_id,
                    farm_id=farm_id,
                    session_id=session_id,
                    user_message=user_message,
                    assistant_response=assistant_response,
                    message_id=message_id,
                )
            except Exception as e:
                logger.error(
                    f"Background memory extraction failed (non-critical): {e}",
                    exc_info=True,
                )

        task = asyncio.create_task(_safe_extract())
        self._memory_tasks.add(task)
        task.add_done_callback(self._memory_tasks.discard)

