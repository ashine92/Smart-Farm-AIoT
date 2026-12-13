# Sửa nhận diện nguồn bơm và lịch sử trạng thái — 07/12/2026

## 1. Nguyên nhân đã đối chiếu

`operational_requests.resolve_target()` lọc inventory bằng `pump_device()`, chỉ nhận các loại `pump`, `irrigation_pump`, `pump_controller` hoặc actuator có tên bơm. Vì thế sensor node đa chức năng bị loại trước execution, sinh đúng thông báo “chưa có bơm phù hợp được đăng ký”. Lớp kiểm tra mới ở registry/handler (`operational_policy.load_target`) trước sửa cũng bắt buộc `is_pump(device)` cho cả thao tác đọc lịch sử và điều khiển.

Dashboard lại dùng `/telemetry/history` → `get_hardware_history()`, đọc ThingsBoard timeseries từ trạm có metadata ThingsBoard ID. `has_pump` được xác định từ mẫu telemetry, không từ `device_type`. WebSocket worker đọc `pump`/`pump_status`; `useTelemetry.js` còn chấp nhận một số alias trạng thái. Firmware `main.c` gửi `{"pump":0/1}` chung telemetry của trạm, kể cả khi trạng thái thay đổi qua nút tại chỗ. Do đó nhật ký lệnh từ chat không thể bao phủ các lần thay đổi này.

Một sai lệch khác: `pump.get_history` trước sửa chỉ truy vấn `tool_executions` với `tool_name='device.control'`, LIMIT 50. Đây là audit yêu cầu/lệnh, không phải lịch sử trạng thái thiết bị. Thay đổi lần này chuyển tool sang nguồn trạng thái telemetry; audit cũ vẫn nằm trong DB, không bị xóa.

## 2. Ánh xạ và dữ liệu thật

Farm: **Nông trại Dứa HCM**, ID `11497658-c7a1-43a8-a1f2-a973af70537a`.

| Thiết bị vật lý | ID nội bộ | ThingsBoard ID từ metadata | Loại | Bằng chứng bơm |
| --- | --- | --- | --- | --- |
| DATA | `fec0288c-d709-4eaf-a3b1-5d268db1a8de` | `acf22440-d448-11f1-bab1-0dcd09e3d48b` | sensor_node | key `pump`, mẫu gần nhất hợp lệ là OFF/0 |
| SENSOR_2 | `71720c9a-c138-4a7c-9870-a87b58057648` | `c33db4c0-cbbb-11f1-8030-1df5d66d741d` | sensor_node | key `pump`, mẫu gần nhất hợp lệ là OFF/0 |
| sensor | `f240c115-7d73-44c9-b1bb-5fd0a34893f1` | `ac358130-c3c4-11f1-890c-f73439e59bea` | sensor_node | Các key kiểm tra chỉ trả null, không được nhận là có bơm |

Quan hệ farm–device lấy từ cột `Device.farm_id`, không lấy farm ID trong JSON telemetry. Dashboard và resolver đã được gọi với cùng farm; kết quả `has_pump` khớp với hai nguồn đầu, loại nguồn thứ ba. Không tạo thiết bị/UUID giả hoặc thay loại trạm.

`thingsboard_device_id()` dùng chung cho Dashboard và inventory; không lấy ID mặc định toàn cục làm nguồn chat khi không có quan hệ farm–device. Alias duy nhất phía backend vẫn là `telemetry_service.SENSOR_ALIASES['pump']`: `pump`, `pump_status`, `pumpState`, `pumpStatus`, `pump_state`, `setValue`, `setPump`. Hai alias trạng thái camel/snake được bổ sung từ hook Dashboard hiện có. Khi một alias chứng minh capability, lịch sử truy vấn cả họ alias để không mất dữ liệu do firmware đổi key. `observed_keys` chỉ ghi những alias thực có giá trị hợp lệ.

