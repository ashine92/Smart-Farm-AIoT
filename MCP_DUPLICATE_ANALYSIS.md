# BÁO CÁO PHÂN TÍCH & LOẠI BỎ CÔNG CỤ TRÙNG LẶP (MCP DUPLICATE ANALYSIS)

**Chuyên viên:** Principal AI Agent Engineer & MCP Protocol Specialist  
**Ngày thực hiện:** 05/11/2026  
**Dự án:** Smart Farm AIoT Platform (Dứa MD2)

---

## 1. NGUYÊN TẮC ĐÁNH GIÁ TƯƠNG ĐƯƠNG CHỨC NĂNG (DEDUPLICATION PRINCIPLES)

Theo tiêu chuẩn kiểm toán MCP nghiêm ngặt, **không bao giờ kết luận hai tool trùng lặp chỉ dựa trên sự tương đồng về tên gọi**. Hai công cụ chỉ được coi là trùng lặp chức năng khi và chỉ khi thỏa mãn đầy đủ các tiêu chí đối chiếu kỹ thuật:
1. **Năng lực nghiệp vụ (Business Capability):** Cung cấp cùng một giá trị nghiệp vụ cho Agent.
2. **Phạm vi dữ liệu (Data Scope):** Cùng tác động hoặc truy vấn trên cùng một tập đối tượng/nguồn dữ liệu.
3. **Mô hình đầu vào (Input Parameters):** Tham số cốt lõi tương đương về mặt ngữ nghĩa.
4. **Hợp đồng đầu ra (Output Contract):** Định dạng dữ liệu và lược đồ trả về tương thích.
5. **Cơ chế xác thực & Phân quyền (Authorization & Permissions):** Cùng áp dụng chung chính sách bảo mật.
6. **Tác dụng phụ (Side Effects):** Cùng là Read-Only hoặc cùng có nguy cơ thay đổi trạng thái hệ thống.
7. **Bản chất lời gọi (Invocation Semantics):** Mã nguồn thực tế gọi lại cùng một API/Engine hoặc một bên là vỏ bọc (wrapper) của bên kia.

---

## 2. MA TRẬN ĐỐI CHIẾU CHỨC NĂNG (FUNCTIONAL EQUIVALENCE MATRIX)

| Cặp Công Cụ So Sánh | Năng Lực Nghiệp Vụ | Nguồn Dữ Liệu / Endpoint | Tham Số Đầu Vào | Tác Dụng Phụ | Kết Luận Kỹ Thuật | Hành Động Xử Lý |
|---|---|---|---|---|---|---|
| `classify_pineapple_disease`<br>vs<br>`vision.detect_disease` | Nhận dạng 4 loại bệnh dứa MD2 (Fusarium, Healthy, Leaf Blight, Mealybug Wilt) qua Edge Impulse | Cùng gọi `pineapple-disease-inference:1337/api/info` và endpoint suy luận | `image_url`, `image_data`, `farm_id`, `crop_type` | Cả hai: `READ_ONLY` | **TRÙNG LẶP 100% (WRAPPER CODE)** | **Chọn `classify_pineapple_disease` làm Canonical Tool. Đăng ký `vision.detect_disease` làm Alias chính thức.** |
| `filesystem.write_report`<br>vs<br>`gdrive-create-file`<br>vs<br>`notion-create-pages` | Tạo báo cáo / lưu trữ tài liệu | `filesystem`: `./reports/`<br>`gdrive`: Google Drive Cloud<br>`notion`: Notion Database | Khác biệt cấu trúc lưu trữ và metadata | Cả 3: `WRITE` (Khác phạm vi đích) | **KHÔNG TRÙNG LẶP**<br>(Khác Provider, khác Destination, khác Auth Scope) | Giữ nguyên cả 3 công cụ độc lập |
| `knowledge.search`<br>vs<br>`table.query`<br>vs<br>`toc.query` | Tra cứu tri thức tài liệu kỹ thuật dứa | `knowledge`: Qdrant Vector Embeddings<br>`table`: Structured Table JSON<br>`toc`: Structured TOC JSON | `knowledge`: Semantic Query<br>`table`: Bảng / Cột / Lookup<br>`toc`: Mục lục / Chương / Số mục | Cả 3: `READ_ONLY` | **KHÔNG TRÙNG LẶP**<br>(Kiến trúc RAG đa phương thức bổ trợ lẫn nhau, giải quyết Hallucination số liệu và mục lục) | Giữ nguyên cả 3 công cụ |
| `vietgap.get_form`<br>vs<br>`vietgap.create_draft`<br>vs<br>`vietgap.confirm_record`<br>vs<br>`vietgap.check_completeness` | Quản lý nhật ký VietGAP Phụ lục C | Cùng thao tác cơ sở dữ liệu VietGAP | Khác biệt hoàn toàn theo 4 giai đoạn vòng đời bản ghi | `get_form`: L0 Read<br>`create_draft`: L1 Draft<br>`confirm_record`: L2 Write<br>`check_completeness`: L0 Audit | **KHÔNG TRÙNG LẶP**<br>(Tách biệt nghiêm ngặt giữa khâu xem, tạo nháp an toàn, duyệt chính thức 2 bước, và kiểm toán độ đầy đủ) | Giữ nguyên quy trình 4 bước |
| `weather.get_current`<br>vs<br>`weather.get_forecast` | Thời tiết | OpenWeatherMap / Open-Meteo | `current`: Tức thời<br>`forecast`: Dự báo 3-7 ngày | Cả hai: `READ_ONLY` | **KHÔNG TRÙNG LẶP**<br>(Một bên là dữ liệu quá khứ/hiện tại, một bên là mô hình dự báo tương lai) | Giữ nguyên cả 2 |
| `forecast.predict_yield`<br>vs<br>`forecast.predict_environment` | Dự báo AI/ML | `predict_yield`: Mô hình XGBoost sản lượng (tấn/ha)<br>`predict_environment`: Mô hình LSTM vi khí hậu nhà màng (nhiệt/ẩm) | `predict_yield`: Cây trồng, ngày thu hoạch<br>`predict_environment`: Số giờ tới (hours_ahead) | Cả hai: `READ_ONLY` (Mock Scaffold) | **KHÔNG TRÙNG LẶP**<br>(Khác bài toán nghiệp vụ học máy, khác tính chất bài toán hồi quy vs chuỗi thời gian) | Giữ nguyên cả 2 |
| `system.search_tools`<br>vs<br>`system.request_tool_creation` | Quản trị khả năng Agent | In-memory Registry & Tool Catalog | `search_tools`: Tìm tool đã có<br>`request_tool_creation`: Báo hiệu thiếu tool | Cả hai: `ADMINISTRATION` | **KHÔNG TRÙNG LẶP**<br>(Một bên tìm kiếm chủ động, một bên kích hoạt cơ chế tự thích ứng khi không có công cụ) | Giữ nguyên cả 2 |

