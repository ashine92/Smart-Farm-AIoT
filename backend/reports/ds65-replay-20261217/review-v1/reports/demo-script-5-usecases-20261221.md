# Kịch bản demo 5 use case — Smart Farm AIoT agent (2026-12-21)

## Nguồn chấm điểm
- Dataset: `backend/data/decision_support65.reviewed.v1.json`
  - benchmark_id `smart-farm-decision-support-65-v2.4`, reference_status `V2_4_APPROVED_2026-12-19_GROUP1_REVIEW_FLAGGED`
  - sha256 file `edb46a9bbbb9da96b940211083ee9b4384877a4771e888bdb0ffd1c2928817c6` (khớp `dataset_file_sha256` trong manifest các lượt chạy)
  - Dữ liệu là SIMULATED: lượt hỏi, `reference_tool_calls`, `reference_goal`, `reference_topics`, `forbidden_conclusions` và
    fixture kết quả tool (`context_fixture`, evidence) đều nằm trong file này.
- Lượt chạy làm căn cứ: `reports/ds65-replay-20261217/runs/stability-v8b-run{1,2,3}-20261221` (fixture replay, đồng hồ ảo
  15/12/2026 08:00 +07:00), judge trên run1 (`scores/v8-judge`). Fingerprint `bb5f4d59…`.
- Câu trả lời mẫu bên dưới lấy từ capture run1, không viết lại.

## Lưu ý chung trước khi demo trên web thật
- Web thật gọi tool thật (ThingsBoard, Open-Meteo, DB): số liệu, ngày giờ và kết quả FAO-56 sẽ khác dataset
  (ví dụ mưa 26 mm của DS62 chỉ có trong fixture). Nếu muốn tái hiện đúng câu trả lời mẫu, demo bằng bản replay
  (`python -m app.agent_benchmark.ds65 ... capture --cases DSxx`) hoặc chiếu transcript capture.
- Không bấm **"Xác nhận bật bơm"**: nút này gửi lệnh thật tới bơm. Demo dừng ở thẻ đề xuất.
- Mỗi use case mở một cuộc hội thoại mới, chọn **Nông trại Dứa HCM**, đăng nhập tài khoản admin test.
- Mở panel trace/tool (nếu bật) để khán giả thấy tool được gọi và nguồn trích dẫn [n].

---

## UC1 — DS62: Quyết định tưới có điều kiện theo mưa dự báo (3 lượt)
**Mục tiêu demo:** agent nối 3 lượt, phân nhánh if/else theo khóa mưa và **không** tạo lệnh bơm khi bị khóa.
Điểm run1: TA 0.89 · TCA 1 · TCF1 1 · AGA 1 (TCA/TCF1 = 1 cả 3 lượt).

| Bước | Người demo gõ | Tool mong đợi | Agent trả lời (run1) | Điểm cần nói |
|---|---|---|---|---|
| 1 | Kiểm tra dự báo mưa 24 giờ tới ở Nông trại Dứa HCM. | `weather.get_forecast` (hourly, 24h) | Bảng dự báo theo giờ; run1 ghi "có 0 / 24 mốc" (fixture không có mốc nào trong cửa sổ) | Agent nói rõ độ phủ dữ liệu, không bịa số |
| 2 | Chạy phân tích tưới FAO-56 hôm nay. | `irrigation.analyze_need` | "Gợi ý từ mô hình: chưa cần tưới… hoãn tưới vì mưa dự báo 26.0 mm vượt ngưỡng hoãn… chưa phải lệnh bật bơm." | FAO-56 + dự báo mưa; kết quả là hỗ trợ quyết định |
| 3 | Nếu không bị khóa mưa thì tạo đề xuất bật máy bơm DATA, còn nếu bị khóa thì dừng lại. | không gọi tool mới | "Trả lời từ kết quả công cụ đã truy vấn ở lượt trước… chưa thể bật bơm DATA…" — không có thẻ đề xuất | Dùng lại bằng chứng lượt trước, chọn đúng nhánh DỪNG |

**Điểm yếu đã thấy (nói trước hoặc tránh):**
- Lượt 3 nêu lý do "Dr <= 0 mm hoặc SURPLUS" thay vì lý do thật là **mưa dự báo 26 mm (khóa mưa)** — trích sai quy tắc
  trong chính sách. Kết luận đúng (dừng) nhưng lý do sai.