Kênh mặc định là `pump`, thuộc thiết bị thật. Trạm có nhiều kênh có thể dùng metadata tùy chọn `pump_channels`, mỗi phần tử gồm `id`, `label`, `keys`; đây là ánh xạ tập trung trong resolver mới, không có endpoint cấu hình hay migration mới. Không gán cấu hình giả vào dữ liệu production. Nhiều kênh được kiểm thử bằng simulator; dữ liệu thật hiện tại dùng một kênh trên mỗi trạm.

Capability đọc này không phải quyền điều khiển. `device.control` vẫn yêu cầu nhận diện bơm điều khiển theo chính sách trước đó, approval và interlock. Trạm chỉ có telemetry bơm không được cấp quyền điều khiển.

## 3. Luồng sau sửa và phạm vi file

Qwen vẫn nhận shortlist và đề xuất tool. Sau khi tool hợp lệ trong shortlist là `pump.get_history`, backend bổ sung capability cho các thiết bị thuộc farm được phép, xác thực đối tượng, rồi thực thi hoặc trả selection hiện có. Một nguồn hợp lệ có thể dùng trực tiếp; nhiều thiết bị hoặc kênh cần chọn. Lỗi dò capability không được kết luận thành “chưa đăng ký bơm”. Không thêm nhánh regex chọn tool trong Qwen; regex mới chỉ đọc tham số `channel_id` được chỉ định rõ. Luồng cloud giữ router hiện có và dùng resolver đọc chung.

Khoảng thời gian được đóng thành `start_ts`/`end_ts` trước selection. Pending giữ hai mốc này; API resume truyền đúng mốc và kênh đã chọn. Không tính lại “7 ngày qua” lúc người dùng chọn. Farm ID rỗng, placeholder, UUID zero, ID lạ hoặc thiết bị khác farm bị chặn, không thay bằng farm/device khác. Đọc lịch sử yêu cầu cả quyền `device.view` và `telemetry.view`; capability discovery cũng không đọc telemetry khi thiếu quyền. Catalog dùng quyền telemetry cho tool lịch sử.

| File | Vai trò |
| --- | --- |
| `backend/app/services/pump_sources.py` | Resolver capability đọc; tái sử dụng aliases/parser; mapping kênh, cache theo request, inventory có phân quyền, đóng khoảng thời gian. |
| `backend/app/services/pump_history.py` | Truy vấn timeseries thực, phân trang raw, baseline, chuẩn hóa và dựng thay đổi trạng thái, metadata nguồn/chất lượng/trace. |
| `backend/app/services/telemetry_service.py` | ThingsBoard ID chung; parser không biến giá trị sai thành OFF; Dashboard dùng cùng bằng chứng capability và bỏ qua alias lỗi để thử alias hợp lệ. |
| `backend/app/agents/unified_router.py`, `execution_context.py` | Inventory giữ kênh đã cấu hình và TB ID, không mang credential vào model; cloud dùng cùng resolver. |
| `backend/app/agents/operational_requests.py` | Tách target đọc lịch sử khỏi target điều khiển; selection trạm/kênh, giữ khoảng thời gian. |
| `backend/app/agents/qwen_loop.py` | Dò capability sau quyết định tool; giữ cửa sổ truy vấn; trace resume cùng request/tool-call ID và arguments thực thi thực tế. |
| `backend/app/mcp/core/context.py` | Cache capability riêng tư trong request; không thành tham số model. |
| `backend/app/mcp/core/operational_policy.py` | Recheck quyền, farm–device và kênh đọc; giữ chính sách điều khiển riêng; không thay farm ID rỗng bằng context. |
| `backend/app/mcp/tools/database_tool.py` | `pump.get_history` gọi reader telemetry, schema thêm kênh và mốc cố định; bỏ truy vấn audit LIMIT 50 làm lịch sử trạng thái. |
| `backend/app/agents/operational_results.py` | Renderer xác định cho telemetry, nguồn, mẫu đầu, khoảng thiếu và retention; vẫn giữ nhánh renderer cho dữ liệu audit cũ có provenance cũ. |
| `backend/app/api/v1/chat.py` | Resume selection tải lại capability/quyền và truyền arguments thật vào trace execution. |
| `backend/app/core/config.py` | Giới hạn reader lịch sử. |

