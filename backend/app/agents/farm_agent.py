"""
FarmAgent using Microsoft Semantic Kernel.
Supports Azure OpenAI (primary) and Ollama (local fallback).

Architecture (Qwen2.5 1.5B path):
  User → authorized hybrid shortlist → structured Qwen decision → registry policy
       → execution/pending user interaction → evidence → fresh shortlist → decision.
  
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
        self._request_stop_events = {}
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
            from app.agents.ollama_timing import timed_ollama_client
            ollama_service = OllamaChatCompletion(
                ai_model_id=model_id,
                host=self.settings.ollama_host,
                client=timed_ollama_client(self.settings.ollama_host),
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
                from app.core.evaluation_clients import azure_task_client

                azure_service = AzureChatCompletion(
                    async_client=azure_task_client(self.settings),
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
    def request_stop(self, session_id: str, request_id: Optional[str] = None) -> None:
        """Signal the agent to stop generating for a given session."""
        event = (getattr(self, "_request_stop_events", {}).get((session_id, request_id))
                 if request_id else self._stop_events.get(session_id))
        if event is not None:
            event.set()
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
        execution_context: Optional["AgentExecutionContext"] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Process a user message with a verified 7-layer `AgentExecutionContext`.
        - Pre-LLM shared router dispatches deterministic / workflow / clarify / deny routes.
        - `llm_required` dispatches to Qwen/Ollama or GPT-5/Azure OpenAI with bounded tool shortlists.
        """
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context
        from app.mcp.core.context import ToolExecutionContext, current_tool_context
        from app.agents.execution_context import ExecutionContextBuilder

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

        # Ensure a complete 7-layer ExecutionContext exists even when `agent.chat()` is invoked directly
        if execution_context is None:
            import uuid as _uuid_mod
            try:
                _uid = tool_context.user_id if tool_context and tool_context.user_id else _uuid_mod.UUID(str(user_id))
            except Exception:
                _uid = _uuid_mod.uuid4()
            _role = getattr(tool_context, "user_role", "UNKNOWN") if tool_context else "UNKNOWN"
            _perms = set(tool_context.permissions) if tool_context and tool_context.permissions else None
            _allowed = set(tool_context.allowed_farm_ids) if tool_context and tool_context.allowed_farm_ids is not None else None
            execution_context = await ExecutionContextBuilder.build(
                user_id=_uid,
                user_role=_role,
                session_id=session_id,
                user_message=user_message,
                requested_farm_id=farm_id,
                allowed_farm_ids=_allowed,
                permissions=_perms,
                selected_doc_ids=selected_doc_ids,
                selected_tools=selected_tools,
                image_data=image_data,
            )

        db_history = list(execution_context.conversation_context.db_history)
        request_stop_key = (session_id, execution_context.identity.request_id)
        if not hasattr(self, "_request_stop_events"):
            self._request_stop_events = {}
        self._request_stop_events[request_stop_key] = stop_event
        if tool_context is None:
            tool_context = execution_context.to_tool_context()
        if execution_context.farm_context.active_farm_id:
            farm_id = str(execution_context.farm_context.active_farm_id)

        # ── 1. PERSIST CURRENT USER MESSAGE TO DATABASE IMMEDIATELY (Token-accurate count) ──
        from app.memory.token_budget import TokenBudgetManager
        active_model_name = self._get_active_model_name()
        exact_user_tokens = TokenBudgetManager.count_tokens(user_message, model_name=active_model_name)
        try:
            async with get_session_context() as save_user_session:
                save_repo = ChatHistoryRepository(save_user_session)
                await save_repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="user",
                    content=user_message,
                    token_count=exact_user_tokens,
                )
                logger.info(f"[FarmAgent] Persisted user message for session {session_id} ({exact_user_tokens} tokens)")
        except Exception as e:
            logger.error(f"[FarmAgent] Failed to persist user message: {e}")

        if True: # preserve block indentation structure

            start_time = time.time()

            # ── GUARDRAILS INPUT VALIDATION ──
            from app.guardrails.guardrails_engine import guardrails_engine
            user_role = execution_context.authorization.role
            input_guard_res = guardrails_engine.validate_input(user_message, user_role)
            if not input_guard_res.passed:
                yield f"🛡️ **[CẢNH BÁO AN TOÀN - GUARDRAILS]**: {input_guard_res.reason}\n\n"
                return

            # Retrieve memory context (with fast timeout so sensor/tool queries never stall)
            memory_context = ""
            from app.agents.intent_router import is_conversational_greeting
            if self.active_provider not in {"ollama","azure"} and not is_conversational_greeting(user_message):
                try:
                    from app.memory.service import MemoryService
                    memory_service = MemoryService(self.settings)
                    async with asyncio.timeout(2.5):
                        memory_context = await memory_service.retrieve_context(
                            user_id=user_id, farm_id=farm_id, query=user_message
                        )
                except Exception as e:
                    logger.debug(f"Memory retrieval skipped/timed out: {e}")
            elif self.active_provider in {"ollama","azure"}:
                logger.debug("Using request execution context for shared model-directed turn")
            else:
                logger.info(f"[FarmAgent] ⚡ Fast-tracking conversational greeting: '{user_message}' (bypassed BGE-M3 vector memory search)")

            # Attach pre-resolved farm profile from Layer 4 (`execution_context.farm_context`)
            if execution_context.farm_context.formatted_profile:
                memory_context = execution_context.farm_context.formatted_profile + memory_context

            # ============================================================
            # SHARED PRE-LLM ROUTER (Unified for BOTH Qwen & Azure OpenAI)
            # ============================================================
            from app.mcp.core.context import current_tool_context, ToolExecutionContext
            from app.agents.unified_router import RouteMode, shared_pre_llm_router
            from app.agents.shared_orchestrator import execute_non_llm_or_deterministic_route

            token_ctx = current_tool_context.set(tool_context) if tool_context else None

            try:
                if self.active_provider in {"ollama","azure"}:
                    # Both providers propose structured decisions; this backend
                    # loop alone validates, authorizes and executes tools.
                    from app.agents.qwen_loop import stream_model_turn
                    yield "[AGENT_EXEC_CONTEXT]" + json.dumps(execution_context.to_public_ui_summary(), ensure_ascii=False) + "[/AGENT_EXEC_CONTEXT]"
                    async for chunk in stream_model_turn(
                        self, chat_service, execution_context, user_message, stop_event,
                        selected_tools=selected_tools, selected_doc_ids=selected_doc_ids, image_data=image_data,
                    ):
                        yield chunk
                    return
                t_pre_route = time.perf_counter()
                top_k_cfg = (
                    int(getattr(self.settings, "tool_search_top_k", 5) or 5)
                    if self.active_provider == "azure"
                    else 3
                )
                pre_route = await shared_pre_llm_router.route(
                    user_message=user_message,
                    context=tool_context,
                    conversation_history=db_history,
                    selected_tools=selected_tools,
                    selected_doc_ids=selected_doc_ids,
                    image_data=image_data,
                    catalog_snapshot=execution_context.tool_context_layer.catalog_snapshot,
                    inventory_override=execution_context.farm_context.inventory,
                    shortlist_top_k=top_k_cfg,
                )
                pre_routing_ms = int((time.perf_counter() - t_pre_route) * 1000)

                execution_context.bind_route_decision(pre_route)
                exec_ctx_summary = execution_context.to_public_ui_summary()
                yield f"[AGENT_EXEC_CONTEXT]{json.dumps(exec_ctx_summary, ensure_ascii=False)}[/AGENT_EXEC_CONTEXT]"

                if pre_route.mode != RouteMode.LLM_REQUIRED:
                    async for chunk in execute_non_llm_or_deterministic_route(
                        agent=self,
                        pre_route=pre_route,
                        user_message=user_message,
                        session_id=session_id,
                        user_id=user_id,
                        farm_id=farm_id,
                        chat_service=chat_service,
                        db_history=db_history,
                        stop_event=stop_event,
                        selected_doc_ids=selected_doc_ids,
                        start_time=start_time,
                        routing_ms=pre_routing_ms,
                        memory_context=memory_context,
                        execution_context_summary=exec_ctx_summary,
                    ):
                        yield chunk
                elif self.active_provider == "ollama":
                    # ── QWEN 1.5B `llm_required` PATH ──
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
                        pre_route=pre_route,
                        routing_ms=pre_routing_ms,
                        exec_ctx_summary=exec_ctx_summary,
                    ):
                        yield chunk
                else:
                    # ── GPT-5 / AZURE `llm_required` PATH ──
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
                        pre_route=pre_route,
                        routing_ms=pre_routing_ms,
                        exec_ctx_summary=exec_ctx_summary,
                    ):
                        yield chunk
            finally:
                if tool_context and token_ctx:
                    try:
                        current_tool_context.reset(token_ctx)
                    except Exception:
                        pass
                if self._stop_events.get(session_id) is stop_event:
                    self._stop_events.pop(session_id, None)
                if self._request_stop_events.get(request_stop_key) is stop_event:
                    self._request_stop_events.pop(request_stop_key, None)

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
        pre_route: Optional[Any] = None,
        routing_ms: int = 0,
        exec_ctx_summary: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[str, None]:
        """Qwen2.5 1.5B execution path unified under Dynamic BM25 Shortlist (Model-Guided Tool Selection)."""
        from app.agents import handlers
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context
        from app.agents.skill_router import SkillRouter
        from app.agents.skill_loader import SkillLoader
        from app.agents.intent_router import Lane

        route_start = time.time()
        skill_decision = await SkillRouter.route_query_with_experiences(user_message, active_farm_id=farm_id)
        loaded_primary_skill = SkillLoader.load_skill(skill_decision.selected_skill, load_references=True)
        skills_prompt_text = loaded_primary_skill.get_prompt_context(include_references=False) if loaded_primary_skill else ""
        for aux_name in skill_decision.auxiliary_skills:
            SkillLoader.load_skill(aux_name, load_references=False)

        if skill_decision.few_shot_reflection_prompt:
            memory_context = (
                f"{memory_context}\n\n{skill_decision.few_shot_reflection_prompt}".strip()
                if memory_context
                else skill_decision.few_shot_reflection_prompt
            )

        route = skill_decision.route_result
        route_duration = round(time.time() - route_start, 4)

        # Propagate requested_metrics and follow-up farm/station context from conversation history
        from app.sensors.sensor_registry import (
            build_sensor_ledger_payload,
            extract_requested_metrics,
            format_deterministic_sensor_response,
            format_projected_evidence_for_llm,
            is_analytical_sensor_query,
            project_sensor_results,
            validate_sensor_llm_response,
        )
        from app.agents.intent_router import Intent, _extract_telemetry_entity

        if route.entities is None:
            route.entities = {}
        extracted_metrics = route.entities.get("requested_metrics") or extract_requested_metrics(
            user_message, conversation_history=db_history, allow_history_fallback=True
        )
        if extracted_metrics:
            route.entities["requested_metrics"] = extracted_metrics
            # If a follow-up query specifies a sensor metric (e.g. "Còn độ ẩm đất thì sao?")
            # and fell into GENERAL_CHAT, upgrade it to LATEST_TELEMETRY
            if route.intent == Intent.GENERAL_CHAT:
                route.intent = Intent.LATEST_TELEMETRY
                route.lane = Lane.SIMPLE
                route.confidence = "high"

        # If farm_id was not explicitly mentioned in a follow-up telemetry query, inherit from recent history
        if (
            route.intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY)
            and not route.entities.get("selected_farm_id")
            and db_history
        ):
            for prev_msg in reversed(db_history):
                prev_content = getattr(prev_msg, "content", None) or (
                    prev_msg.get("content") if isinstance(prev_msg, dict) else ""
                )
                if not prev_content:
                    continue
                prev_ent = _extract_telemetry_entity(str(prev_content))
                if prev_ent.get("selected_farm_id"):
                    route.entities["selected_farm_id"] = prev_ent["selected_farm_id"]
                    break

        logger.info(
            f"[Ollama Dynamic BM25] Skill: '{skill_decision.selected_skill}' | Query: '{user_message[:50]}' "
            f"(entities={route.entities}, {route_duration}s)"
        )

        tool_trace: List[dict] = []
        final_response = ""
        verified_citations: List[Dict[str, Any]] = []
        sanitized_final_override: Optional[str] = None
        from app.citations.manager import CentralizedCitationManager

        timing = {
            "routing_ms": int(route_duration * 1000),
            "tool_execution_ms": 0,
            "rag_retrieval_ms": 0,
            "llm_ttft_ms": 0,
            "llm_total_ms": 0,
        }

        # 1. Unified Dynamic BM25 Shortlist & Deterministic + Model-Guided Tool Selection
        t_sel_start = time.perf_counter()
        discovery_cfg = getattr(self.settings, "qwen_tool_search_mode", "pre_routed") == "model_initiated"
        if pre_route is not None and getattr(pre_route, "candidate_tools", None) and not discovery_cfg:
            qwen_tool_decision = await self._qwen_model_guided_tool_selection(
                user_message=user_message,
                chat_service=chat_service,
                stop_event=stop_event,
                _candidate_tools=pre_route.candidate_tools,
            ) or {"action": "clarify", "reason": "selection_failed"}
        else:
            qwen_tool_decision = await self._choose_ollama_tool(
                route, user_message, farm_id, chat_service, stop_event, image_data
            )
        llm_selection_ms = int((time.perf_counter() - t_sel_start) * 1000)
        if stop_event.is_set():
            return

        # If image_data is attached and model did not pick classify_pineapple_disease, ensure vision tool is selected
        if image_data and (
            not qwen_tool_decision
            or qwen_tool_decision.get("action") != "call_tool"
            or not qwen_tool_decision.get("tool_name")
        ):
            qwen_tool_decision = {
                "action": "call_tool",
                "tool_name": "classify_pineapple_disease",
                "arguments": {"farm_id": farm_id},
                "selection_mode": "dynamic_bm25_shortlist",
                "shortlist_metadata": {"mode": "dynamic_bm25_shortlist", "candidates": ["classify_pineapple_disease"]},
                "token_usage": {"prompt_tokens": "UNKNOWN", "completion_tokens": "UNKNOWN", "total_tokens": "UNKNOWN"},
            }

        # 2. Execute Chosen Tool from Dynamic BM25 Shortlist
        if qwen_tool_decision and qwen_tool_decision.get("action") == "call_tool":
            from app.agents.mcp_plugin import strip_identity_overrides
            raw_chosen_tool = qwen_tool_decision.get("tool_name", "")
            chosen_tool = tool_registry.resolve_name(raw_chosen_tool)
            chosen_args = strip_identity_overrides(qwen_tool_decision.get("arguments", {}) or {})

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

                # Inject runtime attachments (image_data, selected_doc_ids)
                if chosen_tool == 'classify_pineapple_disease':
                    for image_key in ('image_id','image_url','image_data'):
                        chosen_args.pop(image_key, None)
                    if image_data:
                        chosen_args['image_data'] = image_data
                if chosen_tool == "knowledge.search" and selected_doc_ids and "doc_ids" not in chosen_args:
                    chosen_args["doc_ids"] = selected_doc_ids

                # Agronomic Safety Interlock check for hardware actuation (device.control)
                if chosen_tool == "device.control":
                    soil_moisture = (route.entities or {}).get("soil_moisture")
                    action_str = str(chosen_args.get("action") or "on").lower()
                    if soil_moisture is not None and action_str == "on":
                        from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
                        interlock_check = IoTSafetyInterlock.evaluate_control_request(
                            device_id=str(chosen_args.get("device_id") or "MD2_PUMP_STATION_01"),
                            device_type="pump",
                            action=action_str,
                            soil_moisture_pct=soil_moisture,
                            is_confirmed=True,
                        )
                        if not interlock_check["allowed"] and interlock_check["status"] == "BLOCKED_INTERLOCK":
                            final_response = (
                                f"⛔ **LỆNH BỊ CHẶN BỞI KHÓA AN TOÀN NÔNG HỌC (HIGH_SOIL_MOISTURE_LOCKOUT)**\n\n"
                                f"- **Lý do:** Độ ẩm đất hiện tại (`{soil_moisture:.1f}%` >= 38.0% ngưỡng khóa an toàn).\n"
                                f"- **Trạng thái phần cứng:** Không có xung điều khiển RPC nào được phát tới máy bơm."
                            )
                            tool_trace.append({
                                "tool": chosen_tool,
                                "args": tool_registry._redact_sensitive(chosen_args),
                                "duration": 0.01,
                                "status": "blocked",
                                "source": "qwen_model_guided",
                                "selection_mode": "dynamic_bm25_shortlist",
                            })
                            yield final_response
                            trace_json = json.dumps(tool_trace, ensure_ascii=False)
                            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"
                            return

                # Check if required DB parameters (farm_id, device_id, document_id, user_id) are missing or zero-UUID
                missing_param_prompt = None if chosen_tool in ("farm.list", "farm.get") else await handlers.check_and_prompt_missing_tool_params(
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

                # Tool arguments must never expand the authenticated farm scope.
                selection_mode = qwen_tool_decision.get("selection_mode", "dynamic_bm25_shortlist")
                shortlist_meta = qwen_tool_decision.get("shortlist_metadata", {})
                token_meta = qwen_tool_decision.get("token_usage", {
                    "prompt_tokens": "UNKNOWN",
                    "completion_tokens": "UNKNOWN",
                    "total_tokens": "UNKNOWN",
                })
                yield f"\n\n⚙️ **Qwen đã chọn công cụ: `{chosen_tool}` (Model-Guided Tool Selection [{selection_mode}])...**\n\n"
                t_tool_start = time.time()
                tool_timeout = 60.0 if chosen_tool in ("knowledge.search", "kb.search") else 30.0
                farm_target_source = None
                if chosen_tool in ("farm.list", "farm.get"):
                    from app.agents.farm_lookup import execute_farm_lookup
                    tool_res, chosen_args, farm_target_source = await execute_farm_lookup(
                        chosen_tool, chosen_args, user_message, tool_registry, tool_timeout,
                    )
                else:
                    tool_res = await tool_registry.execute(chosen_tool, chosen_args, timeout=tool_timeout)
                tool_duration_ms = int((time.time() - t_tool_start) * 1000)
                timing["tool_execution_ms"] = tool_duration_ms

                evidence_text = ""
                if hasattr(tool_res, "content") and isinstance(tool_res.content, list):
                    evidence_text = "\n".join([item.get("text", "") for item in tool_res.content if isinstance(item, dict) and "text" in item])
                else:
                    evidence_text = str(tool_res)

                parsed_res = None
                try:
                    parsed_res = json.loads(evidence_text)
                except Exception:
                    parsed_res = None

                tool_output_payload = tool_registry._redact_sensitive(parsed_res) if parsed_res is not None else evidence_text[:4000]
                tool_trace.append({
                    "tool": chosen_tool,
                    "args": tool_registry._redact_sensitive(chosen_args),
                    "arguments": tool_registry._redact_sensitive(chosen_args),
                    "duration": round(tool_duration_ms / 1000.0, 3),
                    "duration_ms": tool_duration_ms,
                    "status": "success" if not getattr(tool_res, "isError", False) else "error",
                    "source": "qwen_model_guided",
                    "farm_id_source": farm_target_source,
                    "selection_mode": selection_mode,
                    "shortlist_metadata": shortlist_meta,
                    "token_usage": token_meta,
                    "result_preview": json.dumps(tool_registry._redact_sensitive(parsed_res), ensure_ascii=False)[:4000] if parsed_res is not None else evidence_text[:4000],
                    "response": tool_output_payload,
                    "output_data": tool_output_payload,
                    "provenance": getattr(tool_res, 'provenance', None),
                })

                from app.agents.knowledge_fallback import maybe_fallback_to_web, parse_tool_result
                effective_tool, effective_args, effective_result = await maybe_fallback_to_web(
                    chosen_tool, chosen_args, tool_res, tool_trace, stop_event=stop_event,
                )
                if stop_event.is_set():
                    return
                if effective_tool != chosen_tool:
                    timing["tool_execution_ms"] += tool_trace[-1].get("duration_ms", 0)
                    yield "🔎 Tài liệu nội bộ chưa đủ bằng chứng; đang tìm nguồn web bổ sung có URL.\n\n"
                    chosen_tool, chosen_args, tool_res = effective_tool, effective_args, effective_result
                    evidence_text, parsed_res = parse_tool_result(tool_res)
                    tool_def = tool_registry.get_tool(chosen_tool)

                if isinstance(parsed_res, dict) and parsed_res.get("status") == "pending_confirmation":
                    from app.agents.operational_requests import interaction_event
                    final_response = 'Yêu cầu chưa được thực hiện. Vui lòng xác nhận hoặc từ chối trong chat.'
                    yield final_response
<<<<<<< HEAD
                    yield interaction_event(parsed_res.get('interaction') or {'kind':'approval','action_id':parsed_res['action_id'],'title':'Xác nhận thao tác','status':'PENDING'})
                elif chosen_tool == 'classify_pineapple_disease':
                    from app.agents.operational_results import diagnose_with_evidence
                    final_response, verified_citations = await diagnose_with_evidence(tool_res, user_message, tool_registry, tool_trace)
                    sanitized_final_override = final_response
                    yield final_response
                elif chosen_tool in ('pump.get_history','device.control','farm_location_update','irrigation.analyze_need'):
                    from app.agents.operational_results import render_operation
                    final_response = render_operation(chosen_tool, tool_res)
                    sanitized_final_override = final_response
                    yield final_response
                elif chosen_tool in ("farm.list", "farm.get"):
                    from app.agents.farm_lookup import render_farm_result
                    final_response = render_farm_result(chosen_tool, tool_res, chosen_args, farm_target_source)
                    sanitized_final_override = final_response
                    yield final_response
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                elif chosen_tool == "database.query_sensors":
                    # ── SEMANTIC, TEMPORAL & MULTI-STATION GROUNDING PIPELINE FOR SENSOR QUERIES ──
                    is_tool_err = bool(getattr(tool_res, "isError", False)) or (
                        isinstance(parsed_res, dict) and parsed_res.get("isError")
                    )
                    if is_tool_err or parsed_res is None:
                        final_response = (
                            f"❌ **Không thể truy xuất dữ liệu cảm biến (`{chosen_tool}`):**\n\n"
                            f"- **Chi tiết lỗi:** `{evidence_text[:300] or 'Timeout hoặc lỗi kết nối ThingsBoard / Cơ sở dữ liệu'}`\n"
                            f"- Hệ thống từ chối suy đoán hoặc thay thế bằng thông số khác khi công cụ truy vấn gặp sự cố."
                        )
                        yield final_response
                    else:
                        req_metrics = (route.entities or {}).get("requested_metrics") or extract_requested_metrics(
                            user_message, conversation_history=db_history, allow_history_fallback=True
                        )
                        target_station = (
                            (route.entities or {}).get("selected_station_name")
                            or chosen_args.get("station_name")
                            or chosen_args.get("device_id")
                        )
                        projection = project_sensor_results(
                            raw_tool_output=parsed_res,
                            requested_metrics=req_metrics,
                            hours_requested=int(chosen_args.get("hours") or 24),
                            query_timestamp=chosen_args.get("query_timestamp"),
                            target_station=target_station,
                            farm_id=str(chosen_args.get("farm_id") or farm_id or ""),
                        )
                        # Attach projected ground truth & Hallmark structured ledger to tool_trace
                        if tool_trace:
                            tool_trace[-1]["requested_metrics"] = projection.get("requested_metrics")
                            tool_trace[-1]["temporal_status"] = projection.get("overall_temporal_status")
                            tool_trace[-1]["projected_data"] = {
                                "requested_metrics": projection.get("requested_metrics"),
                                "overall_temporal_status": projection.get("overall_temporal_status"),
                                "query_timestamp": projection.get("query_timestamp"),
                                "provenance": projection.get("provenance"),
                                "stations": projection.get("stations"),
                            }
                            tool_trace[-1]["sensor_ledger"] = build_sensor_ledger_payload(projection)

                        needs_llm_analysis = is_analytical_sensor_query(user_message)
                        if not needs_llm_analysis:
                            # Deterministic Response Formatter: zero hallucination, 0 extra LLM inference passes
                            raw_det_resp = format_deterministic_sensor_response(
                                projection, user_query=user_message
                            )
                            ev_cands = CentralizedCitationManager.collect_evidence_from_trace(
                                tool_trace, default_query_timestamp=projection.get("query_timestamp")
                            )
                            c_val = CentralizedCitationManager.validate_and_map_citations(
                                raw_det_resp, ev_cands, is_deterministic_response=True
                            )
                            final_response = c_val.sanitized_response
                            sanitized_final_override = final_response
                            verified_citations = c_val.to_public_citations()
                            yield final_response
                        else:
                            # Multi-tool enrichment: when user asks an analytical / agronomic question on sensor data,
                            # also retrieve verified RAG guidelines (`knowledge.search`) so both IoT & RAG sources ground the answer.
                            if tool_registry.has_tool("knowledge.search") and not stop_event.is_set():
                                try:
                                    rag_args: Dict[str, Any] = {"query": user_message, "limit": 3}
                                    if selected_doc_ids:
                                        rag_args["doc_ids"] = selected_doc_ids
                                    t_rag_start = time.time()
                                    rag_res = await tool_registry.execute("knowledge.search", rag_args)
                                    rag_dur_ms = int((time.time() - t_rag_start) * 1000)
                                    timing["rag_retrieval_ms"] = rag_dur_ms
                                    rag_ev_txt = (
                                        "\n".join([it.get("text", "") for it in rag_res.content if isinstance(it, dict) and "text" in it])
                                        if hasattr(rag_res, "content") and isinstance(rag_res.content, list)
                                        else str(rag_res)
                                    )
                                    try:
                                        rag_parsed = json.loads(rag_ev_txt)
                                    except Exception:
                                        rag_parsed = None
                                    tool_trace.append({
                                        "tool": "knowledge.search",
                                        "args": rag_args,
                                        "arguments": rag_args,
                                        "duration": round(rag_dur_ms / 1000.0, 3),
                                        "duration_ms": rag_dur_ms,
                                        "status": "success" if not getattr(rag_res, "isError", False) else "error",
                                        "source": "multi_tool_iot_rag_enrichment",
                                        "result_preview": rag_ev_txt[:4000],
                                        "response": rag_parsed if rag_parsed is not None else rag_ev_txt[:4000],
                                        "output_data": rag_parsed if rag_parsed is not None else rag_ev_txt[:4000],
<<<<<<< HEAD
                                        "provenance": getattr(rag_res, 'provenance', None),
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                                    })
                                except Exception as rag_enrich_err:
                                    logger.debug(f"Auxiliary RAG retrieval for analytical sensor query skipped: {rag_enrich_err}")

                            ev_cands = CentralizedCitationManager.collect_evidence_from_trace(
                                tool_trace, default_query_timestamp=projection.get("query_timestamp")
                            )
                            yield f"✅ **Đã xác thực dữ liệu từ `{chosen_tool}`, Qwen đang phân tích...**\n\n"
                            sensor_ev_block = format_projected_evidence_for_llm(projection)
                            numbered_ev_block = CentralizedCitationManager.format_evidence_for_llm(ev_cands)
                            compact_evidence = (
                                f"{sensor_ev_block}\n\nBẰNG CHỨNG ĐỐI CHỨNG ĐÁNH SỐ:\n{numbered_ev_block}".strip()
                                if numbered_ev_block
                                else sensor_ev_block
                            )
                            t_llm_start = time.time()
                            first_token = True
                            llm_draft = ""
                            async for chunk in self._qwen_summarize(
                                evidence=compact_evidence,
                                user_message=user_message,
                                chat_service=chat_service,
                                stop_event=stop_event,
                                start_time=start_time,
                                skills_prompt=skills_prompt_text,
                                tools=[tool_def] if tool_def else None,
                                memory_facts="",  # Isolate from unrelated historical sensor facts
                            ):
                                if first_token:
                                    timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                                    first_token = False
                                llm_draft += chunk
                            timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)

                            guard_check = validate_sensor_llm_response(llm_draft, projection)
                            if guard_check.get("passed"):
                                clean_draft = self._clean_response_for_storage(llm_draft)
                                c_val = CentralizedCitationManager.validate_and_map_citations(
                                    clean_draft, ev_cands, is_deterministic_response=False
                                )
                                final_response = c_val.sanitized_response
                                sanitized_final_override = final_response
                                verified_citations = c_val.to_public_citations()
                                yield final_response
                            else:
                                logger.warning(
                                    "[SensorGuardrail] Qwen response failed semantic/temporal validation (%s); "
                                    "falling back to deterministic formatter.",
                                    guard_check.get("reasons"),
                                )
                                if tool_trace:
                                    tool_trace[-1]["guardrail_fallback_reasons"] = guard_check.get("reasons")
                                raw_det_resp = format_deterministic_sensor_response(
                                    projection, user_query=user_message
                                )
                                c_val = CentralizedCitationManager.validate_and_map_citations(
                                    raw_det_resp, ev_cands, is_deterministic_response=True
                                )
                                final_response = c_val.sanitized_response
                                sanitized_final_override = final_response
                                verified_citations = c_val.to_public_citations()
                                yield final_response
                else:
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
                    is_empty_or_blocked_web = (
                        chosen_tool in ("web.search", "web_search.search")
                        and (
                            getattr(tool_res, "isError", False)
                            or (
                                isinstance(parsed_res, dict)
                                and (parsed_res.get("status") != "success" or not parsed_res.get("results"))
                            )
                        )
                    )

                    if is_empty_rag:
                        final_response = (
                            "Dữ liệu hiện có chưa đề cập đến vấn đề này: Không tìm thấy đoạn tài liệu nào đạt ngưỡng tin cậy "
                            "trong Cơ sở tri thức đã thẩm định cho câu hỏi trên. Hệ thống không tự suy diễn ngoài tài liệu gốc."
                        )
                        sanitized_final_override = final_response
                        verified_citations = []
                        yield final_response
                    elif is_empty_or_blocked_web:
                        msg_web = (
                            parsed_res.get("message")
                            if isinstance(parsed_res, dict) and parsed_res.get("message")
                            else "Không tìm thấy kết quả phù hợp trên Internet cho truy vấn này."
                        )
                        final_response = str(msg_web)
                        sanitized_final_override = final_response
                        verified_citations = []
                        yield final_response
                    else:
