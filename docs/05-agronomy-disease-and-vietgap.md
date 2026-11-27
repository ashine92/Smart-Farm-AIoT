# 05. Nông học FAO-56, Chẩn đoán Bệnh cây TinyML, Tuân thủ VietGAP & Live Voice

Tài liệu này trình bày các mô-đun nghiệp vụ nông nghiệp cốt lõi của hệ thống **Smart Farm AIoT**: Mô hình cân bằng nước và tưới tiêu chuẩn **FAO-56 (`pyfao56`)** cho cây dứa MD2 (thực vật CAM), dịch vụ thời tiết vi khí hậu **Open-Meteo**, mô hình **TinyML / Edge Impulse** chẩn đoán 4 lớp bệnh lá dứa, hệ thống nhật ký số **VietGAP (TCVN 11892-1:2026 Annex C1–C4)** kèm mã QR truy xuất nguồn gốc, và giao thức đàm thoại giọng nói song công **Full-Duplex Live Voice (`VieNeu-TTS-v3-Nano`)**.

---

## 1. Động cơ Tưới tiêu Chính xác FAO-56 (`backend/app/services/fao56_service.py`)

Hệ thống tích hợp thư viện khoa học **`pyfao56==1.4.3`** chuẩn hóa theo tài liệu **FAO Irrigation and Drainage Paper No. 56 (Allen et al., 1998)**, được tinh chỉnh chuyên biệt cho sinh lý **Thực vật CAM (Crassulacean Acid Metabolism)** của giống **Dứa Queen / MD2 (*Ananas comosus*)**.

### 1.1. Đặc trưng Sinh lý CAM của Cây Dứa MD2 trong Mô hình FAO-56
Khác với cây trồng C3/C4 mở khí khổng vào ban ngày, cây dứa MD2 đóng khí khổng vào ban ngày để hạn chế thoát hơi nước và chỉ mở khí khổng vào ban đêm để cố định $\text{CO}_2$. Do đó, hệ số cây trồng cơ sở ($K_{cb}$) của dứa thấp hơn nhiều so với cây ăn quả thông thường nhưng lại rất nhạy cảm với hiện tượng ngập úng rễ:

| Giai đoạn sinh trưởng | Thời gian (Ngày sau trồng - DAT) | Hệ số cây trồng cơ sở ($K_{cb}$) | Chiều sâu bộ rễ hiệu dụng ($Z_r$, m) | Hệ số cạn kiệt cho phép ($p$) |
| :--- | :---: | :---: | :---: | :---: |
| **1. Giai đoạn Đầu (Initial - Bén rễ)** | $0 - 60$ ngày | $K_{cb,\text{ini}} = 0.15$ | $0.15 - 0.20\text{ m}$ | $0.50$ |
| **2. Giai đoạn Phát triển (Development)** | $61 - 210$ ngày | $0.15 \rightarrow 0.30$ (nội suy tuyến tính) | $0.20 \rightarrow 0.30\text{ m}$ | $0.50$ |
| **3. Giai đoạn Giữa vụ (Mid-season - Xử lý ra hoa & Nuôi quả)** | $211 - 390$ ngày | $K_{cb,\text{mid}} = 0.30$ | $0.30\text{ m}$ | $0.45$ |
| **4. Giai đoạn Cuối vụ (Late-season - Chín & Thu hoạch)** | $391 - 450$ ngày | $K_{cb,\text{end}} = 0.25$ | $0.30\text{ m}$ | $0.55$ |

> Xem diễn giải toán học đầy đủ của phương trình Penman-Monteith và cân bằng ẩm độ vùng rễ tại [08-fao56-calculation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/docs/08-fao56-calculation.md).