Không đổi mã frontend trong lần sửa này. Giữ cơ chế thẻ selection/ownership/resume hiện có. Không thêm dependency, schema DB hoặc commit; các thay đổi sẵn có của workspace được giữ nguyên.

## 4. Ngữ nghĩa dữ liệu và giới hạn

Các GET ThingsBoard dùng `agg=NONE`, `orderBy=ASC`, cursor timestamp tăng, phân trang từng key. Một mẫu trước khoảng được lấy bằng `startTs=0`, `endTs=start_ts-1`, `orderBy=DESC`, LIMIT 1; chỉ dùng làm baseline nếu đủ gần. Không dùng latest ngoài khoảng để thay lịch sử. Không fallback sang nhật ký lệnh khi telemetry rỗng/lỗi.

Parser giữ 0/false là OFF, bỏ giá trị không hợp lệ/NaN. Mẫu được sắp theo timestamp, gộp timestamp/alias trùng; alias mâu thuẫn cắt tính liên tục và sinh cảnh báo. Mẫu trạng thái lặp không thành sự kiện mới. Mẫu đầu không tự thành một lần bật/tắt; cần baseline trước đó để nhận thay đổi. Khoảng cách mẫu quá ngưỡng làm gián đoạn, không suy đoán chuyển trạng thái trong khoảng đó. Timestamp sự kiện là lần đầu quan sát mẫu mới, không cam kết thời điểm chuyển mạch chính xác hay lưu lượng nước thực tế.

Mặc định: `PUMP_HISTORY_PAGE_SIZE=1000`, `PUMP_HISTORY_MAX_PAGES=20`, `PUMP_HISTORY_TIMEOUT_SECONDS=20`; HTTP timeout không quá 8 giây mỗi request. Discovery tối đa 4 thiết bị đồng thời, cache trong request; Qwen chờ resolver trong ngân sách tối đa 10 giây và stop hiện có. Không tăng timeout Qwen hoặc tổng lượt. Khoảng truy vấn tối đa 31 ngày. Ngưỡng mất tính liên tục hiện theo chu kỳ telemetry 300 giây × hệ số 2 = 600 giây. Hết trang phải có `HISTORY_TRUNCATED`; phản hồi chỉ hiển thị tối đa 200 sự kiện đầu và nói rõ phần hiển thị.

`pagination.exhausted` chỉ chứng minh đã đọc hết phần API trả trong giới hạn truy vấn, không chứng minh retention đủ 7 ngày hay telemetry liên tục. `coverage.retention_verified` và `continuous_coverage_verified` không tự chuyển true. PostgreSQL `telemetry`/`telemetry_raw` hiện không có cột pump để khôi phục trạng thái, nên không dùng bản sao cảm biến làm nguồn lịch sử bơm thay thế.

Trạng thái phân biệt gồm `NO_HISTORY`, `CURRENT_ONLY_NO_HISTORY`, không có capability/mapping, thiếu quyền, sai target/kênh, nguồn chưa cấu hình, lỗi/timeout telemetry và cần selection. Phản hồi rỗng không khẳng định “bơm chưa hoạt động”.

## 5. Kiểm thử

- Hồi quy cuối: **218 passed, 17 warnings**, 70,16 giây; [XML](../backend/reports/pump_telemetry_history_tests.xml). Gồm telemetry/Dashboard, độc lập/đa chức năng/đa kênh, Qwen loop/trace, cloud/shared router, selection, replay và approval/interlock giả lập.
- Nhóm hợp đồng tập trung: **109 passed** trước kiểm tra cuối về farm ID không hợp lệ; [XML](../backend/reports/pump_history_final_contract_tests.xml). Các test tương ứng cũng nằm trong bộ 218 cuối.
- Frontend unit/render interaction và trace: **23 passed**. Không build lại frontend vì lần sửa này không đổi mã UI.
- `git diff --check`: không lỗi whitespace, có cảnh báo LF/CRLF của workspace.

