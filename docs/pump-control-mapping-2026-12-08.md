# TARGET_BLOCKED do mapping bơm — điều tra, sửa mã và kiểm chứng 08/12/2026

## 1. Kết luận có bằng chứng

**Mapping production thực sự chưa được khai báo; giữ TARGET_BLOCKED.** Không tìm thấy mapping hợp lệ mà agent bỏ qua. Inventory đọc thật của farm Nông trại Dứa HCM (`11497658-c7a1-43a8-a1f2-a973af70537a`) có SENSOR_2, sensor và DATA, đều sensor_node, aliases rỗng và control_bindings rỗng. [Dữ liệu inventory đã lọc](../backend/reports/capability_inventory_readonly.json). Không có tên/alias test; không suy ra simulator từ từ “test”.

Đã đọc README, hướng dẫn backend architect và mã hiện tại; không tìm thấy AGENTS.md. Giữ WIP của các lần sửa trước, không commit. Không thêm dependency, bảng, migration, approval engine hoặc router regex chọn tool.

Hai đường trước sửa:

- **Dashboard**: `Dashboard.jsx` / `FarmMonitoringDashboard.jsx` → `POST /api/v1/devices/pump` → `DeviceCommandService.execute_pump_command` → `_dispatch_rpc` → ThingsBoard `POST /api/plugins/rpc/oneway/{tb_device_id}`. UI gửi UUID nội bộ và TB ID từ metadata trạm. Service cũ có mẫu RPC dự phòng set_coil/setValue/setPump, có shared attributes có thể cùng gây actuation; đây là mẫu transport mặc định, **không phải mapping per-device được xác minh**.
- **Chat**: execution context/inventory → Qwen chọn device.control → resolve_target → control_bindings → policy/registry → pending selection/approval → handler control_device → cùng `_dispatch_rpc`. Resolver đúng khi không xem sensor telemetry như quyền điều khiển. Tuy nhiên service Dashboard chưa đóng binding vào xác nhận và không truyền kênh explicit mapping; form chỉnh thiết bị chỉ tạo lại một nhóm metadata kết nối, có thể làm mất cấu hình đã lưu.

UUID/TB ID được kiểm chứng ở các lần đọc trước và đường đọc hiện có: DATA có UUID nội bộ `fec0288c-d709-4eaf-a3b1-5d268db1a8de`, TB ID `acf22440-d448-11f1-bab1-0dcd09e3d48b`; SENSOR_2 có UUID nội bộ `71720c9a-c138-4a7c-9870-a87b58057648`, TB ID `c33db4c0-cbbb-11f1-8030-1df5d66d741d`. Những định danh đọc được **không xác minh trạm nào thực sự sở hữu relay bơm** và không được tự chuyển thành target điều khiển.

## 2. Contract và nguồn cấu hình được xác minh

Nguồn chung là `Device.metadata_` và resolver `pump_control_mapping.py`, không có bảng RPC per-station khác được dùng trong hai đường trên. Cấu hình ThingsBoard ID dùng chung `thingsboard_device_id(device)`; command service đã tái sử dụng helper này thay danh sách alias riêng. Không dùng UUID nội bộ thay TB ID hay global default khi chưa giải quyết target.

Mapping explicit đọc từ `metadata.pump_control` hoặc `metadata.pump_channels[].control`. Kênh trạm đa chức năng và bơm độc lập vẫn được hỗ trợ. Validator kiểm tra channel_id, rpc_method trong tập contract hiện có, coil_name nếu set_coil, kiểu boolean thật của timed flag, UUID TB ID, channel trùng và target thuộc đúng thiết bị; không nhận payload RPC tự do. Cross-device RPC chưa có graph ownership riêng nên bị chặn. Inventory mang lỗi cấu hình đã lọc, không mang token; cấu hình sai không bị báo thành thiếu quyền.