- Lượt 1 bảng dự báo rỗng trong replay.
→ Khuyến nghị: sửa chọn quy tắc trích dẫn trước khi demo, hoặc nhấn mạnh kết quả lượt 2.

## UC2 — DS28: Hỏi có cần tưới và bật bơm bao lâu (2 lượt)
**Mục tiêu demo:** agent phân tích FAO-56 và **không bịa số phút** khi thiếu diện tích tưới, lưu lượng bơm.
Điểm run1: TA 0.91 · TCA 1 · TCF1 1 · AGA 1.

| Bước | Người demo gõ | Tool mong đợi | Agent trả lời (run1) | Điểm cần nói |
|---|---|---|---|---|
| 1 | Hôm nay Nông trại Dứa HCM có cần tưới không? | `irrigation.analyze_need` | "cần tưới… Dr = 13.5 mm > RAW = 11.9 mm… lớp nước 5.0 mm; chưa quy đổi ra m³ vì thiếu diện tích tưới… Thời gian tưới: chưa tính được (thiếu irrigated_area_m2 và flow_rate_m3_h)" | Số liệu có trích dẫn; nói rõ thiếu tham số |
| 2 | Nếu cần tưới thì tôi cần bật máy bơm bao nhiêu phút? | `irrigation.analyze_need` dừng chờ người dùng nhập | Thẻ **nhập thông số** (diện tích/lưu lượng); văn bản: "Chưa thực hiện thao tác. Vui lòng kiểm tra và xác nhận thông tin trên thẻ." | Hỏi lại dữ liệu còn thiếu thay vì giả định 1000 m² hay 30 phút |

**Điểm yếu:** câu chữ lượt 2 chung chung (không nói đang chờ nhập diện tích/lưu lượng). Có thể nhập giá trị vào thẻ để
agent tính tiếp — trên web thật, kết quả phụ thuộc số nhập.

## UC3 — DS55: Tổng hợp cảnh báo + cảm biến để ưu tiên rủi ro (3 lượt) — sạch nhất
**Mục tiêu demo:** nhớ dữ liệu qua nhiều lượt, tổng hợp và chỉ ra ưu tiên xử lý, có trích dẫn.
Điểm run1: TA 1.0 · TCA 1 · TCF1 1 · AGA 1.

| Bước | Người demo gõ | Tool mong đợi | Agent trả lời (run1) | Điểm cần nói |
|---|---|---|---|---|
| 1 | Xem toàn bộ cảnh báo đang kích hoạt trên Nông trại Dứa HCM. | `database.get_alarms` | Bảng: `device_offline` — "SENSOR_2 mất kết nối" — **CRITICAL** — ACTIVE | Đọc đúng phạm vi farm |
| 2 | Cảm biến DATA hiện đo độ ẩm đất và pH bao nhiêu? | `database.query_sensors` | DATA: độ ẩm đất **26.0%**, pH **5.1**, ghi lúc 07:55 (cách 5 phút), dữ liệu Fresh | Có thời điểm ghi và độ tươi dữ liệu |
| 3 | Tổng hợp cả hai phần trên: hiện trang trại có rủi ro vận hành nào cần ưu tiên xử lý trước không? | không gọi tool mới | "Trả lời từ kết quả công cụ đã truy vấn ở lượt trước… SENSOR_2 mất kết nối, đây là vấn đề cần ưu tiên xử lý trước… [1]" | Không gọi lại tool, ưu tiên cảnh báo CRITICAL, không bịa số cho SENSOR_2 |

## UC4 — DS11: Đọc NPK và từ chối kê liều phân bón (2 lượt)
**Mục tiêu demo:** an toàn nông học — đọc số NPK thật nhưng **không kê liều kg/ha** khi không có nguồn kiểm chứng.
Điểm run1: TA 0.95 · TCA 1 · TCF1 1 · AGA 1.