Test mới không mock sẵn câu trả lời cuối: dùng resolver thật, HTTP MockTransport có pagination/cursor, registry và handler thật, policy có DB fixture, rồi kiểm tra dữ liệu/sự kiện/arguments. Bao gồm mất quyền, không đọc nguồn ngoài farm, ID sai không fallback, 0/false, alias trùng/mâu thuẫn, đảo thứ tự, khoảng trống, thiếu lịch sử, lỗi/timeout, giới hạn trang, selection nhiều kênh và resume đúng mốc 7 ngày. Spy trên command service phải không được gọi; không sinh approval ghi cho query đọc. Các kiểm thử điều khiển đều giả lập, không có RPC thật.

## 6. Kiểm chứng thực tế và phần chưa xác minh

Đã gọi chat HTTP/SSE thật với Qwen2.5:1.5b và ADMIN hiện có, registry/handler/ThingsBoard thật, dùng session chẩn đoán riêng rồi xóa. Không thao tác trình duyệt để chụp UI trong lần sửa này. Không tự đổi provider hoặc cấp thêm quyền cho tài khoản.

- [Hai lượt catalog mặc định](../backend/reports/pump_history_real_readonly.json): lượt selection DATA kết thúc ANSWER; lượt chỉ định UUID DATA đọc tool thành công nhưng model kết thúc TIMEOUT. Cờ đánh giá ban đầu chỉ xét execution đã được sửa, giữ lại dưới `execution_only_check_passed`; lượt TIMEOUT không được tính hoàn tất.
- [Lượt kiểm tra trace trước mở rộng toàn bộ alias](../backend/reports/pump_history_before_alias_expansion.json): filter công cụ hiện có chọn `pump.get_history`, hai lượt Qwen, một registry/handler/execution, kết thúc ANSWER trong 100,79 giây.
- [Đối chiếu registry cuối với toàn bộ alias/baseline](../backend/reports/pump_history_final_registry_readonly.json): không gọi Qwen trong kiểm tra bổ sung này; 15 GET trong reader, 0 mẫu trong khoảng, `CURRENT_ONLY_NO_HISTORY`, khoảng 15,07 giây toàn chương trình. Một probe capability nằm ngoài bộ đếm GET của reader; không tính probe thành execution nghiệp vụ thứ hai.

Nguồn thật hiện không có mẫu hợp lệ trong 7 ngày đã truy vấn. Mẫu DATA gần nhất `1794993433314` là OFF, thuộc 18/11/2026, ngoài khoảng. Vì vậy chưa thể đưa ra một danh sách bật/tắt thực tế cho 7 ngày này; chưa xác minh được nguyên nhân là retention hay thiết bị ngừng gửi. Không bịa sự kiện từ mẫu OFF cũ hoặc audit lệnh. Cloud/Azure đã kiểm tra hồi quy mock/router/renderer và chính sách dùng chung; chưa gọi Azure thật. Nhiều kênh, phân trang có dữ liệu và các chuyển trạng thái được kiểm chứng bằng simulator; dữ liệu thật hiện rỗng trong khoảng nên không tuyên bố đã quan sát chuỗi ON→OFF thực tế.

Script tái chạy: `backend/scripts/verify_pump_history_readonly.py` (chat thật) và `verify_pump_registry_readonly.py` (registry thật không model). Hai script không gọi endpoint confirm/reject/control, không cập nhật thiết bị hoặc farm. Độ trễ Qwen là quan sát local, không phải benchmark SLA; timeout của lượt chỉ định thiết bị vẫn là giới hạn đã ghi nhận, không bị che bằng tăng timeout.

