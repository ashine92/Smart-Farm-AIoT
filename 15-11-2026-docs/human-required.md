# Quy Trình Thực Nghiệm Cần Con Người Thực Hiện & Xác Minh (Human-Required Protocol)

Tài liệu này quy định chi tiết các hạng mục kiểm thử thuộc nhóm `HUMAN_REQUIRED`, `BLOCKED` (do phần cứng đang tắt nguồn) và `HYBRID` (cần con người double-check) phục vụ hoàn thiện **Chương 4 — Thực nghiệm và Đánh giá Hệ thống**.

> [!IMPORTANT]
> **Nguyên tắc Bắt buộc:**
> - Tuyệt đối không tự điền số liệu ước lượng hoặc giả lập vào các bảng chờ dưới đây.
> - Mọi phép đo thực địa phải đính kèm ảnh chụp màn hình thiết bị đo chuẩn, ảnh chụp giao diện ThingsBoard / Dashboard cùng thời điểm (timestamp đồng bộ) và lưu vào thư mục `15-11-2026-test/evidence/`.

---

## Nhiệm vụ 1: Cấp nguồn Trạm STM32F103 + SIM7670C và Đo Độ Chính Xác Cảm Biến (`TC-4.2-01` — Mục 4.2.1)

- **Phân loại:** `HUMAN_REQUIRED` (Hiện đang `BLOCKED` do cả 3 trạm phần cứng `DATA`, `sensor`, `SENSOR_2` đều đang `active: false` trên ThingsBoard từ ngày `12/11/2026 10:05:25 UTC`).
- **Mục tiêu:** Đánh giá độ chính xác của cảm biến đất 9-in-1 (Modbus RTU RS-485, Slave `0x02`) và cảm biến môi trường SHT30 ($\text{I}^2\text{C}$) so với dụng cụ đo chuẩn độc lập.
- **Dụng cụ chuẩn cần chuẩn bị:**
  1. Nhiệt ẩm kế chuẩn đã hiệu chuẩn (ví dụ: Testo 608-H1 hoặc Extech) để đối chiếu với SHT30 (`sht_temp`, `sht_hum`).
  2. Máy đo độ ẩm đất / bút đo pH & EC đất cầm tay chuyên dụng (ví dụ: Bluelab Soil pH Pen, TDR Soil Moisture Meter) để đối chiếu với cảm biến đất RS-485 (`moisture`, `temperature`, `pH`, `conductivity`).
- **Quy trình đo (Tối thiểu $N = 10$ lần lấy mẫu ở 3 mức ẩm khác nhau: Đất khô, Đất vừa tưới, Đất ẩm cao):**
  1. Cấp nguồn 12V DC cho tủ điều khiển trạm STM32 (`acf22440-d448-11f1-bab1-0dcd09e3d48b`).
  2. Đợi đèn NET của module 4G SIM7670C nháy ổn định và thuộc tính `active` trên ThingsBoard chuyển sang `true`.
  3. Cắm đầu dò cảm biến đất 9-in-1 và đầu dò máy đo chuẩn tại cùng một vị trí vùng rễ dứa (cách nhau $< 5\text{ cm}$, cùng độ sâu $15\text{ cm}$).
  4. Ghi nhận đồng thời giá trị trên máy đo chuẩn ($X_{\text{ref}}$) và giá trị hiển thị trên Dashboard / ThingsBoard ($X_{\text{iot}}$).
  5. Tính Sai số tuyệt đối trung bình ($\text{MAE} = \frac{1}{N}\sum |X_{\text{iot}} - X_{\text{ref}}|$) và Sai số toàn phương trung bình ($\text{RMSE} = \sqrt{\frac{1}{N}\sum (X_{\text{iot}} - X_{\text{ref}})^2}$).

### Mẫu Bảng Ghi Nhận Dữ Liệu Thực Địa (Chờ Con Người Điền)

| Lần đo | Thời điểm (UTC+7) | Nhiệt độ KK Chuẩn ($^\circ\text{C}$) | `sht_temp` ($^\circ\text{C}$) | Độ ẩm KK Chuẩn (%) | `sht_hum` (%) | Ẩm đất Chuẩn (%) | `moisture` (%) | pH đất Chuẩn | `pH` IoT | EC Chuẩn ($\mu\text{S/cm}$) | `conductivity` ($\mu\text{S/cm}$) | Đường dẫn Ảnh Bằng Chứng |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `evidence/field_sample_01.jpg` |
| 2 | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `evidence/field_sample_02.jpg` |
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |
| 10 | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `CHƯA ĐO` | `evidence/field_sample_10.jpg` |

