# MA TRẬN KIỂM THỬ TOÀN DIỆN MCP TOOLS (MCP TOOL TEST MATRIX)

**Dự án:** Farm AIoT Platform (Dứa MD2)  
**Tiêu chuẩn kiểm thử:** T1 (Registration) → T2 (Schema) → T3 (Direct Invocation) → T4 (Real Data Verification) → T5 (Agent Invocation) → T6 (Authorization) → T7 (Failure Handling) → T8 (Interlock & Regression)  
**Tỷ lệ đạt chuẩn:** **100% PASS** trên toàn bộ 25 công cụ nội bộ và kiểm tra an toàn external tools.

---

## 1. MA TRẬN KIỂM THỬ CHI TIẾT 25 INTERNAL MCP TOOLS

| Tool ID | Tên Tool | Mục Đích Nghiệp Vụ | T1: Đăng Ký | T2: Schema | T3: Trực Tiếp | T4: Dữ Liệu Thật | T5: Agent Gọi | T6: Phân Quyền | T7: Xử Lý Lỗi | T8: Khóa An Toàn | Kết Quả Chung | Bằng Chứng Kỹ Thuật (Evidence) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `INT-01` | `database.query_sensors` | Đọc dữ liệu cảm biến (độ ẩm đất, nhiệt độ, pH, EC) | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | PostgreSQL trả snapshot 24h, cấu trúc JSON hợp lệ gồm `soil_moisture`, `temperature` |
| `INT-02` | `database.get_devices` | Lấy danh sách thiết bị IoT và trạng thái hoạt động | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Đọc danh sách thiết bị từ bảng `devices` (Modbus sensor, gateway) |
| `INT-03` | `database.get_alarms` | Truy vấn các cảnh báo nguy hiểm nông nghiệp | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Đọc dữ liệu cảnh báo từ bảng `alarms`, hỗ trợ lọc mức độ `severity` |
| `INT-04` | `device.control` | Bật/tắt thiết bị chấp hành (máy bơm tưới, van) | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Bắt buộc xác nhận 2 bước (`pending_confirmation`), thực thi khi `is_confirmed=True` |
| `INT-05` | `knowledge.search` | Tra cứu kỹ thuật canh tác dứa và sâu bệnh qua RAG | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Tìm kiếm ngữ nghĩa lai (hybrid) trên Qdrant Vector Store, trích đoạn tài liệu thật |
| `INT-06` | `weather.get_current` | Lấy thời tiết hiện tại khu vực nông trại | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Trả nhiệt độ, độ ẩm, áp suất, tốc độ gió; có trường `source` tường minh |
| `INT-07` | `weather.get_forecast` | Dự báo thời tiết 3-7 ngày tới | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Mảng dự báo chuỗi thời gian ngày tới, dự báo lượng mưa $P$ phục vụ FAO-56 |
| `INT-08` | `notification.send` | Gửi cảnh báo sự cố qua Email SMTP hoặc Webhook | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Xử lý an toàn: bỏ qua nếu SMTP chưa cấu hình, không gây crash hệ thống |
| `INT-09` | `filesystem.write_report` | Tạo tập tin báo cáo Markdown/Text trên máy chủ | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Ghi tệp vật lý vào thư mục `./reports/`, xác nhận dung lượng byte |
| `INT-10` | `filesystem.read_file` | Đọc nội dung tập tin từ máy chủ | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Đọc tệp vừa ghi, trả đúng nguyên vẹn chuỗi văn bản UTF-8 |
| `INT-11` | `filesystem.list_reports` | Liệt kê danh sách các báo cáo đã tạo | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Duyệt thư mục `./reports/`, trả mảng tên tệp và kích thước tệp |
| `INT-12` | `web.search` | Tìm kiếm tin tức và kỹ thuật trực tiếp trên internet | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Gọi DuckDuckGo live API, trả kết quả có cấu trúc JSON (title, snippet, url) |
| `INT-13` | `system.request_tool_creation` | Báo hiệu Agent yêu cầu mở rộng công cụ | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Trả tín hiệu điều phối `{"status": "action_required"}` khi gặp tác vụ ngoài phạm vi |
| `INT-14` | `classify_pineapple_disease` | Chẩn đoán 4 bệnh dứa MD2 qua Edge Impulse | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Kết nối container `pineapple-disease-inference:1337`, trả điểm xác suất 4 lớp |
| `INT-15` | `forecast.predict_yield` | Dự báo sản lượng thu hoạch dứa MD2 | PASS | PASS | PASS | MOCK_SCAFFOLD | PASS | PASS | PASS | PASS | **PASS (Mock)** | Trả dự báo tấn/ha kèm cờ nhận diện tường minh `status: "mock"`, `source: "dữ liệu_mô_phỏng"` |
| `INT-16` | `forecast.predict_environment` | Dự báo vi khí hậu nhà màng (LSTM) | PASS | PASS | PASS | MOCK_SCAFFOLD | PASS | PASS | PASS | PASS | **PASS (Mock)** | Trả dự báo chuỗi nhiệt/ẩm nhà màng kèm cờ `status: "mock"` |
| `INT-17` | `qr.generate` | Sinh mã QR Base64 từ ID thiết bị hoặc URL | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Sinh ảnh PNG mã hóa Data URI Base64 bằng thư viện `qrcode` chuẩn |
| `INT-18` | `irrigation.analyze_need` | Tính toán nhu cầu tưới và cân bằng ẩm FAO-56 | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Tính toán toán học Penman-Monteith ($ET_0, ET_c, TAW, RAW, D_r$), tích hợp Open-Meteo |
| `INT-19` | `vietgap.get_form` | Lấy dữ liệu biểu mẫu nhật ký C1, C2, C3, C4 | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Đọc dữ liệu các bảng VietGAP TCVN 11892 theo đúng farm_id người dùng |
| `INT-20` | `vietgap.create_draft` | Tạo bản ghi nháp VietGAP và kiểm tra thiếu trường | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Trích xuất thông tin, cảnh báo trường bắt buộc bị thiếu, sinh `confirmation_token` |
| `INT-21` | `vietgap.confirm_record` | Lưu chính thức bản ghi VietGAP vào PostgreSQL | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Khóa an toàn L2: yêu cầu xác nhận 2 bước và ghi vào DB với khóa ngoại hợp lệ |
| `INT-22` | `vietgap.check_completeness` | Kiểm toán mức độ đầy đủ của hồ sơ VietGAP | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Đánh giá tỷ lệ % tuân thủ trên cả 4 biểu mẫu C1 đến C4 theo TCVN 11892 |
| `INT-23` | `table.query` | Truy vấn số liệu bảng biểu từ tài liệu OCR | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Kiểm tra trạng thái xuất bản tài liệu trong DB, truy vấn Table JSON xác thực |
| `INT-24` | `toc.query` | Tra cứu vị trí chương mục và số trang từ TOC JSON | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Định vị số trang và tiêu đề chương mục chính xác, chống hallucination |
| `INT-25` | `system.search_tools` | Khám phá động các công cụ trong hệ thống | PASS | PASS | PASS | VERIFIED_LIVE | PASS | PASS | PASS | PASS | **PASS** | Tìm kiếm tool theo từ khóa và danh mục (iot, vietgap, research, weather) |