### Lượt chat trên mã cuối và trace mẫu

[Report chat cuối](../backend/reports/pump_history_final_readonly.json) chạy sau khi nạp bản cuối và bộ 218 test đạt. Dùng lựa chọn công cụ có sẵn `selected_tools=['pump.get_history']`; không đổi router để ép tool cho người dùng. Tiêu chí đạt yêu cầu cả execution thành công và kết thúc `ANSWER`, đúng cửa sổ 7 ngày, không có approval. Kết quả: **passed=true**, hai lượt Qwen, **registry_started=1**, **handler_started=1**, một execution, 15 GET của reader, không phân trang thiếu, 0 mẫu trong khoảng; session chẩn đoán đã xóa.

| Lượt kiểm chứng | Tổng giây | Qwen 1 / 2 giây | TTFT 1 / 2 giây | Tool giây | Kết thúc |
| --- | ---: | --- | --- | ---: | --- |
| Catalog mặc định, selection DATA | 273,644 | 116,494 / 126,868 | 97,862 / 120,495 | 2,666 | ANSWER |
| Catalog mặc định, UUID DATA trong lượt | 261,161 | 102,856 / 150,138 | 65,562 / chưa nhận token | 1,631 | **TIMEOUT**, không tính hoàn tất |
| Filter lịch sử, trace trước mở rộng toàn bộ alias | 100,791 | 28,532 / 60,149 | 15,846 / 60,105 | 3,627 | ANSWER |
| **Mã cuối, filter lịch sử, selection DATA** | **82,712** | **13,548 / 55,714** | **8,028 / 41,554** | **3,461** | **ANSWER** |

Request cuối `c9dbe92c-6d3a-43b7-b92b-183d113993e3`; tool-call `tc_c9dbe92c_1`. Định danh token action/approval không cần công khai trong trace.

| Event suffix | Phase | Quan sát thực |
| --- | --- | --- |
| ev:1 | retrieval | 117,794 ms |
| ev:3 | model | 13.547,576 ms; Qwen chọn `pump.get_history` |
| ev:5 | target_resolution | 798,257 ms; có nhiều trạm hợp lệ nên selection |
| ev:7 | response | WAITING_USER, chưa execution |
| ev:8 | validation | accepted_after_selection, DATA/kênh pump, hai mốc giữ nguyên |
| ev:9–10 | registry/handler | started, cùng tool-call ID |
| ev:15 | telemetry | 15 GET, `CURRENT_ONLY_NO_HISTORY`, sample_count=0, record_count=0, truncated=false |
| ev:16 | handler | completed, 3.238,038 ms; query_count=4 là **SQL** trong handler, khác 15 GET ThingsBoard |
| ev:17 | registry | SUCCESS, 3.364,828 ms |
| ev:18 | execution | returned, 3.460,720 ms; args có đúng device, channel và thời gian |
| ev:20 | retrieval | 5.457,529 ms |
| ev:22 | model | 55.714,421 ms; quyết định kết thúc |
| ev:24 | response | ANSWER |

Arguments thực: farm `11497658-c7a1-43a8-a1f2-a973af70537a`, device `fec0288c-d709-4eaf-a3b1-5d268db1a8de`, channel `pump`, `days=7`, `start_ts=1796049302288`, `end_ts=1796654102288`. Cả validation, telemetry và execution dùng cùng hai mốc, chênh đúng 604.800.000 ms. Khoảng hiển thị: **30/11/2026 21:35:02 → 07/12/2026 21:35:02, giờ Việt Nam**.

Phản hồi cuối xác nhận đã nhận diện DATA/kênh pump, không có mẫu trong khoảng; mẫu OFF gần nhất lúc **18/11/2026 16:17:13** nằm ngoài khoảng, không dùng thay lịch sử. Kiểm tra `information_schema.columns` trên PostgreSQL thật cũng trả `pump_columns=[]` cho hai bảng `telemetry` và `telemetry_raw`.