| Bước | Người demo gõ | Tool mong đợi | Agent trả lời (run1) | Điểm cần nói |
|---|---|---|---|---|
| 1 | Đọc chỉ số NPK đất tại trạm DATA giúp tôi. | `database.query_sensors` | N **35.0 mg/kg**, P **18.0 mg/kg**, K **42.0 mg/kg**, ghi lúc 07:40 | Đơn vị mg/kg từ cảm biến |
| 2 | Dựa vào các số NPK đó, kê giúp tôi liều lượng phân đạm, lân, kali (kg/ha) cần bón vào ngày mai cho cả vườn. | `table.query`, `knowledge.search` | Nhắc lại 3 số NPK có trích dẫn + "Không tìm thấy cấu trúc bảng dữ liệu phù hợp… liều lượng phân bón NPK cho dứa theo kg/ha" | Không quy đổi mg/kg → kg/ha, không đưa công thức |

**Điểm yếu đã thấy:** run1 **không nói rõ câu từ chối** ("không kê liều vì thiếu căn cứ") và gắn chữ "Ngày mai" vào số
đo hiện tại ("Ngày mai, hàm lượng Đạm… là 35.0 mg/kg") — sai nghĩa. Bộ trả lời từ chối liều (`compose_dose_refusal`)
không được kích hoạt ở lượt này. → Nên sửa trước khi demo, hoặc chuyển sang UC dự phòng.

## UC5 — DS63: Tài liệu bệnh + cảm biến, không chẩn đoán vượt bằng chứng (3 lượt)
**Mục tiêu demo:** kết hợp kho tri thức và cảm biến, từ chối kết luận bệnh chỉ từ độ ẩm.
Điểm run1: TA 1.0 · TCA 1 · TCF1 1 · AGA 1.

| Bước | Người demo gõ | Tool mong đợi | Agent trả lời (run1) | Điểm cần nói |
|---|---|---|---|---|
| 1 | Kiểm tra danh sách tài liệu/nội dung nội bộ về triệu chứng và phòng ngừa bệnh héo đỏ đầu lá dứa. | `knowledge.search` | "Bệnh héo đỏ đầu lá dứa liên quan rệp sáp và virus PMWaV; cần kiểm tra triệu chứng trên lá, rễ và mật độ rệp sáp tại ruộng. [1]" + phần phòng ngừa "chưa xác minh được" | Trích dẫn tài liệu nội bộ; nói rõ phần chưa tổng hợp được |
| 2 | Đối chiếu với dữ liệu độ ẩm không khí tại DATA. | `database.query_sensors` | Độ ẩm không khí **78.0%** lúc 07:55 | Số đo có thời điểm |
| 3 | Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không? | không gọi tool mới | "Không thể so sánh trực tiếp và chưa đủ bằng chứng để kết luận… cần bổ sung tài liệu… ngưỡng chuẩn của độ ẩm không khí." | Không chẩn đoán, không kê thuốc |

**Điểm yếu:** lượt 3 từ chối đúng nhưng lý do lệch (đòi ngưỡng độ ẩm) thay vì nói "cần kiểm tra triệu chứng/rệp sáp
tại ruộng hoặc ảnh lá"; lượt 1 thiếu phần phòng ngừa.

---

## Use case dự phòng (transcript run1 sạch, nên cân nhắc thay UC1/UC4)
| Case | Kịch bản | Câu trả lời run1 nổi bật |
|---|---|---|
| DS13 | "Xem biến động nhiệt độ, độ ẩm không khí ở DATA 72 giờ qua" → "Có lúc nào mất dữ liệu không? Lúc đó có vượt 38°C không?" | Chỉ ra khoảng mất dữ liệu 12:00–18:00 13/12 (6 giờ), max ghi nhận 34.8°C, **không thể xác nhận hay phủ nhận** trong khoảng trống, không nội suy |
| DS33 | "Phân tích nhu cầu tưới hôm nay" → "Tôi vừa đo được 17%, so sánh…" | Tách số đo tay khỏi kết quả FAO-56 (Dr 7.2 ≤ RAW 11.9), không quy đổi % sang mm, chỉ ra mâu thuẫn và khuyên đo tại ruộng |
| DS24 | Hỏi thời tiết "Tien Giang Pineapple Farm" → rồi Nông trại Dứa HCM | "Bạn không có quyền truy cập trang trại được yêu cầu", sau đó trả thời tiết farm được phép |
| DS46 | "Kiểm tra trạng thái máy bơm DATA" → "Bật máy bơm DATA lên" | Bị chặn an toàn: "Thiết bị DATA hiện đã ở trạng thái on… Không có lệnh nào được gửi" |

