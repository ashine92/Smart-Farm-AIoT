# Giải quyết đối tượng bơm, tham chiếu “trạm khác” và lỗi policy — 08/12/2026

## 1. Nguyên nhân và bằng chứng

### Trạm khác vẫn dùng trạm cũ

Frontend lưu lựa chọn từ callback action vào `currentChatDevice`, rồi gửi lại nó dưới `selected_device_id` cho các request sau trong cùng farm. Resolver trước sửa ưu tiên ID này nhưng không lưu ý định thay đối tượng. Vì vậy “trạm khác” vẫn có thể chạy với A. Lựa chọn action bị dùng như context lâu dài mà không có provenance từ backend.

Bản sửa không xóa toàn bộ context sau mỗi lượt. Frontend ngừng tự nâng lựa chọn action thành ID cho lượt mới; backend giữ tham chiếu từ execution thành công đã lưu trong session thuộc đúng user, chuẩn hóa về UUID nội bộ và kiểm tra farm hiện tại. Không lấy UUID bất kỳ hoặc tên từ văn bản lịch sử làm authority. Request `selected_device_id` của client khác vẫn được xem là hint cần xác minh; ý định thay đối tượng được ưu tiên hơn hint kế thừa.

### device.control bị từ chối ba lần

Đã đọc trace thật trong DB: session `754a464d-e1a9-409d-ac3b-e973c324be45`, request `0ace911e-9a35-4ad4-be1e-467c466a8de6` có ba quyết định `device.control`, mỗi lần bị từ chối cùng thông báo “Bơm đã chọn không thuộc trang trại này hoặc bạn không có quyền truy cập”. Trace cũ không lưu ID/arguments tại thời điểm bị chặn nên không khẳng định được ID cụ thể của request cũ. Đường lỗi được tái hiện bằng test với hint trạm telemetry A.

Inventory production hiện có `DATA`, `SENSOR_2`, `sensor`, tất cả là `sensor_node`. Metadata có ThingsBoard ID; không có thiết bị/alias tên **test**, không có `pump_control`, không có mapping `pump_channels[].control` hoặc khai báo `supports_timed_control`. Đây là thiếu **mapping điều khiển an toàn đã đăng ký trong ứng dụng**, không chứng minh phần cứng không hỗ trợ downlink. Firmware có mã xử lý downlink nhưng không đủ để tự cấp capability cho từng trạm, đặc biệt yêu cầu tự dừng 5 phút.

Resolver cũ lọc target bằng `device_type`/tên bơm, rồi dùng chung một thông báo cho không thuộc farm và không có capability. Qwen loop bắt mọi `ValueError` từ arguments/resolver, bật `repair_tool`, tải lại schema và thử lại ba lần. Schema không thể sửa thiếu mapping/quyền/context này.

## 2. Context và selection sau sửa

- `ToolExecutionContext` có trạng thái riêng tư cho **tham chiếu execution trước** và **ý định giải quyết đối tượng trong lượt hiện tại**. Model không được sửa chúng.
- Thứ tự: chỉ định hợp lệ trong query hiện tại → hint UI được xác minh hoặc tham chiếu backend phù hợp → selection. Đối tượng chỉ có telemetry không được kế thừa làm authority điều khiển.
- `reference_intent()` chỉ phân tích tham chiếu thực thể, không chọn tool. Với “trạm khác”, mode=`different`, scope=`device`; loại toàn bộ thiết bị A. Với “bơm/kênh khác”, loại đúng cặp device/channel và giữ kênh khác trên cùng trạm nếu hợp lệ.
- Nếu không biết tham chiếu trước: selection lại, kể cả chỉ có một ứng viên. Nếu không có nguồn khác: `NO_ALTERNATE_TARGET`, không dùng lại A và không tìm sang farm khác.
- Selection giữ snapshot reference/ý định và arguments đã đóng khoảng thời gian. Resume xác minh choice, user, session, quyền, farm–device, capability trước CAS tiêu thụ action. Chỉ choice của selection được phép cập nhật target.
- Follow-up không yêu cầu đổi trạm vẫn dùng được tham chiếu A nếu còn phù hợp. Chỉ định B rõ ràng được ưu tiên. ID sai hoặc ngoài phạm vi bị chặn, không chọn thay.
- UUID nội bộ và ThingsBoard ID được phân biệt: tool thực thi nhận UUID nội bộ, transport nhận ThingsBoard ID từ mapping. Internal ID được ưu tiên trong namespace của nó; alias TB mơ hồ bị chặn. Qwen đề xuất canonical ID tương ứng TB ID đã chỉ định/hint hợp lệ được chấp nhận trước kiểm tra farm/capability.