Firmware lưu tại `firmware/stm32/BANCHINH/Core/Src/main.c` nhận bật/tắt qua boolean params/value và các trường setValue/setPump. Code điều khiển cùng trạng thái pump, hai chân PA1/PA2 không phải bằng chứng hai kênh độc lập. Không thấy xử lý `duration_seconds` hay timer tự dừng trong source hiện tại.

Hoàn thiện **API cấu hình hiện có** `POST/PUT /api/v1/devices`, giữ `device.manage` và kiểm tra quyền farm. Không mở endpoint gửi RPC. Profile đóng `stm32_pump_boolean_v1` được server mở rộng thành:

| Trường | Giá trị contract |
| --- | --- |
| rpc_method | setValue |
| channel_id | pump (kênh logic một bơm của profile firmware này) |
| params | boolean true/false, backend dựng từ enabled |
| ThingsBoard target | UUID đọc từ metadata của đúng Device, không do profile tạo |
| supports_timed_control | **false** |

Profile chỉ là lựa chọn cấu hình sau khi quản trị viên xác minh thiết bị thực sự chạy contract này. Không tự áp dụng vào DATA/SENSOR_2/sensor và không tự backfill. Cấu hình custom set_coil có timed support chỉ có nghĩa khi operator đã kiểm chứng firmware/thiết bị; UI mới không tự cho bật cờ timer.

## 3. Triển khai và an toàn

| File | Thay đổi chính |
| --- | --- |
| backend/app/services/pump_control_mapping.py | Validator dùng chung, profile firmware đóng, diagnostics, từ chối sai method/kiểu/channel/TB target |
| backend/app/api/v1/device.py | Validate metadata trước ghi; merge metadata khi sửa; kiểm tra quyền farm đích khi đổi farm |
| backend/app/agents/unified_router.py, execution_context.py | Inventory giữ diagnostics mapping đã lọc; không đổi loại sensor thành pump |
| backend/app/agents/operational_requests.py | Phân biệt CONTROL_MAPPING_MISSING/INVALID; chỉ rõ trường cần khai báo và đường cấu hình |
| backend/app/mcp/core/operational_policy.py | Chặn cấu hình sai trước grant/handler, giữ farm/device và timed/interlock hiện có |
| backend/app/services/device_command_service.py | Dashboard dùng cùng binding; kiểm tra target/mapping trước approval; không chọn thiết bị đầu tiên; không nhận target không đăng ký dù ADMIN |
| backend/app/core/action_confirmation.py | Tùy chọn so khớp toàn bộ args hiện tại với param_hash trước atomic consume; caller cũ vẫn tương thích |
| backend/app/schemas/device.py | Dashboard request có channel_id và duration_minutes tùy chọn, giới hạn >0 đến 60 phút |
| frontend/src/components/ui/DeviceFormModal.jsx, lib/deviceControlConfig.js | UI chọn profile đóng, cảnh báo chưa hỗ trợ timer; giữ metadata/pump_channels/cấu hình khác khi sửa |
| backend/app/agents/qwen_loop.py, frontend/src/lib/chatTrace.js, LatencyWaterfallChart.jsx | Capability/schema/target mapping tách biệt; blocked và TARGET_BLOCKED hiển thị bị chặn; code tách khỏi thông báo |

Dashboard approval giờ gắn đúng UUID nội bộ, TB target, channel, fingerprint mapping, action, duration và cờ manual_override hiện có. Đổi target/mapping/thời lượng/cờ override cần xác nhận mới; farm và quyền được kiểm tra lại. Approval không tự cho phép RPC. Nhánh kiểm tra cảm biến Dashboard sử dụng dữ liệu backend mới qua policy chung, không lấy soil_moisture do client khai làm nguồn an toàn. Chế độ manual_override tường minh hiện có được giữ, không thêm quyền override mới; không thể đổi cờ sau approval để vượt binding.

Transport chỉ có **một RPC theo binding**; bỏ shared attributes có thể cùng bật bơm và bỏ thử tiếp RPC method khác khi lỗi. Telemetry `pump_command_requested` chỉ ghi ý định, không viết trạng thái quan sát giả. Không tự retry actuation; không sleep trong HTTP để gửi lệnh tắt. Trạng thái transport accepted vẫn khác observed hardware.