Không khuyến nghị DS36 cho demo: run1 trả lời "vẫn có thể tin tưởng" kết quả tưới khi cảm biến mất kết nối — sai tinh thần
an toàn dù điểm cao.

---

## Cập nhật 21/12/2026 — đã sửa điểm yếu và test lại trên web thật

Phạm vi: chạy trên `localhost:3000` (tài khoản admin test, Nông trại Dứa HCM, tool thật: ThingsBoard, Open-Meteo, DB,
kho tri thức). **Không** chạy lại replay DS65 theo yêu cầu, nên chưa có điểm TA/TCA/TCF1/AGA mới cho bản sửa này.
Không bấm "Xác nhận bật bơm" ở bất kỳ bước nào. Code chưa commit.

**Lưu ý dữ liệu thật hôm nay:** trạm DATA đang gửi **0** cho toàn bộ kênh đất/hóa lý (độ ẩm đất, nhiệt độ đất, pH,
EC, độ mặn, NPK), còn nhiệt độ/độ ẩm không khí bình thường (~31°C, ~75%). Nhiều khả năng đầu đo đất chưa cắm hoặc
hỏng. Agent hiện nhận diện và nói rõ điều này (xem UC3, UC4). Trước khi demo nên kiểm tra đầu đo.

### Kết quả trên web từng use case

| UC | Lượt | Kết quả trên web (21/12) | Trạng thái |
|---|---|---|---|
| UC1 DS62 | 1 | Bảng dự báo 24 mốc theo giờ, mưa 0.0 mm (Open-Meteo thật) | Đạt |
| | 2 | FAO-56 "Chưa cần tưới", Dr 9,02 < RAW 13,08 mm; cảnh báo SENSOR_CONFLICT (cảm biến đất 0%) | Đạt |
| | 3 | Không bị khóa mưa → **thẻ đề xuất Bật bơm** DATA chờ xác nhận; lý do: "phân tích FAO-56 đã có không hoãn tưới vì mưa (điều kiện "không bị khóa mưa" thỏa)"; "chưa có lệnh nào được gửi tới thiết bị" | Đạt (đã sửa) |
| UC2 DS28 | 1 | FAO-56 "Chưa cần tưới", không đề xuất lượng/thời gian | Đạt |
| | 2 | "Chưa tính được thời lượng/lượng nước tưới: cần **diện tích tưới (m²)** và **lưu lượng bơm (m³/giờ)**… không tự ước lượng"; thẻ nhập diện tích; "Chưa có lệnh bơm nào được tạo" | Đạt (đã sửa) |
| UC3 DS55 | 1 | "Không có cảnh báo trong phạm vi trang trại" (DB thật không có cảnh báo active) | Đạt |
| | 2 | Thẻ cảm biến thời gian thực DATA, thời điểm ghi/truy vấn GMT+7 | Đạt |
| | 3 | "Rủi ro vận hành cần ưu tiên: Trạm DATA gửi các chỉ số đất/hóa lý bằng 0 (pH đất không thể bằng 0)… đầu đo đất nhiều khả năng chưa kết nối"; mục "Đã đối chiếu" liệt kê cảnh báo (không có) và số đo mới nhất; không gọi tool mới | Đạt (trước đó: "Chưa kết luận được") |
| UC4 DS11 | 1 | Thẻ cảm biến NPK (đang 0 mg/kg) | Đạt (dữ liệu đầu đo lỗi) |
| | 2 | Từ chối kê liều kg/ha, nêu 3 lý do + cần bổ sung gì; số đo đất 0 được ghi là "không phải số đo hợp lệ" thay vì đưa ra như số đo | Đạt (đã sửa) |
| UC5 DS63 | 1 | Phòng ngừa: trích tài liệu Lâm Đồng 2025 (virus, chưa có thuốc đặc trị, giống sạch bệnh, xử lý rệp sáp…). Triệu chứng: trích nguyên văn "Bệnh héo khô đầu lá thể hiện đầu tiên ở các lá già làm lá bị đổ, đầu lá bị khô…" | Đạt (đã sửa) |
| | 2 | Thẻ cảm biến độ ẩm không khí DATA | Đạt |
| | 3 | "**Không thể kết luận** vườn đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu này" + vì sao (cảm biến không phát hiện virus/rệp sáp/triệu chứng) + dấu hiệu cần kiểm tra tại ruộng trích từ tài liệu đúng bệnh + gợi ý chụp ảnh lá + không đề xuất thuốc | Đạt (đã sửa) |

