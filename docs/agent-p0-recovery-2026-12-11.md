# Agent Smart Farm AIoT — sửa vòng lặp và xác minh ngày 11/12/2026

## Phạm vi và an toàn

Đã đọc tìm AGENTS.md ở workspace, thư mục con và các thư mục cha liên quan; không tìm thấy tệp. Workspace có nhiều thay đổi sẵn có, được giữ nguyên. Không commit, push hoặc deploy. Không điều khiển thiết bị thật. Các kiểm tra RPC dùng mock transport/simulator; script Qwen chỉ cho phép HTTP tới Ollama và chặn mọi đích khác.

Không gọi Azure/RAGAS trả phí. Không reset hoặc mở rộng ledger/cap 10 USD mục tiêu, 20 USD hard cap. Một lượt unit test ban đầu bị chặn do fixture dùng lại session `test-session` trong ledger. Các lượt unit test sau dùng `EVALUATION_BUDGET_ENABLED=false` chỉ trong tiến trình pytest với model/RPC mock, không sửa cấu hình chạy thật hay ledger. Qwen thật chạy local, session simulator riêng.

## Nguyên nhân và thay đổi

| Vấn đề | Nguyên nhân tìm thấy | Sửa |
|---|---|---|
| Duplicate/repeated failure | Duplicate đi qua bộ đếm invalid chung; failed fingerprint bị cho một lượt repair nữa; implicit farm và explicit farm hash khác nhau | Canonical alias/schema/default/UUID/scope; hai duplicate dừng; fingerprint lỗi vĩnh viễn dừng ngay; lỗi tạm thời giữ retry hữu hạn hiện có |
| Lượt quá dài | Điều phối dùng hết deadline, không giữ phần tổng hợp; công cụ bị timeout có thể thiếu event kết thúc UI | Reserve finalization cố định qua pause/resume; chặn tool khi hết ngân sách điều phối; đóng running event thành error/cancelled |
| Hồ sơ farm/GPS | Thiếu operation_kind; tool chưa khai báo capability vẫn lọt validation; header trước “gồm” thành requirement riêng | Metadata farm_profile/farm_location_update; prefilter capability và kiểm tra lại trước execute; kiểm chứng trường id/name/area/address/GPS để chia sẻ evidence |
| Năm chỉ số IoT | Coverage thiên về một evidence cho một ý, thiếu kiểm chứng từng trường | Tích lũy evidence; tái dùng sensor registry để kiểm tra metric/range/unit; forecast không đáp ứng sensor_read; giữ source/time/station ở từng record |
| OFFLINE | Metadata device inventory nghèo, thiếu từ trạng thái song ngữ | operation_kind=device_inventory; metadata offline/online/disconnected; status filter từ yêu cầu được chuẩn hóa. Đây là trạng thái DB, không giả thành probe ThingsBoard mới |
| GPS | Model có thể dùng weather thay write; lý do không luôn được giữ nguyên | Capability chặn thay thế; parse tọa độ/lý do sau model chọn tool; approval/hash/scope/replay đi qua registry cũ |
| Lịch sử bơm | Lặp gọi/coverage; cần giữ window qua selection | Dùng fingerprint và cửa sổ start_ts/end_ts được freeze hiện có; ngày irrigation và tháng báo cáo cũng freeze theo lượt |
| Cảnh báo | Tool đọc và side effect thông báo có thể lẫn | Capability alarm_read, severity critical; DB vẫn lọc unresolved; empty khác service error; không gọi notification.send cho câu đọc cảnh báo |
| PDF | Tool chat chỉ hỗ trợ Markdown; grammar data_need có thể cho reference tùy ý khi chưa có evidence hợp lệ | Grammar chỉ cho ID evidence thành công đang tồn tại, validator giữ nguyên; report.generate hỗ trợ PDF bằng ReportService hiện có; tháng lịch trước theo Asia/Ho_Chi_Minh; ownership/farm access và hash trên download |
| PDF thiếu dữ liệu | ReportService cũ tạo số đo 28.5/75/62.4/1.15 và kết luận FAO-56 khi không có telemetry | Bỏ số đo mẫu và kết luận không có bằng chứng; ghi rõ thiếu dữ liệu hoặc lỗi truy vấn; giữ tên farm/kỳ báo cáo trong PDF |
| Greeting | Qwen đi thẳng vào vòng tool, không qua nhánh greeting của shared router | QwenTurn cho phép greeting/capability introduction không catalog/model/tool; greeting kèm dữ liệu thật vẫn đi vòng nghiệp vụ |
| Query tiếng Anh | Metadata tri thức thiếu fertilizer/furrow/basal dressing | Bổ sung metadata song ngữ, pump_control chỉ được phép với speech act điều khiển; không thêm query→tool map |