<<<<<<< HEAD
                        # Multi-tool RAG enrichment if `irrigation.analyze_need` was called on a mixed query
                        # that also asks about general watering intervals, duration standards, or seasonal schedules
                        if (
                            chosen_tool == "irrigation.analyze_need"
                            and tool_registry.has_tool("knowledge.search")
                            and not stop_event.is_set()
                            and re.search(
                                r'bao\s*nhiêu\s*(?:ngày|lâu|phút|giờ|lần)|bao\s*lâu|một\s*lần|mấy\s*ngày'
                                r'|chu\s*kỳ|tần\s*suất|mùa\s*khô|nắng\s*hạn|how\s+often|how\s+long|interval',
                                user_message,
                                re.I,
                            )
                        ):
                            try:
                                rag_args_irr: Dict[str, Any] = {"query": user_message, "limit": 3}
                                if selected_doc_ids:
                                    rag_args_irr["doc_ids"] = selected_doc_ids
                                t_rag_irr = time.time()
                                rag_res_irr = await tool_registry.execute("knowledge.search", rag_args_irr, timeout=60.0)
                                rag_dur_irr = int((time.time() - t_rag_irr) * 1000)
                                timing["rag_retrieval_ms"] = rag_dur_irr
                                rag_txt_irr = (
                                    "\n".join([it.get("text", "") for it in rag_res_irr.content if isinstance(it, dict) and "text" in it])
                                    if hasattr(rag_res_irr, "content") and isinstance(rag_res_irr.content, list)
                                    else str(rag_res_irr)
                                )
                                try:
                                    rag_parsed_irr = json.loads(rag_txt_irr)
                                except Exception:
                                    rag_parsed_irr = None
                                tool_trace.append({
                                    "tool": "knowledge.search",
                                    "args": rag_args_irr,
                                    "arguments": rag_args_irr,
                                    "duration": round(rag_dur_irr / 1000.0, 3),
                                    "duration_ms": rag_dur_irr,
                                    "status": "success" if not getattr(rag_res_irr, "isError", False) else "error",
                                    "source": "multi_tool_fao56_rag_enrichment",
                                    "result_preview": rag_txt_irr[:4000],
                                    "response": rag_parsed_irr if rag_parsed_irr is not None else rag_txt_irr[:4000],
                                    "output_data": rag_parsed_irr if rag_parsed_irr is not None else rag_txt_irr[:4000],
                                })
                            except Exception as irr_rag_err:
                                logger.debug(f"Auxiliary RAG retrieval for irrigation query skipped: {irr_rag_err}")

                        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
                        yield f"✅ **Đã có dữ liệu từ `{chosen_tool}`, Qwen đang phân tích...**\n\n"
                        formatted_primary = self._format_tool_evidence_for_qwen(chosen_tool, evidence_text, parsed_res)
                        if ev_cands and chosen_tool == "irrigation.analyze_need":
                            numbered_rag = CentralizedCitationManager.format_evidence_for_llm(ev_cands)
                            compact_evidence = f"{formatted_primary}\n\nTÀI LIỆU KỸ THUẬT ĐỐI CHỨNG:\n{numbered_rag}"
                        elif ev_cands:
                            compact_evidence = CentralizedCitationManager.format_evidence_for_llm(ev_cands)
                        else:
                            compact_evidence = formatted_primary
                        t_llm_start = time.time()
                        first_token = True
                        async for chunk in self._qwen_summarize(
                            evidence=compact_evidence,
                            user_message=user_message,
                            chat_service=chat_service,
                            stop_event=stop_event,
                            start_time=start_time,
                            skills_prompt=skills_prompt_text,
                            tools=[tool_def] if tool_def else None,
                            memory_facts=memory_context,
                        ):
                            if first_token:
                                timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                                first_token = False
                            final_response += chunk
                            yield chunk
                        timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)