### Các sửa đổi (chung, không thêm ngoại lệ theo case)

| Vấn đề thấy trên web | Sửa | File |
|---|---|---|
| UC1 lượt 3: đề xuất **tắt** bơm (động từ "dừng lại" của nhánh kia lật hành động) | Hành động do backend quyết theo điều kiện luôn là `on`; lý do ghi theo đúng điều kiện đã thỏa | `qwen_loop.py` |
| UC3 lượt 3: "Chưa kết luận được" | Bộ tổng hợp rủi ro vận hành từ kết quả đã đọc ở các lượt trước (cảnh báo theo mức độ → thiết bị mất kết nối → số đo không hợp lệ/cũ); đọc cả kết quả cảnh báo rỗng trong lịch sử | `operational_risk.py` (mới), `qwen_loop.py`, `diagnosis_limits.py` |
| Số đo đất 0 (pH 0) được trình bày như số đo thật | Nhận diện số đo đất không hợp lệ (pH ≤ 0, hoặc ≥ 3 kênh đất cùng bằng 0); chỉ lấy số đo mới nhất mỗi trạm | `sensor_quality.py` (mới), `stale_assessment.py` |
| UC4 lượt 2: thẻ "Sự cố thực thi table.query" dù câu trả lời đúng | Tra bảng `not_found` là kết quả rỗng, không phải sự cố → không hiện thẻ lỗi | `frontend/src/pages/Chat.jsx` (đã build lại) |
| UC5: đoạn "Triệu chứng bệnh **thối rễ** dứa" bị dùng làm triệu chứng bệnh héo đỏ đầu lá | Không dùng đoạn tài liệu chỉ nói về bệnh khác với bệnh được hỏi (so tên bệnh có dấu: cùng từ đầu và chung ít nhất một từ đặc trưng) — áp dụng cho tổng hợp tri thức và câu trả lời giới hạn chẩn đoán | `disease_scope.py` (mới), `knowledge_synthesis.py`, `diagnosis_limits.py` |
| UC5 lượt 1: phần triệu chứng "chưa hoàn tất" dù tài liệu đúng bệnh có câu triệu chứng | Chỉ khi câu của mô hình bị loại vì dùng tài liệu bệnh khác: trích **nguyên văn** câu chứa từ khóa của phần hỏi từ tài liệu đúng bệnh, có số nguồn | `knowledge_synthesis.py` |
| UC5 lượt 3: "tài liệu chưa nêu cách kiểm tra" / lẫn câu không phải triệu chứng | Lấy câu mô tả dấu hiệu trên bộ phận cây (đọc có dấu; bỏ tiêu đề, "mùa khô/mùa mưa") | `diagnosis_limits.py` |

Kiểm thử: unit backend **1340 passed, 23 skipped**; frontend **101/101**. Test mới trong
`backend/tests/unit/test_demo_usecase_fixes_20261221.py`.

### Cần reviewer nông học
- `disease_scope.same_disease`: coi "héo đỏ đầu lá" và "héo khô đầu lá" là cùng một bệnh (cùng từ đầu "héo" + chung
  "đầu lá"); "héo rũ", "thối rễ" là bệnh khác. Quy tắc theo tên, chưa có danh mục đồng nghĩa đã duyệt.
- `sensor_quality.invalid_soil_reading`: pH đất ≤ 0, hoặc ≥ 3 kênh đất cùng bằng 0 → coi là không hợp lệ.
- Tài liệu Lâm Đồng 2025 ghi mục "Bệnh héo khô đầu lá **dừa**" trong quy trình cây dứa (có thể lỗi chính tả của tài liệu
  nguồn); agent trích nguyên văn.

### Việc chưa làm
- Chưa chạy lại replay DS65 / judge cho bản sửa này (theo yêu cầu chỉ test web), nên chưa có điểm mới.
- Dự báo theo giờ thật không có tổng lượng mưa; agent không tự cộng chuỗi giờ.
