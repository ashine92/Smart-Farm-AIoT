# Actual runtime architecture

**Kết luận: CHƯA tích hợp Skills + standardized Tools + AgentOrchestrator vào main chatbot API.**

```mermaid
flowchart TD
  UI[Chat.jsx fetch /api/v1/chat/stream] --> API[chat.py send_message_stream]
  API --> FA[FarmAgent.chat]
  FA --> Q[Ollama: IntentRouter + handlers]
  FA --> AZ[Azure: LLM tool-calling loop]
  Q --> MCP[MCP tool_registry.execute]
  AZ --> MCP
  MCP --> OLD[Legacy tools / irrigation.analyze_need]
  Q --> SSE[SSE text and AGENT_TRACE]
  AZ --> SSE
  SSE --> UI
  TEST[Standalone callers / tests] --> NEW[AgentOrchestrator]
  NEW --> SR[SkillRouter + SkillLoader]
  NEW --> TOOLS[5 standardized wrappers]
  TOOLS --> MCP
  DASH[Dashboard] --> PUMP[/devices/pump]
  PUMP --> RPC[ThingsBoard RPC set_coil]
```

Nguồn: `frontend/src/pages/Chat.jsx:576`; `backend/app/api/v1/chat.py:27`; `backend/app/agents/farm_agent.py:409`; `backend/app/agents/farm_agent.py:1060`. Dispatcher chọn một provider branch, không thấy hai loops cùng chạy cho một request. Hai hệ kiến trúc cùng tồn tại, chỉ hệ cũ nối API. SSE thực sự có frontend consumer; `orchestrator.stream_chat` chỉ chia chuỗi response thành words, không có nơi gọi ở API.

Runtime evidence: `evidence/traces/api-A.json` đến `api-J.json`, thật handler/FarmAgent/IntentRouter nhưng DB/auth/MCP/LLM mock; network none. Các mảng selected_skills, loaded_skill_files, guardrails_executed rỗng được tính từ profiler và file-read interception. Không hard-code để khẳng định absence. Azure branch mới static-reviewed, không live evaluated.

`evidence/traces/orchestrator-A.json`..`J` ghi calls/reads thực ở standalone orchestrator; body skill nạp vào local variable nhưng không đọc tiếp. No LLM calls trong orchestrator này; I malformed LLM tool-call không áp dụng kiến trúc này, không được dùng nó để xác thực Azure path.

WebSocket `/ws/chat` cũng dùng FarmAgent nhưng không truyền tool_context. Thiếu/invalid token vẫn vào anonymous session, từ đó fallback ADMIN. `evidence/traces/ws-anonymous.json` xác nhận quyền được cấp trong process cô lập; không thực thi tool.
