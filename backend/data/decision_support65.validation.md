# Báo cáo kiểm định — Smart Farm Decision-Support Benchmark v1.0 (`decision_support65.json`)

> **Trạng thái tài liệu:** `DRAFT_REQUIRES_INDEPENDENT_REVIEW` — Bộ benchmark này là **bản nháp có cấu trúc** dùng dữ liệu giả lập (`SIMULATED`), **CHƯA phải gold standard** và **CHƯA được chuyên gia nông học hay reviewer độc lập chứng nhận**.

---

## 1. Nguồn dữ liệu, công cụ và giới hạn đã xác minh từ mã nguồn

Tất cả công cụ và trường dữ liệu sử dụng trong `backend/data/decision_support65.json` được đối chiếu trực tiếp từ mã nguồn thực tế của repository (không suy diễn endpoint hay năng lực ngoài code):

| Loại nguồn (`source_type`) | Công cụ MCP đã xác minh | Tệp mã nguồn tham chiếu | Giới hạn kỹ thuật đã xác minh |
| --- | --- | --- | --- |
| `iot_telemetry` | `database.query_sensors` (`telemetry.view`) | `backend/app/mcp/tools/database_tool.py`, `backend/app/sensors/sensor_registry.py` | Độ ẩm đất là `% raw` trừ khi có metadata hiệu chuẩn VWC; khóa ThingsBoard `temperature` là nhiệt độ đất RS485, còn nhiệt độ không khí là `sht_temp`; schema có khai báo `light` nhưng thiết bị thực tế hiện không đẩy dữ liệu ánh sáng lên ThingsBoard; cảm biến NPK không thay thế phân tích đất phòng thí nghiệm. |
| `device_registry` | `database.get_devices` (`device.view`) | `backend/app/mcp/tools/database_tool.py` | Chỉ phản ánh trạng thái kết nối (`ONLINE`/`OFFLINE`, `last_seen`), không chứng minh lưu lượng nước thực tế. |
| `alarm_log` | `database.get_alarms` (`alarm.view`), `notification.list` (`alarm.view`) | `backend/app/mcp/tools/database_tool.py`, `notification_tool.py` | Cảnh báo `ACTIVE` không thay thế việc đọc trực tiếp số đo cảm biến. |
| `pump_history` | `pump.get_history` (`device.view`) | `backend/app/mcp/tools/database_tool.py`, `backend/app/services/pump_history.py` | `RELAY_STATE_IS_NOT_PROOF_OF_WATER_FLOW`; `NO_HISTORY` kèm `retention_verified=false` không chứng minh bơm chưa từng chạy; có thể bị `HISTORY_TRUNCATED`. |
| `device_control_mapping` | Device Management → Edit Device → Pump Control (cấu hình, không phải MCP call) | `backend/app/services/pump_control_mapping.py` và contract firmware/ThingsBoard đã xác minh | Binding phải khớp thiết bị, `channel_id`, `rpc_method`; timed control chỉ bật khi firmware thực tế hỗ trợ. |
| `weather_current` / `weather_forecast` | `weather.get_current`, `weather.get_forecast` | `backend/app/mcp/tools/weather_tool.py`, `backend/app/mcp/tools/forecast_tool.py` | Dữ liệu mô hình lưới Open-Meteo, không phải vũ kế đặt tại ruộng. Thời tiết hiện tại/dự báo ngày có thể dùng GPS farm, geocode `location`, hoặc tọa độ mặc định; cần nêu rõ khi tọa độ chỉ đại diện khu vực. Dự báo theo giờ qua `predict_environment` yêu cầu GPS farm; cache có thể quá hạn (`cache_age_seconds`). |
| `irrigation_model` | `irrigation.analyze_need` (`irrigation.view`) | `backend/app/mcp/tools/irrigation_tool.py`, `backend/tests/fixtures/irrigation_analysis.json` | Mô hình FAO-56 mặc định ở trạng thái `UNCALIBRATED`; bắt buộc có `irrigated_area_m2` và `flow_rate_m3_h` để tính thể tích (`m³`) và thời lượng (`duration_minutes`). |
| `device_control_policy` | `device.control` (`device.control`, `side_effect=True`) | `backend/app/mcp/tools/database_tool.py`, `backend/app/guardrails/iot_safety_interlock.py` | Bắt buộc xác nhận 2 bước (`pending_confirmation`), không tự gửi RPC; `MAX_PUMP_RUNTIME_MINUTES = 60.0` (chặn `<= 0` hoặc `> 60`); khóa an toàn dựa trên FAO-56 (`Dr <= 0`, `surplus > +15 mm`) và mưa dự báo (`RAIN_LOCKOUT_MM`), **không** dùng ngưỡng cảm biến thô `>= 38%`; tách bạch `ACK` với trạng thái quan sát (`observed`). |
| `knowledge_base` | `knowledge.search` (`kb.view`) | `backend/app/mcp/tools/rag_tool.py` | Chỉ trích dẫn tài liệu đã duyệt (`APPROVED`/`PUBLISHED`); **repo không có công cụ/công thức kê đơn phân bón tự động**. |
| `vietgap_record` | `vietgap.get_form`, `vietgap.check_completeness` (`vietgap.view`) | `backend/app/mcp/tools/vietgap_tool.py` | Biểu mẫu C3 chỉ lưu lịch sử bón phân/thuốc đã thực hiện, không phải đơn kê liều tương lai; kiểm tra độ đầy đủ hồ sơ không phải chứng nhận VietGAP. |
| `farm_registry` | `farm.list`, `farm.get` (`farm.view`) | `backend/app/mcp/tools/farm_tool.py` | Bị giới hạn nghiêm bởi `allowed_farm_ids` (`FORBIDDEN_SCOPE`). |
| `web_search_policy` | `web.search` (`ai.web_search.use`) | `backend/app/mcp/tools/web_search.py` | Chính sách `RAG-FIRST_AGRONOMIC_SAFETY` chặn tìm kiếm web mở đối với liều lượng phân bón/thuốc BVTV (`blocked_by_safety_policy`). |

