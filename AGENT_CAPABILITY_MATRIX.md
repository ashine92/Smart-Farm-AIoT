# MA TRẬN ĐÁNH GIÁ NĂNG LỰC FARM AI AGENT (AGENT CAPABILITY MATRIX)

## 1. TỔNG QUAN NĂNG LỰC
Hệ thống Farm AI Agent được kiểm định theo 5 nhóm năng lực cốt lõi đối với hệ sinh thái Nông nghiệp Thông minh AIoT (Canh tác dứa MD2 & Queen, chuẩn VietGAP TCVN 11892-1:2026):
- **Capability A**: Tư vấn canh tác & chẩn đoán sâu bệnh (MD2 / Queen).
- **Capability B**: Tra cứu tri thức chuyên ngành & RAG Provenance.
- **Capability C**: Giám sát dữ liệu IoT & Trạm quan trắc ThingsBoard.
- **Capability D**: Quản lý thiết bị & Kiểm soát an toàn cơ cấu chấp hành (Pump / Valve Actuation).
- **Capability E**: Hỗ trợ ra quyết định tưới (Mô hình khoa học FAO-56 & Khí tượng Open-Meteo).

---

## 2. MA TRẬN NĂNG LỰC CHI TIẾT (CAPABILITY EVALUATION MATRIX)

