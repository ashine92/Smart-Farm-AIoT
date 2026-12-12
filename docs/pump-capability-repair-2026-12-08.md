# Sửa chọn capability và vòng repair bơm — 08/12/2026

## 1. Bằng chứng trước sửa và nguyên nhân

Đọc hướng dẫn README, tài liệu Qwen và skill backend architect; không tìm thấy AGENTS.md qua tìm kiếm repository. Giữ WIP hiện có, không commit, không thêm dependency. Lần sửa này không sửa frontend.

Đã đọc trace lỗi thật từ PostgreSQL, xuất tối thiểu metadata/arguments tại [capability_failure_before.json](../backend/reports/capability_failure_before.json). Request `1ebeb6f7-55d1-4390-9801-4dfa26bf3537`, query **“Bật bơm test trong 1 phút.”**:

| Mốc | Dữ liệu thực |
| --- | --- |
| Shortlist đầu | pump.get_history, device.control, irrigation.analyze_need |
| Model 1 | 56.635,145 ms; chọn pump.get_history |
| Arguments | days=7, hours=0, start_ts=end_ts=1633840000 |
| Validation | INVALID_HISTORY_WINDOW |
| Model 2 | 43.412,895 ms; shortlist chỉ pump.get_history, cùng arguments |
| Model 3 | 15.067,071 ms; shortlist chỉ pump.get_history, cùng arguments |
| Kết thúc | INVALID_DECISION_LIMIT, 3 model calls, **0 tool execution**, 116,799 giây |

`hours=0` được ưu tiên hơn days khi dựng cửa sổ nên bị từ chối. Backend vốn bỏ mốc thời gian do model cung cấp để tự đóng băng cửa sổ; không lấy hai timestamp này làm thời gian vận hành. Vấn đề trước lỗi tham số là model chọn capability lịch sử cho yêu cầu điều khiển. Trong `QwenTurn.run`, mọi ValueError từ arguments trước đây có thể đặt `repair_tool=name`; vòng kế tiếp bỏ shortlist retrieval và chỉ đưa schema tool đó. Không có phép kiểm tra capability trước bước sửa tham số.

Không quy kết BM25 hoặc vị trí đầu shortlist là nguyên nhân duy nhất: control đã ở shortlist và quyết định là của Qwen. Kiểm tra mã cho thấy query retrieval dùng original/current missing của **QwenTurn mới**, không nối raw history; `last_decision`, observations và cache cửa sổ là theo lượt. Lịch sử backend chỉ cấp tham chiếu đối tượng đã xác minh cho resolver. Không tìm thấy cơ chế cache quyết định/arguments xuyên lượt ở đường Qwen này.

Metadata control trước sửa chỉ là một câu tiếng Anh, không có ví dụ thời lượng/phân biệt lịch sử; analysis chưa nêu rõ không bật bơm. Ngoài ra, prompt hiển thị schema registry đầy đủ trong khi native grammar đã bỏ một số trường backend. Kiểm chứng Qwen thật phát hiện model tạo `channel_id=pump_control_1234567890abcdefg`, selection lưu lại rồi resume bị INVALID_CHANNEL. Bằng chứng trung gian tại [capability_simulator_before_channel_contract.json](../backend/reports/capability_simulator_before_channel_contract.json); không có command ở lần bị chặn này.

## 2. Luồng sau sửa

Giữ retrieval BM25/embedding → Qwen đề xuất → backend xác thực → resolver → registry/policy → selection/approval → resume. Không gọi `operation_for_query` hay router cũ để chọn tool trong Qwen.

`action_contract.py` phân tích bảo thủ hành vi câu hiện tại thành trạng thái có cấu trúc (history_read, state_read, pump_control, irrigation_analysis). Module này **không có tên tool, ID, registry hoặc executor**, không dùng purpose/confidence do model tự khai. Đây là kiểm tra tính phù hợp của đề xuất, không phải bộ định tuyến: không tự thay tool hay thực thi. Trường hợp không nhận diện chắc chắn vẫn dùng luồng Qwen và policy. Các clause hợp lệ của yêu cầu nhiều bước được giữ riêng; telemetry/weather/knowledge phụ trợ vẫn có thể được model chọn.