### 1.2. Kết hợp Cảm biến Đất 9-in-1 & Dự báo Thời tiết Open-Meteo
- **Đầu vào thực tế từ cảm biến**: Độ ẩm đất thể tích ($\theta_v$, %), nhiệt độ đất, độ dẫn điện EC ($\mu\text{S/cm}$), nhiệt độ không khí ($T_{\text{air}}$) và độ ẩm không khí ($RH_{\text{air}}$) từ bảng `public.telemetry`.
- **Đầu vào khí tượng từ Open-Meteo (`weather_service.py`)**: Bức xạ mặt trời ngắn hạn ($R_s$), tốc độ gió ở độ cao 2m ($u_2$), lượng mưa thực tế và dự báo xác suất mưa 24–72 giờ tới (được lưu cache 15 phút trong bảng `weather_cache`).
- **Quyết định tưới thông minh (`fao56.compute_irrigation`)**:
  1. Tính lượng bốc thoát hơi nước tham chiếu $ET_0$ (mm/ngày) và nhu cầu nước thực tế của cây dứa $ET_c = (K_{cb} \cdot K_s + K_e) \cdot ET_0$.
  2. Tính độ hụt ẩm vùng rễ hiện tại $D_r$ (mm) so với ngưỡng nước dễ hữu dụng $RAW = p \cdot TAW$.
  3. **Luật Tránh Mưa & Chống Úng Rễ**: Nếu dự báo mưa trong 24h tới $\ge 5.0\text{ mm}$ hoặc độ ẩm đất hiện tại $\theta_v \ge \theta_{FC}$ (độ ẩm tối đa đồng ruộng), hệ thống tự động hoãn tưới để tiết kiệm nước và ngăn ngừa nấm *Phytophthora* gây thối nõn.
  4. Nếu $D_r > RAW$ và không có mưa lớn, hệ thống quy đổi lượng nước cần bù (mm) sang **thời gian bật bơm chính xác (giây)** dựa trên lưu lượng hệ thống tưới nhỏ giọt và gửi đề xuất (hoặc kích hoạt RPC qua `iot.control_pump` nếu ở chế độ tự động).

---

## 2. Chẩn đoán Bệnh Lá Dứa bằng TinyML / Edge Impulse (`:1337`)

Container **`edge-impulse`** chạy máy chủ suy luận WebAssembly / Linux EIM Runtime tại cổng nội bộ `1337`, được bọc bởi dịch vụ Python `backend/app/services/disease_detector.py` và công cụ MCP `disease.diagnose_pineapple`.

### 2.1. Các Lớp Bệnh Nhận diện (4 Classes)
Mô hình thị giác máy tính phân loại ảnh chụp lá/quả dứa thành 4 trạng thái bệnh lý phổ biến nhất tại Việt Nam:

| Mã Lớp (Class Label) | Tên Tiếng Việt & Tác nhân gây bệnh | Triệu chứng đặc trưng | Hướng xử lý nông học (RAG VietGAP) |
| :--- | :--- | :--- | :--- |
| **`healthy`** | **Cây dứa khỏe mạnh** | Lá xanh bóng, phiến lá cứng, không có đốm hoại tử hoặc héo đỏ đầu lá. | Duy trì lịch tưới FAO-56 và bón phân cân đối N-P-K theo giai đoạn sinh trưởng. |
| **`heart_rot`** | **Bệnh thối nõn / thối tâm** (*Phytophthora nicotianae* / *P. cinnamomi*) | Lá non ở tâm (nõn) chuyển màu vàng nâu, dễ dàng rút rời khỏi thân, gốc lá có mùi hôi thối đặc trưng; thường bùng phát khi đất quá ẩm và pH cao. | Ngừng tưới ngay lập tức, khơi thông rãnh thoát nước, hạ pH đất bằng lưu huỳnh/phân chua sinh lý, phun/tưới hoạt chất *Fosetyl-aluminium* hoặc *Metalaxyl* theo danh mục VietGAP. |
| **`mealybug_wilt`** | **Bệnh héo đỏ đầu lá do Rệp sáp** (*Dysmicoccus brevipes* truyền Pineapple Mealybug Wilt-associated Virus - PMWaV) | Đầu lá chuyển màu đỏ đồng hoặc hồng nhạt, mép lá cuộn vào trong, lá mất sức trương nước và héo rũ từ lá già lên lá non; rễ bị thối khô. | Tiêu hủy cây bệnh nặng, kiểm soát kiến cộng sinh (kiến phát tán rệp sáp), sử dụng chế phẩm sinh học hoặc hoạt chất được phép để diệt rệp sáp ở bẹ lá và cổ rễ. |
| **`leaf_spot`** | **Bệnh đốm lá / thán thư** (*Colletotrichum* spp. / *Curvularia eragrostidis*) | Xuất hiện các đốm hình bầu dục màu vàng nhạt sau chuyển nâu sẫm có quầng vàng xung quanh trên phiến lá. | Cắt tỉa lá già bị bệnh đem tiêu hủy, giảm mật độ ẩm tán lá, bổ sung Kali ($K_2SO_4$) tăng sức đề kháng và phun thuốc trừ nấm gốc đồng hoặc *Mancozeb* đúng thời gian cách ly. |

### 2.2. Quy trình Kết hợp Thị giác Máy tính & RAG (`Vision + RAG Pipeline`)
1. Người dùng tải ảnh lá dứa lên giao diện `/chat` hoặc gửi đường dẫn ảnh.
2. `disease.diagnose_pineapple` tiền xử lý ảnh (crop vuông, chuẩn hóa RGB) và gửi tới container `edge-impulse:1337`.
3. Nhận về nhãn dự đoán (`predicted_class`) và phân phối xác suất độ tin cậy (`confidence_score`).
4. `FarmAgent` tự động kích hoạt truy vấn chéo sang `knowledge.search_kb` và `database.query_sensors` (kiểm tra xem độ ẩm đất và pH hiện tại có đang tạo điều kiện cho nấm *Phytophthora* hay không) để đưa ra phác đồ điều trị toàn diện, tuân thủ danh mục thuốc BVTV VietGAP.