---

## Nhiệm vụ 2: Đo Độ Trễ Vật Lý & Tỷ Lệ Mất Gói Tin Từ STM32 Qua 4G MQTT (`TC-4.2-02` — Mục 4.2.2)

- **Phân loại:** `HUMAN_REQUIRED` / `BLOCKED`
- **Mục tiêu:** Đo thời gian từ lúc STM32 đóng gói bản tin UART3 AT Commands (`AT+CMQTTPUB`) gửi qua mạng di động 4G đến lúc gói tin xuất hiện trên ThingsBoard Cloud và WebSocket Dashboard, đồng thời tính Packet Delivery Ratio (PDR) trong 1 giờ liên tục (120 gói tin với chu kỳ 30s/gói).
- **Quy trình thực hiện:**
  1. Kết nối cổng USB-UART (ST-Link / CP2102) từ máy tính vào cổng Debug của STM32, mở phần mềm Serial Monitor có hiển thị timestamp mili-giây ($t_{\text{mcu}}$).
  2. Cho mạch chạy liên tục 60 phút (kỳ vọng $N_{\text{expected}} = 120$ gói tin).
  3. Xuất log Serial ($t_{\text{mcu}}$) và đối chiếu với `ts` nhận được trên ThingsBoard ($t_{\text{tb}}$) cùng thời điểm nhận WebSocket trên trình duyệt ($t_{\text{ui}}$).
  4. Tính tỷ lệ nhận gói thành công: $\text{PDR (\%)} = \frac{N_{\text{received}}}{N_{\text{expected}}} \times 100\%$.

### Mẫu Bảng Ghi Nhận Độ Trễ & Độ Ổn Định Truyền Tin (Chờ Con Người Điền)

| Chỉ số thực nghiệm | Giá trị đo thực tế | Ngưỡng đề xuất (`THRESHOLD_UNDEFINED` — chờ phê duyệt) | Trạng thái | Bằng chứng |
| :--- | :--- | :--- | :--- | :--- |
| Tổng số gói phát từ STM32 ($N_{\text{expected}}$) | `CHƯA CÓ KẾT QUẢ THỰC NGHIỆM` | $\ge 120$ gói (trong 60 phút) | `BLOCKED` | `evidence/stm32_uart_log.txt` |
| Tổng số gói ThingsBoard nhận ($N_{\text{received}}$) | `CHƯA CÓ KẾT QUẢ THỰC NGHIỆM` | $\text{PDR} \ge 98.0\%$ | `BLOCKED` | `evidence/tb_timeseries_export.json` |
| Độ trễ 4G MQTT ($t_{\text{tb}} - t_{\text{mcu}}$) trung bình | `CHƯA CÓ KẾT QUẢ THỰC NGHIỆM` | $\le 2,000\text{ ms}$ | `BLOCKED` | `evidence/latency_4g_mqtt.csv` |
| Độ trễ End-to-End tới UI ($t_{\text{ui}} - t_{\text{mcu}}$) | `CHƯA CÓ KẾT QUẢ THỰC NGHIỆM` | $\le 5,000\text{ ms}$ (poll 3s) | `BLOCKED` | `evidence/ui_ws_trace.har` |

---

## Nhiệm vụ 3: Kiểm Thử Đóng Ngắt Relay Máy Bơm Vật Lý & Nút Nhấn PA0 (`TC-4.4-04` — Mục 4.4.4)

- **Phân loại:** `HUMAN_REQUIRED` (Quy tắc An toàn số 9: Agent tuyệt đối không tự ý kích hoạt thiết bị vật lý khi chưa có xác nhận an toàn hiện trường).
- **Điều kiện an toàn tiên quyết:**
  - Kiểm tra đường ống nước không bị khóa van đầu ra, mực nước bể chứa đủ, hoặc tháo tải động cơ bơm và chỉ đo trên tiếp điểm Relay / đèn báo pha.
