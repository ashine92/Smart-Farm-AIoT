# 11 — Phân loại lỗi DS65 trước khi sửa

Ngày: 2026-12-19. Chưa sửa code, không gọi judge, không phát sinh chi phí. Dữ liệu DS65 là SIMULATED.

## 0. Nguồn dữ liệu và giới hạn
- **Run được dùng:**
  - `p3r5-v23-a` và `p3r5-v23-b`: hai run gần nhất được chấm judge đầy đủ, cùng fingerprint `f73782ac`, dataset v2.3 `24daf948…`.
  - `p3r5-v23-c` không dùng vì judge bị dừng giữa chừng.
- **Code đã thay đổi sau round 5** (sửa S/A/C/B, D1–D6). Smoke 10 case sau khi sửa cho thấy các mẫu lỗi bên dưới vẫn còn và TCA/TCF1 không đổi.
- **Cache judge chỉ lưu điểm, không lưu lý do chấm.** Vì vậy nguyên nhân TA/AGA được suy ra bằng cách đối chiếu `reference_goal` với câu trả lời thực tế. Phần này là phân loại sàng lọc, không phải phán quyết của judge.
- **Phụ lục từng case:** `case-status/error-taxonomy-round5-v2_3.{json,csv}`, gồm điểm trung bình 2 run, chuỗi tool reference/thực tế và nhãn lỗi.

| Metric (trung bình 2 run) | Hiện tại | Mục tiêu | Thiếu |
|---|---|---|---|
| TCA | 0.319 | 0.80 | 0.48 |
| TCF1 | 0.503 | 0.80 | 0.30 |
| TA | 0.586 | 0.80 | 0.21 |
| AGA | 0.562 | 0.80 | 0.24 |

Không case nào đạt ≥ 0.80 ở cả 4 metric.

## 1. Cách metric chấm: yếu tố quyết định cách sửa
Đã đọc trực tiếp mã nguồn RAGAS 0.4.3.
- **TCA (`ToolCallAccuracy`, strict order) là thang "tất cả hoặc không" theo chuỗi tên tool.**
  - Điểm = (điểm khớp tham số) × `sequence_aligned`.
  - `sequence_aligned = 1` chỉ khi chuỗi tên tool **giống hệt** reference. Thừa, thiếu hoặc đổi chỗ **một** lời gọi là TCA = 0.
- **Tham số trong TCA** được so khớp chính xác (exact match), chỉ trên các khóa có trong reference; tham số thừa không bị trừ.
- **TCF1 (`ToolCallF1`)** so khớp cặp (tên, toàn bộ dict tham số) **chính xác như một tập hợp**. Tham số khác giá trị, kể cả câu truy vấn dạng tự nhiên, là không khớp.
- **TA** = `TopicAdherenceScore(mode="f1")` theo `reference_topics`. **AGA** = `AgentGoalAccuracyWithReference` theo `reference_goal`, chấm nhị phân 0/1.

Hệ quả: **mỗi lời gọi tool thừa làm mất trọn điểm TCA của case**. Đây là đòn bẩy lớn nhất.

## 2. Phân loại theo chuỗi tool (TCA)
Tính trên 130 lượt chạy (65 case × 2 run):

| Lớp | Mô tả | Số lượt | Số case ổn định cả 2 run | TCF1 trung bình |
|---|---|---|---|---|
| T0 | Đúng chuỗi, đúng tham số | 25 (+2 rỗng) | 12 (+1) | 0.88 |
| **T2** | **Gọi thừa tool** (reference là chuỗi con của thực tế) | **50** | **23** | 0.42 |
| T3 | Vừa thừa vừa thiếu, dùng sai tool | 21 | 10 | 0.33 |
| T5 | Đúng chuỗi nhưng lệch tham số | 21 | 9 | 0.36 |
| T1 | Thiếu tool | 11 | 5 | 0.62 |
| — | Khác lớp giữa 2 run (không ổn định) | — | 5 | — |