=======
                        ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
                        yield f"✅ **Đã có dữ liệu từ `{chosen_tool}`, Qwen đang phân tích...**\n\n"
                        compact_evidence = (
                            CentralizedCitationManager.format_evidence_for_llm(ev_cands)
                            if ev_cands
                            else self._format_tool_evidence_for_qwen(chosen_tool, evidence_text, parsed_res)
                        )
                        t_llm_start = time.time()
                        first_token = True
                        async for chunk in self._qwen_summarize(
                            evidence=compact_evidence,
                            user_message=user_message,
                            chat_service=chat_service,
                            stop_event=stop_event,
                            start_time=start_time,
                            skills_prompt=skills_prompt_text,
                            tools=[tool_def] if tool_def else None,
                            memory_facts=memory_context,
                        ):
                            if first_token:
                                timing["llm_ttft_ms"] = int((time.time() - t_llm_start) * 1000)
                                first_token = False
                            final_response += chunk
                            yield chunk
                        timing["llm_total_ms"] = int((time.time() - t_llm_start) * 1000)

                        # Append QR image if qr.generate returned base64_image
                        if isinstance(parsed_res, dict) and parsed_res.get("base64_image"):
                            qr_md = f"\n\n![QR Code]({parsed_res['base64_image']})"
                            final_response += qr_md
                            yield qr_md
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

                        cleaned_streamed = self._clean_response_for_storage(final_response)
                        c_val = CentralizedCitationManager.validate_and_map_citations(
                            cleaned_streamed, ev_cands, is_deterministic_response=False
                        )
                        sanitized_final_override = c_val.sanitized_response
                        verified_citations = c_val.to_public_citations()

                # Emit sanitized content & verified citations (strictly separated from debug tool_trace)
                if sanitized_final_override is not None:
                    yield f"\n\n[AGENT_SANITIZED_CONTENT]{json.dumps(sanitized_final_override, ensure_ascii=False)}[/AGENT_SANITIZED_CONTENT]\n"
                yield f"\n\n[AGENT_CITATIONS]{json.dumps(verified_citations, ensure_ascii=False)}[/AGENT_CITATIONS]\n"
                if tool_trace:
                    trace_json = json.dumps(tool_trace, ensure_ascii=False)
                    yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

                    # Save assistant response
                try:
                    async with get_session_context() as db_session:
                        repo = ChatHistoryRepository(db_session)
                        clean_response = sanitized_final_override or self._clean_response_for_storage(final_response)
                        total_duration = round(time.time() - start_time, 2)
                        real_total_tokens = token_meta.get("total_tokens")
                        adv_cands = shortlist_meta.get("candidates") or (
                            getattr(pre_route, "candidate_tool_names", []) if pre_route else []
                        )
                        llm_turn_count = 1 + (1 if timing.get("llm_total_ms", 0) > 0 else 0)
                        conf_state = (
                            "REQUESTED_PENDING_CONFIRMATION"
                            if isinstance(parsed_res, dict) and parsed_res.get("status") == "pending_confirmation"
                            else "NONE"
                        )
                        stage_lat = {
                            "routing_ms": routing_ms or timing.get("routing_ms", 0),
                            "tool_execution_ms": timing.get("tool_execution_ms", 0),
                            "workflow_ms": 0,
                            "llm_selection_ms": llm_selection_ms,
                            "llm_synthesis_ms": timing.get("llm_total_ms", 0),
                            "total_ms": int((time.time() - start_time) * 1000),
                        }
                        obs_payload = {
                            "total_duration_seconds": total_duration,
                            "selected_skill": skill_decision.selected_skill,
                            "route_mode": getattr(getattr(pre_route, "mode", None), "value", "llm_required"),
                            "reason_code": getattr(pre_route, "reason_code", "QWEN_MODEL_GUIDED"),
                            "advertised_candidates": list(adv_cands),
                            "llm_calls": llm_turn_count,
                            "workflow_step_count": 0,
                            "confirmation_state": conf_state,
                            "stage_latencies_ms": stage_lat,
                            "routing_strategy": "DYNAMIC_BM25_SHORTLIST",
                            "tool_selection_source": "qwen_model_guided",
                            "tool_selection_mode": selection_mode,
                            "shortlist_metadata": shortlist_meta,
                            "token_usage": token_meta,
                            "provider": "ollama",
                            "tool_count": len(tool_trace),
                            "citations": verified_citations,
                            "execution_context": exec_ctx_summary,
                        }
                        self._log_observability(
                            request_id=session_id,
                            model=self._get_active_model_name(),
                            agent_phase=AgentState.COMPLETED.value,
                            **obs_payload,
                        )
                        await repo.add_message(
                            session_id=session_id,
                            user_id=user_id,
                            role="assistant",
                            content=clean_response or "Phản hồi đã xử lý thành công.",
                            trace_data=tool_trace if tool_trace else None,
<<<<<<< HEAD
                            metrics=obs_payload,
=======
                            metrics={
                                "total_duration_seconds": total_duration,
                                "selected_skill": skill_decision.selected_skill,
                                "routing_strategy": "DYNAMIC_BM25_SHORTLIST",
                                "tool_selection_source": "qwen_model_guided",
                                "tool_selection_mode": selection_mode,
                                "shortlist_metadata": shortlist_meta,
                                "token_usage": token_meta,
                                "provider": "ollama",
                                "tool_count": len(tool_trace),
                                "citations": verified_citations,
                            },
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                            token_count=real_total_tokens if isinstance(real_total_tokens, int) else None,
                        )
                        await db_session.commit()
                    # Stage 2: Trigger Episodic Self-Critique Reflection
                    try:
                        from app.memory.reflection_engine import EpisodicReflectionEngine
                        await EpisodicReflectionEngine.reflect_and_store(
                            user_message=user_message,
                            skill_name=skill_decision.selected_skill,
                            tool_trace=tool_trace,
                            final_response=final_response,
                            user_id=user_id,
                            farm_id=farm_id,
                            session_id=session_id,
                            intent=route.intent.value,
                        )
                    except Exception as ref_err:
                        logger.debug(f"Episodic reflection skipped: {ref_err}")
                except Exception as save_err:
                    logger.debug(f"Save message skipped: {save_err}")
                return

        # 3. Direct General Chat Fallback (when Qwen returns {"action": "direct_answer"})
        t_llm_start = time.time()
        first_token = True
        non_tool_response = self._qwen_non_tool_response(qwen_tool_decision)
        if non_tool_response:
            final_response = non_tool_response
            yield final_response
        else:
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

        # Invariant: Ensure final_response is never completely blank
        if not final_response.strip():
            final_response = "Đã hoàn thành xử lý nhưng hệ thống không nhận được nội dung phản hồi. Vui lòng thử lại."
            yield final_response
            
        # Log timing info instead of appending to trace to prevent breaking frontend parser
        if timing["llm_total_ms"] > 0 or timing["tool_execution_ms"] > 0 or timing["rag_retrieval_ms"] > 0:
            logger.info(f"Session {session_id} Profiling: {timing}")

        # 3. Validate direct-chat response (guarantees zero hallucinated citations on conversational turns)
        raw_chat_clean = self._clean_response_for_storage(final_response)
        chat_c_val = CentralizedCitationManager.validate_and_map_citations(raw_chat_clean, [])
        clean_chat_final = chat_c_val.sanitized_response or raw_chat_clean

        if clean_chat_final != raw_chat_clean:
            yield f"\n\n[AGENT_SANITIZED_CONTENT]{json.dumps(clean_chat_final, ensure_ascii=False)}[/AGENT_SANITIZED_CONTENT]\n"
        yield "\n\n[AGENT_CITATIONS][][/AGENT_CITATIONS]\n"
        if tool_trace:
            trace_json = json.dumps(tool_trace, ensure_ascii=False)
            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

        # 4. Save assistant response
        try:
            async with get_session_context() as db_session:
                repo = ChatHistoryRepository(db_session)
                clean_response = clean_chat_final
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
                        "citations": [],
