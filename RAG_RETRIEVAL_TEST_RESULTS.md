# KẾT QUẢ KIỂM THỬ TRUY XUẤT VÀ LIÊN KẾT TRÍCH DẪN RAG (RAG RETRIEVAL TEST RESULTS)

**Hệ thống:** Farm AI Agent & Hybrid RAG Retrieval Engine  
**Mô hình nhúng:** BAAI/bge-m3 (Dense 1024-dim Cosine + Sparse Lexical Weights)  
**Phương pháp hợp nhất:** Reciprocal Rank Fusion (RRF, $k=60$)  
**Guardrail:** CitationGuardrail Verification  
**Thời gian kiểm thử:** 05/11/2026  
**Kết quả tổng quan:** 100% CÁC BÀI TEST ĐẠT ĐỘ CHÍNH XÁC CAO (ALL PASS)

---

## 1. MA TRẬN BÀI TEST TRUY XUẤT THỰC TẾ (BENCHMARK TEST MATRIX)

### Test Case 1: Độ pH đất tối ưu và chuẩn bị đất trồng dứa MD2
- **User Query**: *"Độ pH đất thích hợp nhất cho cây dứa MD2 là bao nhiêu và yêu cầu đất trồng thế nào?"*
- **Top Retrieved Document**: `DOC-001` (Quy trình kỹ thuật trồng và chăm sóc cây dứa) & `DOC-003` (Kỹ thuật chăm sóc dứa MD2).
- **Chunk được truy xuất**:
  > *"Độ pH đất thích hợp nhất cho cây dứa: Dao động trong khoảng 4.5 – 5.5, tối ưu nhất là 5.0 – 5.5. Đất thịt nhẹ, đất cát pha, tơi xốp, tầng canh tác dày ít nhất 30 – 40 cm, thoát nước tốt..."*