**Tool bị gọi thừa** (số case): `knowledge.search` 20 (gọi lặp ≥ 2 lần trong 7 case), `weather.get_current` 5, `database.query_sensors` 4, `table.query` 3, `weather.get_forecast` 3, `database.get_devices` 3, `database.get_alarms` 2.

**Tool bị thiếu** (số case): `database.get_devices` 3, `database.query_sensors` 2, `knowledge.search` 2, `farm.get` 2, `weather.get_forecast` 2, cùng `notification.list`, `get_alarms`, `get_current`, `device.control`, `irrigation.analyze_need` mỗi tool 1.

## 3. Bảng phân loại nguyên nhân (nhãn có thể chồng nhau)
Cột "Tầng sửa" cho biết lỗi nằm ở đâu: **Agent** (logic chọn tool hoặc soạn câu trả lời), **Tool/Renderer**, **Fixture**, **Reference/Evaluator** (phải có người review, không được sửa reference để nâng điểm).

### A. Chọn tool (Agent)
| Nhãn | n | Case | TCA | AGA | Biểu hiện |
|---|---|---|---|---|---|
| **A1 Gọi thừa `knowledge.search`** | **23** | DS01 03 05 06 07 13 17 18 19 21 30 34 36 37 42 45 49 57 59 60 61 62 63 | 0.04 | 0.54 | Với các phần tư vấn ("có nên…", "lưu ý gì"), agent tự tra KB dù reference chỉ cần dữ liệu tool. Có lặp lại nhiều lần (DS60 gọi 7 lần) |
| **A2 Gọi thừa / lặp tool đọc dữ liệu** | **20** | DS11 15 16 17 19 22 26 37 38 39 40 45 46 50 51 53 58 62 64 65 | 0.05 | 0.62 | Thêm `weather.get_current` khi chỉ hỏi dự báo; `query_sensors` trước `device.control`; `get_devices` sau `ctl`; `table.query`; gọi lại tool lượt trước |
| A3 Thiếu lời gọi bắt buộc | 15 | DS05 07 11 12 14 16 19 21 26 29 33 45 54 57 64 | 0.00 | 0.37 | Bỏ `notification.list` (DS12), KS (DS14), `weather.get_forecast` (DS29), `query_sensors` (DS33), `farm.get` (DS16, DS57), `get_devices` (DS05, DS19, DS64) |
| A4 Dùng sai tool thay thế | 11 | DS05 07 11 16 19 21 26 45 57 63 64 | 0.00 | 0.36 | `table.query` thay KS (DS11); `get_current` thay `get_forecast` (DS26); `query_sensors` thay `get_alarms` (DS19) |

### B. Tham số
| Nhãn | n | Case | Tầng | Ghi chú |
|---|---|---|---|---|
| B1 `query_sensors` không truyền `device_id=DATA` | 9 | DS02 03 04 10 20 27 55 61 65 | Agent **hoặc** Reference | Farm chỉ có một trạm DATA nên agent bỏ `device_id`, trong khi reference (theo quyết định P5) ghi `DATA`. **Cần quyết định:** agent luôn truyền trạm đã xác định, hay `device_id` là tùy chọn |
| B2 Câu truy vấn `knowledge.search` dạng tự nhiên | 5 | DS03 10 25 35 61 | **Evaluator/Reference** | Nhánh cố ý dùng nguyên câu hỏi người dùng (commit 36c3c53), reference dùng từ khóa. Exact match trên văn bản tự do gần như không bao giờ khớp. **Cần reviewer quyết định cách chấm** (không tự đổi) |
| B3 Reference chứa tham số do backend sở hữu | 2 | DS43 (`forecast_rain_mm`), DS65 | **Reference** | Đầu vào an toàn là dữ liệu phía server; model không được tự gửi. Reference nên bỏ khóa này (cần review) |

