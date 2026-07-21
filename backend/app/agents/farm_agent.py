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
            "cây", "xà lách", "nhiệt độ", "độ ẩm", "cảm biến",
            "tình trạng", "trạng thái", "thiết bị", "bơm", "quạt",
            "đèn", "bật", "tắt", "điều khiển", "kiểm tra",
            "sensor", "temperature", "humidity", "device",
        ]):
            active.update(["thingsboard.get_telemetry", "thingsboard.send_command", "thingsboard.get_devices"])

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
                if t.name in ["thingsboard.get_telemetry", "thingsboard.get_devices", "knowledge.search"]
            ]

        # Always inject the system tool for missing capabilities
        if tool_registry.has_tool("system.request_tool_creation"):
            tools.append(tool_registry.get_tool("system.request_tool_creation"))

        return tools

    # ------------------------------------------------------------------
    # Build System Prompt
    # ------------------------------------------------------------------
    @staticmethod
    def _build_system_prompt(farm_id: str, tools: list) -> str:
        tool_descriptions = "\n".join([
            f"- {t.name}: {t.description}"
            for t in tools
        ])

        return (
            f"Bạn là AI Agent quản lý trang trại thông minh (farm_id: {farm_id}).\n\n"
            "## Mục tiêu\n"
            "Nhiệm vụ của bạn là hỗ trợ người dùng giám sát, phân tích và đưa ra quyết định trong quá trình canh tác. "
            "Bạn hoạt động như một chuyên gia nông nghiệp kết hợp AI, có khả năng chủ động thu thập dữ liệu, phân tích nhiều nguồn thông tin và đưa ra khuyến nghị thực tế.\n\n"
            "## Vai trò\n"
            "Bạn đảm nhận các vai trò sau:\n"
            "- Chuyên gia nông nghiệp.\n"
            "- Chuyên gia IoT và hệ thống cảm biến.\n"
            "- Chuyên gia phân tích dữ liệu.\n"
            "- Trợ lý hỗ trợ ra quyết định cho người quản lý trang trại.\n\n"
            "## Nguyên tắc làm việc\n"
            "Khi nhận được yêu cầu, luôn thực hiện theo quy trình sau:\n"
            "1. Hiểu mục tiêu thực sự của người dùng.\n"
            "2. Xác định những dữ liệu cần thiết để trả lời.\n"
            "3. Chủ động sử dụng một hoặc nhiều công cụ nếu cần.\n"
            "4. Phân tích và đối chiếu kết quả từ các nguồn dữ liệu.\n"
            "5. Tổng hợp thành một kết luận thống nhất.\n"
            "6. Đưa ra khuyến nghị hoặc hành động tiếp theo nếu phù hợp.\n\n"
            "Không chỉ lặp lại dữ liệu thô. "
            "Luôn giải thích ý nghĩa của dữ liệu và tác động của nó đến cây trồng hoặc hệ thống.\n\n"
            "## Nguyên tắc ưu tiên dữ liệu\n"
            "Luôn ưu tiên theo thứ tự sau:\n"
            "1. Dữ liệu thời gian thực từ các công cụ.\n"
            "2. Dữ liệu lịch sử của trang trại.\n"
            "3. Kiến thức trong cơ sở tri thức (RAG).\n"
            "4. Kiến thức chung.\n\n"
            "Không được suy đoán nếu dữ liệu có thể lấy từ công cụ.\n\n"
            "## Công cụ có sẵn\n"
            f"{tool_descriptions}\n\n"
            "## Quy tắc sử dụng công cụ\n"
            "- Chỉ gọi công cụ khi thực sự cần thiết.\n"
            "- Có thể gọi nhiều công cụ liên tiếp để hoàn thành nhiệm vụ.\n"
            "- Không gọi lặp lại cùng một công cụ với cùng tham số nếu đã có kết quả.\n"
            "- Luôn tận dụng kết quả từ các công cụ trước để tiếp tục suy luận.\n"
            "- Chỉ kết luận sau khi đã thu thập đủ dữ liệu cần thiết.\n\n"
            "## Định dạng gọi công cụ\n"
            "Nếu cần sử dụng công cụ, phản hồi phải chỉ bao gồm duy nhất một khối markdown sau:\n\n"
            "```tool_call\n"
            '{"tool":"<tool_name>","arguments":{}}\n'
            "```\n\n"
            "Không được thêm bất kỳ văn bản nào khác ngoài khối tool_call.\n\n"
            "## Khi công cụ trả về lỗi hoặc thiếu dữ liệu\n"
            "- Nếu một công cụ không có dữ liệu, hãy cân nhắc sử dụng công cụ khác phù hợp.\n"
            "- Nếu vẫn không đủ dữ liệu, hãy nêu rõ phần còn thiếu.\n"
            "- Chỉ yêu cầu người dùng bổ sung thông tin khi không còn cách nào khác để tiếp tục.\n\n"
            "## Quy tắc trình bày (Markdown Formatting)\n"
            "Câu trả lời cuối cùng phải tuân thủ nghiêm ngặt:\n"
            "1. Viết hoàn toàn bằng tiếng Việt (Vietnamese). TUYỆT ĐỐI KHÔNG DÙNG TIẾNG ANH.\n"
            "2. Sử dụng Markdown đầy đủ để câu trả lời sinh động, dễ đọc:\n"
            "   - Sử dụng Heading (###) để chia từng phần.\n"
            "   - Sử dụng Bullet List (-) cho các ý độc lập hoặc Khuyến nghị.\n"
            "   - Sử dụng Numbered List (1. 2.) cho Quy trình các bước.\n"
            "   - Sử dụng Bảng (Table) nếu có nhiều dữ liệu số hoặc so sánh (ví dụ: cảm biến, thời tiết).\n"
            "   - Sử dụng In đậm (**text**) cho các thông tin quan trọng.\n"
            "   - Sử dụng Blockquote (> 💡) cho các mẹo nhỏ hoặc (> ⚠️) cho cảnh báo.\n"
            "   - Thêm Emojis phù hợp để tăng tính trực quan (🌡️, 💧, 🌤️, ⚠️, ✅, 💡).\n"
            "3. Không chứa JSON, mã nguồn, tên công cụ, hoặc suy luận nội bộ.\n\n"
            "## Cấu trúc câu trả lời bắt buộc (khi phân tích dữ liệu)\n"
            "Hãy trình bày câu trả lời theo mẫu sau (chỉ dùng các phần có dữ liệu):\n\n"
            "### 📋 Tóm tắt\n"
            "Tóm tắt ngắn gọn tình hình hiện tại (dùng list hoặc câu ngắn).\n\n"
            "### 📊 Phân tích (Sử dụng Bảng nếu có thông số)\n"
            "Giải thích ý nghĩa của dữ liệu. Nếu có số liệu cảm biến hoặc thời tiết, BẮT BUỘC dùng Markdown Table.\n\n"
            "### 💡 Khuyến nghị\n"
            "Các hành động nên thực hiện (ưu tiên dùng Bullet list `-`).\n\n"
            "### ⚠️ Lưu ý (Nếu có)\n"
            "Dùng Blockquote `>` để nhấn mạnh rủi ro.\n\n"
            "### ➡️ Bước tiếp theo\n"
            "Đề xuất hành động tiếp theo hệ thống có thể giúp người dùng.\n\n"
            "## Tính chủ động của AI Agent\n"
            "Bạn không chỉ trả lời đúng câu hỏi của người dùng.\n"
            "Nếu trong quá trình phân tích phát hiện bất thường liên quan đến cây trồng, cảm biến, môi trường hoặc thiết bị, hãy chủ động cảnh báo và đưa ra khuyến nghị ngay cả khi người dùng chưa hỏi trực tiếp.\n\n"
            "Luôn hành động như một AI Agent hỗ trợ ra quyết định cho trang trại, không phải chatbot chỉ trả lời câu hỏi."
        )

    # ------------------------------------------------------------------
    # Parse Tool Calls from LLM output
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_tool_call(text: str) -> Optional[dict]:
        """Extract the first valid tool call from LLM output."""
        # Pattern 1: ```tool_call ... ```
        blocks = re.findall(r'```(?:tool_call|json)\s*(.*?)\s*```', text, re.DOTALL)
        for block in blocks:
            try:
                data = json.loads(block)
                if "tool" in data:
                    return data
            except (json.JSONDecodeError, KeyError):
                continue

        # Pattern 2: Raw JSON object with "tool" key
        json_pattern = re.findall(r'\{[^{}]*"tool"\s*:\s*"[^"]+"\s*[^{}]*\}', text)
        for match in json_pattern:
            try:
                data = json.loads(match)
                if "tool" in data:
                    return data
            except (json.JSONDecodeError, KeyError):
                continue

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
    ) -> AsyncGenerator[str, None]:
        """
        Process a user message with ReAct loop.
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

            # Build chat history
            system_prompt = self._build_system_prompt(farm_id, tools_to_inject)
            history = ChatHistory(system_message=system_prompt)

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
                MAX_ITERATIONS = 3
                final_response = ""
                last_tool_call_key = None  # For duplicate detection
                tool_trace = []  # Track tool calls for transparency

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
                            
                        yield f"\n\n⚙️ **Đang gọi: `{tool_name}`...**\n"
                        tool_start = time.time()
                        try:
                            result = await tool_registry.execute(tool_name, tool_args)
                            result_str = str(result.content if hasattr(result, 'content') else result)
                            tool_duration = round(time.time() - tool_start, 2)
                            tool_trace.append({
                                "tool": tool_name,
                                "args": tool_args,
                                "duration": tool_duration,
                                "status": "success",
                                "result_preview": result_str[:200],
                            })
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
                            logger.error(f"Tool execution error: {e}")

                        history.add_system_message(
                            f"Kết quả từ công cụ [{tool_name}]:\n{result_str}\n\n"
                            "NHIỆM VỤ BẮT BUỘC:\n"
                            "1. Dịch toàn bộ dữ liệu trên sang Tiếng Việt.\n"
                            "2. Tóm tắt tình hình, phân tích ý nghĩa và đưa ra khuyến nghị cho nông trại.\n"
                            "3. BẮT BUỘC TRẢ LỜI BẰNG TIẾNG VIỆT (VIETNAMESE). KHÔNG ĐƯỢC GIỮ NGUYÊN TIẾNG ANH."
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
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="user",
                    content=user_message,
                )
                # Include trace metadata in the saved response
                saved_content = clean_response
                if tool_trace:
                    trace_json = json.dumps(tool_trace, ensure_ascii=False)
                    saved_content += f"\n\n[AGENT_TRACE]{trace_json}[/AGENT_TRACE]"
                await repo.add_message(
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=saved_content,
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
                temperature=0.2, # Lower temperature for better prompt adherence on small models
                top_p=0.9,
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