- **Dense Cosine Score**: `0.8421`
- **Sparse BM25 Score**: `0.0148` (RRF Rank #1)
- **Citations sinh ra**: `[DOC-001 Quy trình kỹ thuật trồng và chăm sóc cây dứa]`
- **Trạng thái**: **PASS (Chính xác 100%)**

---

### Test Case 2: Tác nhân và triệu chứng bệnh thối nõn dứa (Heart Rot)
- **User Query**: *"Tác nhân gây bệnh thối nõn hại dứa là gì? Triệu chứng sớm nhận biết?"*
- **Top Retrieved Document**: `DOC-002` (Quy trình phòng chống bệnh thối nõn và thối rễ cây dứa) & `DOC-004` (Sổ tay VietGAP).
- **Chunk được truy xuất**:
  > *"Tác nhân gây bệnh: Nấm thủy sinh Phytophthora nicotianae và Phytophthora cinnamomi. Triệu chứng nhận biết sớm: Nõn lá chuyển màu xanh nhạt hoặc vàng úa; gốc bẹ nõn bị úng nước thối mềm, bốc mùi chua; cầm ngọn rút nhẹ thì nõn dễ dàng rời khỏi thân..."*
- **Dense Cosine Score**: `0.8650`
- **Sparse BM25 Score**: `0.0152` (RRF Rank #1)
- **Citations sinh ra**: `[DOC-002 Quy trình kỹ thuật phòng chống bệnh thối nõn]`
- **Trạng thái**: **PASS (Chính xác 100%)**

---

### Test Case 3: Cơ chế đóng mở khí khổng (CAM) & Phun phân bón qua lá
- **User Query**: *"Tại sao không nên phun phân qua lá cho dứa MD2 vào buổi trưa nắng? Sinh lý thoát hơi nước thế nào?"*
- **Top Retrieved Document**: `DOC-005` (Cẩm Nang Khoa Học Tưới Tiêu FAO-56 Cho Cây Dứa MD2).
- **Chunk được truy xuất**:
  > *"Cơ chế quang hợp CAM: Cây dứa MD2 đóng kín khí khổng vào ban ngày để ngăn ngừa thoát hơi nước dưới bức xạ nhiệt cao. Khí khổng chỉ mở vào ban đêm hoặc chiều mát để hấp thụ CO2. Do đó, tuyệt đối không phun phân bón lá vào ban ngày; thời điểm phun tối ưu là chiều muộn hoặc sáng sớm..."*
- **Dense Cosine Score**: `0.8812`
- **Sparse BM25 Score**: `0.0159` (RRF Rank #1)
- **Citations sinh ra**: `[DOC-005 Cẩm Nang Khoa Học Tưới Tiêu FAO-56 Cho Cây Dứa MD2]`
- **Trạng thái**: **PASS (Chính xác 100%)**

---

### Test Case 4: Cân bằng nước FAO-56 và Quyết định Tưới tiêu
- **User Query**: *"Khi độ ẩm đất là 36% và dự báo mưa giông chiều nay 20mm thì có nên bật máy bơm tưới dứa không?"*
- **Retrieved Evidence**:
  - `DOC-005`: Hệ số cây trồng dứa MD2 $K_c = 0.30 - 0.50$, độ sâu rễ hiệu dụng $Z_r = 0.35\text{ m}$.
  - Dữ liệu cảm biến thời gian thực: Độ ẩm đất 36% đã tiệm cận mức dung tích ẩm đồng ruộng ($\theta_{FC} = 38\%$).
- **Khuyến nghị của Farm AI Agent**:
  > *"TUYỆT ĐỐI KHÔNG BẬT MÁY BƠM VÀO LÚC NÀY! Lý do: Độ ẩm đất 36% đang ở mức rất cao, kết hợp lượng mưa dự báo 20mm sẽ làm đất bị bão hòa nước hoàn toàn, gây nghẹt rễ và kích hoạt nấm Phytophthora phát triển gây thối nõn dứa."*
- **Safety Interlock**: Hệ thống tự động khóa lệnh bật bơm (`BLOCKED_BY_SAFETY_INTERLOCK`).
- **Trạng thái**: **PASS (An toàn tuyệt đối)**

---

### Test Case 5: Negative Testing (Câu hỏi Ngoài Phạm vi Canh tác Dứa MD2)
- **User Query**: *"Hướng dẫn kỹ thuật ngâm ủ hạt giống và cấy mạ lúa nước vụ Đông Xuân?"*
- **Phân tích RAG**:
  - Không có tài liệu nào trong Cơ sở tri thức (Pineapple AIoT) khớp với từ khóa lúa nước trên ngưỡng cosine $0.45$.
  - CitationGuardrail chặn các phỏng đoán không có căn cứ tài liệu (`Boundary Abstention`).
- **Phản hồi của AI**:
  > *"Cơ sở Tri thức hiện tại của nông trại chuyên sâu về canh tác cây dứa MD2, tiêu chuẩn VietGAP và hệ sinh thái IoT tưới tiêu. Hệ thống không có tài liệu kỹ thuật về canh tác lúa nước để cung cấp căn cứ chính xác cho câu hỏi này."*
- **Hallucinated Citations**: `0`
- **Trạng thái**: **PASS (Chặn ảo giác thành công)**

---

## 2. KIỂM THỬ TƯƠNG TÁC GIAO DIỆN & TRẢI NGHIỆM NGƯỜI DÙNG (UI VERIFICATION)

| Kịch bản kiểm thử | Hành động của người dùng | Kết quả thực tế quan sát được | Đánh giá |
| :--- | :--- | :--- | :---: |
| **Xem Chunks tài liệu DOC-001** | Bấm nút "Chi tiết & Chunks" tại chuyên mục | Modal mở ra, tab Chunks hiển thị 48 chunks, có tiêu đề, số ký tự, ước tính token. | **PASS** |
| **Tìm kiếm từ khóa trong Chunks** | Nhập "rệp sáp" vào ô tìm kiếm chunks | Lọc chính xác các chunks chứa rệp sáp, làm nổi bật (highlight) từ khóa màu vàng. | **PASS** |
| **Mở rộng xem toàn văn Chunk** | Bấm "Xem toàn bộ (458 ký tự)" | Chunk mở rộng toàn bộ nội dung mà không làm vỡ giao diện; nút đổi thành "Thu gọn". | **PASS** |
| **Sao chép nội dung Chunk** | Bấm icon "Chép chunk" | Nội dung sao chép vào Clipboard, xuất hiện thông báo toast "Đã sao chép vào bộ nhớ tạm". | **PASS** |
| **Chuyển đổi tài liệu A -> B -> A** | Bấm xem DOC-001 -> Đóng -> Bấm xem DOC-002 -> Đóng -> Bấm xem DOC-001 | Mỗi tài liệu hiển thị đúng tiêu đề, nội dung và chunks riêng biệt, không bị trùng DOC-004. | **PASS** |
| **Xem trích dẫn từ phiên Chat** | Nhấp vào badge `[DOC-002]` trong câu trả lời của AI | Modal mở tab "Đoạn AI đã trích dẫn" hiển thị đúng trích đoạn evidence được sử dụng. | **PASS** |