---

## 3. Quản trị Nhật ký Số VietGAP (TCVN 11892-1:2026) & Truy xuất Nguồn gốc QR

Hệ thống số hóa hoàn toàn 4 phụ lục ghi chép bắt buộc của tiêu chuẩn **VietGAP Trồng trọt (TCVN 11892-1:2026)** tại trang `/vietgap` và bảng cơ sở dữ liệu `vietgap_records`:

| Phụ lục VietGAP | Tên Biểu mẫu Quản lý | Các trường dữ liệu bắt buộc trong hệ thống | Công cụ MCP tương ứng |
| :--- | :--- | :--- | :--- |
| **Phụ lục C1** | **Nhật ký Sử dụng Phân bón** | Ngày bón, lô canh tác, tên thương mại & hàm lượng N-P-K, lượng bón (kg/ha), phương pháp bón, người thực hiện. | `vietgap.log_activity(category="fertilizer")`, `vietgap.check_compliance` |
| **Phụ lục C2** | **Nhật ký Sử dụng Thuốc BVTV & Kiểm soát PHI** | Ngày phun, đối tượng dịch hại, tên thuốc & hoạt chất, nồng độ/liều lượng, **Thời gian cách ly (Pre-Harvest Interval - PHI, ngày)**, ngày dự kiến an toàn thu hoạch. | `vietgap.log_activity(category="pesticide")`, `vietgap.check_compliance` |
| **Phụ lục C3** | **Nhật ký Tưới nước & Quản lý Nguồn nước** | Ngày tưới, thời lượng tưới (phút/giây), lưu lượng ($m^3$), độ ẩm đất trước và sau tưới, chỉ số EC/pH nguồn nước. | Tự động ghi nhận khi thực thi `iot.control_pump` hoặc qua `vietgap.log_activity(category="irrigation")` |
| **Phụ lục C4** | **Nhật ký Thu hoạch & Xuất xưởng Lô hàng** | Mã lô (`batch_code`), ngày thu hoạch, sản lượng (kg/tấn), độ Brix/tiêu chuẩn phân loại, kiểm tra khóa an toàn PHI trước khi cấp mã QR. | `vietgap.generate_report`, `vietgap.get_traceability` |

### 3.1. Kiểm tra Thời gian Cách ly Tự động (Automated PHI Guard)
Khi nông dân hoặc quản lý yêu cầu xuất mã QR thu hoạch cho một lô dứa, hàm `vietgap.check_compliance` tự động quét toàn bộ bản ghi **Phụ lục C2** của lô đó:
$$\text{Days Elapsed} = \text{Ngày Thu Hoạch} - \text{Ngày Phun Thuốc Cuối Cùng}$$
Nếu $\text{Days Elapsed} < \text{PHI}_{\text{bắt buộc}}$, hệ thống lập tức cảnh báo đỏ **"VI PHẠM THỜI GIAN CÁCH LY (PHI)"**, khóa chức năng cấp chứng nhận VietGAP của lô hàng và thông báo số ngày cần chờ thêm.

### 3.2. Cổng Truy xuất Nguồn gốc Công khai (`/traceability`)
- Mỗi lô dứa đạt chuẩn được cấp một mã định danh duy nhất (ví dụ: `BATCH-MD2-2026-01`) kèm mã **QR Code**.
- Người tiêu dùng hoặc siêu thị quét mã QR sẽ truy cập trang công khai **`/traceability`** (không yêu cầu đăng nhập) để xem toàn bộ lịch sử minh bạch của trái dứa: thông tin nông trại, biểu đồ vi khí hậu trung bình trong suốt vụ mùa, lịch sử tưới nước FAO-56, danh sách phân bón hữu cơ/vô cơ đã dùng và chứng nhận hoàn thành thời gian cách ly thuốc BVTV (100% PHI Compliant).

---

## 4. Đàm thoại Giọng nói Song công Toàn phần (Full-Duplex Live Voice & `VieNeu-TTS-v3-Nano`)

Để hỗ trợ nông dân thao tác rảnh tay ngoài đồng ruộng (khi tay đang dính đất hoặc đang kiểm tra cây), hệ thống cung cấp chế độ **Đàm thoại Giọng nói Trực tiếp (Live Voice Mode)** qua giao thức WebSocket **`/api/v1/voice/ws`** kết hợp cùng máy chủ giọng nói thần kinh **`CIT Voice Studio` (`:8001`)**.