Không ép chọn phần tử đầu shortlist. Model chọn trong catalog còn quyền/khả dụng; registry vẫn xác minh tham số, scope, approval và interlock. Context budget vẫn được kiểm tra: chỉ bỏ prose mô tả schema khi cần, không bỏ constraints, identity, evidence IDs hoặc thông tin thiếu dữ liệu.

Finalization không có catalog, discovery hay API gọi tool. Qwen được thử reconcile evidence IDs/missing parts trong ngân sách còn lại; output phải tham chiếu ID có thật. Facts vận hành vẫn dùng renderer hiện có, giữ cả evidence và lỗi; tổng hợp tri thức tiếp tục dùng Qwen cùng kiểm tra citations. Nếu model lỗi/timeout/context quá lớn thì renderer kết thúc xác định, không bịa phần chưa xác minh.

## UI bơm

Tái sử dụng ChatInteractionCard, endpoint selection/confirm, PendingAction, ThingsBoard service và mapping hiện có. Có bật/tắt và thời lượng giây, mặc định bật 5 giây. Selection có thể nhận cấu hình bơm; đọc history không nhận tham số điều khiển. Đổi tham số của approval hủy bản cũ và tạo approval/hash mới qua registry; không RPC trong bước preview. Xác nhận mới và replay/double-click đều được kiểm tra.

Countdown bắt đầu từ receipt RPC, chỉ mang tính tham khảo; hết thời lượng vẫn ghi chưa xác minh OFF. `requested`, transport accepted và telemetry observed không được nhập làm một. Mapping firmware boolean hiện có không hỗ trợ timed control sẽ bị chặn khi yêu cầu thời lượng. Đã kiểm tra payload RPC 5 giây qua mock HTTP; chưa xác minh thiết bị vật lý thực sự tự dừng. UI không hứa đã tự dừng.

## Timeout và đo thời gian

| Cấu hình | Giá trị mặc định |
|---|---:|
| Tổng active time của lượt | 300 s |
| Model decision | 150 s |
| Retrieval | 10 s |
| Tool, gồm irrigation.analyze_need | 30 s — không tăng |
| Reserve finalization | min(30 s, 20% ngân sách ban đầu), giữ qua resume |
| Một model finalization | tối đa 25 s, đồng thời bị chặn bởi remaining |

Chờ người dùng không tính vào active time; resume không reset remaining, evidence hoặc window. Trace có budget/model/retrieval/handler/database và component spans riêng.

Lượt local Qwen irrigation simulator: 59.915 s tổng, 56.304 s model, 66.4 ms retrieval, một business call. Không phải phép đo live weather. Test pipeline thật với SQLite/telemetry-weather fixture: farm DB 8.632 ms; weather fixture 0.023 ms; delivery DB/telemetry 179.387 ms; sensor bị bỏ qua đúng zone scope 0.001 ms; FAO-56 thật 40.438 ms. Các số đo này không chứng minh cần tăng timeout irrigation. Xem JSON timings để biết số đo của lần chạy cuối.