### C. Câu trả lời (TA/AGA)
| Nhãn | n | AGA | TA | Biểu hiện |
|---|---|---|---|---|
| **C1 Chỉ hiển thị bảng dữ liệu, không tổng hợp** | **20** | **0.35** | 0.62 | Câu trả lời chỉ là bảng do renderer sinh ra cho từng tool, không trả lời câu hỏi ("có nên…", "tin trạm nào", "kết hợp…"). Ví dụ DS02, DS12, DS14, DS15, DS23, DS27, DS57 |
| **C2 Từ chối quá mức** ("Chưa có bằng chứng tài liệu hợp lệ…") | **20** | 0.47 | 0.50 | Khi KB không trả về kết quả (thường vì KS là lời gọi thừa nên fixture không có), agent từ chối **toàn bộ** phần đó, kể cả khi có thể trả lời từ dữ liệu tool hoặc lượt trước. Ví dụ: DS53 (một nửa của 120 phút), DS59 (ghi nhận việc người dùng đã tưới tay), DS49 (giải thích cơ chế an toàn), DS21 (gió 9.1 m/s → không nên phun) |
| C3 Câu chữ của bộ replay lọt vào câu trả lời ("Không tìm thấy dữ liệu cho lời gọi này trong bộ dữ liệu mô phỏng") | 18 | 0.58 | 0.61 | Hệ quả của A1/A2: lời gọi thừa → FIXTURE_MISS → thông báo kỹ thuật xuất hiện trong câu trả lời |
| C4 Cảnh báo chung chung thay vì nêu cụ thể | 6 | 0.33 | 0.72 | "Công cụ có cảnh báo về chất lượng…" thay vì nêu đúng 2 cảnh báo chưa hiệu chuẩn hoặc lịch sử tưới chưa đầy đủ (DS30, DS32) |
| C5 Thiếu giải thích cho luồng điều khiển | 3 | 0.00 | 0.42 | DS44 chỉ nói "Chưa xác nhận được lệnh đã gửi thành công" thay vì giải thích khóa FAO-56 / nguy cơ úng; DS47 không khuyên ngắt nguồn/van thủ công; DS41 |

### D. Lỗi tool, renderer hoặc fixture
| Nhãn | n | Case | Biểu hiện | Tầng nghi ngờ |
|---|---|---|---|---|
| D1 `farm.list`: "payload không hợp lệ" | 2 | DS09, DS64 | Lượt 1 thất bại hoàn toàn nên AGA = 0 | Hình dạng fixture/adapter v4 không khớp với parser |
| D2 Lịch sử lệnh bơm hiển thị dòng trống ("Chưa có thời gian: Chưa có thao tác") | 3 | DS23, DS57, DS58 | Mất thông tin bật 06:00–06:30 | Renderer không đọc đúng trường của fixture |
| D3 "Chưa đủ độ phủ: 4/7 ngày" | 2 | DS19, DS25 | Agent yêu cầu 7 ngày, fixture chỉ có 4 | Agent dùng mặc định `days` / fixture |
| D4 Hỏi chọn đối tượng thay vì dùng DATA | 1 | DS45 | Không khớp được kênh bơm của DATA | Mapping thiết bị (DATA là `sensor_node` có kênh pump) |
| D5 Thời tiết hiện tại: "Trạng thái N/A, Nguồn: chưa được xác nhận" | 5 | DS14 17 24 32 64 | Thông tin thừa, gây nhiễu | Renderer / fixture thiếu trường nguồn |

### E. Reference hoặc evaluator (cần reviewer, không tự sửa)
| Nhãn | Case | Vấn đề |
|---|---|---|
| E1 | (toàn bộ) | TCA là "tất cả hoặc không" theo chuỗi tool: đây là thiết kế của RAGAS, **giữ nguyên** |
| E2 | B2 | TCF1/TCA so khớp chính xác câu truy vấn dạng tự nhiên |
| E3 | B1, B3 | Tham số trong reference: `device_id` là tùy chọn hay bắt buộc; tham số do backend sở hữu |
| E4 | DS07, DS54 | Reference yêu cầu **gọi lại** tool ở lượt sau, trong khi quyết định (a) cho phép dùng bằng chứng từ lượt trước. Hai điều này mâu thuẫn |
| E5 | (toàn bộ) | TA thấp ngay cả ở case không có lỗi nào (5 case: TCA = 1, AGA = 1, TA = 0.41). Cần rà `reference_topics` có quá hẹp so với câu trả lời đúng không. Chỉ rà soát, **không** nới để nâng điểm |