```
[Micro Người dùng (16kHz PCM)]
       │  (WebSocket Binary Frames: /api/v1/voice/ws)
       ▼
┌──────────────────────────────────────────────────────────┐
│ 1. Silero VAD & RMS Energy Gate (voice_stream.py)        │
│    • Phát hiện điểm bắt đầu nói (user_speech_start)      │
│    • Barge-in Guard: Tránh tự ngắt TTS bởi nhiễu nền     │
│    • Phát hiện điểm ngừng nói (Silence Timeout 900ms)    │
└───────────────────────────┬──────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────┐
│ 2. Speech-to-Text (Faster-Whisper / Cloud ASR)           │
│    • Chuyển chuỗi âm thanh tiếng Việt thành văn bản      │
│    • Gửi sự kiện JSON {"type": "transcript", "text": ...}│
└───────────────────────────┬──────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────┐
│ 3. FarmAgent Streaming + Sentence Chunker                │
│    • Thực thi Fast-Path / MCP Tools lấy số liệu cảm biến │
│    • Cắt luồng văn bản trả lời thành từng câu ngắn       │
└───────────────────────────┬──────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────┐
│ 4. CIT Voice Studio (:8001) - VieNeu-TTS-v3-Nano (24kHz) │
│    • Tổng hợp từng câu thành gói WAV PCM 24,000 Hz       │
│    • Stream Binary Audio Chunks về trình duyệt tức thì   │
└──────────────────────────────────────────────────────────┘
```

### 4.1. Danh sách 11 Giọng đọc Nhân vật Tiếng Việt (`VieNeu-TTS-v3-Nano`)
Người dùng có thể chọn và nhấn **"Nghe thử" (Preview)** hoặc **"Đọc to" (Read Aloud)** bất kỳ giọng đọc nào trong 11 giọng nhân vật vùng miền (Bắc - Trung - Nam) ngay trên thanh công cụ `/chat` hoặc trong `VoiceConversationModal`:

| Mã Giọng (`voice_id`) | Tên Nhân vật | Giới tính | Vùng miền | Phong cách âm sắc |
| :--- | :--- | :---: | :---: | :--- |
| **`Binh`** | **Bình** (Mặc định) | Nam | Miền Bắc | Trầm ấm, rõ ràng, chuẩn mực cho tư vấn kỹ thuật |
| **`Tuyen`** | **Tuyên** | Nam | Miền Bắc | Đĩnh đạc, dứt khoát, phù hợp đọc báo cáo số liệu |
| **`Nguyen`** | **Nguyên** | Nam | Miền Nam | Thân thiện, gần gũi với nhà nông Nam Bộ |
| **`Son`** | **Sơn** | Nam | Miền Nam | Trẻ trung, năng động |
| **`Vinh`** | **Vĩnh** | Nam | Miền Bắc | Điềm đạm, chuyên gia nông học |
| **`Doan`** | **Đoàn** | Nữ | Miền Nam | Dịu dàng, tự nhiên, truyền cảm |
| **`Ly`** | **Ly** | Nữ | Miền Bắc | Trong trẻo, sắc nét |
| **`Ngoc`** | **Ngọc** | Nữ | Miền Bắc | Ấm áp, nhẹ nhàng |
| **`Huong`** | **Hương** | Nữ | Miền Bắc | Tự nhiên, mạch lạc |
| **`Dung`** | **Dung** | Nữ | Miền Nam | Mềm mại, thân thiện |
| **`uyen`** | **Uyên** | Nữ | Miền Trung | Giọng miền Trung nhẹ nhàng, đặc trưng |

### 4.2. Cơ chế Chống Tự Ngắt Lời (Anti-Self-Barge-In & Echo Protection)
- Khi AI đang phát giọng nói (`isSpeaking = true`), loa thiết bị hoặc nhiễu môi trường có thể lọt vào micro và kích hoạt nhầm sự kiện `user_speech_start`.
- Để đảm bảo âm thanh TTS được phát trọn vẹn 100%, hệ thống tách biệt rõ sự kiện phát hiện tiếng động đầu vào (`user_speech_start`) và lệnh hủy luồng chủ động (`cancel` từ nút **"Ngắt lời / Barge-in"** trên giao diện), đồng thời khóa truyền mẫu âm thanh micro về backend trong lúc hàng đợi WebAudio (`AudioContext`) đang phát các gói WAV 24kHz của AI.

---

## 5. Tác giả (Author)

* **Họ và tên**: **Nguyễn Ánh** (`ashine92`)
* **Email**: [nguyenatm0902@gmail.com](mailto:nguyenatm0902@gmail.com)
* **GitHub**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