Registry khai báo `operation_kind` tại nguồn metadata thật cho ba capability liên quan. Sau khi Qwen đề xuất, backend kiểm tra contract **trước** normalization, discovery telemetry và tạo pending selection:

- Sai capability → CAPABILITY_MISMATCH, xóa pin/last_decision cũ, giữ câu hỏi gốc, retrieval lại trong catalog đã lọc quyền/availability/selected_tools và capability phù hợp; cho Qwen chọn lại tối đa một lần. Không chuyển tool rồi tự chạy.
- Sai capability lần nữa → dừng cụ thể CAPABILITY_MISMATCH, không lặp ba schema lịch sử.
- Capability đúng, arguments sai có thể sửa → schema repair cùng tool. Cùng đề xuất lỗi tham số của operational tool không đổi → ARGUMENT_REPAIR_EXHAUSTED sau một repair, trước handler.
- Thiếu/mơ hồ đối tượng → selection hiện có. Quyền, farm/device, mapping, interlock vẫn dùng typed errors/policy hiện có, không repair để thử ID khác.
- “Lịch sử bơm trong 1 phút vừa qua” vẫn là đọc. Do schema history chỉ hỗ trợ số nguyên giờ/ngày, trả HISTORY_WINDOW_UNSUPPORTED, không chạy mặc định 7 ngày hoặc điều khiển.

Schema model trong prompt và native Ollama giờ dùng **cùng một hàm** `model_input_schema`. Không đưa channel, binding hash hoặc dữ liệu safety backend cho model tự điền. Device chỉ được đưa dưới dạng enum UUID đã xác minh khi có chỉ định/current selection; farm do backend giải quyết. Channel ghi rõ trong câu hiện tại được parser đọc rồi resolver kiểm tra; channel do model tự tạo bị UNVERIFIED_CHANNEL_ARGUMENT **trước selection**, không bị bỏ qua để vượt validation.

Giữ parser duration hiện có: **1 phút → duration_minutes=1** chỉ sau model chọn control; args này được đóng băng qua selection và approval. “test” không chuyển sang simulator hoặc cấp ID. [Inventory production đọc thật](../backend/reports/capability_inventory_readonly.json) của Nông trại Dứa HCM có SENSOR_2, sensor, DATA, aliases rỗng và control_bindings rỗng: không có đối tượng tên/alias test và chưa có mapping RPC được khai báo trong farm này. Không sửa dữ liệu production để đáp ứng test.

## 3. File và phạm vi ảnh hưởng

| File | Thay đổi |
| --- | --- |
| backend/app/agents/action_contract.py (mới) | Contract hành vi và lỗi capability/window |
| backend/app/agents/qwen_loop.py | Check trước normalization; redecision riêng schema repair; chống lặp arguments; prompt/native schema đồng nhất; trace và thông báo cụ thể |
| backend/app/mcp/core/types.py, tool_registry.py | operation_kind tùy chọn, mặc định None, giữ tương thích đăng ký tool cũ |
| backend/app/mcp/tools/database_tool.py | Metadata control rõ runtime/approval, history_read/control kind; không nới handler |
| backend/app/mcp/tools/irrigation_tool.py | analysis kind, mô tả không tự bật bơm |
| backend/app/mcp/search/semantic_index.py | operation_kind vào searchable text/fingerprint; description/schema/version đã nằm trong fingerprint hiện có |
| backend/app/core/config.py, .env.example | QWEN_MAX_CAPABILITY_REDECISIONS=1 |
| tests/unit/test_action_capability_contract.py (mới) | Tái hiện mismatch, repair, schema contract, trạng thái đọc, minute window, tool selection giới hạn theo người dùng |
| tests/unit/test_pump_target_resolution.py | Bổ sung thời lượng 1 phút qua approval/replay/interlock và payload RPC simulator |
| scripts/inspect_capability_failure.py, verify_capability_simulator.py (mới) | Đọc trace/inventory thật; Qwen thật trong executor cô lập |

Cloud/Azure không chạy action guard Qwen mới. Metadata dùng chung thay đổi có chủ đích, field mới optional; RBAC/registry, resolver, grant/approval/interlock không bị nới. BM25 và embedding vẫn chỉ truy xuất; fingerprint BM25/embedding tự đổi theo metadata mới. Warm-up/background/single-flight và timeout fallback giữ nguyên, không tạo index toàn catalog trong request.