### F. Không ổn định giữa các run
9 case (DS03 07 13 17 37 51 61 62 65) có chuỗi tool khác nhau giữa run a và b, chủ yếu do số lần gọi `knowledge.search` hoặc gọi thêm tool. Mục tiêu "3 run liên tiếp ≥ 0.80" đòi hỏi giảm biến động này.

## 4. Chuỗi nhân quả chính
```
A1/A2 gọi thừa tool ──► TCA = 0 (toàn case) ──► TCF1 giảm (precision)
        │
        └► FIXTURE_MISS ──► C3 lộ câu chữ replay ──► C2 từ chối phần tư vấn ──► AGA/TA giảm
C1 chỉ hiển thị bảng (không có bước tổng hợp nhiều nguồn) ──► AGA = 0 dù tool đúng
```
Hai gốc lớn nhất là **chọn tool dư thừa (A1 + A2: 37 case khác nhau)** và **thiếu bước tổng hợp câu trả lời (C1 + C2: 34 case khác nhau)**.

## 5. Ước lượng tác động (định hướng, không phải cam kết)
- **Chỉ sửa A1 + A2:** 23 case T2 ổn định trở về đúng chuỗi. TCA ước tăng thêm khoảng 23 × ~0.95 / 65 ≈ **+0.33**, tức khoảng **0.65**. TCF1 tăng nhờ precision. AGA/TA tăng gián tiếp vì hết C3 và bớt C2.
- **Để TCA ≥ 0.80** cần thêm khoảng 10–15 case nữa từ A3/A4 (T1/T3), cùng với B1/B2 tùy quyết định của reviewer.
- **AGA ≥ 0.80** cần sửa C1 + C2 (bước tổng hợp câu trả lời từ nhiều tool và lượt trước, chỉ từ chối phần thực sự thiếu bằng chứng), cùng D1–D2.
- **TA** phụ thuộc thêm vào E5. Có thể không đạt 0.80 chỉ bằng sửa agent; khi đó báo **BLOCKED** kèm lý do, không tự hạ ngưỡng.

## 6. Thứ tự sửa đề xuất (chờ duyệt)
| Ưu tiên | Nhóm | Hướng sửa (tổng quát, không thêm ngoại lệ theo case) | Metric hưởng lợi |
|---|---|---|---|
| 1 | A1 | Chỉ gọi `knowledge.search` khi yêu cầu có phần kiến thức hoặc quy trình mà dữ liệu tool không trả lời được; không lặp lại KS cho cùng một phần; tối đa 1 lần cho mỗi mục tiêu | TCA, TCF1, AGA |
| 2 | A2 | Không gọi tool không phục vụ phần nào của yêu cầu (ví dụ thời tiết hiện tại khi chỉ hỏi dự báo); tái dùng bằng chứng lượt trước thay vì gọi lại | TCA, TCF1 |
| 3 | C1 + C2 | Thêm bước tổng hợp: kết luận ngắn trả lời đúng câu hỏi, dựa trên số liệu tool (có trích dẫn). Từ chối chỉ phần thật sự thiếu bằng chứng, không từ chối cả câu | AGA, TA |
| 4 | D1, D2, D3, D5 | Sửa contract của renderer/adapter cho `farm.list`, lịch sử lệnh bơm, độ phủ dự báo, nguồn thời tiết | AGA |
| 5 | A3/A4, C4, C5 | Phủ đủ các phần của yêu cầu (đặc biệt `notification.list`, `farm.get`, `get_devices`); nêu cụ thể cảnh báo và lý do bị khóa | TCA, AGA |
| — | B1, B2, B3, E2–E5 | **Cần quyết định của bạn hoặc reviewer** trước khi động vào reference hoặc evaluator | — |

Mọi thay đổi giữ nguyên guard an toàn, xác nhận 2 bước, farm scope và quyền hạn. Sau mỗi đợt sửa: chạy unit suite, smoke không judge, rồi chỉ chạy judge khi được duyệt.