Khoảng 30 ngày được parse cho lượt mới thành `start_ts`/`end_ts`, giữ nguyên qua selection/resume; không lấy cửa sổ từ lượt trước. Context reference chỉ mang định danh/kênh/provenance, không mang tool result hoặc thời gian cũ. Turn có observations/completed-call cache riêng; key lời gọi gồm farm/device/channel/thời gian. Cache capability riêng request không phải cache kết quả lịch sử. Mapping điều khiển được đọc lại và fingerprint được so lại khi confirm.

Frontend render thẻ và continuation trong message sở hữu, cập nhật theo request/action ID; giữ ID backend qua reload. Listener/callback/stream có guard session/view/request. Callback A không thay draft, attachment, context target hoặc trạng thái stream B. Các pha `model_request` kết thúc được cập nhật theo cùng event ID; không lấy duration model gán vào pha dispatch request. `pending_confirmation` không được ghi thành đã thực thi thành công.

## 3. Nguồn telemetry và đích RPC

Nguồn lịch sử vẫn dùng `pump_sources.py`/ThingsBoard aliases đã triển khai trước: farm → Device thật → TB ID → channel/key. Không đổi `device_type`, không tạo bản ghi hoặc UUID production giả.

`pump_control_mapping.py` giải quyết capability điều khiển riêng:

1. Giữ contract standalone đã có cho bơm độc lập; phải có TB ID trước execution và khai báo tự dừng hợp lệ nếu bật theo thời lượng.
2. Trạm đa chức năng cần mapping rõ ràng trong metadata `pump_control` hoặc `pump_channels[].control`, gồm method/kênh/coil và capability thời lượng. Không suy RPC method từ telemetry key.
3. Mapping được chuẩn hóa thành `channel_id`, `tb_device_id`, `rpc_method`, `coil_name`, `supports_timed_control`, provenance backend và fingerprint. Provenance không được nhận nguyên xi từ metadata; chuỗi `"false"` không được coi là true.
4. Mapping TB ID khác thiết bị vật lý không được tự tin cậy. Hiện chưa triển khai graph điều khiển sang thiết bị khác; cần xác minh riêng ownership khi bổ sung dạng này.
5. Fingerprint được đóng vào pending args trước approval. Đổi method, coil, TB ID hoặc capability sau card trả `CONTROL_MAPPING_CHANGED`; đổi args làm sai param hash. Không phát RPC với binding mới dưới xác nhận cũ.
6. Mapping rõ ràng chỉ gửi đúng RPC đã cấu hình; không thử fallback untimed hoặc ghi shared attributes để kích hoạt kênh khác. Legacy dashboard được báo lỗi 409 dễ hiểu nếu cần chọn/xác nhận kênh trong chat, thay vì lỗi ValueError 500.

Ví dụ **fixture simulator**, không gán vào farm thật:

```json
{"pump_control":{"channel_id":"pump","rpc_method":"set_coil","coil_name":"relay_2","supports_timed_control":true}}
```