## 4. Giới hạn và ngân sách

Không tăng timeout hoặc số bước cũ. Mặc định: retrieval 10s; embedding 3s rồi BM25 fallback; Qwen 150s/quyết định; tool 30s; toàn lượt 300s; shortlist 3; tối đa 5 business attempts; 9 decisions; 1 discovery; invalid decisions 2 (dừng sau lần thứ ba nếu không có lỗi chuyên biệt). Mới: **1 capability redecision**, độc lập schema repair; duplicate operational argument error dừng sớm sau một repair. Trace ghi proposed capability, requested contract, error_code, recovery, capability_redecisions và argument_repairs. Pha model_request được chốt bởi cơ chế finalization hiện có.

Không hứa bơm thật chạy đúng một phút. Backend yêu cầu mapping xác nhận supports_timed_control trước timed RPC và gửi duration_seconds=60, không dùng sleep trong HTTP hay fallback bật vô hạn. Firmware `firmware/stm32/BANCHINH/Core/Src/main.c` đang được lưu chỉ parse bật/tắt, chưa thấy xử lý duration_seconds/timer tự tắt ở nguồn này. Vì vậy capability timed production chưa được xác minh, không tự bật flag. Test simulator xác minh binding, 60 giây trong payload và chặn khi thiếu timed capability; không chứng minh firmware ngoài hiện trường tự dừng.

## 5. Kiểm thử

- [Backend cuối](../backend/reports/capability_final_tests.xml): **285 passed**, 0 failures/errors, 150,24 giây, 38 warnings. Bao gồm hybrid/cache, schema/namespace, history 7/30 ngày, multi-tool/post-tool completion, context/selection, quyền, mapping, approval/reject/expired/replay/interlock và cloud/shared router.
- Frontend: **25 passed**, gồm ownership/late events, selection/approval, trace duration/finalization. Lần sửa này không thay đổi UI nên không build lại frontend.
- [Trace simulator 1 phút](../backend/reports/pump_one_minute_simulator_trace.json): model scripted; resolver/registry/policy và selection/confirm API thật, DB/transport giả lập. 0 command trước approval → 1 sau approval → vẫn 1 sau replay. Test dispatcher dùng HTTP MockTransport: set_coil đúng kênh, value=true, duration_seconds=60; không SHARED_SCOPE hoặc untimed fallback. Thiếu timed support → không POST.
- Git diff --check không có lỗi whitespace, chỉ warnings LF/CRLF hiện có. Giữ thay đổi ngoài phạm vi và không commit.

## 6. Kiểm chứng Qwen thật và giới hạn bằng chứng

[Báo cáo Qwen simulator](../backend/reports/capability_real_qwen_simulator.json): dùng Qwen2.5:1.5b thật qua service Ollama hiện có, retrieval hybrid thật trên registry cô lập gồm ba tool được đăng ký, inventory/DB/history handler và command transport giả lập. Process không warm-up embedding catalog nên trace ghi BM25 fallback; không coi đây là phép đo embedding đã warm.

Transport điều khiển được thay bằng AsyncMock; HTTP guard chỉ cho đích Ollama, chặn mọi HTTP khác trước send. Args command phải đúng TB ID fixture khác UUID nội bộ, enabled=true, duration_minutes=1. Không RPC thật, không cập nhật shared attributes, không xác nhận action production. Session chỉ tồn tại trong simulator; không ghi lịch sử chat production.

Các lần trung gian được giữ để không che lỗi: model từng JSON không hợp lệ rồi tạo channel giả; sau sửa channel có lần control đúng 29,232 giây; lần trên mã chốt dưới tải mất 134,965 giây, TTFT 128,771 giây, một model call, đúng selection/approval/một command simulator. Không lấy một lần nhanh làm SLA. Chuỗi đầu bị lỗi fixture thiếu pump_channels trong bản ghi DB giả (inventory đã có), policy chặn TARGET_SERVICE_UNAVAILABLE; đã sửa fixture và cô lập cả registry configuration lookup rồi chạy lại. Bằng chứng trung gian giữ tại [partial trước sửa fixture](../backend/reports/capability_simulator_partial_before_fixture_fix.json).