<<<<<<< HEAD
                        "execution_context": exec_ctx_summary,
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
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
                
                # Only run background LLM memory extraction & reflection on substantive answers
                if not non_tool_response:
                    await self._schedule_memory_extraction(
                        user_id=user_id, farm_id=farm_id, session_id=session_id,
                        user_message=user_message, assistant_response=clean_response,
                    )
                    try:
                        from app.memory.reflection_engine import EpisodicReflectionEngine
                        await EpisodicReflectionEngine.reflect_and_store(
                            user_message=user_message,
                            skill_name=skill_decision.selected_skill,
                            tool_trace=tool_trace,
                            final_response=clean_response,
                            user_id=user_id,
                            farm_id=farm_id,
                            session_id=session_id,
                            intent=route.intent.value,
                        )
                    except Exception as ref_err:
                        logger.debug(f"Episodic reflection skipped: {ref_err}")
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

    @staticmethod
    def _format_tool_evidence_for_qwen(
        tool_name: str,
        raw_evidence: str,
        parsed_res: Any,
        requested_metrics: Optional[List[str]] = None,
    ) -> str:
        """
        Compacts verbose JSON tool results (such as 100 telemetry rows from `database.query_sensors`)
        into a concise, station-attributed, temporally grounded Vietnamese summary containing only
        the requested metrics so Qwen2.5-1.5B on CPU never hallucinates or substitutes metrics.
        """
        if tool_name == "database.query_sensors" and isinstance(parsed_res, (list, dict)) and parsed_res:
            from app.sensors.sensor_registry import (
                format_projected_evidence_for_llm,
                project_sensor_results,
            )
            projection = project_sensor_results(
                raw_tool_output=parsed_res,
                requested_metrics=requested_metrics,
                hours_requested=24,
            )
            return format_projected_evidence_for_llm(projection)