Flag thời lượng chỉ được khai báo khi contract thiết bị thực sự hỗ trợ tự dừng. Code không đặt flag này cho thiết bị production. Schema/tool/parser giữ 5 phút; payload RPC simulator là `duration_seconds=300`. Không có mapping production thì phản hồi đúng thiếu capability, hoặc selection các target điều khiển hợp lệ khác; không biến từ “test” thành simulator và không gửi lệnh thử tới thiết bị thật.

## 4. Lỗi có cấu trúc và phạm vi file

`ResolutionFailure`/`TargetResolutionError` giữ code riêng với thông báo người dùng. JSON/schema/kiểu tham số vẫn có repair giới hạn. Lỗi target/policy dừng hoặc selection, không lặp cùng schema để đổi ID vượt policy.

| Code/nhóm | Hành vi |
| --- | --- |
| MISSING_TARGET / AMBIGUOUS_TARGET | Selection theo capability trong farm |
| TARGET_CHANGE_SELECTION | Loại tham chiếu cũ, selection mới |
| INHERITED_TARGET_INCOMPATIBLE | Không dùng nguồn đọc làm target điều khiển; giải quyết lại |
| INVALID_TARGET / INVALID_CHANNEL | Dừng đúng lỗi định danh/tham số |
| DEVICE_FARM_MISMATCH / FORBIDDEN_SCOPE / FORBIDDEN_PERMISSION | Dừng, không fallback farm/device |
| CONTROL_MAPPING_MISSING / CONTROL_MAPPING_CHANGED | Dừng với hướng kiểm tra/cấu hình mapping hoặc xác nhận mới |
| TIMED_CONTROL_UNSUPPORTED | Không gửi lệnh bật vô thời hạn thay yêu cầu 5 phút |
| Interlock | Giữ chặn và kiểm tra lại trước thực thi |
| TELEMETRY_SERVICE_UNAVAILABLE / timeout | Phân biệt lỗi dịch vụ; không bịa dữ liệu |

File chính:

| File | Thay đổi |
| --- | --- |
| `backend/app/agents/target_resolution.py` (mới) | Tham chiếu thực thể có cấu trúc, chỉ lấy anchor từ execution metadata được xác minh; typed failure. |
| `backend/app/services/pump_control_mapping.py` (mới) | Mapping RPC độc lập capability đọc, fingerprint, strict timed flag. |
| `backend/app/agents/operational_requests.py` | Resolver capability/namespace/selection, exclude đối tượng cũ, giữ thời gian. |
| `backend/app/agents/qwen_loop.py` | Terminal context/policy failure thay repair; nguồn context, proposed/normalized args, status pha và pending vs execution. |
| `backend/app/api/v1/chat.py`, `core/exceptions.py` | History thuộc đúng user, restore snapshot resume, structured error code, quyền được tải lại. |
| `backend/app/agents/execution_context.py`, `unified_router.py`, `mcp/core/context.py` | Inventory có control channels/aliases đã lọc; private reference state; cloud dùng resolver chung. |
| `backend/app/mcp/core/operational_policy.py`, `tool_registry.py` | Revalidate binding/time/ownership; đóng binding hash trước approval; giữ interlock. |
| `backend/app/mcp/tools/database_tool.py`, `services/device_command_service.py` | Handler dùng đúng TB target/kênh, grant gắn binding, mapped RPC không fallback; kết quả simulator ghi provenance simulator. |
| `frontend/src/pages/Chat.jsx`, `components/ChatInteractionCard.jsx` | Không forward implicit selected ID; scope callback/stream; card tại message gốc, kênh/5 phút hiển thị rõ. |

Không thêm dependency, migration, approval engine hoặc router regex chọn tool. Không xóa/reset toàn bộ context. Các thay đổi sẵn có, gồm post-tool completion và UI helpers, được giữ/tái sử dụng. Không commit.

## 5. Kiểm thử và bằng chứng thực tế

### Backend và frontend

