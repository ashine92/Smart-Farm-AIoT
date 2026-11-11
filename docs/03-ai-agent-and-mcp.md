# 03. Kiến Trúc AI Agent, Skills, Memory & Hybrid MCP

## 1. Động cơ `FarmAgent` (`backend/app/agents/farm_agent.py`)

`FarmAgent` xây dựng trên **Microsoft Semantic Kernel** (`semantic-kernel>=1.17.1`), đăng ký song song hai LLM providers:
- **Azure OpenAI** (`gpt-5` qua `AzureChatCompletion`).
- **Ollama Local LLM** (`qwen2.5:1.5b` / `qwen2.5:7b` qua `OllamaChatCompletion`, service_id `"ollama"`).

Người dùng có thể xem trạng thái và chuyển đổi nóng provider qua API `GET /api/v1/llm/status` và `POST /api/v1/llm/switch` ngay trên thanh tiêu đề của ứng dụng web.

## 2. Kiến trúc Định tuyến & Điều phối Đa tầng

```mermaid
flowchart LR
    Q["Truy vấn Người dùng"] --> PI["Kiểm tra Prompt Injection<br/>(AgentOrchestrator)"]
    PI --> IR["IntentRouter (Deterministic)<br/>Phân loại Intent & Lane"]
    IR -->|Lane: SIMPLE| H["Deterministic Handlers<br/>Gọi Tool + Template (<2s)"]
    IR -->|Lane: KNOWLEDGE| RAG["Knowledge Handler<br/>Hybrid RAG + NLG + Citations"]
    IR -->|Lane: COMPLEX| SK["SkillRouter -> SkillLoader<br/>Semantic Kernel / ReAct Loop"]
    IR -->|Lane: CHAT| LLM["LLM Direct Minimal Prompt"]
    H & RAG & SK --> RB["ResponseBuilder + Guardrails<br/>(Phân tách Evidence vs Inference)"]
```

### 2.1 `IntentRouter` & `CapabilityRegistry`
- **`IntentRouter`** (`backend/app/agents/intent_router.py`): Phân loại truy vấn vào hơn 30 `Intent` (thời tiết, telemetry hiện tại/lịch sử, danh sách/trạng thái/điều khiển thiết bị, cảnh báo, dự báo năng suất/môi trường, phân tích tưới FAO-56, tạo QR, xuất báo cáo, chẩn đoán ảnh, Notion/Google Drive/Gmail, VietGAP C.1–C.4) và ánh xạ vào 4 làn (`Lane`): `SIMPLE`, `KNOWLEDGE`, `COMPLEX`, `CHAT`.
- **`CapabilityRegistry`** (`backend/app/agents/capability_registry.py`): Khai báo trạng thái khả dụng (`ACTIVE`, `MOCK`, `SCAFFOLD`, `DISABLED`), danh sách tool yêu cầu, điều kiện tiên quyết (`preconditions`) và thông điệp từ chối trung thực nhằm ngăn mô hình tự bịa tính năng không tồn tại.

### 2.2 Hệ thống 13 Agent Skills (`backend/app/skills/` & `skill_registry.py`, `skill_router.py`, `skill_loader.py`)
Mỗi skill là một thư mục chứa `SKILL.md` với YAML frontmatter được validate path-traversal khi khởi tạo `SkillRegistry`:
- **Nông học & Canh tác**: `pineapple-md2-expert`, `irrigation-advisor`, `farm-scientific-advisor`, `pineapple-disease-diagnosis`, `disease-advisor`.
- **Dữ liệu & Tri thức**: `farm-data-acquisition`, `sensor-validation`, `weather-analysis`, `rag-evidence`, `farm-research`.
- **Hành động & Báo cáo**: `farm-controlled-actions`, `iot-control-safety`, `farm-report-automation`.

## 3. Hệ thống Bộ nhớ Dài hạn (`backend/app/memory/`)

Hỗ trợ 3 lớp bộ nhớ lưu trong PostgreSQL (`AgentMemory`, `SessionSummary`):
1. **Chat Summary (`summarizer.py`)**: Tóm tắt ngữ cảnh phiên trò chuyện dài.
2. **User & Farm Profile (`extractor.py`, `retriever.py`)**: Trích xuất thông tin trang trại, giống cây, thói quen vận hành.
3. **Procedural Memory (`policies.py`)**: Lưu quy trình/sở thích thao tác của người dùng.

Người dùng toàn quyền bật/tắt từng loại bộ nhớ và xóa dữ liệu cá nhân thông qua `/api/v1/memory` (`backend/app/api/v1/memory.py`).

## 4. Kiến trúc Hybrid MCP (`backend/app/mcp/`)

### 4.1 `ToolRegistry` & Execution Context (`mcp/core/`)
- `tool_registry` (`tool_registry.py`) quản lý schema JSON chuẩn của tất cả công cụ nội bộ và công cụ ngoài đồng bộ từ DB (`McpTool`, `ToolExecution`).
- `context.py` (`ToolExecutionContext`) truyền `user_id`, `role`, `farm_id`, `session_id` qua `contextvars` vào từng lần thực thi tool để cưỡng chế phạm vi dữ liệu trang trại (`_enforce_farm_scope`) và ghi log kiểm toán (`ToolExecution`).
- `mcp/search/` (`indexer.py`, `search_service.py`, `shortlist_builder.py`): Hỗ trợ tìm kiếm công cụ động (`system_search_tool.py`) khi số lượng tool lớn.

### 4.2 Danh mục 18 Module MCP Tools Nội bộ (`backend/app/mcp/tools/`)
- **IoT & Nông trại**: `database_tool.py` (cảm biến, thiết bị, cảnh báo, điều khiển bơm qua `DeviceCommandService`), `farm_tool.py`, `irrigation_tool.py`, `forecast_tool.py`.
- **Khí tượng & Tìm kiếm**: `weather_tool.py`, `web_search.py` (`ddgs`), `system_search_tool.py`, `system_tool.py`.
- **Tri thức & Tài liệu**: `rag_tool.py`, `document_tool.py`, `table_tool.py`, `toc_tool.py`.
- **Nghiệp vụ & Tiện ích**: `vietgap_tool.py`, `vision_tool.py`, `qr_tool.py`, `notification_tool.py`, `user_tool.py`, `filesystem_tool.py`.

### 4.3 MCP Server & Client Tích hợp Ngoài
- **STDIO MCP Server** (`backend/app/mcp/main.py` -> `core/server.py`): Dùng `mcp==1.29.1` (`Server("smartfarm-mcp")`, `stdio_server`) phơi bày `list_tools` và `call_tool` cho Claude Desktop / Cursor IDE.
- **Notion MCP Client** (`mcp/client/notion_client.py` + `services/notion_oauth_service.py`): Kết nối Official Hosted Streamable HTTP (`https://mcp.notion.com/mcp`) thông qua **OAuth 2.0 + PKCE (RFC 7636)** & Dynamic Client Registration, lưu kết nối theo từng user (`UserNotionConnection`).
- **Google Drive MCP & Gmail API** (`mcp/client/google_drive_client.py` + `services/google_oauth_service.py`, `gmail_notification_service.py`): Kết nối Official Hosted Drive MCP (`https://drivemcp.googleapis.com/mcp/v1`) và Gmail REST API thông qua OAuth 2.0 (`UserGoogleConnection`).