<<<<<<< HEAD

        if tool_name == "irrigation.analyze_need" and isinstance(parsed_res, dict) and parsed_res:
            rec = parsed_res.get("recommendation") or {}
            iq = rec.get("irrigation_quantity") or {}
            dur_min = iq.get("duration_minutes")
            vol_m3 = iq.get("volume_m3")
            dur_line = (
                f"{dur_min} phút (Thể tích: {vol_m3} m³)"
                if dur_min is not None
                else (
                    "CHƯA XÁC ĐỊNH — Chưa cấu hình diện tích lô (irrigated_area_m2) và lưu lượng máy bơm (flow_rate_m3_h). "
                    "TUYỆT ĐỐI KHÔNG tự ước tính hay bịa ra số phút/giờ tưới."
                )
            )
            lines = [
                f"KẾT QUẢ MÔ HÌNH CÂN BẰNG NƯỚC FAO-56 NGÀY {parsed_res.get('target_date', 'hiện tại')} "
                f"(Nông trại: {parsed_res.get('farm_name', 'N/A')} | Lô: {parsed_res.get('plot_id', 'MD2_ZONE_01')}):",
                f"- Trạng thái: {rec.get('decision_status', 'N/A')} (Mức khẩn cấp: {rec.get('urgency', 'N/A')})",
                f"- Nhận định: {rec.get('rationale_vi', '')}",
                f"- Độ hụt ẩm vùng rễ (Dr): {rec.get('root_zone_depletion_mm')} mm | "
                f"Ngưỡng dễ hút (RAW): {rec.get('readily_available_water_mm')} mm | "
                f"Tổng nước hữu hiệu (TAW): {rec.get('total_available_water_mm')} mm | "
                f"Hệ số stress nước (Ks): {rec.get('water_stress_coefficient_ks')}",
                f"- Độ sâu nước cần bù hôm nay: {iq.get('net_depth_mm')} mm (Tổng gộp hiệu suất {iq.get('application_efficiency')}: {iq.get('gross_depth_mm')} mm)",
                f"- Dự báo mưa: {rec.get('forecast_rain_mm')} mm | Ghi chú cảm biến: {rec.get('sensor_notes', 'N/A')}",
                f"- Thời gian tưới tính toán: {dur_line}",
                "- GIỚI HẠN DỮ LIỆU BẮT BUỘC: Mô hình FAO-56 này chỉ tính trạng thái ẩm trong ngày hiện tại, "
                "KHÔNG chứa quy định chu kỳ bao nhiêu ngày tưới 1 lần. Nếu không có tài liệu RAG đi kèm nêu rõ số ngày/số phút, "
                "phải nói rõ dữ liệu hiện có chưa xác định, TUYỆT ĐỐI KHÔNG tự bịa con số.",
            ]
            return "\n".join(lines)
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

        if len(raw_evidence) > 1600:
            return raw_evidence[:1600]
        return raw_evidence

    # ------------------------------------------------------------------
    # Deterministic Intent -> Tool Resolution + Dynamic BM25 Shortlist
    # ------------------------------------------------------------------
    def _resolve_deterministic_tool_decision(
        self,
        route: Any,
        user_message: str,
        farm_id: str,
    ) -> Optional[dict]:
        """
        Deterministically resolves the primary MCP tool and arguments from `IntentRouter`'s
        `RouteResult` while attaching `ToolShortlistBuilder` BM25 shortlist metadata.
        Eliminates 8-second CPU LLM tool-selection timeouts on well-defined intents.
        """
        from app.agents.intent_router import Intent
        from app.mcp.search import tool_shortlist_builder, ToolSearchMode
        from app.mcp.core.context import current_tool_context

        ent = route.entities or {}
        effective_farm_id = ent.get("selected_farm_id") or farm_id
        args: Dict[str, Any] = {}
        if effective_farm_id and effective_farm_id != "00000000-0000-0000-0000-000000000000":
            args["farm_id"] = effective_farm_id

        tool_name: Optional[str] = None
        intent = route.intent

        if intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY):
            tool_name = "database.query_sensors"
            args["hours"] = int(ent.get("hours") or (24 if intent == Intent.TELEMETRY_HISTORY else 24))
            if ent.get("selected_device_id"):
                args["device_id"] = ent["selected_device_id"]
        elif intent == Intent.CURRENT_WEATHER:
            tool_name = "weather.get_current"
        elif intent == Intent.WEATHER_FORECAST:
            tool_name = "weather.get_forecast"
        elif intent in (Intent.DEVICE_LIST, Intent.DEVICE_STATE):
            tool_name = "database.get_devices"
        elif intent == Intent.DEVICE_CONTROL:
            tool_name = "device.control"
            ql = user_message.lower()
            action = "off" if any(w in ql for w in ("tắt", "đóng", "dừng", "ngắt", "stop", "off")) else "on"
            args["action"] = action
            args["device_id"] = ent.get("selected_device_id") or ent.get("device_identifier") or "PUMP_01"
        elif intent in (Intent.ALARM_RECENT, Intent.ALARM_HISTORY):
            tool_name = "database.get_alarms"
        elif intent == Intent.IRRIGATION_ANALYSIS:
            tool_name = "irrigation.calculate_balance"
            for k in ("kc", "zr", "et0", "fc", "pwp", "theta", "rain", "soil_moisture_pct", "forecast_rain_mm", "plot_id"):
                if k in ent:
                    args[k] = ent[k]
        elif intent == Intent.ENV_FORECAST:
            tool_name = "weather.get_forecast"
            args["granularity"] = "hourly"
            args["hours_ahead"] = 24
        elif intent == Intent.YIELD_FORECAST:
            tool_name = "forecast.predict_yield"
        elif intent == Intent.GENERATE_REPORT:
            tool_name = "report.generate"
        elif intent == Intent.IMAGE_ANALYSIS:
            tool_name = "classify_pineapple_disease"
        elif intent == Intent.KNOWLEDGE_SEARCH:
            tool_name = "knowledge.search"
            args = {"query": user_message}
        elif intent == Intent.WEB_SEARCH:
            tool_name = "web.search"
            args = {"query": user_message}
        elif intent in (Intent.VIEW_VIETGAP_C1, Intent.VIEW_VIETGAP_C2, Intent.VIEW_VIETGAP_C3, Intent.VIEW_VIETGAP_C4):
            tool_name = "vietgap.query_records"
            if ent.get("form_type"):
                args["form_type"] = ent["form_type"]
        elif intent == Intent.CHECK_VIETGAP_COMPLETENESS:
            tool_name = "vietgap.check_completeness" if tool_registry.has_tool("vietgap.check_completeness") else "vietgap.query_records"
        elif intent == Intent.EXPORT_VIETGAP_FORM:
            tool_name = "vietgap.export_report"
        elif intent == Intent.CREATE_VIETGAP_RECORD:
            tool_name = "vietgap.log_activity"

        if not tool_name:
            return None

        resolved_canonical = tool_registry.resolve_name(tool_name)
        if not tool_registry.has_tool(resolved_canonical):
            return None

        active_ctx = current_tool_context.get()
        try:
            ranked_tools, search_meta = tool_shortlist_builder.get_shortlist(
                query=user_message,
                context=active_ctx,
                mode=ToolSearchMode.PRE_ROUTED,
                top_k=5,
            )
            candidates = [t.name for t in ranked_tools]
            if resolved_canonical not in candidates:
                candidates.insert(0, resolved_canonical)
        except Exception:
            candidates = [resolved_canonical]
            search_meta = {}

        return {
            "action": "call_tool",
            "tool_name": resolved_canonical,
            "arguments": args,
            "reason_code": f"DETERMINISTIC_INTENT_{intent.value}",
            "selection_mode": "dynamic_bm25_shortlist",
            "shortlist_metadata": {
                "mode": "dynamic_bm25_shortlist",
                "candidates": candidates,
                "candidates_count": len(candidates),
                "search_meta": search_meta,
            },
            "token_usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "source": "DETERMINISTIC_BM25_ROUTER",
            },
        }

    # ------------------------------------------------------------------
    # Qwen Model-Guided Tool Selection (Hybrid Agentic Orchestration)
    # ------------------------------------------------------------------
    @staticmethod
    def _qwen_non_tool_response(decision):
        if not decision:
            return None
        if decision.get("action") == "out_of_domain":
            return (
                "Mình là trợ lý chuyên về nông nghiệp và vận hành nông trại, "
                "nên chưa hỗ trợ câu hỏi này. Bạn có thể hỏi về cây trồng, đất, "
                "tưới tiêu hoặc hệ thống IoT trong nông nghiệp."
            )
        if decision.get("action") == "clarify":
            if decision.get("reason") == "selection_failed":
                return "Mình chưa xử lý được yêu cầu tra cứu lúc này. Bạn vui lòng thử lại."
            return "Bạn muốn tìm hiểu hoặc kiểm tra vấn đề gì trong nông nghiệp? Hãy nêu rõ nội dung cần hỗ trợ."
        return None

    async def _choose_ollama_tool(
        self, route, user_message, farm_id, chat_service, stop_event, image_data=None,
    ) -> dict:
        """Keep known routes fast; ask Qwen about unmatched queries, including short ones."""
        from app.agents.intent_router import Intent, is_conversational_greeting, is_explicit_out_of_domain_query

        if stop_event.is_set():
            return {"action": "clarify"}
        if route.intent == Intent.GENERAL_CHAT and not image_data and is_explicit_out_of_domain_query(user_message):
            return {"action": "out_of_domain"}
        if (route.intent == Intent.GENERAL_CHAT
                and is_conversational_greeting(user_message) and not image_data):
            return {"action": "direct_answer"}
        deterministic = self._resolve_deterministic_tool_decision(route, user_message, farm_id)
        if deterministic and route.confidence == "high":
            return deterministic
        try:
            effective_query = (
                f"{user_message} (Đính kèm hình ảnh cây dứa cần chẩn đoán bệnh classify_pineapple_disease)"
                if image_data else user_message
            )
            decision = await self._qwen_model_guided_tool_selection(
                user_message=effective_query, chat_service=chat_service, stop_event=stop_event,
            )
        except Exception as exc:
            logger.debug("[Qwen] Model-guided tool selection failed: %s", exc)
            decision = None
        if deterministic and (not decision or decision.get("action") != "call_tool"):
            return deterministic
        return decision or {"action": "clarify", "reason": "selection_failed"}

    @staticmethod
    def _build_qwen_selection_context(user_message, tools, system_prompt, context_window, compact=False):
        """Bound text by UTF-8 bytes; omit whole schemas rather than truncating JSON."""
        user_text = f"Câu hỏi: {user_message}\nJSON:"
        budget = context_window - 256 - 256  # generation + message framing/safety
        prefix = system_prompt + "\nDANH SÁCH TOOL:\n"
        if len((prefix + user_text).encode("utf-8")) > budget:
            return None
        entries, visible_tools = [], []

        def compact_schema(value):
            if isinstance(value, dict):
                return {key: compact_schema(item) for key, item in value.items()
                        if key not in {"description", "title", "examples"}}
            if isinstance(value, list):
                return [compact_schema(item) for item in value]
            return value

        for tool in tools:
            schema = tool.inputSchema.model_dump()
            entry = json.dumps({
                "name": tool.name,
                "description": (tool.description or "")[:120 if compact else 220],
                "input_schema": compact_schema(schema) if compact else schema,
            }, ensure_ascii=False, separators=(",", ":"))
            proposed = "\n".join(entries + [entry])
            if len((prefix + proposed + user_text).encode("utf-8")) <= budget:
                entries.append(entry)
                visible_tools.append(tool)
        if not visible_tools:
            return None
        history = ChatHistory(system_message=prefix + "\n".join(entries))
        history.add_user_message(user_text)
        return history, visible_tools, {
            "context_window": context_window,
            "prompt_utf8_bytes": len((prefix + "\n".join(entries) + user_text).encode("utf-8")),
            "reserved_tokens": 512,
            "omitted_tools": len(tools) - len(visible_tools),
        }

    async def _qwen_model_guided_tool_selection(
        self,
        user_message: str,
        chat_service: ChatCompletionClientBase,
        stop_event: asyncio.Event,
        *,
        _candidate_tools: Optional[list] = None,
        _discovery_complete: bool = False,
    ) -> Optional[dict]:
        """
        Prompt Qwen2.5-1.5B with a lightweight, structured JSON decision prompt to select
        an appropriate tool and parameters autonomously using Dynamic BM25 + Synonym + RBAC
        Top-K shortlisting over all registered tools via `ToolShortlistBuilder`.
        """
        import os
        from app.agents.prompts import QWEN_TOOL_SELECTION_PROMPT, QWEN_TOOL_DISCOVERY_PROMPT
        from app.mcp.search import tool_shortlist_builder, ToolSearchMode
        from app.mcp.core.context import current_tool_context
        from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaChatPromptExecutionSettings
        from typing import Literal

        class StructuredOllamaSettings(OllamaChatPromptExecutionSettings):
            # Older SK releases restrict format to "json", although Ollama accepts
            # a JSON schema. Keep chat-settings identity so SK does not reconvert it.
            format: Literal["json"] | dict[str, Any] | None = None

        settings = getattr(self, "settings", None)
        discovery_mode = getattr(settings, "qwen_tool_search_mode", "pre_routed") == "model_initiated"
        selection_mode = "model_initiated_tool_search" if discovery_mode else "backend_hybrid_shortlist"
        active_ctx = current_tool_context.get()
        top_k = max(1, min(int(os.getenv("QWEN_SHORTLIST_TOP_K", "3")), 3))
        if stop_event.is_set():
            return None
        if _candidate_tools is not None:
            ranked_tools = [t for t in _candidate_tools if t.name != "system.search_tools"]
            search_meta = {"source": "system.search_tools"}
        elif discovery_mode:
            meta_tool = tool_registry.get_tool("system.search_tools")
            if not meta_tool or meta_tool.name != "system.search_tools":
                return None
            ranked_tools = [meta_tool]
            search_meta = {"stage": "discovery"}
        else:
            ranked_tools, search_meta = await tool_shortlist_builder.get_hybrid_shortlist(
                query=user_message, context=active_ctx,
                top_k=top_k,
            )
        # Lexical matching may miss unfamiliar phrasing; retain authorized RAG as an option.
        ranked_tools = list(ranked_tools)
        knowledge_tool = tool_registry.get_tool("knowledge.search")
        if (not discovery_mode and _candidate_tools is None
                and knowledge_tool and not any(t.name == knowledge_tool.name for t in ranked_tools)
                and tool_shortlist_builder.search_service._check_permission(knowledge_tool, active_ctx)):
            ranked_tools = ranked_tools[:max(0, top_k - 1)] + [knowledge_tool]
        ranked_tools = [t for t in ranked_tools
                        if tool_shortlist_builder.search_service._check_permission(t, active_ctx)
                        and (discovery_mode or t.name != "system.search_tools")]
        context_window = min(
            int(getattr(settings, "ollama_num_ctx", 8192)),
            int(getattr(settings, "qwen_tool_selection_num_ctx", 4096)),
        )
        prompt = QWEN_TOOL_DISCOVERY_PROMPT if discovery_mode and not _discovery_complete else QWEN_TOOL_SELECTION_PROMPT
        bounded = self._build_qwen_selection_context(
            user_message, ranked_tools, prompt, context_window, compact=not discovery_mode,
        )
        if bounded is None:
            return None
        history, ranked_tools, budget_meta = bounded
        allowed_names = {t.name for t in ranked_tools}
        shortlist_meta: Dict[str, Any] = {
            "mode": selection_mode,
            "candidates": [t.name for t in ranked_tools],
            "candidates_count": len(ranked_tools),
            "search_meta": search_meta,
            "context_budget": budget_meta,
        }

        output_format = "json" if discovery_mode else {
            "oneOf": [
                {"type": "object", "properties": {
                    "action": {"const": "call_tool"},
                    "tool_name": {"type": "string", "enum": sorted(allowed_names)},
                    "arguments": {"type": "object"},
                }, "required": ["action", "tool_name", "arguments"], "additionalProperties": False},
                {"type": "object", "properties": {
                    "action": {"enum": ["direct_answer", "clarify", "out_of_domain"]},
                }, "required": ["action"], "additionalProperties": False},
            ],
        }
        max_sel_tokens = int(getattr(settings, "llm_tool_selection_max_tokens", 128) or 128)
        exec_settings = StructuredOllamaSettings(
            format=output_format,
            options={
                "temperature": 0.0,
                "top_p": 0.9,
                "num_ctx": context_window,
                "num_predict": max_sel_tokens if not discovery_mode else max(256, max_sel_tokens),
            },
        )
        selection_timeout = float(getattr(settings, "qwen_tool_selection_timeout", 45.0) or 45.0)
        try:
            async with asyncio.timeout(selection_timeout):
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
            if isinstance(parsed, dict) and parsed.get("action") in {"call_tool", "direct_answer", "clarify", "out_of_domain"}:
                if parsed["action"] == "call_tool":
                    raw_name = parsed.get("tool_name")
                    args = parsed.get("arguments", {})
                    if not isinstance(raw_name, str) or not isinstance(args, dict):
                        return None
                    from app.agents.mcp_plugin import strip_identity_overrides
                    canonical_name = tool_registry.resolve_name(raw_name)
                    if canonical_name not in allowed_names:
                        logger.warning("[Qwen] Rejected tool outside shortlist: %s", raw_name)
                        return None
                    args = strip_identity_overrides(args)
                    parsed["tool_name"] = canonical_name
                    parsed["arguments"] = args
                    if canonical_name == "system.search_tools":
                        if _discovery_complete or not discovery_mode:
                            return None
                        discovery_query = args.get("query") or user_message
                        if not isinstance(discovery_query, str) or not discovery_query.strip():
                            return None
                        # Only one bounded discovery call; never forward arbitrary model arguments.
                        result = await tool_registry.execute("system.search_tools", {
                            "query": discovery_query, "top_k": top_k,
                        }, timeout=30.0)
                        if result.isError or stop_event.is_set():
                            return None
                        text = "\n".join(item.get("text", "") for item in result.content if isinstance(item, dict))
                        data = json.loads(text)
                        if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
                            return None
                        candidates = []
                        for item in data["tools"][:top_k]:
                            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                                continue
                            tool = tool_registry.get_tool(tool_registry.resolve_name(item["name"]))
                            if (tool and tool.name != "system.search_tools"
                                    and tool_shortlist_builder.search_service._check_permission(tool, active_ctx)
                                    and tool not in candidates):
                                candidates.append(tool)
                        if not candidates:
                            return None
                        decision = await self._qwen_model_guided_tool_selection(
                            user_message, chat_service, stop_event,
                            _candidate_tools=candidates, _discovery_complete=True,
                        )
                        if decision:
                            decision["shortlist_metadata"]["discovery"] = {
                                "tool": "system.search_tools", "query": discovery_query,
                                "candidates": [t.name for t in candidates],
                                "token_usage": token_usage,
                            }
                        return decision
                    if canonical_name == "knowledge.search" and not args.get("query"):
                        args["query"] = user_message
                parsed["selection_mode"] = selection_mode
                parsed["shortlist_metadata"] = shortlist_meta
                parsed["token_usage"] = token_usage
                parsed["raw_model_output"] = raw_text
                return parsed
        except TimeoutError:
            logger.warning(
                "[Qwen] Tool selection timed out after %.1fs (mode=%s, candidates=%s)",
                selection_timeout, selection_mode, shortlist_meta["candidates"],
            )
            if (
                not discovery_mode
                and ranked_tools
                and ranked_tools[0].name == "knowledge.search"
                and "knowledge.search" in allowed_names
            ):
                sem_score = float((search_meta.get("semantic_scores") or {}).get("knowledge.search", 0.0) or 0.0)
                top_score = float((search_meta.get("top_scores") or {}).get("knowledge.search", 0.0) or 0.0)
                if sem_score >= 0.35 or top_score >= 0.015:
                    logger.info(
                        "[Qwen] Falling back to top-ranked authorized hybrid candidate 'knowledge.search' "
                        "(sem_score=%.4f, top_score=%.6f) after CPU tool-selection timeout.",
                        sem_score, top_score,
                    )
                    return {
                        "action": "call_tool",
                        "tool_name": "knowledge.search",
                        "arguments": {"query": user_message},
                        "selection_mode": "hybrid_shortlist_timeout_fallback",
                        "shortlist_metadata": shortlist_meta,
                        "token_usage": {
                            "prompt_tokens": "UNKNOWN",
                            "completion_tokens": "UNKNOWN",
                            "total_tokens": "UNKNOWN",
                            "source": "HYBRID_SHORTLIST_TIMEOUT_FALLBACK",
                        },
                    }
        except Exception as e:
            logger.warning("[Qwen] Tool selection failed (%s): %s", type(e).__name__, e)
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
        skills_prompt: str = "",
        tools: Optional[Any] = None,
        memory_facts: str = "",
    ) -> AsyncGenerator[str, None]:
        """Use Qwen to summarize RAG evidence. Enforces Stage 1 Hard Token-Budget Optimization."""
        from app.agents.prompts import build_slim_knowledge_prompt, QWEN_KNOWLEDGE_PROMPT
        from app.memory.token_budget import TokenBudgetManager

        ctx_max = int(getattr(self.settings, "ollama_num_ctx", 4096) or 4096)
        base_sys_template = QWEN_KNOWLEDGE_PROMPT.format(evidence="")
        pruned_mem = TokenBudgetManager.prune_working_memory(
            context_window_max=ctx_max,
            system_prompt=base_sys_template,
            skills_prompt=skills_prompt,
            tools=tools,
            memory_facts=memory_facts,
            user_query=user_message,
            raw_evidence=evidence,
            chat_history=[],
            safety_buffer=512,
            model_name=self._get_active_model_name(),
        )

        system_prompt = build_slim_knowledge_prompt(pruned_mem.pruned_evidence or evidence)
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
        """Use Qwen for general conversation with Stage 1 Hard Token-Budget Optimization."""
        from app.agents.prompts import QWEN_CHAT_PROMPT
        from app.memory.token_budget import TokenBudgetManager

        base_sys = QWEN_CHAT_PROMPT.format(memory_context="")
        prompt = QWEN_CHAT_PROMPT.format(memory_context=memory_context)
        history = ChatHistory(system_message=prompt)

        # Get session context (summarized)
        summary_text = ""
        recent = db_history or []
        if db_history and len(db_history) > 0:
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

        ctx_max = int(getattr(self.settings, "ollama_num_ctx", 4096) or 4096)
        pruned_mem = TokenBudgetManager.prune_working_memory(
            context_window_max=ctx_max,
            system_prompt=base_sys,
            skills_prompt=summary_text,
            memory_facts=memory_context,
            user_query=user_message,
            chat_history=recent,
            safety_buffer=512,
            model_name=self._get_active_model_name(),
        )

        if summary_text:
            history.add_system_message(f"Tóm tắt các tin nhắn cũ:\n{summary_text}")

        for msg in pruned_mem.pruned_history:
            if msg.role == "user":
                history.add_user_message(msg.content)
            elif msg.role == "assistant":
                content = TokenBudgetManager.truncate_to_token_limit(
                    msg.content or "", max_tokens=180, model_name=self._get_active_model_name()
                )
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
        pre_route: Optional[Any] = None,
        routing_ms: int = 0,
        exec_ctx_summary: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[str, None]:
        """
        GPT-5 / Azure Path (`llm_required`): API-Native Function Calling over shared catalog shortlist.
        """
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context
        from app.agents.mcp_plugin import build_native_mcp_plugin, current_native_tool_traces
        from app.agents.prompts import build_native_agent_system_prompt
        from app.mcp.core.context import current_tool_context

        active_tool_context = tool_context or current_tool_context.get()

        # 1. Use shared UnifiedToolCatalog + Shortlist from `pre_route` when available
        if pre_route is not None and getattr(pre_route, "candidate_tools", None) is not None:
            active_tools = list(pre_route.candidate_tools)
        else:
            active_tools = await tool_registry.get_active_tools(context=active_tool_context)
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
            native_plugin = build_native_mcp_plugin(
                plugin_name="MCPTools", active_tools=active_tools, user_query=user_message
            )
            self.kernel.plugins["MCPTools"] = native_plugin
        except Exception as plug_err:
            logger.warning(f"Failed to update native MCP plugin on kernel: {plug_err}")

        # 2. Build system prompt for API-native tool calling + Stage 2 Episodic Reflections
        from app.agents.skill_router import SkillRouter
        from app.agents.skill_loader import SkillLoader
        from app.memory.token_budget import TokenBudgetManager

        skill_decision = await SkillRouter.route_query_with_experiences(user_message, active_farm_id=farm_id)
        loaded_skill = SkillLoader.load_skill(skill_decision.selected_skill, load_references=False)
        skills_text = loaded_skill.get_prompt_context(include_references=False) if loaded_skill else ""
        if skill_decision.few_shot_reflection_prompt:
            memory_context = (
                f"{memory_context}\n\n{skill_decision.few_shot_reflection_prompt}".strip()
                if memory_context
                else skill_decision.few_shot_reflection_prompt
            )

        base_system_prompt = build_native_agent_system_prompt(farm_id=farm_id, memory_context="")
        system_prompt = build_native_agent_system_prompt(farm_id=farm_id, memory_context=memory_context)
        history = ChatHistory(system_message=system_prompt)

        # 3. Add memory summary & recent history pruned via Stage 1 Hard Token-Budget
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

        azure_ctx_max = int(getattr(self.settings, "azure_context_window_max", 16384) or 16384)
        pruned_azure_mem = TokenBudgetManager.prune_working_memory(
            context_window_max=azure_ctx_max,
            system_prompt=base_system_prompt,
            skills_prompt=f"{skills_text}\n{summary_text}",
            tools=active_tools,
            memory_facts=memory_context,
            user_query=user_message,
            chat_history=recent_history,
            safety_buffer=1024,
            model_name=self._get_active_model_name(),
        )

        if summary_text:
            history.add_system_message(f"Tóm tắt các tin nhắn cũ:\n{summary_text}")
        for msg in pruned_azure_mem.pruned_history:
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
        azure_failure = None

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
            from app.services.chat_stream_failure import failure_receipt
            azure_failure = failure_receipt(cloud_err, provider="azure", session_id=session_id,
                request_id=getattr(active_tool_context, "request_id", None) or session_id)
            logger.error("[Azure] Native tool calling failure type=%s code=%s", type(cloud_err).__name__, azure_failure["error_code"])
            self._log_observability(
                request_id=request_id,
                provider=self.active_provider,
                model=self._get_active_model_name(),
                agent_phase=AgentState.MODEL_ERROR.value,
                error_status=azure_failure["error_code"],
            )
            full_response = azure_failure["error"]
            yield full_response
        finally:
            current_native_tool_traces.reset(trace_token)

        # 6. Validate citations & emit verified citations + agent trace (strictly separated)
        from app.citations.manager import CentralizedCitationManager
        from app.sensors.sensor_registry import build_sensor_ledger_payload, project_sensor_results

        for t_step in tool_trace:
            if isinstance(t_step, dict) and t_step.get("tool") == "database.query_sensors" and "sensor_ledger" not in t_step:
                raw_out = t_step.get("output_data") if t_step.get("output_data") is not None else t_step.get("response")
                if raw_out and str(t_step.get("status", "")).upper() not in ("ERROR", "FAIL"):
                    try:
                        t_args = t_step.get("args") or t_step.get("arguments") or {}
                        proj = project_sensor_results(
                            raw_tool_output=raw_out,
                            hours_requested=int(t_args.get("hours") or 24),
                            farm_id=str(t_args.get("farm_id") or farm_id or ""),
                        )
                        t_step["sensor_ledger"] = build_sensor_ledger_payload(proj)
                    except Exception:
                        pass

        azure_raw_clean = self._clean_response_for_storage(full_response)
        azure_ev_cands = CentralizedCitationManager.collect_evidence_from_trace(tool_trace)
        azure_c_val = CentralizedCitationManager.validate_and_map_citations(
            azure_raw_clean, azure_ev_cands, is_deterministic_response=False
        )
        azure_clean_final = azure_c_val.sanitized_response or azure_raw_clean
        azure_verified_citations = azure_c_val.to_public_citations()

        if azure_clean_final != azure_raw_clean:
            yield f"\n\n[AGENT_SANITIZED_CONTENT]{json.dumps(azure_clean_final, ensure_ascii=False)}[/AGENT_SANITIZED_CONTENT]\n"
        yield f"\n\n[AGENT_CITATIONS]{json.dumps(azure_verified_citations, ensure_ascii=False)}[/AGENT_CITATIONS]\n"