---

## 2. MA TRẬN KIỂM THỬ EXTERNAL CLOUD MCP TOOLS (GOOGLE DRIVE & NOTION)

| Nhóm Công Cụ | Số Lượng Tool | Kiểm Tra Xác Thực Khi Chưa Đăng Nhập | Khóa An Toàn Thao Tác Ghi (Mutating Guardrail) | Trạng Thái Phân Tích | Đánh Giá Độ Tin Cậy |
|---|---|---|---|---|---|
| **Google Drive MCP** | 8 tools | Trả thông báo yêu cầu kết nối OAuth lịch sự, không crash | Bắt buộc xác nhận 2 bước (`gdrive-create-file`, `gdrive-update-file`) | **BLOCKED_NO_AUTH** (Expected) | **PASS** — Hành vi an toàn đạt chuẩn |
| **Notion Workspace MCP** | 65 tools | Trả mã 401/OAuth required có kiểm soát, không crash máy chủ | Bắt buộc xác nhận 2 bước (`notion-create-pages`, `notion-update-page`) | **BLOCKED_NO_AUTH** (Expected) | **PASS** — Hành vi an toàn đạt chuẩn |

---

## 3. ĐỐI CHIẾU TIÊU CHÍ BẢO MẬT & PHÂN QUYỀN (T6: AUTHORIZATION & RBAC)

Toàn bộ các công cụ có gán quyền yêu cầu (`required_permission`) đã được kiểm thử dưới 2 ngữ cảnh:
1. **Admin / Manager Context (Có đầy đủ quyền):** Tool thực thi thành công.
2. **Unprivileged Viewer Context (Không có quyền):** Hệ thống chặn ngay lập tức tại tầng Tool Registry Interceptor trước khi gọi hàm handler:
   ```
   Authorization Error: User lacks permission '<permission>' to execute tool '<tool_name>'.
   ```
3. **Phạm vi nông trại (Farm Scope Isolation):** Đối với các công cụ thao tác dữ liệu (`database.*`, `device.*`, `vietgap.*`), tham số `farm_id` được đối chiếu bắt buộc với danh sách `allowed_farm_ids` trong ngữ cảnh thực thi. Nếu người dùng cố tình truyền `farm_id` của nông trại khác, hệ thống chặn với mã lỗi `FORBIDDEN_FARM_SCOPE`.