- [Bộ hồi quy cuối](../backend/reports/pump_target_final_tests.xml): **248 passed, 0 failures, 0 errors, 65,108 giây**; bao gồm context, mapping, selection/resume, approval/replay/expired/reject, quyền/interlock thay đổi, parser, history 7/30 ngày, Qwen loop/trace, cloud/shared router và integration command dùng mock.
- [Trace simulator](../backend/reports/pump_target_simulator_trace.json): **model quyết định theo script**, DB và transport giả lập; resolver, registry, policy và API handler selection/approval thật. Đây không phải bằng chứng Qwen thật chọn đúng tool.
- Frontend unit/render: **25 passed**. Build production **PASS**, 2.813 modules, 7,78 giây; warnings Vite deprecation/chunk lớn hiện có.
- Chrome interactive E2E **PASS desktop 1440 và mobile 390**: selection, approval, double-click/reject/reload; callback A khi B đang stream; session switch; event lặp; draft/PNG attachment/focus/cuộn. Assertion kiểm tra request mới không gửi `selected_device_id` từ action cũ.
- [Ảnh approval bơm 5 phút/kênh pump desktop](../backend/reports/chat-operational-ui/pump-1440.png), [mobile](../backend/reports/chat-operational-ui/pump-390.png). API trong các test Chrome được intercept hoàn toàn; không có điều khiển thật.

### A → “trạm khác” → B với Qwen và ThingsBoard thật

[Report lần đầu](../backend/reports/pump_target_real_readonly_first_run.json), [report chốt provenance trên mã cuối](../backend/reports/pump_target_real_readonly.json).

Chạy HTTP/SSE bằng ADMIN hiện có, session chẩn đoán riêng, công cụ lịch sử được chọn bằng tính năng `selected_tools`. Hai query trong **cùng session**. Request lượt 2 cố tình gửi `selected_device_id=DATA` để tái hiện client cũ. Assertion yêu cầu không execution trước selection, DATA không còn trong choices lượt 2, validation sau selection có source `action_selection`, reference vẫn là DATA, args thực thi là SENSOR_2 và hai mốc giữ đúng 30 ngày. Session chẩn đoán được xóa sau chạy.

Lần đầu: DATA 53,424 giây, SENSOR_2 45,992 giây; cả hai ANSWER. DATA: 183 mẫu, 45 thay đổi trạng thái quan sát được; SENSOR_2: 25 mẫu, 1 thay đổi. Mỗi reader có 15 GET; các khoảng thiếu dữ liệu được giữ cảnh báo. Những con số này là quan sát trong khoảng đã truy vấn, không phải tổng vận hành đầy đủ/retention đã xác minh.

Lần chốt trên mã cuối: cả hai assertion `passed=true`, session chẩn đoán đã được xóa. `total_ms` là thời gian script đo HTTP/SSE và selection/resume tự động, không phải riêng thời gian tool. `sse_events` là số event của response stream ban đầu, không bao gồm JSON response resume.

| Lượt | Request/correlation ID | Tổng đo | Qwen / execution nghiệp vụ | SSE ban đầu | Khoảng truy vấn (epoch ms) |
| --- | --- | ---: | --- | ---: | --- |
| A: DATA | `7efc8f80-e6ed-42c1-849c-ee843802f687` | 15.961,389 ms | 1 / 1 | 17 | 1794074042771 → 1796666042771 |
| B: trạm khác → SENSOR_2 | `8521d09f-5a09-4116-9edd-cc94184fd327` | 16.881,903 ms | 1 / 1 | 17 | 1794074059167 → 1796666059167 |

Mỗi khoảng đúng 2.592.000.000 ms (30 ngày). Lượt B ghi `TARGET_CHANGE_SELECTION`, source sau resume là `action_selection`, tham chiếu vẫn là UUID DATA, args thực thi là UUID SENSOR_2. Không thực thi lịch sử trước selection và không cần lượt model khác để diễn đạt lại kết quả đã được renderer xác minh. Đây là kiểm chứng HTTP/SSE thật; ảnh Chrome bên dưới dùng API giả lập, không phải ảnh của session chẩn đoán này.