<<<<<<< HEAD
        public_trace = list(tool_trace)
        if azure_failure:
            public_trace.append({"phase": "response", "status": "error", "stop_reason": azure_failure["error_code"],
                "request_id": azure_failure["request_id"], "event_id": azure_failure["request_id"] + ":terminal-error"})
        if public_trace:
            trace_json = json.dumps(public_trace, ensure_ascii=False)
=======
        if tool_trace:
            trace_json = json.dumps(tool_trace, ensure_ascii=False)
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

        total_time = round(time.time() - iter_start, 2)

        # 7. Persist assistant response with execution metrics
        try:
            async with get_session_context() as db_session:
                repo = ChatHistoryRepository(db_session)
                clean_response = azure_clean_final
                real_total = azure_token_usage.get("total_tokens")
                adv_names = [t.name for t in active_tools]
                azure_llm_calls = 1 + (1 if tool_trace else 0)
                if getattr(self.settings, "evaluation_budget_enabled", False):
                    from app.core.evaluation_budget import BudgetLedger
                    azure_llm_calls = sum(r["category"] == "task" and r["case_key"] == session_id
                        for r in BudgetLedger(self.settings.ragas_ledger_path).snapshot()["requests"])
                conf_state = (
                    "REQUESTED_PENDING_CONFIRMATION"
                    if "[ACTION_REQUIRED]" in full_response
                    else "NONE"
                )
                azure_obs = {
                    "total_duration_seconds": total_time,
                    "route_mode": getattr(getattr(pre_route, "mode", None), "value", "llm_required"),
                    "reason_code": getattr(pre_route, "reason_code", "AZURE_NATIVE_LLM_REQUIRED"),
                    "advertised_candidates": adv_names,
                    "llm_calls": azure_llm_calls,
                    "workflow_step_count": 0,
                    "confirmation_state": conf_state,
                    "stage_latencies_ms": {
                        "routing_ms": routing_ms,
                        "tool_execution_ms": sum(int(t.get("duration_ms", 0) or 0) for t in tool_trace if isinstance(t, dict)),
                        "workflow_ms": 0,
                        "llm_selection_ms": 0,
                        "llm_synthesis_ms": int(total_time * 1000),
                        "total_ms": int((time.time() - (start_time or iter_start)) * 1000),
                    },
                    "routing_strategy": "NATIVE_AGENTIC_TOOLS",
                    "tool_calling_mode": "native_api",
                    "provider": "azure",
                    "tool_count": len(tool_trace),
                    "llm_invoked": bool(azure_llm_calls),
                    "token_usage": azure_token_usage,
                    "citations": azure_verified_citations,
                    "execution_context": exec_ctx_summary,
                    "terminal_status": "FAILED" if azure_failure else "COMPLETED",
                    "stop_reason": azure_failure["error_code"] if azure_failure else "ANSWER",
                    "api_request_count": azure_llm_calls,
                }
                self._log_observability(
                    request_id=session_id,
                    model=self._get_active_model_name(),
                    agent_phase=AgentState.MODEL_ERROR.value if azure_failure else AgentState.COMPLETED.value,
                    **azure_obs,
                )
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=clean_response or "Phản hồi đã xử lý hoàn tất.",
<<<<<<< HEAD
                    trace_data=public_trace if public_trace else None,
                    metrics=azure_obs,