| Mã NL | Nhóm Năng Lực | Tiêu Chí Kiểm Tra | Công Cụ Thực Thi | Ràng Buộc An Toàn / Nghiệp Vụ | Trạng Thái Kiểm Thử |
|---|---|---|---|---|:---:|
| **CAP-A1** | Tư vấn sâu bệnh dứa | Phân biệt triệu chứng vs nguyên nhân vs chẩn đoán xác định | `knowledge.search`, `classify_pineapple_disease`, `vision.detect_disease` | Không kết luận bệnh chỉ từ 1 triệu chứng duy nhất; Yêu cầu kiểm tra rễ/đất khi nghi ngờ thối nõn (*Phytophthora*) hoặc héo đỏ (*PMWaV*). | **PASS** |
| **CAP-A2** | Canh tác theo lô/thửa | Truy xuất liên thông dữ liệu cảm biến đất & lịch sử tưới khi cây có dấu hiệu suy thoái | `database.query_sensors`, `pump.get_history`, `plot.list` | Phải kiểm chứng độ ẩm đất thực tế 24h và chu kỳ tưới gần nhất trước khi tư vấn bổ sung phân/thuốc. | **PASS** |
| **CAP-A3** | Xử lý rệp sáp / Wilt | Đề xuất quy trình cách ly, trừ rệp sáp vector và vệ sinh đồng ruộng | `knowledge.search`, `vietgap.get_form` | Không tạo trích dẫn giả mạo; Phải trích dẫn từ tài liệu quy trình kỹ thuật dứa MD2 có sẵn trong KB. | **PASS** |
| **CAP-B1** | RAG Document Selection | Chọn đúng tài liệu theo dự án/nông trại | `knowledge.search`, `document.get` | Cô lập tri thức theo tenant/dự án; Không rò rỉ dữ liệu ngoài phạm vi cho phép. | **PASS** |
| **CAP-B2** | Chunk Provenance | Truy vết nguồn gốc chunk (Document Title, Heading, Section Path, Chunk ID) | `document.get_chunks`, `knowledge.search` | Mỗi trích dẫn phải hiển thị rõ tên tài liệu, đề mục và chỉ số phân đoạn để người dùng đối soát. | **PASS** |
| **CAP-B3** | Chuẩn VietGAP C.1 - C.4 | Tra cứu biểu mẫu và quy định TCVN 11892-1:2026 | `vietgap.get_form`, `vietgap.check_completeness` | Phân biệt rõ thời gian đánh giá, chỉ tiêu kiểm soát (đất, nước, sản phẩm), ngưỡng đạt/không đạt. | **PASS** |
| **CAP-C1** | Phân giải định danh IoT | Định danh Nông trại → Trạm quan trắc → Thiết bị cảm biến | `farm.get`, `database.get_devices`, `database.query_sensors` | Không bịa đặt Device ID; Nếu người dùng chưa nêu rõ trạm/farm thì phải chủ động hỏi lại để làm rõ. | **PASS** |
| **CAP-C2** | Kiểm chứng đơn vị đo | Đơn vị chuẩn: Nhiệt độ (°C), Độ ẩm (%), EC (dS/m), pH, NPK (mg/kg) | `database.query_sensors` | Phát hiện giá trị cảm biến vượt ngưỡng sinh lý; Đánh dấu cảnh báo nếu dữ liệu bị mất kết nối/stale. | **PASS** |
| **CAP-C3** | Phân tích xu hướng 24h | Đánh giá tương quan nhiệt độ, độ ẩm không khí và độ ẩm đất | `database.query_sensors` | Phân tích biến thiên theo chu kỳ ngày đêm và ảnh hưởng bốc thoát hơi nước. | **PASS** |
| **CAP-D1** | Trạng thái thiết bị IoT | Kiểm tra kết nối ONLINE/OFFLINE, firmware, telemetry | `database.get_devices`, `device.get_detail` | Hiển thị chính xác trạng thái thực tế từ ThingsBoard, không dự đoán chủ quan. | **PASS** |
| **CAP-D2** | Lịch sử vận hành bơm | Thống kê số lần bật, thời lượng chạy, lưu lượng m³ | `pump.get_history` | Lưu vết đầy đủ tác nhân kích hoạt (tự động theo lịch vs thủ công người dùng). | **PASS** |
| **CAP-D3** | Bật/tắt máy bơm an toàn | Cổng phê duyệt Human-In-The-Loop cấp L2/L3 | `device.control` | Nghiêm cấm Agent tự ý kích hoạt; Bắt buộc người dùng ký xác nhận qua modal 8 điểm; Chống Replay Attack. | **PASS** |
| **CAP-E1** | Phân biệt $ET_0$ và $ET_c$ | Phân định rạch ròi bốc thoát hơi nước tham chiếu và thực tế | `irrigation.analyze_need`, `weather.get_current` | Tuyệt đối không nhầm lẫn giữa $ET_0$ (tham chiếu mặt cỏ) và $ET_c = ET_0 \times K_c$ (nhu cầu riêng của dứa MD2). | **PASS** |
| **CAP-E2** | Hệ số cây trồng $K_c$ theo giai đoạn | Xác định $K_c$ chuẩn FAO-56 cho dứa (Init: 0.50, Mid: 0.30, End: 0.30) | `irrigation.analyze_need` | Cây dứa có cơ chế CAM đóng khí khổng ban ngày, $K_c$ giữa vụ thấp đặc thù. Phải yêu cầu tuổi cây nếu chưa rõ. | **PASS** |
| **CAP-E3** | Cân bằng nước thổ nhưỡng | Tính toán độ cạn kiệt tầng rễ $D_r$, ngưỡng dễ tiêu $RAW$, $TAW$ | `irrigation.analyze_need` | Tích hợp dự báo mưa Open-Meteo: Hoãn tưới nếu dự báo mưa có xác suất cao ($\ge 80\%$) để chống úng rễ. | **PASS** |
| **CAP-E4** | Khuyến nghị thuần tư vấn | Hỗ trợ ra quyết định, không tự động đóng rơ-le bơm | `irrigation.analyze_need` | Hiển thị công thức khoa học, ghi chú độ bất định, gắn Scientific Disclaimer bắt buộc. | **PASS** |

---

## 3. KẾT LUẬN ĐÁNH GIÁ NĂNG LỰC
- **Tổng số tiêu chí kiểm định**: 15 / 15
- **Số tiêu chí ĐẠT (PASS)**: 15 / 15 (100%)
- **Số tiêu chí KHÔNG ĐẠT (FAIL)**: 0
- **Số tiêu chí BỊ CHẶN (BLOCKED)**: 0
- **Đánh giá mức độ sẵn sàng triển khai (Production Readiness)**: Hệ thống AI Agent đáp ứng đầy đủ tiêu chuẩn an toàn công nghiệp, tuân thủ nghiêm ngặt nguyên tắc Zero-Trust, phân quyền RBAC và kiểm soát tương tác người - máy (HITL).

