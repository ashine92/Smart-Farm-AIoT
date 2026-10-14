# BÁO CÁO TỔNG KẾT TOÀN DIỆN VÀ LỘ TRÌNH TRIỂN KHAI (EXECUTIVE SUMMARY & ROADMAP)
**Dự án:** Smart Farm AIoT — Nền tảng Trí tuệ Nhân tạo Vạn vật Quản trị Canh tác Dứa MD2  
**Các hướng nghiên cứu trọng tâm:**
1. Mở rộng Knowledge Base và Nâng cao chất lượng Agricultural RAG.
2. Kiểm tra và Mở rộng khả năng Weather Tool phục vụ Nông nghiệp.
3. Đánh giá Khả năng ứng dụng FAO-56 trong Hệ thống Hỗ trợ Ra Quyết định Tưới.

**Ngày hoàn thành:** Tháng 10/2026  
**Nhóm tác giả:** Senior AIoT Engineer, Agricultural RAG Researcher & Irrigation Decision Support Specialist  

---

## 1. Tóm tắt Dành cho Lãnh đạo (Executive Summary)

Dự án Smart Farm AIoT đã phát triển được nền tảng phần mềm vững chắc kết hợp giữa IoT, Vector Database (Qdrant), Multi-Agent (Farm Agent) và giao diện trực quan. Để nâng tầm hệ thống từ một chatbot hỏi đáp thông thường lên một **Hệ sinh thái Hỗ trợ Quyết định Nông học Thực thụ (Agricultural Decision Support System - DSS)**, nhóm nghiên cứu đã thực hiện audit toàn diện mã nguồn, thử nghiệm có kiểm soát và xây dựng thành công module Proof-of-Concept (PoC) độc lập.

### Ba Kết luận Chiến lược Cốt lõi:
1. **Về Agricultural RAG:** Hệ thống đã có hạ tầng hiện đại (BGE-M3 Dense + Sparse trên Qdrant), nhưng kho tài liệu hiện tại (chỉ có 2 văn bản chung) đang thiếu trầm trọng tri thức chuyên sâu về sinh lý CAM, quản lý dịch bệnh nguy hiểm (*Phytophthora*, *PMWaV*), và chế độ dinh dưỡng NPK theo ngày sau trồng (DAP). Cần khẩn trương nạp bổ sung bộ tài liệu chuyên sâu đã được biên soạn.
2. **Về Weather Tool:** Công cụ OpenWeatherMap hiện tại chỉ phục vụ hiển thị dân dụng, hoàn toàn thiếu 2 biến số sống còn cho thủy nông: **Bức xạ mặt trời ($R_s$)** và **Bốc thoát hơi nước tham chiếu ($ET_0$)**. Nhóm kiến nghị nâng cấp sang **Open-Meteo Agricultural API** (hoàn toàn miễn phí, không cần API Key, tính sẵn $ET_0$ chuẩn ECMWF).
3. **Về Mô hình FAO-56 cho Dứa MD2:** Đã xây dựng và kiểm thử thành công module độc lập `backend/app/irrigation/fao56.py` (**15/15 tests passing**). Khám phá sinh lý quan trọng: Dứa MD2 thuộc nhóm thực vật CAM có **đường cong $K_c$ "ngược"** ($K_{c\_mid} \approx 0.30$ thấp hơn $K_{c\_ini} \approx 0.50$) và lượng tiêu thụ nước cực thấp ($1.2 - 2.5\text{ mm/ngày}$). **Rủi ro lớn nhất không phải là thiếu nước mà là ngập úng gây nấm *Phytophthora* thối nõn**. Do đó, hệ thống tuyệt đối không được điều khiển máy bơm tự động khép kín mà bắt buộc phải có cơ chế **Human-in-the-Loop (Kỹ sư nông học phê duyệt)**.

---

## 2. Bảng Phân loại Minh bạch Tri thức Nông học & Khoảng trống Dữ liệu

Nhằm đảm bảo tính trung thực khoa học, nhóm kỹ sư thiết lập ma trận phân loại minh bạch giữa những gì đã được chứng minh và những gì còn là giả định:

| Hạng mục | Hiện trạng | Phân loại Độ tin cậy | Biện pháp Quản trị Rủi ro |
| :--- | :--- | :---: | :--- |
| **Công thức FAO-56 Penman-Monteith** | Phương trình vật lý chuẩn quốc tế (Allen et al., 1998) | `VALIDATED` (Đã kiểm chứng) | Đã kiểm thử 100% trong bộ test `test_fao56.py`. |
| **Bốc thoát hơi nước $ET_0$** | Tính từ dữ liệu thời tiết thực tế | `ESTIMATED` (Ước tính) | Cần tích hợp Open-Meteo có bức xạ mặt trời để giảm sai số. |
| **Hệ số Cây trồng ($K_c$) Dứa MD2** | Lấy từ Bảng 12 FAO-56 chung | `ASSUMPTION` (Giả định) | Gắn cờ cảnh báo trong khuyến nghị; cần thí nghiệm lysimeter hiệu chuẩn. |
| **Độ ẩm Dung tích Đồng ruộng ($\theta_{FC}$)** | Lấy theo lý thuyết loại đất | `ASSUMPTION` (Giả định) | Đề xuất lấy mẫu đất tại farm gửi phòng thí nghiệm đo đường cong pF. |
| **Tự động Bật Bơm Thủy lực** | Tiềm ẩn nguy cơ úng rễ do nấm | `NGUY CƠ CAO` | **CẤM TỰ ĐỘNG HÓA HOÀN TOÀN; BẮT BUỘC HUMAN-IN-THE-LOOP.** |