=======
                    trace_data=tool_trace if tool_trace else None,
                    metrics={
                        "total_duration_seconds": total_time,
                        "routing_strategy": "NATIVE_AGENTIC_TOOLS",
                        "tool_calling_mode": "native_api",
                        "provider": "azure",
                        "tool_count": len(tool_trace),
                        "llm_invoked": True,
                        "token_usage": azure_token_usage,
                        "citations": azure_verified_citations,
                    },
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                    token_count=real_total if isinstance(real_total, int) else None,
                )
                await db_session.commit()
                try:
                    from app.memory.reflection_engine import EpisodicReflectionEngine
                    if not azure_failure:
                        await EpisodicReflectionEngine.reflect_and_store(
                            user_message=user_message,
                            skill_name=skill_decision.selected_skill,
                            tool_trace=tool_trace,
                            final_response=clean_response or full_response,
                            user_id=user_id,
                            farm_id=farm_id,
                            session_id=session_id,
                        )
                except Exception as ref_err:
                    logger.debug(f"Azure episodic reflection skipped: {ref_err}")
        except Exception as save_err:
            logger.debug(f"Save message skipped: {save_err}")

    # ------------------------------------------------------------------
    # Build System Prompt (Delegates to Native Agent System Prompt)
    # ------------------------------------------------------------------
    @staticmethod
    def _build_system_prompt(farm_id: str, tools: list = None, memory_context: str = "") -> str:
        from app.agents.prompts import build_native_agent_system_prompt
        return build_native_agent_system_prompt(farm_id=farm_id, memory_context=memory_context)

    # ------------------------------------------------------------------
    # Execution Settings per Provider
    # ------------------------------------------------------------------
    def _get_exec_settings(self, enable_native_tools: bool = True, max_output_tokens: Optional[int] = None):
        eff_max_out = int(
            max_output_tokens
            if max_output_tokens is not None
            else (getattr(self.settings, "llm_synthesis_max_tokens", 768) or 768)
        )
        if self.active_provider == "azure":
            if getattr(self.settings, "evaluation_budget_enabled", False) and max_output_tokens is None:
                eff_max_out = 4096
            from semantic_kernel.connectors.ai.open_ai import OpenAIChatPromptExecutionSettings
            from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior
            settings = OpenAIChatPromptExecutionSettings(temperature=1.0)
            try:
                settings.max_completion_tokens = eff_max_out
            except Exception:
                try:
                    settings.max_tokens = eff_max_out
                except Exception:
                    pass
            if enable_native_tools:
                try:
                    settings.function_choice_behavior = FunctionChoiceBehavior.Auto(
                        auto_invoke=True,
                        maximum_auto_invoke_attempts=5,
                    )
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
                    "num_predict": eff_max_out,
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
        header_title = "### 📋 Tổng hợp thông tin từ Cơ sở Tri thức & Web Search\n\n" if has_web else "### 📋 Tổng hợp chẩn đoán & thông tin từ Cơ sở Tri thức\n\n"

        if evidence_snippets:
            body = "\n\n".join(evidence_snippets[:3])
            if citations_list:
                citations_md = "\n".join([f"- {c}" for c in citations_list])
                return f"{header_title}{body}\n\n### Nguồn dữ liệu đối chứng:\n{citations_md}"
            return f"{header_title}{body}"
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
        text = re.sub(r'⚙️\s*\*\*Qwen đã chọn công cụ:.*?\*\*', '', text)
