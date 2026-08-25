"""
FarmAgent using Microsoft Semantic Kernel.
Supports Azure OpenAI (primary) and Ollama (local fallback).
"""

import asyncio
import json
import logging
import re
import time
from typing import Any, AsyncGenerator, Dict, Optional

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
    # Intent-based Tool Filtering
    # ------------------------------------------------------------------
    @staticmethod
    def _filter_tools_by_intent(user_message: str) -> list:
        """Return only the tools relevant to the user's intent."""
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
            # Also keep weather forecast just in case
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

        # Filter from registry
        tools = [t for t in tool_registry.list_tools() if t.name in active]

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
    # Pre-emptive Tool Execution (for small models that can't tool-call)
    # ------------------------------------------------------------------
    async def _preemptive_execute_tools(
        self, user_message: str, farm_id: str, selected_doc_ids: Optional[list] = None
    ) -> tuple[str, list]:
        """
        Auto-execute tools based on intent keywords BEFORE sending to LLM.
        Returns (context_string, tool_trace_list).
        This bypasses the LLM's inability to output structured tool_call JSON.
        """
        msg = user_message.lower()
        context_parts = []
        tool_trace = []

        # --- Knowledge / RAG ---
        knowledge_keywords = [
            "bệnh", "wilt", "triệu chứng", "phòng trị", "rệp sáp",
            "tài liệu", "hướng dẫn", "kỹ thuật", "quy trình",
            "phân bón", "sinh trưởng", "canh tác", "trồng",
            "nhiệt độ", "độ ẩm", "ph", "điều kiện",
            "cách", "kiến thức", "làm sao", "knowledge",
            "so sánh", "đề xuất", "lịch",
        ]
        if any(kw in msg for kw in knowledge_keywords):
            if tool_registry.has_tool("knowledge.search"):
                try:
                    tool_start = time.time()
                    args = {"query": user_message, "limit": 5}
                    if selected_doc_ids:
                        args["doc_ids"] = selected_doc_ids
                    result = await tool_registry.execute("knowledge.search", args)
                    duration = round(time.time() - tool_start, 2)

                    result_str = self._extract_result_text(result)
                    is_err = getattr(result, "isError", False)

                    trace_entry = {
                        "tool": "knowledge.search",
                        "args": {"query": user_message},
                        "duration": duration,
                        "status": "error" if is_err else "success",
                        "result_preview": result_str[:200],
                    }
                    # Extract citations
                    filenames = list(set(re.findall(
                        r'([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))',
                        result_str, re.IGNORECASE
                    )))
                    if filenames:
                        trace_entry["citations"] = filenames

                    tool_trace.append(trace_entry)
                    if result_str and not is_err:
                        context_parts.append(
                            f"[Kết quả tra cứu tài liệu knowledge.search]:\n{result_str}"
                        )
                    logger.info(f"Pre-emptive knowledge.search: {duration}s, {len(result_str)} chars")
                except Exception as e:
                    logger.error(f"Pre-emptive knowledge.search failed: {e}")
                    tool_trace.append({
                        "tool": "knowledge.search",
                        "args": {"query": user_message},
                        "duration": 0, "status": "error", "error": str(e),
                    })

        # --- Sensor Data ---
        sensor_keywords = [
            "cảm biến", "sensor", "nhiệt độ", "độ ẩm", "temperature",
            "humidity", "đất", "tình trạng", "trạng thái", "tưới",
            "soil", "moisture", "dữ liệu",
        ]
        if any(kw in msg for kw in sensor_keywords):
            if tool_registry.has_tool("database.query_sensors"):
                try:
                    tool_start = time.time()
                    result = await tool_registry.execute(
                        "database.query_sensors", {"farm_id": farm_id}
                    )
                    duration = round(time.time() - tool_start, 2)
                    result_str = self._extract_result_text(result)
                    is_err = getattr(result, "isError", False)

                    tool_trace.append({
                        "tool": "database.query_sensors",
                        "args": {"farm_id": farm_id},
                        "duration": duration,
                        "status": "error" if is_err else "success",
                        "result_preview": result_str[:200],
                    })
                    if result_str and not is_err:
                        context_parts.append(
                            f"[Kết quả dữ liệu cảm biến database.query_sensors]:\n{result_str}"
                        )
                    logger.info(f"Pre-emptive database.query_sensors: {duration}s")
                except Exception as e:
                    logger.error(f"Pre-emptive database.query_sensors failed: {e}")

        # --- Weather ---
        weather_keywords = [
            "thời tiết", "mưa", "nắng", "gió", "dự báo",
            "weather", "forecast", "tưới",
        ]
        if any(kw in msg for kw in weather_keywords):
            if tool_registry.has_tool("weather.get_current"):
                try:
                    tool_start = time.time()
                    result = await tool_registry.execute("weather.get_current", {})
                    duration = round(time.time() - tool_start, 2)
                    result_str = self._extract_result_text(result)
                    is_err = getattr(result, "isError", False)

                    tool_trace.append({
                        "tool": "weather.get_current",
                        "args": {},
                        "duration": duration,
                        "status": "error" if is_err else "success",
                        "result_preview": result_str[:200],
                    })
                    if result_str and not is_err:
                        context_parts.append(
                            f"[Kết quả thời tiết weather.get_current]:\n{result_str}"
                        )
                    logger.info(f"Pre-emptive weather.get_current: {duration}s")
                except Exception as e:
                    logger.error(f"Pre-emptive weather.get_current failed: {e}")

        # Build combined context
        if context_parts:
            context = (
                "DỮ LIỆU THU THẬP TỰ ĐỘNG TỪ CÁC CÔNG CỤ (đã được hệ thống truy xuất sẵn):\n\n"
                + "\n\n---\n\n".join(context_parts)
                + "\n\nNHIỆM VỤ: Dựa trên DỮ LIỆU THU THẬP ở trên, hãy phân tích và trả lời câu hỏi của người dùng bằng Tiếng Việt.\n"
                "- Sử dụng bảng số liệu (Markdown table) khi có dữ liệu cảm biến.\n"
                "- BẮT BUỘC có mục '📚 Nguồn trích dẫn / Tài liệu tham khảo' ở cuối nếu có dữ liệu từ knowledge.search.\n"
                "- KHÔNG bịa thêm số liệu ngoài dữ liệu đã cung cấp."
            )
        else:
            context = ""

        return context, tool_trace

    @staticmethod
    def _extract_result_text(result) -> str:
        """Extract text content from an MCPToolResult."""
        if hasattr(result, "content") and isinstance(result.content, list):
            return "\n".join([
                item.get("text", "")
                for item in result.content
                if isinstance(item, dict) and "text" in item
            ])
        return str(result)

    # ------------------------------------------------------------------
    # Build System Prompt
    # ------------------------------------------------------------------
    @staticmethod
    def _build_system_prompt(farm_id: str, tools: list) -> str:
        from app.agents.prompts import build_system_prompt
        return build_system_prompt(farm_id=farm_id, tools=tools)

    # ------------------------------------------------------------------
    # Parse Tool Calls from LLM output (Multi-Strategy with <think> stripping)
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
    # Main Chat Loop (ReAct with duplicate detection)
    # ------------------------------------------------------------------
    async def chat(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: str,
        selected_doc_ids: Optional[list] = None,
        image_data: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Process a user message with 4-Phase Agentic RAG ReAct loop.
        Streams response chunks as an async generator.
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

            # Intent-based tool filtering
            tools_to_inject = self._filter_tools_by_intent(user_message)
            logger.info(f"Injecting {len(tools_to_inject)} tools: {[t.name for t in tools_to_inject]}")

            # ========================================================
            # PRE-EMPTIVE TOOL EXECUTION
            # Execute tools based on intent BEFORE sending to LLM.
            # This allows small models (e.g. qwen2.5:1.5b) that can't
            # output structured tool_call JSON to still get grounded data.
            # ========================================================
            preemptive_context, preemptive_trace = await self._preemptive_execute_tools(
                user_message, farm_id, selected_doc_ids
            )

            if preemptive_trace:
                tool_names = [t["tool"] for t in preemptive_trace]
                logger.info(f"Pre-emptive tools executed: {tool_names}")
                yield f"\n\n⚙️ **Đã truy xuất dữ liệu: {', '.join(tool_names)}**\n"

            # Build chat history
            system_prompt = self._build_system_prompt(farm_id, tools_to_inject)
            history = ChatHistory(system_message=system_prompt)

            # Inject pre-emptive tool results as system context
            if preemptive_context:
                history.add_system_message(preemptive_context)

            # Reconstruct history (limit to last 10 messages for speed)
            recent_history = db_history[-10:] if len(db_history) > 10 else db_history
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
                MAX_ITERATIONS = 1 if preemptive_context else 3
                final_response = ""
                last_tool_call_key = None  # For duplicate detection
                tool_trace = list(preemptive_trace)  # Start with pre-emptive trace

                for iteration in range(MAX_ITERATIONS):
                    # Check stop signal
                    if stop_event.is_set():
                        yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                        break

                    start_time = time.time()
                    first_token_time = None

                    # Stream response from LLM with Hybrid Fallback
                    try:
                        response_stream = chat_service.get_streaming_chat_message_content(
                            chat_history=history,
                            settings=exec_settings,
                            kernel=self.kernel,
                        )

                        full_response = ""
                        async for chunk in response_stream:
                            # Check stop signal mid-stream
                            if stop_event.is_set():
                                yield "\n\n⏹ **Đã dừng suy luận theo yêu cầu.**"
                                break

                            if chunk.content:
                                if first_token_time is None:
                                    first_token_time = time.time()
                                    ttf = first_token_time - start_time
                                    yield f"\n\n*(⏱️ TTFT: {ttf:.1f}s | Vòng {iteration + 1}/{MAX_ITERATIONS})*\n\n"

                                full_response += chunk.content
                                yield chunk.content
                                
                    except Exception as cloud_err:
                        if self.active_provider != "ollama":
                            logger.error(f"Cloud LLM failed: {cloud_err}. Falling back to Ollama.")
                            yield "\n\n⚠️ **Mất kết nối Cloud LLM. Đang tự động chuyển sang Local AI (Ollama) để tiếp tục...**\n\n"
                            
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
                                        ttf = first_token_time - start_time
                                        yield f"\n\n*(⏱️ TTFT: {ttf:.1f}s | Vòng {iteration + 1}/{MAX_ITERATIONS}) [Local Fallback]*\n\n"

                                    full_response += chunk.content
                                    yield chunk.content
                        else:
                            raise cloud_err

                    if stop_event.is_set():
                        final_response += full_response
                        break

                    total_time = time.time() - start_time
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
                            # Special case: Agent wants a new tool
                            task_desc = tool_args.get("task", "")
                            yield f"\n\n[ACTION_REQUIRED]: {task_desc}\n\n"
                            final_response += f"\n[Agent requested tool creation for: {task_desc}]"
                            history.add_assistant_message(f"I need a tool for: {task_desc}")
                            break
                            
                        if tool_name == "knowledge.search" and selected_doc_ids:
                            if "doc_ids" not in tool_args or not tool_args["doc_ids"]:
                                tool_args["doc_ids"] = selected_doc_ids

                        yield f"\n\n⚙️ **Đang gọi: `{tool_name}`...**\n"
                        tool_start = time.time()
                        try:
                            result = await tool_registry.execute(tool_name, tool_args)
                            tool_duration = round(time.time() - tool_start, 2)

                            
                            # Extract text from MCPToolResult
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
                            
                            # Extract citations explicitly for the frontend UI before truncation
                            if tool_name == "knowledge.search":
                                import re
                                filenames = list(set(re.findall(r'([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))', result_str, re.IGNORECASE)))
                                if filenames:
                                    trace_entry["citations"] = filenames

                            tool_trace.append(trace_entry)
                        except Exception as e:
                            result_str = f"Error executing tool: {str(e)}"
                            tool_duration = round(time.time() - tool_start, 2)
                            tool_trace.append({
                                "tool": tool_name,
                                "args": tool_args,
                                "duration": tool_duration,
                                "status": "error",
                                "error": str(e),
                            })
                            logger.error(f"Tool execution error: {e}", exc_info=True)

                        history.add_system_message(
                            f"Kết quả từ công cụ [{tool_name}]:\n{result_str}\n\n"
                            "NHIỆM VỤ TIẾP THEO:\n"
                            "1. Phân tích kết quả dữ liệu trên bằng Tiếng Việt (Vietnamese).\n"
                            "2. Đưa ra bảng số liệu và khuyến nghị cụ thể cho người quản lý nông trại.\n"
                            "3. BẮT BUỘC liệt kê mục '📚 Tài liệu tham khảo' ở cuối câu trả lời dựa trên Tên tài liệu (filename/title) từ kết quả trên.\n"
                            "4. Nếu cần thêm dữ liệu khác, tiếp tục gọi công cụ. Nếu đã đủ, hãy đưa ra câu trả lời hoàn chỉnh."
                        )
                        yield f"✅ **Đã có kết quả, đang phân tích...**\n\n"
                    else:
                        # Tool not found - give helpful error
                        available = [t.name for t in tools_to_inject]
                        error_msg = (
                            f"Công cụ '{tool_name}' không tồn tại. "
                            f"Các công cụ khả dụng: {', '.join(available)}. "
                            "Hãy dùng đúng tên công cụ hoặc trả lời trực tiếp."
                        )
                        history.add_system_message(error_msg)
                        yield f"\n\n⚠️ **Công cụ `{tool_name}` không tìm thấy. AI đang thử lại...**\n\n"

                # Yield agent trace if any tools were called
                if tool_trace:
                    trace_json = json.dumps(tool_trace, ensure_ascii=False)
                    yield f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]\n"

                # Save to database — clean internal noise before persisting
                clean_response = self._clean_response_for_storage(final_response)
                
                # Compute metrics
                total_duration = round(time.time() - start_time, 2)
                metrics_data = {
                    "total_duration_seconds": total_duration,
                    "iterations": iteration + 1,
                    "provider": self.active_provider,
                    "tool_count": len(tool_trace),
                }

                # Save user message
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="user",
                    content=user_message,
                    token_count=len(user_message.split()),
                )

                # Save assistant response with structured trace_data and metrics
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=clean_response,
                    trace_data=tool_trace if tool_trace else None,
                    metrics=metrics_data,
                    token_count=len(clean_response.split()),
                )
                await db_session.commit()

            except Exception as e:
                logger.error(f"Agent chat error: {e}", exc_info=True)
                yield f"\n\n❌ Lỗi: {str(e)}"
            finally:
                # Cleanup stop event
                self._stop_events.pop(session_id, None)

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
                temperature=0.2,  # Lower temperature for better prompt adherence on small models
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

        # Remove internal status lines
        text = re.sub(r'⚙️\s*\*\*Đang gọi:.*?\*\*', '', text)
        text = re.sub(r'✅\s*\*\*Đã có kết quả.*?\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*', '', text)
        text = re.sub(r'⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*', '', text)
        text = re.sub(r'⏹\s*\*\*Đã dừng suy luận.*?\*\*', '', text)
        text = re.sub(r'\[Agent requested tool creation for:.*?\]', '', text)
        text = re.sub(r'\[ACTION_REQUIRED\]:[^\n]*', '', text)

        # Collapse excessive blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)

        return text.strip()