---

## 3. Lộ trình Triển khai 4 Giai đoạn (Actionable Roadmap)

```
[ GIAI ĐOẠN 1: MỞ RỘNG TRI THỨC RAG ]  (Tuần 1 - 2) ──► Rủi ro: Rất thấp
   ├── Nạp tài liệu md2_pineapple_knowledge_base.md vào Qdrant
   ├── Cập nhật bộ từ điển đồng nghĩa nông học (Synonym Expansion)
   └── Bổ sung ràng buộc trích dẫn chống ảo giác (Prompt Guardrails)

[ GIAI ĐOẠN 2: NÂNG CẤP WEATHER TOOL ] (Tuần 3 - 4) ──► Rủi ro: Thấp
   ├── Tích hợp Open-Meteo Agricultural API làm nguồn thời tiết chính
   ├── Sửa lỗi logic lấy mẫu dự báo thời tiết (Full Daily Aggregation)
   └── Giữ OpenWeatherMap và Hargreaves làm tầng dự phòng (Fallback)

[ GIAI ĐOẠN 3: THỬ NGHIỆM DSS DẠNG BÓNG (SHADOW TESTING) ] (Tháng 2) ──► Rủi ro: 0%
   ├── Kết nối dữ liệu cảm biến đất IoT và thời tiết vào fao56.py
   ├── Chạy ngầm thuật toán tính cân bằng nước hàng ngày (Shadow Run)
   └── Đánh giá độ lệch giữa khuyến nghị của AI và quyết định thực tế của Kỹ sư

[ GIAI ĐOẠN 4: THÍ ĐIỂM CÓ CON NGƯỜI DUYỆT (PILOT HITL) ] (Tháng 3 - 4) ──► Rủi ro: Kiểm soát
   ├── Triển khai giao diện Phê duyệt Lệnh tưới (Approval Card) trên Dashboard
   ├── Kỹ sư nông học bấm duyệt trước khi lệnh gửi đến bộ điều khiển bơm ESP32
   └── Lấy mẫu đất hiệu chuẩn thông số dung tích đồng ruộng tại nông trại thực tế
```

---

## 4. Danh mục Các Sản phẩm và Hồ sơ Đã Hoàn thành (Deliverables Manifest)

Toàn bộ các tài liệu nghiên cứu, audit, kiến trúc và mã nguồn PoC đã được tổ chức khoa học trong kho mã nguồn:

### 4.1. Mã nguồn Thực thi & Bộ Kiểm thử:
1. [`backend/app/irrigation/fao56.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/irrigation/fao56.py): Module tính toán FAO-56 Penman–Monteith, hệ số dứa CAM, cân bằng nước vùng rễ độc lập, chuẩn mực, không phụ thuộc thư viện ngoài.
2. [`backend/tests/test_fao56.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/tests/test_fao56.py): Bộ kiểm thử tự động 15 bài test, đạt tỷ lệ vượt qua **100% (15/15 passed)**.

### 4.2. Hồ sơ Báo cáo và Thiết kế Kiến trúc:
1. [`docs/audit/rag_audit.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/audit/rag_audit.md): Báo cáo audit hiện trạng hệ thống Agricultural RAG và kết quả benchmark retrieval.
2. [`docs/audit/weather_tool_audit.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/audit/weather_tool_audit.md): Báo cáo audit Weather Tool, chỉ ra các lỗ hổng đối với nông nghiệp và đánh giá các nguồn API thay thế.
3. [`docs/research/md2_pineapple_knowledge_base.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/research/md2_pineapple_knowledge_base.md): Tài liệu khoa học chuyên sâu về sinh lý CAM, kỹ thuật canh tác, sâu bệnh hại nguy hiểm (*Phytophthora*, *PMWaV*) và chế độ dinh dưỡng dứa MD2.
4. [`docs/research/fao56_irrigation_science.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/research/fao56_irrigation_science.md): Cơ sở khoa học mô hình FAO-56 cho dứa MD2, phân tích đường cong $K_c$ ngược và nguyên tắc an toàn chống úng nước.
5. [`docs/research/agricultural_weather_apis.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/research/agricultural_weather_apis.md): So sánh chi tiết kỹ thuật Open-Meteo, NASA POWER và OpenWeatherMap.
6. [`docs/architecture/rag_enhancement_architecture.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/architecture/rag_enhancement_architecture.md): Bản vẽ thiết kế kiến trúc nâng cấp Agricultural RAG 2.0 (Hierarchical Chunking, Reranker, Synonym Expansion, Grounded Citation).
7. [`docs/architecture/irrigation_dss_architecture.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/architecture/irrigation_dss_architecture.md): Bản vẽ thiết kế hệ sinh thái Hỗ trợ Ra Quyết định Tưới (DSS) với 4 tầng khóa an toàn và quy trình Human-in-the-Loop.
8. [`docs/tests/fao56_test_report.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/tests/fao56_test_report.md): Báo cáo kết quả kiểm thử tự động toàn diện mô hình toán FAO-56.
9. [`docs/reports/EXECUTIVE_SUMMARY_AND_ROADMAP.md`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/reports/EXECUTIVE_SUMMARY_AND_ROADMAP.md): Báo cáo tổng kết chiến lược và lộ trình tích hợp 4 giai đoạn.