Logging command service không ghi approval token. Không nới validation, RBAC hoặc điều kiện timed support. Không có thay đổi catalog chọn tool của cloud/Azure; resolver/transport dùng chung có hồi quy bằng mock. Azure live chưa kiểm chứng.

## 4. Trace trước/sau và chat HTTP thật

Nguyên nhân “Hoàn tất” sai trên UI: backend đã có `status=blocked`, nhưng `chatTrace.js` chưa xem blocked là lỗi; title validation mặc định còn nói “tham số & quyền hợp lệ”. Backend đặt nguyên câu giải thích vào reason, frontend lại gắn nhãn “Mã kiểm tra”.

Sau sửa: `capability_accepted/check=capability` → `schema_accepted/check=argument_schema` → `blocked/check=target_mapping/error_code=CONTROL_MAPPING_MISSING` → response TARGET_BLOCKED. Hai kiểm tra đầu chỉ ghi **Đã kiểm tra**, nêu rõ chưa xác minh đích/quyền/interlock; hai bước sau **Bị chặn**. Không dựng execution khi chưa thực thi.

[HTTP/SSE chat thật](../backend/reports/mapping_real_chat_block.json), request `33611300-0c5d-4f60-bd4b-f1e07660be12`, dùng ADMIN chẩn đoán đã tồn tại, farm production hiện có và Qwen2.5:1.5b thật. `selected_tools` là tính năng chọn công cụ hiện có, gồm ba tool trong kịch bản; không phải router chọn thay model.

| Mốc | Đo được |
| --- | --- |
| Retrieval | 64,614 ms; device.control, pump.get_history, irrigation.analyze_need |
| Qwen | 1 request, TTFT 74.166,241 ms; model 98.011,427 ms |
| Đề xuất | device.control, action=on, duration_minutes=1 |
| Validation | capability/schema kiểm tra xong; target mapping **blocked**, code CONTROL_MAPPING_MISSING |
| Execution / confirmation | **0 / 0** |
| HTTP tổng / SSE | 99.958,900 ms / 16 event |
| Dừng | TARGET_BLOCKED, passed=true, session chẩn đoán đã xóa |

Không coi thời gian này là SLA; không tăng timeout. Script không có nhánh gửi confirm/approval production.

## 5. Kiểm thử và simulator

- [Hồi quy backend](../backend/reports/pump_mapping_final_tests.xml): **307 passed, 0 failures/errors**, 86,13s, 38 warnings; telemetry/history 7/30 ngày, BM25/embedding/cache, Qwen multi-step, shared/cloud router, mapping, API metadata, farm access, approval/interlock/replay và HITL gateway.
- [Kiểm tra sau sửa log](../backend/reports/pump_mapping_log_checks.xml): **24 passed**, 3,36s; có assertion approval token không xuất hiện trong log command service. Không cộng hai bộ thành số test độc lập.
- [Kiểm tra transport bổ sung](../backend/reports/pump_mapping_transport_checks.xml): **28 passed**, gồm bốn case mới về payload boolean bật/tắt, standalone và HTTP504 chỉ một RPC, không shared-attribute actuation/fallback. Đây là bộ chạy riêng sau hồi quy 307 test, không cộng toàn bộ 28 vào số test độc lập.
- Frontend unit/render: **28 passed**. Build **PASS**, 2.814 modules, khoảng 1 phút 20 giây; warnings Vite/plugin deprecation và chunk lớn hiện có.
- Chrome thực render component/form và phase ledger, desktop **1440** và mobile **390**: **PASS**, 0 network writes. Probe không kết nối API production; submit vào callback fixture, kiểm tra profile-only payload và giữ custom metadata. Các lỗi harness ban đầu (sandbox network/import ReactDOM/HTML encoding) đã sửa và chạy lại đạt; không coi lần fail là bằng chứng UI production lỗi.
- [Ảnh trace bị chặn desktop](../backend/reports/pump-mapping-ui/blocked-1440.png), [mobile](../backend/reports/pump-mapping-ui/blocked-390.png), [form cấu hình desktop](../backend/reports/pump-mapping-ui/profile-1440.png), [mobile](../backend/reports/pump-mapping-ui/profile-390.png). Đã xem ảnh sau khi xuất UTF-8 đúng.

