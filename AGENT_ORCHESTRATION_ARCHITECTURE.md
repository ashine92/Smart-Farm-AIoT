# KIẾN TRÚC ĐIỀU PHỐI ĐẠI LÝ AI (AGENTIC TOOL ORCHESTRATION ARCHITECTURE)
## Smart Farm AIoT System — Autonomous Agent, Zero-Trust Human Approval & Workflow Trace

---

## 1. TỔNG QUAN HỆ THỐNG (SYSTEM OVERVIEW)

Hệ thống **Farm AI Agent** được thiết kế theo mô hình **Agentic Autonomous Orchestration** kết hợp với cơ chế **Zero-Trust Human-in-the-Loop (HITL) Security** và chuẩn giao thức **Model Context Protocol (MCP)**. 

Thay vì buộc người dùng phải chọn công cụ thủ công (manual tool selection) qua các dropdown/checklist giao diện, hệ thống chuyển giao toàn quyền khám phá công cụ (Tool Discovery) cho Farm AI Agent, đồng thời thiết lập các chốt an toàn nghiêm ngặt ở tầng backend nhằm đảm bảo tính toàn vẹn, bảo mật và an toàn nông học.

```
+--------------------------------------------------------------------------------------------------+
|                                    USER QUERY / NATURAL LANGUAGE                                 |
+--------------------------------------------------------------------------------------------------+
                                                 │
                                                 ▼
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                        INTENT ROUTER & CONTEXT                                   |
|   - Multi-Turn Entity Extraction (farm_id, device_identifier, soil_moisture, metric, duration)   |
|   - Agronomic Synonyms Matching (bơm tưới, độ ẩm đất, rầy mềm, bệnh héo Wilt, VietGAP C.1-C.4)  |
|   - Ambiguity Detection -> Multi-turn Clarification Invariant                                    |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
                                                 │
                                                 ▼
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                DYNAMIC TOOL DISCOVERY & RANKING                                  |
|   - Role-Based Access Control (RBAC Pre-Filter: VIEWER, FARMER, FARM_MANAGER, ADMIN)             |
|   - BM25 + Agronomic Vector Similarity Search                                                    |
|   - Dynamic Shortlist Injection (Top-k relevant tools, bounded prompt context)                   |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
                                                 │
                                                 ▼
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                   RISK CLASSIFICATION ENGINE                                     |
|   ├── LOW      : Read-only Telemetry, Local Search, Open-Meteo Weather                           |
|   ├── MEDIUM   : Web Search, Agronomic Draft Generation                                         |
|   ├── HIGH     : Pump / Actuator RPC, Google Drive / Notion Write, Access Changes                |
|   └── CRITICAL : Bulk Deletion, Factory Reset, Destructive Configurations                        |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
                                                 │
                    ┌────────────────────────────┴───────────────────────────┐
                    │                                                        │
          [LOW / MEDIUM Risk]                                      [HIGH / CRITICAL Risk]
                    │                                                        │
                    ▼                                                        ▼
+──────────────────────────────────────+             +─────────────────────────────────────────────+
|       DIRECT SAFE EXECUTION          |             |       HUMAN-IN-THE-LOOP APPROVAL CARD       |
|   - Query Sensors / Weather / RAG    |             |   - Action ID + Parameter SHA-256 Hash      |
|   - Latency & Provenance Logging     |             |   - 8-Point Structured Explanation Modal (i)|
+──────────────────────────────────────+             |   - 5-Minute TTL + Strict Identity Binding  |
                    │                                +─────────────────────────────────────────────+
                    │                                                        │
                    │                                 ┌──────────────────────┴─────────────────────┐
                    │                                 │ [Approve]                                  │ [Decline]
                    │                                 ▼                                            ▼
                    │             +───────────────────────────────────────+    +───────────────────────────+
                    │             |     ATOMIC SINGLE-USE EXECUTION       |    |  PERMANENT SAFE LOCKOUT   |
                    │             |   - Status: CONSUMED                  |    |  - Status: DECLINED       |
                    │             |   - Hardware RPC Dispatched           |    |  - Zero RPC Dispatch      |
                    │             +───────────────────────────────────────+    +───────────────────────────+
                    │                                 │                                            │
                    └─────────────────────────────────┼────────────────────────────────────────────┘
                                                      │
                                                      ▼
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                RESPONSE SYNTHESIS & WORKFLOW TRACE                               |
|   - Clean Natural Language Synthesis (Vietnamese Agronomic Terminology)                          |
|   - Provenance Tracking: ThingsBoard, PostgreSQL, Open-Meteo, Qdrant RAG, Notion, Google Drive   |
|   - Collapsible Workflow Trace: Waterfall Latency Gantt + Step-by-Step Status Verification       |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 2. LOẠI BỎ TOOL SELECTION THỦ CÔNG (MANUAL TOOL SELECTION DEPRECATION)

### 2.1. Vấn đề của cách tiếp cận cũ
- Giao diện cũ yêu cầu người dùng phải tự đánh dấu các tool trong dropdown trước khi hỏi.
- Gây quá tải nhận thức cho kỹ sư nông nghiệp và nông dân.
- Frontend quyết định danh sách tool gửi xuống backend, tiềm ẩn nguy cơ bảo mật nếu client bị can thiệp.

### 2.2. Giải pháp Autonomous Orchestration
1. **Frontend Clean-up:** Xóa bỏ hoàn toàn picker `selectedTools` trong `Chat.jsx`. Giao diện hiển thị huy hiệu trạng thái: `MCP Tools: Tự động điều phối`.
2. **Backend Shortlisting:** Khi không nhận `selected_tools` từ client, `FarmAgent` kích hoạt `tool_shortlist_builder.get_shortlist()` để tìm kiếm, xếp hạng và chọn lọc các công cụ tối ưu nhất cho truy vấn.
3. **Preservation:** Không xóa bất kỳ công cụ nào trong Tool Registry, bảo toàn 100% trang Quản lý MCP (`/mcp`) cho Quản trị viên để cấu hình enable/disable công cụ và quản lý OAuth Tokens.

---

## 3. PIPELINE ĐIỀU PHỐI CÔNG CỤ (TOOL DISCOVERY & EXECUTION PIPELINE)

Quy trình xử lý truy vấn 11 bước:

1. **User Query Ingestion:** Tiếp nhận câu hỏi tự nhiên từ người dùng (Web UI, Mobile, hoặc API).
2. **Input Guardrails Check:** Kiểm tra an toàn prompt chống Jailbreak, Prompt Injection, System Override.
3. **Intent & Entity Extraction:** Phân tích ngữ định, trích xuất thực thể nông học: mã thiết bị (`PUMP_MD2_01`), thông số độ ẩm đất (`soil_moisture`), thời gian (`24h`), phạm vi trang trại (`farm_id`).
4. **Context & Multi-Turn State Resolution:** Nạp lịch sử phiên hội thoại, hồ sơ trang trại (`Farm Profile`) và bộ nhớ dài hạn (`Memory Context`).
5. **RBAC Filtering:** Lọc danh sách công cụ theo quyền hạn vai trò người dùng hiện tại (`VIEWER`, `FARMER`, `FARM_MANAGER`, `ADMIN`).
6. **Tool Search & Ranking:** Tìm kiếm ngữ nghĩa BM25 + Semantic Matching trên bảng `mcp_tools` kết hợp từ đồng nghĩa nông học.
7. **Shortlist Injection:** Chọn lọc top $k$ công cụ phù hợp nhất đưa vào ngữ cảnh thực thi của LLM/Planner.
8. **Risk Level Classification:** Phân loại rủi ro theo 4 cấp độ: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
9. **Zero-Trust HITL Interception:** Nếu công cụ thuộc nhóm rủi ro cao hoặc có cờ `requires_confirmation = True`, hệ thống phát hành mã xác nhận bảo mật (`PendingAction`) và tạm dừng phát xung điều khiển.
10. **Execution & Agronomic Interlock Evaluation:** Nếu được phê duyệt, kiểm tra khóa liên động vật lý (ví dụ: độ ẩm $\ge 38\%$ chặn tưới chống úng rễ) trước khi phát lệnh RPC qua ThingsBoard Gateway.
11. **Response Synthesis & Workflow Trace Emission:** Tổng hợp câu trả lời kèm khối dữ liệu truy vết `[AGENT_TRACE]` phục vụ Observability.

---

## 4. QUẢN LÝ ĐA NGUỒN DỮ LIỆU & TRUY XUẤT (MULTI-SOURCE RETRIEVAL)

Farm AI Agent tích hợp và quản lý nguồn gốc dữ liệu (`Data Provenance`) minh bạch:

| Nguồn Dữ Liệu | Giao thức / Adapter | Mục Đích Sử Dụng | Mức Độ Rủi Ro Mặc Định |
|---|---|---|---|
| **ThingsBoard Telemetry** | REST API / Websocket / MQTT | Đọc cảm biến đất, nhiệt độ, EC, pH thời gian thực | `LOW` |
| **ThingsBoard RPC Gateway** | Two-Way RPC Call | Phát lệnh đóng/ngắt rơ le máy bơm, van điện từ | `HIGH` (Bắt buộc HITL) |
| **PostgreSQL Database** | SQLAlchemy AsyncSession | Truy vấn danh mục thiết bị, lịch sử cảnh báo, VietGAP C.1-C.4 | `LOW` / `MEDIUM` |
| **Open-Meteo Weather API** | HTTP Client REST | Dự báo nhiệt độ, bức xạ mặt trời, lượng mưa mô hình FAO-56 | `LOW` |
| **Qdrant Vector DB (RAG)** | Qdrant gRPC / REST | Truy xuất sổ tay kỹ thuật dứa MD2, quy chuẩn VietGAP, sâu bệnh | `LOW` |
| **Notion Cloud MCP** | Notion REST API + OAuth 2.0 | Đồng bộ nhật ký canh tác, chia sẻ báo cáo lên Workspace số | `HIGH` (Ghi) / `LOW` (Đọc) |
| **Google Drive MCP** | Google Drive API + OAuth 2.0 | Lưu trữ tài liệu xuất, biên bản kiểm tra, ảnh viễn thám | `HIGH` (Ghi) / `LOW` (Đọc) |
| **Edge Impulse Model** | Docker / REST Inference | Phân loại bệnh héo chồi Wilt, thối tim, đốm lá qua ảnh chụp | `LOW` |
| **DuckDuckGo Search** | Search API | Tra cứu giá nông sản thị trường, kỹ thuật canh tác mở rộng | `MEDIUM` |

---

## 5. CƠ CHẾ BẢO MẬT PHÊ DUYỆT ZERO-TRUST (HITL SECURITY INVARIANTS)

1. **Anti-Replay Attack Protection:** Mỗi `action_id` chỉ được kích hoạt một lần duy nhất. Trạng thái chuyển đổi nguyên tử: `PENDING` $\rightarrow$ `CONSUMED`. Mọi lần gọi thứ 2 đều bị chặn.
2. **Parameter Hash Integrity:** Tham số được băm theo chuẩn SHA-256 (`param_hash`). Bất kỳ sự thay đổi nào đối với tham số đã đăng ký đều dẫn đến lỗi `Phát hiện giả mạo tham số`.
3. **Strict Expiration (TTL):** Mã xác nhận có thời hạn hiệu lực tối đa 5 phút. Quá thời gian này, token tự động chuyển sang `EXPIRED`.
4. **Decline Lockout Invariant:** Khi người dùng nhấn "Từ chối", hệ thống chuyển trạng thái sang `DECLINED` kèm lý do từ chối. Lệnh này bị vô hiệu hóa vĩnh viễn và không một tiến trình nào có thể kích hoạt lại.
5. **Identity & Scope Binding:** Token bị ràng buộc với `user_id` và `farm_id`. Người dùng B không thể xác nhận lệnh của Người dùng A; lệnh trang trại X không thể áp dụng cho trang trại Y.

---

## 6. KHUNG GIẢI TRÌNH 8 TIÊU CHÍ (8-POINT EXPLANATION FRAMEWORK)

Khi xuất hiện yêu cầu phê duyệt, người dùng có thể nhấp vào biểu tượng `(i)` để mở modal giải trình chuyên sâu:
1. **Tại sao AI Agent muốn thực hiện thao tác này?** (`why`)
2. **Thao tác này sẽ làm gì?** (`what`)
3. **Các tham số được truyền vào chi tiết** (`params`)
4. **Thay đổi trạng thái hệ thống** (`state_changes`)
5. **Rủi ro tiềm ẩn nếu phê duyệt** (`risk_if_approved`)
6. **Hậu quả nếu người dùng từ chối** (`consequences_if_declined`)
7. **Khả năng hoàn tác** (`reversibility`)
8. **Phương án thay thế khả thi** (`alternatives`)

---

## 7. ĐẶC TẢ WORKFLOW TRACE GIAO DIỆN

Workflow Trace được hiển thị ở cuối mỗi bong bóng tin nhắn của Trợ lý AI:
- **Biểu đồ Waterfall Gantt:** Trực quan hóa độ trễ từng bước gọi công cụ (ms).
- **Danh sách tiến trình từng bước:**
  - Số thứ tự bước (Bước 1, Bước 2...).
  - Canonical Tool Name.
  - Huy hiệu trạng thái: `PASS`, `RUNNING`, `FAIL`, `SKIPPED`, `BLOCKED`, `DECLINED`, `CANCELLED`.
  - Nguồn gốc dữ liệu (`data_source`).
  - Tóm tắt tham số đầu vào.
  - Thời gian thực thi (`duration_ms`).
- **An toàn thông tin:** Tuyệt đối không để lộ System Prompt, Chain-of-Thought nội bộ hay thông tin bí mật máy chủ.