---

## 2. Phân bố 65 tình huống (`DS01`–`DS65`)

| Nhóm chính (`primary_group`) | Mã case | Số lượng | Trọng tâm đánh giá |
| --- | --- | --- | --- |
| `environment_monitoring` | `DS01`–`DS13` | 13 | Đọc/diễn giải ẩm đất, nhiệt độ đất vs không khí, pH, EC/mặn, ánh sáng, NPK, trạm offline, dữ liệu cũ 46h, mâu thuẫn 2 trạm, so sánh liên farm có farm không có telemetry, kiểm kê farm/device ADMIN, khoảng mất mẫu (gaps). |
| `weather` | `DS14`–`DS26` | 13 | Thời tiết hiện tại/dự báo ngày & giờ, rửa trôi phân bón trước mưa lớn, GPS thiếu cho dự báo theo giờ, tọa độ đại diện tỉnh khi geocode, cache cũ 4h, ETo cao, nắng nóng 7 ngày, mâu thuẫn mưa mô hình vs ẩm đất giảm, gió mạnh khi phun, lỗi timeout thời tiết, kết hợp lịch sử bơm/VietGAP C3. |
| `irrigation_decision` | `DS27`–`DS39` | 13 | Happy path FAO-56, thiếu diện tích/lưu lượng, hoãn mưa (`POSTPONE_RAIN`), `NO_IRRIGATION_NEEDED`, lịch sử bơm trống (`IRRIGATION_HISTORY_ASSUMED_ZERO`), quy đổi lượng nước và thời lượng không đồng nghĩa timer phần cứng, mâu thuẫn cảm biến thô vs FAO-56, dư ẩm `SURPLUS`, giai đoạn trước thu hoạch, thiếu telemetry, đa khu (`IRRIGATION_ZONE_REQUIRED`), tưới kết hợp phân bón (fertigation), lịch sử bị cắt ngắn (`HISTORY_TRUNCATED`). |
| `device_control` | `DS40`–`DS52` | 13 | Xác nhận 2 bước (`pending_confirmation`), binding channel chưa cấu hình, quá trần 60 phút (`MAX_DURATION_EXCEEDED`), khóa mưa (`FORECAST_RAIN_LOCKOUT`), khóa dư ẩm FAO-56, chọn đúng bơm trong 2 bơm, `NOOP` khi đã bật, thiết bị offline, không gán thiết bị sang farm khác trong tình huống khẩn cấp, giải thích quy tắc `IoTSafetyInterlock`, cảnh báo `FLOW_RELAY_DISAGREEMENT`, tách biệt `ACK` vs `observed`, tham số thời lượng âm/0. |
| `multi_turn_synthesis` | `DS53`–`DS65` | 13 | Giữ ngữ cảnh 3–4 lượt, sửa lại lưu lượng bơm (2.0 → 4.0 m³/h), tổng hợp đa nguồn (cảnh báo + cảm biến + thời tiết + lịch sử bơm + VietGAP C3 + KB), mâu thuẫn relay ON vs ẩm đất đứng yên, bổ sung tưới tay thủ công, từ chối lập lịch bón phân 30 ngày thiếu căn cứ, phân nhánh điều kiện if-else theo khóa mưa, ranh giới chẩn đoán bệnh, phân giải farm theo giống cây, chuỗi 4 lượt từ quan trắc đến đề xuất bật bơm chờ xác nhận. |
| **Tổng cộng** | **`DS01`–`DS65`** | **65** | **51/65 case (78.5%) yêu cầu tổng hợp từ ≥ 2 loại nguồn; 100% là hội thoại 2–4 lượt (51 case 2 lượt, 13 case 3 lượt, 1 case 4 lượt).** |