<<<<<<< HEAD
        text = re.sub(r'⚙️\s*\*\*Thực thi trực tiếp công cụ đã xác minh:.*?\*\*', '', text)
        text = re.sub(r'⚙️\s*\*\*Đang thực thi quy trình nghiệp vụ.*?\*\*', '', text)
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        text = re.sub(r'⚙️\s*\*\*Đã truy xuất:.*?\*\*', '', text)
        text = re.sub(r'✅\s*\*\*Đã có kết quả.*?\*\*', '', text)
        text = re.sub(r'✅\s*\*\*Đã (?:có dữ liệu|xác thực dữ liệu).*?\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*', '', text)
        text = re.sub(r'⏹\s*\*\*Đã dừng suy luận.*?\*\*', '', text)
        text = re.sub(r'\[Agent requested tool creation for:.*?\]', '', text)
        text = re.sub(r'\[ACTION_REQUIRED\]:[^\n]*', '', text)
        text = re.sub(r'\[AGENT_TRACE\][\s\S]*?\[/AGENT_TRACE\]', '', text)
        text = re.sub(r'\[AGENT_CITATIONS\][\s\S]*?\[/AGENT_CITATIONS\]', '', text)
        text = re.sub(r'\[AGENT_SANITIZED_CONTENT\][\s\S]*?\[/AGENT_SANITIZED_CONTENT\]', '', text)
<<<<<<< HEAD
        text = re.sub(r'\[AGENT_EXEC_CONTEXT\][\s\S]*?\[/AGENT_EXEC_CONTEXT\]', '', text)
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

        for marker in ('CHAT_INTERACTION', 'CHAT_DEBUG'):
            text = re.sub(r'\[' + marker + r'\][\s\S]*?\[/' + marker + r'\]', '', text)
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