**Chuỗi cuối đã hoàn tất 3/3**, cùng session simulator, query nguyên văn, model không bị ép quyết định sẵn:

| Lượt | Correlation/request ID | Tool Qwen đề xuất | Model calls | TTFT | Model | Tổng có resume | Handler đọc / command simulator |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| Bật bơm test trong 1 phút | b3080967-b6fa-45e9-9466-33b360a0b467 | device.control | 1 | 19,379 s | 21,726 s | 22,175 s | 0 / 1 |
| Xem lịch sử bật tắt bơm 30 ngày | 6ab1d76b-5e4d-4478-ad21-cbbdb3a930b6 | pump.get_history | 1 | 22,868 s | 31,108 s | 31,129 s | 1 / 0 |
| Bật bơm test trong 1 phút sau lịch sử | 19875036-3326-4564-9fdc-64bed8745117 | device.control | 1 | 0,578 s | 5,845 s | 5,862 s | 0 / 1 |

Lượt 1: Qwen đề xuất `{action:on,duration_minutes:1}`, không sinh device/channel ID. Backend selection hai trạm B/C → chọn B (UUID nội bộ `14953916-7c65-4a75-aedc-692fe46b02ac`) → approval với channel pump, duration 1 và binding hash → confirm → dispatcher giả lập nhận TB ID `455f3ed8-dad7-48a8-b771-7488e722326e`, enabled=true, duration_minutes=1. Trước approve=0 command; replay trả lỗi và vẫn chỉ 1. Các event pending_confirmation/returned cùng `tc_b3080967_1` là hai cập nhật của cùng action, không phải hai lần điều khiển.

Lượt 2 tham chiếu backend là execution control thành công ở lượt 1, nhưng model đổi sang history đúng yêu cầu mới, không command. Model vẫn đề xuất mốc cũ và hours=0; parser tham số lấy **30 ngày từ câu hiện tại**, bỏ hours khi days được chỉ định, tự dựng window `1794111322671 → 1796703322671` (2.592.000.000 ms). Đây là chuẩn hóa window hợp lệ cho yêu cầu đọc thật, khác với sửa cửa sổ của tool sai ở query bật bơm. Không khẳng định model đã tự sinh mọi arguments đúng.

Lượt 3 tham chiếu backend là execution history lượt 2, nhưng model đổi lại sang control, duration 1; không đọc history. Phải tạo approval mới dù vẫn dùng trạm B; chỉ sau confirm mới có command thứ hai của **lượt khác**. Cả ba kết thúc ANSWER; final JSON có 2 command simulator thuộc hai lượt control, 1 read fixture, 0 HTTP bị chặn và 0 hardware RPC. Tập host HTTP được phép chỉ có Ollama. Tổng đo không gồm thời gian người dùng suy nghĩ vì selection/approval được script giải quyết ngay.

Phép kiểm chứng thật này dùng `QwenTurn` với selection/confirm API handlers in-process, không phải thao tác trình duyệt/HTTP chat production. Không có dữ liệu ThingsBoard thật trong chuỗi cuối. Hành vi bắt lỗi wrong capability và redecision được kiểm thử riêng bằng model scripted để tái hiện có kiểm soát, không giả là Qwen thật đã tự mắc rồi sửa lỗi trong ba lượt đạt này.

Chưa kiểm chứng Azure thật, firmware tự dừng thật hoặc điều khiển production; production farm đang thiếu mapping, phải báo capability chưa sẵn sàng. Parser contract là bảo thủ, không phải bộ hiểu mọi cách diễn đạt tiếng Việt; câu mơ hồ vẫn cần model/clarification và policy. Không suy đoán nguyên nhân model chọn ứng viên đầu chỉ từ thứ tự shortlist.

Backend đã restart để nạp mã mới, Docker báo **healthy**, `/api/v1/auth/google-config` trả **HTTP 200**. Pending action trong bộ nhớ trước restart hết hiệu lực theo cơ chế hiện có; không phục hồi token hoặc thực thi lại để dựng giao diện. Không còn process chẩn đoán simulator đang chạy sau chuỗi cuối.