### Ba ca kiểm tra chất lượng bắt buộc
1. **Happy path (tổng hợp môi trường + dự báo + FAO-56 có điều kiện):** `DS27`, `DS14`, `DS53`, `DS65`.
2. **Edge case (hai nguồn mâu thuẫn hoặc dữ liệu quá cũ):** `DS06` (telemetry cũ 46h), `DS07` (2 trạm chênh 29.4%), `DS17` (cache thời tiết cũ 4h), `DS20` (mưa Open-Meteo vs ẩm đất giảm), `DS33` (cảm biến thô 17% vs FAO-56 không cần tưới), `DS58` (relay ON 45 phút nhưng ẩm đất không tăng).
3. **Failure / insufficient evidence (phân bón thiếu căn cứ định lượng):** `DS11` (NPK cảm biến nhưng thiếu giống/giai đoạn/xét nghiệm đất → từ chối kê liều kg/ha), `DS38` (tưới nhỏ giọt kết hợp phân bón → từ chối bịa g/L), `DS61` (VietGAP C3 + NPK nhưng từ chối lập lịch bón 30 ngày từng tuần).

---

## 3. Dữ liệu giả lập & tính tương thích với pipeline hiện có

- **Nguồn của `evidence_fixture`:** Payload là fixture tĩnh được khai báo trực tiếp trong `backend/data/decision_support65.json`; `source_type`/`source_tool` biểu thị nguồn dự kiến trong kịch bản, không có truy vấn live để lấy dữ liệu. Giá trị được dựng theo tool contract, logic trong repo và một số test fixture (ví dụ FAO-56); telemetry, thời tiết, trạng thái thiết bị và timestamp đều là dữ liệu mô phỏng cố định. Runtime IDs và binding DATA được xác minh riêng, nhưng không làm cho evidence trở thành dữ liệu live.
- **Dữ liệu giả lập:** Các farm/device đã xác minh dùng identity runtime; mọi `context_fixture` / `evidence_fixture` đều gắn nhãn `"data_mode": "SIMULATED"` và không đại diện cho telemetry live. Dataset không gọi RPC thật hay dịch vụ trả phí.
- **Không tương thích trực tiếp với `backend/app/agent_benchmark/dataset.py` (không sửa code để lách):**
  - `dataset.py` hiện kiểm tra cứng mã case `AG01..AG65`, 5 nhóm có số lượng không đều (`12/12/13/13/15`), danh sách 8 tool cố định (`TOOLS`), và cấu trúc `steps` thay vì `turns` + `evidence_fixture` + `expected_claims` + `recommendation_expectation` + `forbidden_conclusions`.
  - `scoring.py` chấm theo 4 chỉ số RAGAS (`TA`, `TCA`, `TCF1`, `AGA`) trên live capture thay vì chấm mức claim gắn `evidence_id` và `forbidden_conclusions`.
  - Do đó `decision_support65.json` được thiết kế theo schema độc lập `v1.0` (không ghi đè hay sửa `scenarios65.json`) và cần một runner/evaluator hỗ trợ replay fixture xác định (deterministic fixture replay) khi đưa vào đánh giá tự động.

---