Ca profile local trước sửa prefilter/coverage thất bại sau 123.765 s; lần sau đạt ANSWER với một farm.get trong 12.424 s. Đây là hai lượt local, không phải benchmark SLA. Không tuyên bố đã tái hiện đúng lỗi production 322.36 s vì weather/DB production chưa được gọi lại trong kiểm thử này.

## Kết quả kiểm thử và bằng chứng

- Backend: `backend/reports/agent_p0_final.xml` — 353 test đạt trong bộ đầy đủ trước kiểm tra persistence cuối; bao gồm Azure/Qwen shared contracts, duplicate/retry, A→B→C evidence, timeout/cancel, selection/approval/resume/replay, sensor grounding, PDF/API và simulator RPC.
- Bộ safety bổ sung: `backend/reports/agent_p0_safety.xml` — 57 test đạt, có payload RPC 5 giây và tách timing FAO-56.
- Kiểm tra persistence/reserve/receipt cuối: `backend/reports/agent_p0_last_checks.xml` — 67 test đạt; có test resume không dùng vào phần reserve finalization và xuất PDF không ghi đè khi replay.
- Frontend: `node --test tests/*.test.mjs` — 74 test đạt. `npm run build` đạt; còn cảnh báo Vite/plugin deprecated và chunk lớn hiện có.
- Qwen local thật: `backend/reports/agent-p0/real-qwen-final.json` — 10/10 ca chọn đúng capability và kết thúc ANSWER hoặc chờ approval GPS. Greeting không gọi model/tool. Tiếng Anh chỉ trả thông tin nguồn fixture; nguồn không có độ sâu thì không bịa số.
- Web: `backend/reports/agent-p0/web/results.json` — 20 lượt hiển thị ở 1440/390 px, không pageerror; xác minh đổi duration tạo approval mới, chống double-click, countdown không khẳng định OFF. Đây là Chat UI thật với transport replay trace/arguments/evidence từ Qwen simulator, không phải browser gọi production backend end-to-end.
- PDF thật: `backend/reports/agent-p0/pdf-verified/`; đã mở bằng PyMuPDF, trích xuất tiếng Việt, kiểm tra kỳ 01–30/11/2026, render và xem trang `page1.png`. Empty data hiển thị thiếu dữ liệu.
- Đo thời gian: `backend/reports/agent-p0/timing-summary.json`, `irrigation-timings.json`.

## Tệp triển khai chính

Backend: `agents/qwen_loop.py`, `action_contract.py`, `completion_contract.py`, `evidence_fields.py`, `intent_router.py`, `operational_requests.py`, `operational_results.py`; `mcp/tools/farm_tool.py`, `database_tool.py`, `weather_tool.py`, `rag_tool.py`, `filesystem_tool.py`; `mcp/core/operational_policy.py`; `api/v1/chat.py`, `reports.py`; `core/config.py`, `turn_trace.py`; `services/chat_report_artifacts.py`, `report_service.py`.

Frontend: `components/ChatInteractionCard.jsx`, `lib/chatInteraction.js`, `pages/Chat.jsx`. Cấu hình mẫu: `.env.example`. Có thêm script simulator và test backend/frontend liên quan; không ghi đè các thay đổi sẵn có ngoài phạm vi sửa.

## Giới hạn còn lại

Chưa đo lại DB/weather/ThingsBoard production hoặc Azure live; hồi quy Azure dùng mocks. Qwen verifier cold process dùng BM25 fallback khi semantic index chưa warm; fingerprint metadata/cache invalidation và quyền vẫn do search service hiện có quản lý. Chưa chứng minh tốc độ embedding production hoặc auto-stop phần cứng. Không thay firmware hay tự bật chế độ timed-control cho thiết bị. Báo cáo PDF chat mặc định dùng mẫu môi trường hiện có và ghi rõ template; không tự tạo mẫu nghiệp vụ tài chính.