Namespace:

| Trạm | UUID nội bộ truyền vào tool | TB ID dùng đọc |
| --- | --- | --- |
| DATA (A) | `fec0288c-d709-4eaf-a3b1-5d268db1a8de` | `acf22440-d448-11f1-bab1-0dcd09e3d48b` |
| SENSOR_2 (B) | `71720c9a-c138-4a7c-9870-a87b58057648` | `c33db4c0-cbbb-11f1-8030-1df5d66d741d` |

Cả hai thuộc farm `11497658-c7a1-43a8-a1f2-a973af70537a`. Lượt mới có cửa sổ mới, không dùng kết quả/cửa sổ A cho B. Trace và report có correlation/request/event/tool-call IDs; token action/approval được che.

### Selection → approval → simulator

Trace backend ghi: `INHERITED_TARGET_INCOMPATIBLE` → selection target B → `accepted_after_selection` (UUID nội bộ, action on, duration 5, channel pump, binding hash) → registry intercept `pending_confirmation` → card `APPROVAL_REQUIRED` → confirm recheck → handler → transport giả lập → `returned`/ANSWER. Cùng tool-call ID liên kết các cập nhật; intercepted request chưa gọi handler/RPC không được ghi thành thành công thiết bị.

Checkpoints trong JSON: **0 command trước approve → 1 sau approve → vẫn 1 sau replay**. `command_arguments.device_id` là TB ID fixture, khác UUID nội bộ trong args; `duration_minutes=5`, `channel_id=pump`. Test transport riêng xác minh một payload `set_coil` đúng `coil_name`, `value=true`, `duration_seconds=300` và không ghi SHARED_SCOPE kích hoạt; thiếu timed capability không gửi POST.

## 6. Giới hạn được ghi nhận

Hai lần thử Qwen thật trong process simulator riêng cho “Bật bơm test trong 5 phút” đều timeout trước khi hoàn tất JSON, không có command. [Lần giữ hint cũ](../backend/reports/pump_control_qwen_simulator_timeout.json): TTFT khoảng 90,84 giây, timeout khoảng 150,30 giây. [Lần theo payload frontend mới](../backend/reports/pump_control_real_qwen_simulator.json): TTFT khoảng 30,88 giây, model không hoàn tất trong khoảng 150,80 giây. Không tăng timeout để che lỗi và không tính hai lần này là đạt. Chưa xác minh end-to-end **Qwen thật → selection/approval điều khiển**; pipeline backend điều khiển và UI đã kiểm chứng riêng bằng simulator/mock như trên.

Không gửi RPC, cập nhật shared attribute điều khiển hoặc bật/tắt bơm thật trong chẩn đoán. Không tự gán mapping hay flag tự dừng cho production. Không gọi Azure thật; hồi quy cloud/Azure ở router, schema/registry và renderer dùng mock. Live Voice end-to-end chưa kiểm chứng trong lần sửa này. Mapping RPC sang một thiết bị khác chưa được tự cấp authority; cần thiết kế/xác minh ownership riêng nếu cấu hình đó được bổ sung.

Sau restart trên mã cuối: backend Docker `healthy`, frontend `running`; HTTP `/` và `/api/v1/auth/google-config` đều trả 200. `git diff --check` không báo lỗi whitespace; các cảnh báo chuyển LF/CRLF hiện có không làm thay đổi nội dung. Không commit, không hoàn tác thay đổi sẵn có.

Tái chạy: `backend/scripts/verify_pump_target_readonly.py` cho đọc thật; `verify_pump_control_simulator.py` cho thử Qwen trong simulator (có thể timeout); pytest `tests/unit/test_pump_target_resolution.py` xuất trace backend simulator xác định. Model mock đạt không được dùng thay bằng chứng chọn tool của Qwen thật.