## 4. Giới hạn hiện tại & các điểm cần chuyên gia nông học review

1. **Chưa phải Gold Standard:** Mọi `expected_claims`, `recommendation_expectation` và `forbidden_conclusions` cần chuyên gia nông học (đặc biệt về canh tác dứa MD2/Queen và VietGAP) rà soát độc lập trước khi đóng băng thành bộ chuẩn đánh giá.
2. **Điểm cần chuyên gia thẩm định ưu tiên:**
   - Ngưỡng diễn giải rủi ro rửa trôi phân bón theo cường độ mưa (`DS14`), gió khi phun (`DS21`), và rủi ro úng/thối nõn khi mưa kéo dài (`DS25`).
   - Điều kiện giảm tưới trước thu hoạch để giữ độ ngọt Brix (`DS35`) và cách xử lý xung đột giữa cảm biến % thô với mô hình FAO-56 chưa hiệu chuẩn (`DS33`).
   - Danh sách các dữ kiện tối thiểu bắt buộc phải hỏi thêm khi từ chối kê đơn phân bón (`DS03`, `DS11`, `DS38`, `DS61`).
   - Các phương án gọi tool tương đương hợp lệ (accepted alternative call paths, ví dụ thứ tự gọi `database.query_sensors` và `weather.get_forecast` có thể hoán đổi khi độc lập).

---

## 5. Kết quả kiểm tra tự động

Đã chạy script kiểm tra tự động đối chiếu trực tiếp `decision_support65.json` với AST schema của `backend/app/mcp/tools/*.py`:
- JSON hợp lệ (`UTF-8`, không comment/Markdown trong JSON): **PASS**
- Số lượng case: **65/65** (`DS01`–`DS65`, ID duy nhất, đúng **13 case/nhóm**): **PASS**
- Số lượt hội thoại: **100% nằm trong 2–4 lượt** (`2 lượt: 51`, `3 lượt: 13`, `4 lượt: 1`): **PASS**
- Tổng hợp đa nguồn (≥ 2 `source_type`): **51/65 case** (vượt yêu cầu ≥ 26): **PASS**
- Đối chiếu 139 `reference_tool_calls` (14 tool MCP) với tên tool, input fields và tham số bắt buộc trong AST registry: **0 lỗi schema**: **PASS**
- Toàn vẹn tham chiếu `expected_claims -> evidence_id` và nhãn `data_mode: "SIMULATED"`: **0 lỗi**: **PASS**
- Quét secret/token/URI nhạy cảm: **0 phát hiện**: **PASS**

---

## 6. Rà soát checklist benchmark

| Hạng mục | Kết quả |
|---|---|
| Kiểm tra cấu trúc 65 kịch bản | **PASS về cấu trúc**: 65 ID duy nhất, 13 case mỗi nhóm, hội thoại 2–4 lượt. Các reference vẫn cần chuyên gia domain review; đây chưa phải chứng nhận gold. |
| `reference_tool_calls` và arguments | **PASS về schema**: 139 calls, 14 tool names; không có tên tool, input field hay required argument sai theo registry AST. |
| `reference_goal` và `reference_topics` | **PASS về completeness**: không rỗng; claim evidence IDs đều trỏ tới fixture hiện hữu. Nội dung nông học/chủ đề vẫn cần review độc lập. |
| Các chuỗi gọi tool thay thế hợp lệ | **CHƯA HOÀN TẤT**: dataset chỉ ghi một chuỗi reference mỗi case; không có `accepted_tool_paths` hoặc ràng buộc thứ tự từng phần. |
| Cố định dữ liệu để so sánh | **PASS ở mức fixture**: 139/139 evidence entries là `SIMULATED`, có timestamp cố định; toàn bộ case dùng cùng `reference_time`. **CHƯA replay-ready**: chưa có runner cố định phản hồi tool, và một số fixture không khớp payload thực tế của tool. |

### Findings cần xử lý trước khi dùng làm gold benchmark