---

## 3. PHÂN TÍCH CHUYÊN SÂU TRƯỜNG HỢP TRÙNG LẶP: `classify_pineapple_disease` & `vision.detect_disease`

### 3.1. Bằng chứng kỹ thuật về sự trùng lặp (Technical Evidence)
Khi khảo sát tập tin `backend/app/mcp/tools/vision_tool.py`:
- Dòng 105: Định nghĩa hàm xử lý gốc `async def classify_pineapple_disease(...)` tích hợp trực tiếp với Edge Impulse Docker Client (`pineapple-disease-inference:1337`).
- Dòng 166: Định nghĩa hàm vỏ bọc:
  ```python
  async def detect_disease(
      image_url: str,
      crop_type: Optional[str] = None,
      **kwargs: Any,
  ) -> MCPToolResult:
      """Backwards-compatible wrapper delegating to classify_pineapple_disease."""
      return await classify_pineapple_disease(
          image_url=image_url,
          crop_type=crop_type or "Ananas comosus cv. MD2",
      )
  ```
- Dòng 216 (trước refactor): Đăng ký cả hai tool riêng biệt vào `tool_registry`:
  - `tool_registry.register(name="classify_pineapple_disease", ...)`
  - `tool_registry.register(name="vision.detect_disease", ...)`

### 3.2. Hệ quả tiêu cực của việc đăng ký trùng lặp:
1. **Ô nhiễm Catalog công cụ:** Khi Agent hoặc LLM thực hiện Dynamic Tool Discovery (`system.search_tools`), cả 2 công cụ cùng xuất hiện trong ngữ cảnh prompt, làm phân tán sự chú ý của mô hình và tăng chi phí token.
2. **Không đồng bộ Schema:** Tool `classify_pineapple_disease` hỗ trợ `image_id`, `image_url`, `image_data` (Base64), `farm_id`, `zone_id`, trong khi `vision.detect_disease` chỉ khai báo `image_url`, khiến các lời gọi truyền Base64 hoặc `image_id` qua `vision.detect_disease` dễ bị lỗi xác thực Schema.

### 3.3. Giải pháp chuẩn hóa (Canonicalization & Alias Strategy):
1. **Lựa chọn Canonical Tool:** Chọn `classify_pineapple_disease` làm tên chính thức vì:
   - Mô tả chính xác đối tượng nghiên cứu (Cây dứa MD2).
   - Input schema đầy đủ và linh hoạt nhất.
   - Trực tiếp liên kết với backend inference Edge Impulse.
2. **Cơ chế Alias không mất dữ liệu:**
   - Hệ thống `ToolRegistry` đã có sẵn cơ chế `aliases`:
     ```python
     tool_registry.register(
         name="classify_pineapple_disease",
         aliases=["vision.detect_disease"],
         ...
     )
     ```
   - Khi bất kỳ module cũ, API bên ngoài, hoặc kịch bản kiểm thử gọi `tool_registry.get_tool("vision.detect_disease")` hoặc `tool_registry.execute("vision.detect_disease", ...)`, Registry tự động phân giải (`resolve_name`) về `classify_pineapple_disease` trong $O(1)$.
3. **Cập nhật Capability Registry:**
   - Trong `backend/app/agents/capability_registry.py`, cập nhật `tools=["classify_pineapple_disease"]` và nâng cấp trạng thái lên `CapabilityStatus.ACTIVE`.

---

## 4. CAM KẾT AN TOÀN DỮ LIỆU & TƯƠNG THÍCH NGƯỢC (ZERO-LOSS GUARANTEE)

1. **Không xóa cấu hình người dùng:** Toàn bộ bảng cơ sở dữ liệu `mcp_tools`, `user_notion_connections`, `user_google_connections` được bảo toàn nguyên vẹn.
2. **Không xóa Secrets hay Tokens:** Mọi OAuth Client Secret, Access Token, Refresh Token được giữ nguyên.
3. **Bảo toàn lịch sử gọi tool:** Toàn bộ bản ghi bảng `tool_executions` trong quá khứ không bị chỉnh sửa hay xóa bỏ.
4. **Không loại bỏ các công cụ bị Block do Auth:** Các công cụ Notion và Google Drive đang ở trạng thái `BLOCKED_NO_AUTH` được giữ nguyên trong cơ sở dữ liệu để sẵn sàng hoạt động ngay khi người dùng hoàn tất đăng nhập tài khoản cá nhân.