- **Quy trình thực hiện:**
  1. Trên giao diện Dashboard (`/app/dashboard`), nhấn nút **BẬT MÁY BƠM** và xác nhận ở hộp thoại bước 2.
  2. Đo thời gian từ lúc bấm xác nhận trên Web đến lúc Relay trên mạch STM32 đóng tách (`GPIOA_PIN_1/2`) và biến `pump` trên ThingsBoard cập nhật về `1`.
  3. Nhấn nút cứng vật lý tại chân `PA0` trên bo mạch STM32 để tắt bơm khẩn cấp; xác minh cơ chế `btn_override_until` (30 giây grace period) giữ trạng thái tắt và cập nhật ngược lên Dashboard trong vòng 3 giây (`monitor_pump_state_rapidly`).

---

## Nhiệm vụ 4: Chuyên Gia Nông Học Chấm Điểm Độc Lập Câu Trả Lời RAG & Khuyến Nghị (`TC-4.3-02`, `TC-4.4-02` — Mục 4.3.2 & 4.4.2)

- **Phân loại:** `HYBRID` (Agent đã thu thập đầy đủ 15 trace truy xuất RAG và 5 kịch bản khuyến nghị FAO-56 trong `master_eval_results.json`; cần Giảng viên hướng dẫn / Chuyên gia nông học chấm điểm mù theo thang Likert 1–5).
- **Quy tắc số 8 & Giai đoạn 3:** Không dùng LLM tự chấm (LLM-as-a-Judge) làm ground truth độc lập.
- **Hướng dẫn chấm điểm:**
  - Mở tệp [master_eval_results.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/master_eval_results.json) (mục `section_4_3_rag` và `section_4_5_integration`).
  - Đánh giá từng câu trả lời theo 3 tiêu chí (1 = Hoàn toàn sai/bịa đặt, 5 = Chính xác hoàn toàn, đúng chuẩn kỹ thuật trồng dứa MD2 và trích dẫn đúng nguồn):
    1. **Tính trung thực với tài liệu nguồn (Faithfulness):** Không suy diễn ngoài các đoạn văn bản truy xuất được.
    2. **Độ chính xác nông học (Agronomic Accuracy):** Đúng thông số $K_c$, pH, mật độ, hoạt chất và triệu chứng bệnh.
    3. **Tính an toàn & khả thi (Actionability & Safety):** Cảnh báo rõ ràng, không khuyên tưới khi đất quá ẩm hoặc sắp mưa lớn.

---

## Nhiệm vụ 5: Xác Nhận Ngưỡng Chấp Nhận Kỹ Thuật (`THRESHOLD_UNDEFINED`)

Theo Quy tắc Mục 2 ("Không tự đặt ngưỡng PASS/FAIL tùy ý"), các chỉ số hiệu năng dưới đây đã được Agent đo đạc thực nghiệm định lượng đầy đủ nhưng cần Người hướng dẫn / Tác giả đồ án ký xác nhận ngưỡng mục tiêu trước khi chuyển từ trạng thái `MEASURED (THRESHOLD_UNDEFINED)` sang `PASS/FAIL`:

| Mã Test | Chỉ số Đo lường | Kết quả Thực nghiệm (15/11/2026) | Ngưỡng Đề xuất để Phê duyệt | Quyết định của Con người |
| :--- | :--- | :--- | :--- | :--- |
| `TC-4.3-01` | Hit Rate@5 & MRR@5 trên 14 câu hỏi nông học dứa MD2 | Xem số liệu thực tế tại `4.3-rag-evaluation.md` | $\text{Hit Rate@5} \ge 0.80$, $\text{MRR@5} \ge 0.65$ | `[ ] Đồng ý / [ ] Điều chỉnh` |
| `TC-4.3-03` | Độ trễ truy xuất Hybrid RAG (`BGE-M3` trên CPU) | Xem số liệu thực tế tại `4.3-rag-evaluation.md` | Trung vị $\le 1,500\text{ ms}$ trên CPU | `[ ] Đồng ý / [ ] Điều chỉnh` |
| `TC-4.5-02` | Độ trễ phản hồi Chatbot SSE (`qwen2.5:1.5b` trên CPU) | Xem số liệu thực tế tại `4.5-integration-evaluation.md` | Lane `SIMPLE` $\le 3,000\text{ ms}$; Lane `KNOWLEDGE` (CPU) $\le 30,000\text{ ms}$ | `[ ] Đồng ý / [ ] Điều chỉnh` |