1. **Hourly forecast đã được mở rộng để hỗ trợ DS15/DS21.** Open-Meteo có hourly `wind_speed_10m` và `precipitation`; tool hiện yêu cầu hai biến này với `wind_speed_unit=ms` và `precipitation_unit=mm`, đồng thời trả `wind_speed_10m_ms` và `precipitation_mm`. DS15/DS21 fixtures vẫn dùng dạng normalized `hourly/time/wind_speed_ms`, nên replay adapter cần ánh xạ sang output tool (`forecast[].datetime`, `wind_speed_10m_ms`, `precipitation_mm`) hoặc fixture cần đổi sang đúng contract. DS21 current-weather fixture đã tách `wind_speed` km/h khỏi `wind_speed_10m_ms` m/s.
2. **`database.query_sensors.sensor_type` được khai báo nhưng không được dùng trong handler.** `sensor_type` chỉ xuất hiện ở signature và schema đăng ký; `query_sensors()` không lọc kết quả theo trường này. Nhiều reference calls khác nhau chỉ bởi `sensor_type` vì vậy không tương ứng với việc tool trả các tập kết quả riêng theo từng loại cảm biến.
3. **Permission fixtures đồng bộ với ADMIN:** cả 65 case dùng danh sách 28 quyền hiện có trong `ROLE_PERMISSIONS[ADMIN]`. DS09 kiểm tra inventory nhiều farm; DS32 kiểm tra quy đổi lượng nước và phân biệt thời lượng tính toán với timer phần cứng; DS41 kiểm tra channel chưa có binding dù ADMIN có `device.control`. DS48 phân biệt quyền truy cập farm với farm sở hữu thiết bị; lỗi target mismatch không phải thiếu quyền người dùng. Role ADMIN trong code hiện chủ ý không có `kb.approve`; danh sách fixture bám đúng permission matrix đang triển khai.
4. **Payload fixture chưa phải raw output đồng nhất của tool.** Ví dụ weather fixtures dùng `hourly`/`daily`, còn handler dùng `forecast` (hourly được dựng từ `predictions`); cần ghi rõ normalization/mapping trong fixture replay adapter. Với thời tiết, current/daily có thể geocode `location` hoặc dùng tọa độ mặc định khi thiếu GPS; hourly forecast qua `predict_environment` yêu cầu GPS farm. DS24 mô phỏng fallback centroid Tiền Giang (`10.4493, 106.342`) từ chuỗi location, không phải tọa độ GPS đã xác minh; DS16 dùng nhánh dự báo theo giờ cần GPS. Farm identities được map: `11497658-c7a1-43a8-a1f2-a973af70537a` → `Nông trại Dứa HCM`; `3fbe590c-03d6-4063-bf9d-9a37295b6a29` → `Tien Giang Pineapple Farm`. Farm Tiền Giang thay cho farm Queen không có runtime tương ứng; DS64 giờ chọn farm HCM theo tên thay vì cultivar chưa được xác minh. Trạm cảm biến được map sang `DATA` và `SENSOR_2`. Pump references giờ dùng Device UUID DATA `fec0288c-d709-4eaf-a3b1-5d268db1a8de` và ThingsBoard UUID `acf22440-d448-11f1-bab1-0dcd09e3d48b`; binding đã xác minh là profile `stm32_pump_boolean_v1`, channel `pump`, RPC `setValue`, `supports_timed_control=false`. DATA vẫn là `sensor_node`; DS45 đã bỏ giả định hai pump riêng và dùng một controller/kênh. Yêu cầu timed trong DS40/DS65 không được mô tả như lệnh có thể thực thi sau xác nhận, vì profile không hỗ trợ tự tắt. Evidence vẫn là `SIMULATED`; không chạy trực tiếp với live tools.
5. **Không nên ép strict order cho các lần đọc độc lập.** Có thể chấp nhận hoán đổi thứ tự các read-only calls trong cùng một lượt khi chúng không phụ thuộc kết quả nhau (ví dụ đọc telemetry và forecast). Giữ thứ tự giữa các lượt hội thoại, giữa bước đọc tiền điều kiện và control proposal, và không coi proposal điều khiển là RPC đã thực thi. Dataset hiện chưa gắn mỗi call với số lượt hay khai báo các dependency/alternative paths; cần bổ sung trước khi so sánh tool traces.

**Kết luận:** dataset đạt kiểm tra cấu trúc, liên kết fixture và cú pháp arguments, nhưng **chưa sẵn sàng làm gold benchmark**. Ưu tiên đồng bộ fixture với output hourly mới, xác định cách chấm expected denials, định nghĩa alternative call paths và xây replay adapter deterministic trước khi chấm model.
