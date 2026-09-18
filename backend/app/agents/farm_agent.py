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
import json
import logging
import re
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.chat_completion_client_base import ChatCompletionClientBase
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from semantic_kernel.contents.chat_history import ChatHistory

from app.core.config import get_settings
from app.mcp.core.tool_registry import tool_registry

logger = logging.getLogger(__name__)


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
            ollama_service = OllamaChatCompletion(
                ai_model_id=self.settings.ollama_model,
                host=self.settings.ollama_host,
                service_id="ollama",
            )
            self.kernel.add_service(ollama_service)
            logger.info(f"Registered Ollama service: {self.settings.ollama_model}")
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
        """Bridge MCP Tools into Semantic Kernel Plugins."""
        from app.agents.mcp_plugin import MCPBridgePlugin
        self.kernel.add_plugin(MCPBridgePlugin(), plugin_name="MCPTools")
        logger.info(f"Registered MCPTools plugin with {tool_registry.count} tools")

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
    # GPT-5/Azure: Full Agentic RAG (unchanged logic)
    # ------------------------------------------------------------------
    @staticmethod
    def _filter_tools_by_intent(user_message: str, selected_tools: Optional[list] = None) -> list:
        """Return only the tools relevant to the user's intent, plus any user-selected tools.
        Used by GPT-5/Azure path for full Agentic RAG."""
        msg = user_message.lower()
        active = set()

        # Telemetry & Device Control
        if any(kw in msg for kw in [
            "cây", "dứa", "dứa md2", "cây dứa", "nhiệt độ", "độ ẩm", "cảm biến",
            "tình trạng", "trạng thái", "thiết bị", "bơm", "quạt",
            "đèn", "bật", "tắt", "điều khiển", "kiểm tra",
            "sensor", "temperature", "humidity", "device", "pineapple",
        ]):
            active.update(["database.query_sensors", "database.get_devices"])

        # Weather
        if any(kw in msg for kw in [
            "thời tiết", "mưa", "nắng", "gió", "dự báo",
            "ngoài trời", "khí hậu", "weather", "forecast",
        ]):
            active.update(["weather.get_current", "weather.get_forecast"])

        # Database & Logs
        if any(kw in msg for kw in [
            "lịch sử", "nhật ký", "ghi chú", "khuyến nghị",
            "lời khuyên", "cảnh báo", "alarm", "log",
        ]):
            active.update([
                "database.query_sensors", "database.get_devices",
                "database.get_alarms", "filesystem.write_report",
                "filesystem.read_file", "filesystem.list_reports",
            ])

        # Vision (Disease Detection)
        if any(kw in msg for kw in [
            "bệnh", "hình ảnh", "ảnh", "lá", "đốm", "sâu", "nhận diện", "vision", "yolo",
        ]):
            active.update(["vision.detect_disease"])

        # Forecast (Yield & Environment ML)
        if any(kw in msg for kw in [
            "dự báo", "sản lượng", "thu hoạch", "tương lai", "dự đoán", "ml", "lstm", "xgboost",
        ]):
            active.update(["forecast.predict_yield", "forecast.predict_environment", "weather.get_forecast"])

        # QR Code
        if any(kw in msg for kw in ["qr", "qrcode", "mã vạch", "sinh mã", "tạo mã"]):
            active.update(["qr.generate"])

        # RAG / Knowledge
        if any(kw in msg for kw in [
            "tài liệu", "hướng dẫn", "kỹ thuật", "quy trình",
            "cách", "kiến thức", "làm sao", "knowledge",
        ]):
            active.update(["knowledge.search"])

        # Notifications
        if any(kw in msg for kw in ["thông báo", "gửi", "email", "nhắc nhở", "notify"]):
            active.update(["notification.send"])

        # Web Search
        if any(kw in msg for kw in ["tìm kiếm", "internet", "google", "online", "giá cả", "thị trường", "tin tức", "mới nhất", "web"]):
            active.update(["web.search"])

        # Filter from registry
        tools = [t for t in tool_registry.list_tools() if t.name in active]
        
        # Ensure user-selected tools are always included in the prompt
        if selected_tools:
            for t_name in selected_tools:
                if t_name not in active and tool_registry.has_tool(t_name):
                    tools.append(tool_registry.get_tool(t_name))
                    active.add(t_name)

        # Fallback: if nothing matched, provide minimal set
        if not tools:
            tools = [
                t for t in tool_registry.list_tools()
                if t.name in ["database.query_sensors", "database.get_devices", "knowledge.search"]
            ]

        # Always inject the system tool for missing capabilities
        if tool_registry.has_tool("system.request_tool_creation"):
            tools.append(tool_registry.get_tool("system.request_tool_creation"))

        return tools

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

        async with get_session_context() as db_session:
            repo = ChatHistoryRepository(db_session)
            db_history = await repo.get_session_history(session_id)

            start_time = time.time()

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

            # ============================================================
            # ROUTE: Choose execution path based on provider
            # ============================================================
            if self.active_provider == "ollama":
                # ── QWEN 1.5B PATH: Deterministic Router ──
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
                ):
                    yield chunk

            # Save to database
            total_duration = round(time.time() - start_time, 2)
            try:
                await repo.add_message(
                    session_id=session_id, user_id=user_id,
                    role="user", content=user_message,
                    token_count=len(user_message.split()),
                )
                # Note: assistant message is saved inside each path
            except Exception as e:
                logger.error(f"Failed to save user message: {e}")
            finally:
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

        # 1. Deterministic Routing (no LLM call)
        route_start = time.time()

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
            route = IntentRouter.route(user_message)

        route_duration = round(time.time() - route_start, 4)

        logger.info(
            f"[Ollama] Route: '{user_message[:50]}' → {route.intent.value} "
            f"(lane={route.lane.value}, entities={route.entities}, {route_duration}s)"
        )

        # Yield routing info with timing
        yield f"\n\n🔀 **Intent:** `{route.intent.value}` | **Lane:** `{route.lane.value}` *(⏱️ {route_duration}s)*\n"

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

        # 2. Dispatch to lane
        if route.lane == Lane.SIMPLE:
            # ── SIMPLE LANE: Tool → Template (no Qwen) ──
            t_tool_start = time.time()
            handler_result = await handlers.dispatch(
                route=route, farm_id=farm_id, selected_doc_ids=selected_doc_ids,
                image_data=image_data,
            )
            timing["tool_execution_ms"] = int((time.time() - t_tool_start) * 1000)
            
            tool_trace = handler_result.trace
            final_response = handler_result.response

            total = round(time.time() - start_time, 2)
            yield f"\n*(⏱️ {total}s | Tool: {timing['tool_execution_ms']}ms)*\n\n"
            yield final_response

        elif route.lane == Lane.KNOWLEDGE:
            # ── KNOWLEDGE LANE: RAG → Qwen NLG ──
            t_rag_start = time.time()
            handler_result = await handlers.dispatch(
                route=route, farm_id=farm_id, selected_doc_ids=selected_doc_ids
            )
            timing["rag_retrieval_ms"] = int((time.time() - t_rag_start) * 1000)
            
            tool_trace = handler_result.trace

            if handler_result.needs_llm and handler_result.evidence:
                # Feed evidence to Qwen for summarization
                if handler_result.trace:
                    tool_names = [t["tool"] for t in handler_result.trace]
                    yield f"\n⚙️ **Đã truy xuất: {', '.join(tool_names)}** *(⏱️ {timing['rag_retrieval_ms']}ms)*\n"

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
                total_duration = round(time.time() - start_time, 2)
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=clean_response,
                    trace_data=tool_trace if tool_trace else None,
                    metrics={
                        "total_duration_seconds": total_duration,
                        "intent": route.intent.value,
                        "lane": route.lane.value,
                        "provider": "ollama",
                        "tool_count": len(tool_trace),
                    },
                    token_count=len(clean_response.split()),
                )
                await db_session.commit()
                
                # Schedule non-blocking background memory extraction
                await self._schedule_memory_extraction(
                    user_id=user_id, farm_id=farm_id, session_id=session_id,
                    user_message=user_message, assistant_response=clean_response,
                )
        except Exception as e:
            logger.error(f"Failed to save assistant message: {e}")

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
    # AZURE/GPT-5 PATH: Full 4-Phase Agentic RAG (original logic preserved)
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
    ) -> AsyncGenerator[str, None]:
        """GPT-5/Azure path: Full Agentic RAG with tool calling (unchanged logic)."""
        from app.repositories.chat_history_repository import ChatHistoryRepository
        from app.core.database import get_session_context

        # Intent-based tool filtering (plus user selected)
        tools_to_inject = self._filter_tools_by_intent(user_message, selected_tools)
        logger.info(f"[Azure] Injecting {len(tools_to_inject)} tools: {[t.name for t in tools_to_inject]}")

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

        try:
            MAX_ITERATIONS = 3
            final_response = ""
            last_tool_call_key = None
            tool_trace: List[dict] = []

            for iteration in range(MAX_ITERATIONS):
                if stop_event.is_set():
                    yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                    break

                iter_start = time.time()
                first_token_time = None

                try:
                    response_stream = chat_service.get_streaming_chat_message_content(
                        chat_history=history,
                        settings=exec_settings,
                        kernel=self.kernel,
                    )

                    full_response = ""
                    async for chunk in response_stream:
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

                except Exception as cloud_err:
                    if self.active_provider != "ollama":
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
                    else:
                        raise cloud_err

                if stop_event.is_set():
                    final_response += full_response
                    break

                total_time = time.time() - iter_start
                yield f"\n\n*(⏱️ Tổng: {total_time:.1f}s)*\n\n"

                final_response += full_response
                history.add_assistant_message(full_response)

                # --- Tool Call Detection ---
                tool_call = self._extract_tool_call(full_response)

                if tool_call is None:
                    break  # No tool call → final answer, done

                tool_name = tool_call.get("tool", "")
                tool_args = tool_call.get("arguments", {})

                # Duplicate detection
                current_key = f"{tool_name}:{json.dumps(tool_args, sort_keys=True)}"
                if current_key == last_tool_call_key:
                    yield "\n\n⚠️ **Phát hiện lặp công cụ. Dừng suy luận.**\n"
                    history.add_system_message(
                        "STOP: You already called this tool with the same arguments. "
                        "Analyze the previous result and give a final answer."
                    )
                    break
                last_tool_call_key = current_key

                # Execute tool
                if tool_registry.has_tool(tool_name):
                    if tool_name == "system.request_tool_creation":
                        task_desc = tool_args.get("task", "")
                        yield f"\n\n[ACTION_REQUIRED] {json.dumps({'type': 'tool_creation', 'task': task_desc})}\n\n"
                        final_response += f"\n[Agent requested tool creation for: {task_desc}]"
                        break

                    # Human-in-the-loop Tool Approval
                    if selected_tools is not None and tool_name not in selected_tools and tool_name != "knowledge.search":
                        req_json = json.dumps({"type": "tool_approval", "tool": tool_name, "args": tool_args})
                        yield f"\n\n[ACTION_REQUIRED] {req_json}\n\n"
                        final_response += f"\n[Xin phép người dùng sử dụng công cụ: {tool_name}]"
                        break

                    if tool_name == "knowledge.search" and selected_doc_ids:
                        if "doc_ids" not in tool_args or not tool_args["doc_ids"]:
                            tool_args["doc_ids"] = selected_doc_ids

                    yield f"\n\n⚙️ **Đang gọi: `{tool_name}`...**\n"
                    tool_start = time.time()
                    try:
                        result = await tool_registry.execute(tool_name, tool_args)
                        tool_duration = round(time.time() - tool_start, 2)

                        if hasattr(result, "content") and isinstance(result.content, list):
                            result_str = "\n".join([
                                item.get("text", "") for item in result.content if isinstance(item, dict) and "text" in item
                            ])
                        else:
                            result_str = str(result)

                        is_err = getattr(result, "isError", False)
                        
                        trace_entry = {
                            "tool": tool_name,
                            "args": tool_args,
                            "duration": tool_duration,
                            "status": "error" if is_err else "success",
                            "result_preview": result_str[:200],
                        }
                        
                        if tool_name == "knowledge.search":
                            filenames = list(set(re.findall(r'([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))', result_str, re.IGNORECASE)))
                            if filenames:
                                trace_entry["citations"] = filenames

                        tool_trace.append(trace_entry)
                    except Exception as e:
                        result_str = f"Error executing tool: {str(e)}"
                        tool_duration = round(time.time() - tool_start, 2)
                        tool_trace.append({
                            "tool": tool_name, "args": tool_args,
                            "duration": tool_duration, "status": "error", "error": str(e),
                        })
                        logger.error(f"Tool execution error: {e}", exc_info=True)

                    history.add_system_message(
                        f"Kết quả từ công cụ [{tool_name}]:\n{result_str}\n\n"
                        "NHIỆM VỤ TIẾP THEO:\n"
                        "1. Phân tích kết quả dữ liệu trên bằng Tiếng Việt (Vietnamese).\n"
                        "2. Đưa ra bảng số liệu và khuyến nghị cụ thể cho người quản lý nông trại.\n"
                        "3. BẮT BUỘC liệt kê mục '📚 Tài liệu tham khảo' ở cuối câu trả lời.\n"
                        "4. Nếu cần thêm dữ liệu khác, tiếp tục gọi công cụ. Nếu đã đủ, đưa ra câu trả lời hoàn chỉnh."
                    )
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

            # Yield agent trace
            if tool_trace:
                trace_json = json.dumps(tool_trace, ensure_ascii=False)
                yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

            # Save assistant response
            clean_response = self._clean_response_for_storage(final_response)
            total_duration = round(time.time() - start_time, 2)
            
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
            yield f"\n\n❌ Lỗi: {str(e)}"

    # ------------------------------------------------------------------
    # Build System Prompt (for GPT-5/Azure path)
    # ------------------------------------------------------------------
    @staticmethod
    def _build_system_prompt(farm_id: str, tools: list) -> str:
        from app.agents.prompts import build_system_prompt
        return build_system_prompt(farm_id=farm_id, tools=tools)

    # ------------------------------------------------------------------
    # Execution Settings per Provider
    # ------------------------------------------------------------------
    def _get_exec_settings(self):
        if self.active_provider == "azure":
            from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings
            return OpenAIPromptExecutionSettings()
        else:
            from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings
            return OllamaPromptExecutionSettings(
                temperature=0.1,  # Very low for factual grounding
                top_p=0.9,
                options={
                    "num_ctx": self.settings.ollama_num_ctx,
                },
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

