# Báo Cáo Kiểm Toán Kiến Trúc Hệ Thống (Architecture Audit Report)
**Smart Farm AIoT — Farm AI Agent, Tool Registry & Human-In-The-Loop**

---

## 1. Hiện Trạng Hệ Thống (AS-IS Architecture)

Hệ thống **Smart Farm AIoT** hiện sở hữu hai tầng công cụ chạy song song:
1. **MCP Core Tool Registry (`app.mcp.core.tool_registry.py`):** 
   - Đăng ký và quản lý 20 công cụ (Tools) bao gồm cả công cụ nội bộ (Internal) và kết nối ngoài (External MCP như Google Drive, Notion).
   - Tích hợp ghi nhận nhật ký vào database (`mcp_tool_executions`), khử thông tin nhạy cảm (`_redact_sensitive`), cơ chế xác nhận 2 bước sơ khởi (`PendingAction`).
2. **Standardized Tool Wrappers (`app.tools/`):**
   - Chứa các class độc lập: `FAO56Tool`, `IoTControlTool`, `RAGTool`, `SensorTool`, `WeatherTool`, `TableQATool`.
   - Các class này wrap lại hoặc gọi trực tiếp vào các service lõi, trả về `StandardizedToolResult`.

### Luồng Thực Thi Hiện Tại (AS-IS Flow):
```mermaid
graph TD
    UserQuery[User Query / API / Chatbot] --> SkillRouter[SkillRouter: Rule / Regex matching]
    SkillRouter --> LoadSkill[SkillLoader: Tải SKILL.md]
    LoadSkill --> Orchestrator[AgentOrchestrator: _execute_*_workflow]
    Orchestrator --> AppTools[Tầng app.tools: Wrappers]
    AppTools --> Interlock[IoTSafetyInterlock / FAO56 / Qdrant]
    AppTools -. Gọi lặp hoặc tách rời .-> MCPRegistry[app.mcp.core.tool_registry]
    MCPRegistry --> ThingsBoard[ThingsBoard RPC / Postgre / OpenMeteo]
```

### Các Vấn Đề Kiến Trúc & Lỗ Hổng Phát Hiện Qua Audit:
1. **Trùng Lặp Công Cụ (Duplication):**
   - `knowledge.search` (MCP Tool) và `RAGTool.search_knowledge` (app/tools) gọi cùng engine Qdrant / Hybrid BGE-M3.
   - `weather.get_current` / `weather.get_forecast` (MCP Tool) và `WeatherTool` (app/tools) gọi cùng Open-Meteo adapter.
   - `database.query_sensors` (MCP Tool) và `SensorTool` (app/tools) cùng truy vấn ThingsBoard Telemetry.
2. **HITL Chưa Bao Phủ Toàn Bộ Điểm Vào (Incomplete Enforcement Boundary):**
   - Cơ chế `IoTSafetyInterlock` và `action_confirmation` chủ yếu nằm trong `IoTControlTool` và `tool_registry.execute`. Nếu một API endpoint hoặc background worker gọi trực tiếp service hoặc ThingsBoard client, cơ chế phê duyệt có nguy cơ bị bypass.
3. **Phân Tán Kỹ Năng (Fragmented Skills):**
   - Hệ thống có 7 thư mục kỹ năng nhưng phân bổ không đồng đều, thiếu 6 Kỹ Năng Chuẩn Hóa cấp nghiệp vụ (Research, Data Acquisition, Scientific Advisor, Disease Diagnosis, Report Automation, Controlled Actions).

---

## 2. Kiến Trúc Mục Tiêu Chuẩn Hóa (TO-BE Architecture)

```mermaid
graph TD
    subgraph "Clients & Ingress"
        UI[Web Dashboard / Chat]
        API[FastAPI Endpoints]
        Cron[Scheduled Tasks / Workers]
    end

    subgraph "Agent & Skills Layer (Standardized 6 Skills)"
        S01[S01: farm-research]
        S02[S02: farm-data-acquisition]
        S03[S03: farm-scientific-advisor]
        S04[S04: pineapple-disease-diagnosis]
        S05[S05: farm-report-automation]
        S06[S06: farm-controlled-actions]
    end

    subgraph "Centralized Execution & Security Boundary"
        STR[Centralized Shared Tool Registry<br/>(Validation + RBAC + Alias Resolution)]
        PolicyEngine[HITL Policy Engine<br/>L0: Auto | L1: Conditional | L2: Human Appr | L3: Enhanced]
        ApprovalGateway[Backend Approval Gateway<br/>(Atomic Token + Hash + Device Binding + Expiry)]
    end

    subgraph "Physical & External Execution"
        IoTExecutor[Hardware / ThingsBoard RPC Safe Executor]
        RAGExecutor[Qdrant Hybrid RAG & Table QA Engine]
        CloudExecutor[Open-Meteo / Google Drive / Notion]
    end

    UI --> S01 & S02 & S03 & S04 & S05 & S06
    API --> STR
    Cron --> STR

    S01 & S02 & S03 & S04 & S05 & S06 --> STR
    STR --> PolicyEngine
    PolicyEngine -- "L0 (Read-Only)" --> RAGExecutor & CloudExecutor
    PolicyEngine -- "L1-L3 (Action/Side-Effect)" --> ApprovalGateway
    ApprovalGateway -- "Approved & Verified" --> IoTExecutor
```

---

## 3. Bốn Nguyên Tắc Thực Thi Cốt Lõi

1. **Single Entry Point (Điểm Thực Thi Duy Nhất):** Tất cả các công cụ bắt buộc phải qua `tool_registry.execute()`, áp dụng RBAC và Policy Engine trước khi chạm tới tầng tài nguyên.
2. **Backend-Enforced HITL:** Token phê duyệt gắn chặt với `user_id`, `farm_id`, `device_id`, băm tham số `param_hash`, giới hạn thời gian (TTL = 5 phút), tiêu thụ một lần (Single-use Atomic Consumption).
3. **Multi-Skill Reusability:** Cùng một Tool (ví dụ `database.query_sensors` hoặc `weather.get_current`) được dùng chung giữa S02 (Data Acquisition) và S03 (Scientific Advisor) mà không nhân bản mã nguồn.
4. **Physical Feedback Separation:** Phân định rõ trạng thái `COMMAND_SENT` (mới gửi lệnh qua mạng) và `DEVICE_CONFIRMED` (cảm biến xác nhận trạng thái thực tế).
