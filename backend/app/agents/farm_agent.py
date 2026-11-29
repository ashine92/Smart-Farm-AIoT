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
            async with asyncio.timeout(3.0):
                async with get_session_context() as db_session:
                    history_repo = ChatHistoryRepository(db_session)
                    db_history = await history_repo.get_session_history(session_id)
        except Exception as db_init_err:
            logger.debug(f"DB session history lookup bypassed: {db_init_err}")
            db_history = []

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
            user_role = getattr(tool_context, "user_role", "VIEWER") if tool_context else "VIEWER"
            input_guard_res = guardrails_engine.validate_input(user_message, user_role)
            if not input_guard_res.passed:
                yield f"🛡️ **[CẢNH BÁO AN TOÀN - GUARDRAILS]**: {input_guard_res.reason}\n\n"
                return

            # Retrieve memory context (with fast timeout so sensor/tool queries never stall)
            memory_context = ""
            from app.agents.intent_router import is_conversational_greeting
            if not is_conversational_greeting(user_message):
                try:
                    from app.memory.service import MemoryService
                    memory_service = MemoryService(self.settings)
                    async with asyncio.timeout(2.5):
                        memory_context = await memory_service.retrieve_context(
                            user_id=user_id, farm_id=farm_id, query=user_message
                        )
                except Exception as e:
                    logger.debug(f"Memory retrieval skipped/timed out: {e}")
            else:
                logger.info(f"[FarmAgent] ⚡ Fast-tracking conversational greeting: '{user_message}' (bypassed BGE-M3 vector memory search)")
                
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
        # Fast-track pure conversational queries (Lane.CHAT) without executing tool selection
        qwen_tool_decision = None
        is_pure_chat = (route.lane == Lane.CHAT and not image_data)
        deterministic_decision = (
            self._resolve_deterministic_tool_decision(route, user_message, farm_id)
            if not is_pure_chat
            else None
        )
        if not stop_event.is_set() and not is_pure_chat:
            if deterministic_decision and route.confidence == "high":
                qwen_tool_decision = deterministic_decision
                logger.info(
                    f"[Qwen] ⚡ Fast-path deterministic tool selection: "
                    f"{qwen_tool_decision.get('tool_name')} (intent={route.intent.value})"
                )
            else:
                try:
                    effective_query = (
                        f"{user_message} (Đính kèm hình ảnh cây dứa cần chẩn đoán bệnh classify_pineapple_disease)"
                        if image_data
                        else user_message
                    )
                    qwen_tool_decision = await self._qwen_model_guided_tool_selection(
                        user_message=effective_query,
                        chat_service=chat_service,
                        stop_event=stop_event,
                    )
                except Exception as e:
                    logger.debug(f"[Qwen] Model-guided tool selection failed: {e}")

                if (
                    not qwen_tool_decision
                    or qwen_tool_decision.get("action") != "call_tool"
                    or not qwen_tool_decision.get("tool_name")
                ) and deterministic_decision:
                    qwen_tool_decision = deterministic_decision
                    logger.info(
                        f"[Qwen] 🛟 Fallback to deterministic tool selection: "
                        f"{qwen_tool_decision.get('tool_name')} (intent={route.intent.value})"
                    )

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
            raw_chosen_tool = qwen_tool_decision.get("tool_name", "")
            chosen_tool = tool_registry.resolve_name(raw_chosen_tool)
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

                # Inject runtime attachments (image_data, selected_doc_ids)
                if chosen_tool == "classify_pineapple_disease" and image_data:
                    if image_data.startswith("data:image") or image_data.startswith("http"):
                        chosen_args["image_url"] = image_data
                    else:
                        chosen_args["image_url"] = f"data:image/jpeg;base64,{image_data}"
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
                                "args": chosen_args,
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

                # Sync resolved farm_id into current_tool_context if needed
                resolved_fid = chosen_args.get("farm_id") or farm_id
                if resolved_fid and resolved_fid not in ("00000000-0000-0000-0000-000000000000", "ALL"):
                    try:
                        import uuid as _uuid_mod
                        from app.mcp.core.context import current_tool_context as _cur_ctx
                        _ctx = _cur_ctx.get()
                        _f_uuid = _uuid_mod.UUID(str(resolved_fid))
                        if _ctx:
                            if not _ctx.active_farm_id:
                                _ctx.active_farm_id = _f_uuid
                            if _ctx.allowed_farm_ids is not None:
                                _ctx.allowed_farm_ids.add(_f_uuid)
                    except Exception:
                        pass

                selection_mode = qwen_tool_decision.get("selection_mode", "dynamic_bm25_shortlist")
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

                parsed_res = None
                try:
                    parsed_res = json.loads(evidence_text)
                except Exception:
                    parsed_res = None

                tool_output_payload = parsed_res if parsed_res is not None else evidence_text[:4000]
                tool_trace.append({
                    "tool": chosen_tool,
                    "args": chosen_args,
                    "arguments": chosen_args,
                    "duration": round(tool_duration_ms / 1000.0, 3),
                    "duration_ms": tool_duration_ms,
                    "status": "success" if not getattr(tool_res, "isError", False) else "error",
                    "source": "qwen_model_guided",
                    "selection_mode": selection_mode,
                    "shortlist_metadata": shortlist_meta,
                    "token_usage": token_meta,
                    "result_preview": evidence_text[:4000],
                    "response": tool_output_payload,
                    "output_data": tool_output_payload,
                })

                if isinstance(parsed_res, dict) and parsed_res.get("status") == "pending_confirmation":
                    action_id = parsed_res.get("action_id")
                    target_str = parsed_res.get("target") or chosen_tool
                    final_response = (
                        f"⚠️ **YÊU CẦU XÁC NHẬN THAO TÁC (ZERO-TRUST HUMAN-IN-THE-LOOP)**\n\n"
                        f"- **Công cụ:** `{chosen_tool}`\n"
                        f"- **Mã xác nhận (Action ID):** `{action_id}`\n"
                        f"- **Mục tiêu:** `{target_str}`\n"
                        f"- **Trạng thái:** `PENDING_CONFIRMATION`\n\n"
                        f"Vui lòng nhấn nút **Xác nhận** trên hộp thoại điều khiển để tiến hành thực thi."
                        f"\n\n[ACTION_REQUIRED] {json.dumps(parsed_res, ensure_ascii=False)} [/ACTION_REQUIRED]"
                    )
                    yield final_response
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
                        await repo.add_message(
                            session_id=session_id,
                            user_id=user_id,
                            role="assistant",
                            content=clean_response or "Phản hồi đã xử lý thành công.",
                            trace_data=tool_trace if tool_trace else None,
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
                # Stage 2: Trigger Episodic Self-Critique Reflection if complex or error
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
            tool_name = "forecast.predict_environment"
        elif intent == Intent.YIELD_FORECAST:
            tool_name = "forecast.predict_yield"
        elif intent == Intent.GENERATE_QR:
            tool_name = "qr.generate"
            args["data"] = ent.get("qr_data") or user_message[:80]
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
    async def _qwen_model_guided_tool_selection(
        self,
        user_message: str,
        chat_service: ChatCompletionClientBase,
        stop_event: asyncio.Event,
    ) -> Optional[dict]:
        """
        Prompt Qwen2.5-1.5B with a lightweight, structured JSON decision prompt to select
        an appropriate tool and parameters autonomously using Dynamic BM25 + Synonym + RBAC
        Top-K shortlisting over all registered tools via `ToolShortlistBuilder`.
        """
        import os
        from app.mcp.search import tool_shortlist_builder, ToolSearchMode
        from app.mcp.core.context import current_tool_context
        from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings

        selection_mode = "dynamic_bm25_shortlist"
        active_ctx = current_tool_context.get()
        top_k = int(os.getenv("QWEN_SHORTLIST_TOP_K", "4"))
        ranked_tools, search_meta = tool_shortlist_builder.get_shortlist(
            query=user_message,
            context=active_ctx,
            mode=ToolSearchMode.PRE_ROUTED,
            top_k=top_k,
        )
        shortlist_meta: Dict[str, Any] = {
            "mode": selection_mode,
            "candidates": [t.name for t in ranked_tools],
            "candidates_count": len(ranked_tools),
            "search_meta": search_meta,
        }
        tool_lines = []
        for idx, t in enumerate(ranked_tools, start=1):
            props = getattr(t.inputSchema, "properties", {}) if hasattr(t, "inputSchema") else {}
            req = getattr(t.inputSchema, "required", []) if hasattr(t, "inputSchema") else []
            param_desc = ", ".join(
                f'"{k}": <{v.get("type", "any") if isinstance(v, dict) else "any"}>{"*" if k in req else ""}'
                for k, v in props.items()
                if k != "farm_id"
            )
            short_desc = (t.description or "")[:90]
            tool_lines.append(
                f"{idx}. `{t.name}`: {short_desc} (args: {{{param_desc}}})"
            )
        catalog_block = "\n".join(tool_lines) if tool_lines else "Không có công cụ khả dụng."
        tool_prompt = (
            "Chọn công cụ phù hợp nhất từ danh sách dưới đây và CHỈ xuất JSON hợp lệ:\n"
            f"{catalog_block}\n\n"
            'Nếu cần công cụ: {"action": "call_tool", "tool_name": "<tên>", "arguments": {}}\n'
            'Nếu chỉ trò chuyện: {"action": "direct_answer"}'
        )
        history = ChatHistory(system_message=tool_prompt)
        history.add_user_message(f"Câu hỏi: {user_message}\nJSON:")

        exec_settings = OllamaPromptExecutionSettings(
            temperature=0.0,
            top_p=0.9,
            options={
                "num_ctx": 2048,
                "num_predict": 80,
            },
        )
        try:
            async with asyncio.timeout(12.0):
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
    ) -> AsyncGenerator[str, None]:
        """
        GPT-5 / Azure Path: API-Native Function Calling using NATIVE_AGENT_SYSTEM_PROMPT_TEMPLATE.
        """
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
        if tool_trace:
            trace_json = json.dumps(tool_trace, ensure_ascii=False)
            yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

        total_time = round(time.time() - iter_start, 2)

        # 7. Persist assistant response with execution metrics
        try:
            async with get_session_context() as db_session:
                repo = ChatHistoryRepository(db_session)
                clean_response = azure_clean_final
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
                        "citations": azure_verified_citations,
                    },
                    token_count=real_total if isinstance(real_total, int) else None,
                )
                await db_session.commit()
                try:
                    from app.memory.reflection_engine import EpisodicReflectionEngine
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