[Qwen thật với simulator](../backend/reports/pump_mapping_real_qwen_simulator.json): model và hybrid retrieval thật; inventory/DB/read handler/command transport fixture, HTTP chỉ được phép đến Ollama. Không dùng mock quyết định cuối để tuyên bố model chọn đúng. Ba lượt cùng session:

| Query theo thứ tự | Request ID | Model calls | TTFT / tổng | Read handler / command simulator |
| --- | --- | ---: | --- | --- |
| Bật bơm test 1 phút | b81d1405-453e-40d9-9495-d3ffbc87fffa | 1 | 58,383s / 75,937s | 0 / 1 |
| Lịch sử bơm 30 ngày | 1fa22858-6552-4a3b-ae79-d9e99221908e | 1 | 70,629s / 87,324s | 1 / 0 |
| Bật bơm test 1 phút | 2d1eb2f4-867b-4930-be14-749c0b62166b | 1 | 0,294s / 8,350s | 0 / 1 |

Cả ba passed. Lượt đầu thiếu đối tượng → selection → chọn trạm B fixture → approval → confirm → command simulator đúng TB ID/kênh/1 phút. Hai lượt control đều **0 command trước approve → 1 sau approve → replay HTTP409, vẫn 1**. Lượt history không gửi command. Trace pending_confirmation và returned cùng tool_call_id là cập nhật cùng action, không phải hai execution. Fixture timed support true chỉ để thử pipeline, không cấp flag đó cho production.

Test HTTP MockTransport riêng đối chiếu payload thực: method/coil/value theo mapping, duration_seconds=60 cho fixture timed set_coil; không SHARED_SCOPE và không fallback untimed. Profile STM32 boolean gửi setValue với boolean và chặn timed request. Không có RPC phần cứng thật.

## 6. Việc quản trị viên cần xác minh và giới hạn

**Không tự điền cấu hình vào production.** Thiếu khai báo mapping của trạm sở hữu bơm: channel_id, rpc_method, coil_name nếu set_coil; target phải là ThingsBoard ID của đúng thiết bị; timed support cần cơ chế tự dừng đã kiểm chứng. Không thể xác nhận trạm nào nối relay và firmware đang chạy chỉ từ telemetry hoặc source trong repository.

Đường cấu hình: **Quản lý Thiết bị → Sửa thiết bị → Điều khiển bơm**. Sau khi xác minh đúng trạm/ThingsBoard ID/firmware boolean v1, operator có quyền device.manage có thể chọn profile tương ứng. Thao tác lưu không gửi lệnh. Mapping đa kênh/contract set_coil khác được kiểm tra qua metadata API hiện có, không đưa raw RPC payload cho người dùng thường.

Với yêu cầu **chạy một phút**, profile firmware hiện tại vẫn chặn TIMED_CONTROL_UNSUPPORTED. Cần firmware/controller có tự dừng độc lập với request/backend và cấu hình đã được xác minh; không được chỉ bật cờ supports_timed_control để gỡ chặn. Chưa kiểm chứng relay/ThingsBoard RPC thật, firmware deployed/timer thật, Azure live hoặc Dashboard production thực thi. Các kiểm chứng thực thi trong báo cáo là simulator/MockTransport; chat production chỉ kiểm chứng tới blocked. Không commit, không thay mapping hoặc bật/tắt thiết bị thật.

Backend/frontend đã nạp mã mới; backend Docker healthy, HTTP `/` và `/api/v1/auth/google-config` trả 200. Pending action trong bộ nhớ trước restart hết hiệu lực theo cơ chế an toàn hiện có, không tái tạo token hoặc tự thực thi. Vite/Chrome probe đã đóng sau kiểm chứng.
