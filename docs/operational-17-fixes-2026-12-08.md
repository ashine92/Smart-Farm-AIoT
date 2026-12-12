# Điều tra và sửa 17 nhóm lỗi — 08/12/2026

## Phạm vi và cách đọc bằng chứng

Các thay đổi được thực hiện trên workspace đang có nhiều sửa đổi từ các lượt trước; không reset, commit hay push. Đã đọc README và hướng dẫn kỹ năng backend. Không thêm dependency, không tạo router chọn tool theo từng câu hỏi. Không gửi email/RPC thật hoặc ghi fixture vào database sản xuất.

“Đạt test” dưới đây là kiểm chứng mã với registry, API/database tạm, renderer hoặc trình duyệt thật có API giả lập. “Qwen thật” là Ollama `qwen2.5:1.5b` thực sự sinh quyết định, nhưng handler nghiệp vụ được cách ly bằng fixture và transport chỉ cho phép Ollama. Đây **không phải** bằng chứng toàn bộ chat sản xuất, ThingsBoard, SMTP và Google Drive đã hoạt động end-to-end.

## Kết quả theo 17 mục

| # | Tái hiện / nguyên nhân có bằng chứng | Triển khai và file chính | Test / thực tế | Trạng thái, giới hạn |
|---|---|---|---|---|
| 1 | Form khởi tạo profile thành `keep`, không hydrate profile server; callback lỗi vẫn bị coi là save xong; lỗi bị ẩn khi tên hợp lệ. Backend còn có đường merge metadata ghi đè `is_active=false` bằng giá trị cũ. | `DeviceFormModal.jsx`, `DeviceManagement.jsx`, `deviceControlConfig.js`, `api/v1/device.py`: hydrate, await save, giữ form khi lỗi, merge metadata/false chính xác. Không tự xác minh token từ trạng thái đã lưu. | HTTP PUT→GET qua FastAPI và SQLite tạm, session DB mới; bật/tắt profile, giữ metadata khác và false. Chrome 1440/390: save, đóng/mở, reload, lỗi 500 giữ dữ liệu server; ảnh đính kèm ở cuối. | Đạt test/API round-trip/giao diện giả lập. Không sửa cấu hình thiết bị thật để tạo bằng chứng. |
| 2 | Trước đây tốc độ gió có thể bị hiểu km/h thành m/s, dùng cực đại thay trung bình; % cảm biến chưa hiệu chuẩn bị so như VWC; các giả định tưới/đất thiếu provenance. | `weather/open_meteo.py`, `weather/base.py`, `weather/service.py`, `irrigation_tool.py`, `irrigation/decision_service.py`, `fao56_service.py`, `api/v1/irrigation.py`: đơn vị gió rõ ràng, mean 10m→2m, invalid/missing không bù nhiệt độ/mưa, giữ zero, kiểm tra farm–station và freshness, provenance từng tham số, khuyến nghị có điều kiện. Bỏ plot mặc định giả. | Bộ tham chiếu độc lập TAW=160 mm; đổi thetaWP→TAW=80 mm. Lượng tưới: 20/.8=25 mm; 1000 m²→25 m³→300 phút với 5 m³/h. Open-Meteo thật theo GPS farm; log request/units/7 ngày. | Đạt test và gọi thời tiết thật. Chưa hiệu chuẩn thực địa, chưa nạp lịch sử lượng tưới đã xác minh, farm thiếu diện tích; không xác nhận tình trạng đất thực tế. |
| 3 | Model có thể bịa UUID hoặc dùng ID evidence; chưa có catalog lookup rõ ràng. Deadline tool dùng đồng hồ không đúng phạm vi invocation. | `document_tool.py`, `document_scope.py`, `qwen_loop.py`: đăng ký `document.find` từ catalog thật, tên→ID trong phạm vi published/approved; nhiều kết quả hỏi chọn. Provenance ID và UUID trước DB; đọc ordered chunks. Mỗi invocation nhận deadline riêng và bị chặn bởi tổng lượt còn lại. | DB tạm 12 chunk đảo thứ tự→đúng 10 đầu, không đọc draft; UUID sai không xuống DB. Test tool A chậm→B còn deadline riêng. Qwen thật lookup→get, 2 model/2 execution, 75.126 s. Đọc thật Sổ tay 10/272 đoạn. | Đạt test/Qwen cách ly/đọc tài liệu thật. Tóm lược là trích xuất theo đoạn đã đọc, không khẳng định đọc toàn sách. |
| 4 | Fallback nối tên tool và JSON; RAG chưa ràng buộc chặt tài liệu/issuer hiện tại, có thể lẫn documents/evidence. | `structured_results.py`, `operational_results.py`, `rag_tool.py`, `document_scope.py`, `turn_context.py`: trình bày nội dung/nguồn/cảnh báo, de-dup projection; scope theo tài liệu/issuer đã giải quyết, không đủ scope thì dừng. Không đổi Queen thành MD2. | Test hai issuer cùng bảng, chỉ đúng tài liệu được phép còn lại; chữ Queen/đơn vị/cảnh báo giữ nguyên; injection, dữ liệu lớn và nguồn được kiểm tra. Đã đối chiếu trực quan PDF Lâm Đồng trang2 với chunk7: bốn hàng/cột/số khớp; OCR sai chữ dứa và khoảng trắng tiêu đề. | Đạt test/đối chiếu PDF thật. Chưa kiểm chứng toàn pipeline Qdrant→Qwen cho query này, không ghi sửa OCR nguồn sản xuất. |
| 5 | Chưa có bằng chứng ban đầu. Đọc thật phát hiện `I` của chương La Mã bị match trong “tưới”; fallback Markdown còn suy ra số trang từ số dòng. | `toc_tool.py`: không tự chọn tài liệu đầu tiên, xác thực quyền/UUID; bỏ trang giả, giữ hierarchy từ tiêu đề; match số mục theo ranh giới. `structured_results.py` render mục/trang thật. | Test không chọn Chương I khi tìm “quản lý nước tưới”; không nhầm 2.4 với 2.40. Tool thật tìm mục 3.6/3.6.1, trang in48/PDF49 từ structured TOC. | Đạt test và dữ liệu TOC thật. Markdown không có trang sẽ hiển thị chưa biết, không dựng trang. |
| 6 | C3 không có renderer; header trống còn được mặc định MD2/lô D01/1ha. | `structured_results.py`, `vietgap_tool.py`, `schemas/vietgap.py`, `vietgap_service.py`, `VietGAPRecords.jsx`: đúng columns/footnotes, nhãn biểu mẫu trống; header thiếu là null, PDF/Excel không tự thêm sản xuất. | Test C3 trống, không MD2/10000m²/ngày tự sinh; export PDF/Excel thật bằng dữ liệu fixture; frontend build. | Đạt test. Chưa kiểm chứng bằng người dùng thật trên dữ liệu C3 sản xuất. |
| 7 | Farm lookup thành công được coi là xong yêu cầu tạo nháp; preview tự điền ngày/cây/lô. | `completion_contract.py`, `qwen_loop.py`, `vietgap_tool.py`: lookup không đáp ứng outcome draft; farm tin cậy không cần lookup thừa; thiếu dữ liệu trả clarification, không confirm. | Qwen thật chọn `vietgap.create_draft` một lần→CLARIFY trong18.455 s vì thiếu nội dung. Test không bịa ngày/đầu vào, không ghi chính thức. | Đạt test/Qwen cách ly. Tạo nháp hoàn chỉnh cần người dùng cung cấp dữ liệu thật. |
| 8 | C4 không bản ghi được mặc định score1.0/COMPLETE; UI còn mặc định 100%. | `vietgap_service.py`, `schemas/vietgap.py`, `structured_results.py`, `VietGAPRecords.jsx`: C4 trống→NEEDS_APPLICABILITY/score null, overall chưa xác định; phân biệt field completeness với chứng nhận. | Test C1–C4 và C4 trống không certified; bảng/giải thích không raw JSON. | Đạt test. Chưa có cấu hình phạm vi áp dụng để kết luận C4 không áp dụng; giữ chưa xác định. |
| 9 | Lookup hoặc một nguồn dữ liệu có thể hoàn tất sớm; report còn có thể khai success khi ghi lỗi, file giả định dạng và URL không có route. Live test cuối phát hiện partial schema yêu cầu content trước backend compilation; get_alarms còn coi severity=all là giá trị DB thật. | `completion_contract.py`, `qwen_loop.py`, `database_tool.py`, `operational_results.py`, `filesystem_tool.py`, `chat_report_artifacts.py`, `api/v1/reports.py`: giữ ba outcome cảm biến/cảnh báo/artifact; defer backend-owned content ở partial validation và full validate sau compilation; severity theo enum thật, all là không lọc. Backend ghép evidence đúng title/farm, Markdown thật và route tải có ownership/RBAC/hash, idempotency. | Test actual file/download/owner/farm/disk-full/resume; Qwen thật cuối sensors→alarms→report,3model/3execution80.103s. Cảnh báo rỗng được ghi rõ theo phạm vi. | Đạt test/Qwen fixture. Artifact verifier nằm thư mục tạm đã xóa sau run; không phải URL báo cáo sản xuất. |
| 10 | Không renderer; số trả về bị trình bày như tổng. | `notification_tool.py`, `structured_results.py`: scope user/farm, unread_only/limit; empty message đúng, returned_count không thay total. | Test scope/zero/empty/renderer. Qwen thật 1model/1execution→ANSWER,9.847 s. | Đạt test/Qwen fixture; chưa xác minh hộp thông báo sản xuất bằng tài khoản người dùng. |
| 11 | Model có thể gửi notification ID giả khi chưa có đối tượng. | `qwen_loop.py`, `notification_tool.py`: entity ID phải có provenance; thiếu/UUID sai→clarify/validation trước DB, ownership+farm tại service; không tự mark all. | Test invalid/missing không mở DB; danh sách rỗng không tạo ID. | Đạt test. Chưa chạy ghi thông báo sản xuất; không cần ghi thật để chứng minh guard. |
| 12 | Đọc thông báo có thể bị coi là đã gửi email; tên người nhận chưa phải email xác minh. | `completion_contract.py`, `recipients.py`, `tool_registry.py`, `notification_tool.py`, `structured_results.py`: metadata email, exact recipient lookup có quyền trước approval; không đổi kênh, giữ subject/body; SMTP accepted≠delivered. | Qwen thật chọn `notification.send`, `.Nguyen Anh` không resolve→CLARIFY,1model,handler gửi0. Registry approval→sink1lần/replay bị chặn. | Đạt test/sandbox. Không email thật, chưa xác minh SMTP/delivery. |
| 13 | Collection users không được nhận là evidence đủ; lặp đến invalid limit. Rà trace còn thấy model thêm search=farmer vào rolefilter. | `qwen_loop.py`, `completion_contract.py`, `user_tool.py`, `structured_results.py`: collection completion, chặn canonical duplicate; normalize role filter tách actor identity, không thêm username constraint từ nhãn role; kiểm tra applied_filters/rows. | DB tạm có farmer tên khác và admin username farmer: lọc đúng role/active. Test handler1lần; Qwen thật trả field-worker,1model/1execution,136.273s. | Đạt test/Qwen fixture. Không suy vai trò từ username; độ trễ vẫn cao. |
| 14 | List được coi xong detail; parser tên account từng giữ dấu chấm cuối câu, ghi đè đúng args model. | `user_tool.py`, `qwen_loop.py`, `completion_contract.py`: username exact, verified target_user_id, lookup trung gian không final, xung đột ID/name chặn; chỉ bỏ dấu câu ngoài literal được trích dẫn. | Qwen thật `user.list(search=admin)`→`user.get` đúng UUID/username,2model/2execution57.708 s. SQL tạm xác minh ID+username mismatch bị chặn. | Đạt test/Qwen fixture, không trả hash/token/email trong renderer tài khoản. |
| 15 | Web snippets có thể bị coi là fulltext; e1 bị dùng làm docUUID; raw JSON và payload đôi gây context lớn. | `web_search.py`, `citations/web_sources.py`, `qwen_loop.py`, `turn_context.py`, `structured_results.py`: official_only từ ràng buộc hiện tại, domain chỉ là prior; lấy publisher claim từ trang có provenance, không lấy nguồn thương mại thay chính thức; max3 không cần đủ3; evidenceID không entityID; chọn trường/de-dup. | Test provider/claim/error/url/limit, injection/projection/giới hạn context, không document.get(e1). Tool web thật max3/official_only trả no_results, cảnh báo chưa xác minh nguồn, không bịa URL. | Đạt test/tool web read-only; chưa chạy toàn query Qwen+DDGS end-to-end. `og:site_name` là lời tự khai của trang, chưa phải kiểm định độc lập cơ quan phát hành; chưa có bộ nguồn chính thức đạt để bàn giao. |
| 16 | Nhánh refresh lỗi tạm thời có thể xóa auth và hard-navigate; chưa có bằng chứng mọi lần chuyển tab đều full reload. | `api.js`, `Chat.jsx`, tests auth/session: outage tạm giữ session còn hạn, không replay request; 401/403/hết hạn vẫn logout theo lifecycle SPA. | 41 node tests; Chrome actual Chat desktop/mobile: A approval, B streaming, background/foreground không navigation/replay, draft/file còn, late event/session cô lập; history reload giữ vị trí/expired an toàn. | Đạt các ca đã tái hiện. Chưa tái hiện browser discard/HMR/service-worker trong production; không hứa chặn mọi discard hoặc khôi phục file RAM sau discard. |
| 17 | Hai nút UI health gọi business `search_files` bằng query thử “dứa MD2”; không phải discovery. Client ép protocol version và diễn giải403 quá cụ thể. Chưa có wire trace chứng minh field `d` do phía Google sinh thế nào. | `McpWorkspace.jsx`, `McpConnect.jsx`, `google_drive_mcp.py`, `google_drive_client.py`, `mcp/client/health.py`: tools/list args rỗng, SDK initialize negotiate, read-only discovery; phân loại auth/protocol/network/service, không đổi lỗi thành PASS. | Endpoint test khẳng định list_tools1/call_tool0; legacy business health bị reject; hồi quy Google workspace qua mock SDK. Đối chiếu docs chính thức. | Đạt test. Chưa có credential/ủy quyền để health-check Google Drive thật; không tuyên bố endpoint đã PASS. |

## Kiến trúc trước và sau

Trước: một result thành công thường đủ làm final dù chỉ là lookup; `users` không nhận dạng collection; formatter fallback có thể dump JSON; schema repair và context không phân biệt đầy đủ outcome/entity. Thiếu contract artifact thật, ID tài liệu chưa có nguồn giải quyết rõ ràng.

Sau: giữ một orchestrator `QwenTurn`. State cùng lượt gồm original/requested_parts, requirements, part_evidence, observations, full private evidence_store, lỗi và budgets. Mỗi vòng messages là envelope có original, goal_status, evidence được chọn, allowed schemas và missing sources. Tool data là dữ liệu không tin cậy; identity và allowed_farm_ids vẫn do backend nắm giữ.

`completion_contract.py` kiểm tra **kết quả bắt buộc** của yêu cầu theo speech act và metadata operation_kind. Nó không trả tên tool, không gọi handler, không tạo chuỗi A→B→C. Qwen vẫn chọn trong shortlist registry đã lọc. Unknown outcome dùng checks cũ; parser này có phạm vi bảo thủ, chưa phải bộ hiểu ngữ nghĩa tổng quát cho mọi diễn đạt tiếng Việt.

Retrieval vòng sau dựa phần còn thiếu và dữ kiện nhỏ cần thiết; không ghép toàn raw result. Tool trung gian không được hoàn tất artifact/draft/detail. Đủ evidence và renderer thì final trực tiếp, không bắt thêm model viết lại. Native JSON grammar chỉ cho coverage khi evidence hợp lệ; backend vẫn kiểm tra độc lập nếu model bỏ qua grammar. Capability mismatch được tái quyết định có giới hạn, schema repair chỉ cho lỗi arguments phù hợp.

Entity ID có provenance từ literal UUID hợp lệ hoặc catalog/list thực trong lượt; nhiều ứng viên dùng clarify/selection, không dùng e1 làm UUID. Selection/approval tiếp tục cơ chế hiện có, giữ owner/turn/action/state, không cấp quyền mới. Public user filter dùng `role_filter`, `target_user_id` để không xung đột actor `role`, `user_id`; khóa chống override actor không được nới.

## Thành phần dùng chung và cloud/Azure

Các file mới chính: `completion_contract.py`, `structured_results.py`, `document_scope.py`, `recipients.py`, `chat_report_artifacts.py`, `mcp/client/health.py`; test và script bằng chứng được đặt trong `backend/tests/unit`, `backend/scripts`, `frontend/tests`.

Tool catalog, document/notification/user handlers, weather/FAO, VietGAP schema và artifact route dùng chung cũng ảnh hưởng cloud. Không bỏ router cloud; đã chạy hồi quy unified/shared router, cloud-tool bridge/security và Google workspace. Chưa gọi Azure thật do thiếu môi trường xác minh live; test dùng service doubles. Renderer xác định được dùng cho dữ liệu đủ, không dùng model để bịa trường thiếu.

## Timeout, ngân sách và tải

Không tăng timeout hoặc giới hạn vòng. Cấu hình giữ: shortlist3, execution5, decisions9, discovery1, invalid proposals2, capability redecision1, transient retry1; retrieval10s, embedding3s, model150s, tool30s, tổng lượt300s; model context4096 và decision512tokens. Timeout invocation = min(tool30s, tổng lượt còn lại), khởi đầu khi invocation thực sự chạy; hết tổng ngân sách trước tool B thì không thực thi B.

CPU embedding batch được giới hạn bằng `embedding_cpu_batch_size=1` (hợp lệ1–4), GPU giữ batch12; giữ cache/index fingerprint, shield job dùng chung và không tạo hàng loạt job sau caller timeout. Đã có số đo backend≈356%CPU, Ollama≈264%CPU và áp lực RAM trong lần thất bại; đó là tương quan, **không đủ chứng minh** mọi timeout đều do tải. Các lần Qwen dưới đây không được quy thành bằng chứng CPU cap đã chữa latency khi worker cũ chưa restart.

## Test/build và bằng chứng

- Regression cuối: **421 passed**,49 warnings,146.70s, XML `backend/reports/operational_17_final_tests.xml`. Nhóm TOC/science bổ sung trước đó62passed; không cộng hai số như số test độc lập.
- Sau lỗi report phát hiện ở vòng live cuối: **219 passed**,21 warnings,30.96s trong `operational_17_after_live_fixes.xml`, gồm core orchestration, accumulated context, capability, cloud/shared router, Qwen selection, khoa học tưới và Google workspace. Các nhóm này chồng lấp với421test trên; không cộng thành640test.
- Sau bổ sung giữ cảnh báo OCR/nguồn trong renderer: **96 passed**,4.43s, `operational_17_renderer_source_final.xml`, bao gồm operational flows và shared/cloud renderer. Không có thay đổi UI sau lần frontend build thành công.
- Frontend: 41/41 node tests; `npm run build` thành công, còn cảnh báo Vite/plugin deprecation và bundle >500kB, không phát sinh lỗi build.
- Chrome desktop1440/mobile390: `operational-17-ui/results.json` và `operational-17-chat/after.json`; API giả lập nhưng component/state/DOM/streaming thật. SQLite/API test riêng chứng minh dữ liệu được commit, không dựa localStorage.
- Dữ liệu thật chỉ đọc: `operational_17_real_readonly.json`: GPS10.8231/106.6297, area null; Open-Meteo forecast endpoint `past_days=7,forecast_days=3,timezone=Asia/Ho_Chi_Minh,wind_speed_unit=ms`, daily mean wind. Dr/RAW/Ks được ghi với input_provenance, cảnh báo cảm biến offline/giả định; không phải mô hình đo trực tiếp đất.
- Bảng provenance đủ70dòng: `backend/reports/operational_17_irrigation_provenance.md`, gồm giá trị/đơn vị/loại/nguồn/thời điểm/chuẩn hóa và fallback; sinh trực tiếp từ payload tool đã lưu.
- Catalog thật có Sổ tay272chunk và quy trình Lâm Đồng49chunk. Đọc đúng10đầu của Sổ tay; TOC từ JSON thật có trang48/PDF49.
- Đối chiếu nguồn: `operational_17_real_sources.json`, ảnh `operational-17-sources/lam-dong-page-2.png` đã xem trực quan bằng PyMuPDF sẵn có (Poppler chưa cài, không thêm dependency). Chunk7 ghi bốn hàng chồi ngọn/nách/cuống/giâm hom: chiều cao18–25/25–30/18–25/20–25cm; khối lượng200–300/200–300/180–250/100–150gam, đúng PDF. Caption gốc dùng chung Cayen và MD2, không có hai cột giống riêng. OCR chunk có chữ “dừa” và “Chiề u”, không sửa database để che sai lệch.
- Inventory mới nhất có profile `stm32_pump_boolean_v1`, `setValue`, channel `pump`, `supports_timed_control=false`. Không có thao tác ghi mapping trong verifier; trạng thái này không chứng minh khả năng tự dừng một phút.

## Trace mẫu và phạm vi Qwen thật

Trace đầy đủ trong `operational_17_evidence_summary.json` và các source_report được trỏ ngay trong từng scenario. Có request_id, step, retrieval query, model duration/TTFT và tool_call_id; thời gian handler fixture không đại diện thời gian DB/ThingsBoard thật.

Trong process verifier, semantic index chưa khả dụng nên retrieval ghi nhận BM25 fallback. Vì vậy các ca Qwen này chứng minh quyết định/orchestration với shortlist thật và fallback có ghi nhận, **không chứng minh** đường embedding live đã warm và hoạt động tốt. Hybrid/cache/timeout có kiểm thử riêng; chưa có phép đo cold/warm BGE end-to-end đủ để kết luận tối ưu hiệu năng.

### Giải quyết tài liệu → đọc → tóm lược

Request `10b96f7f-a40d-402a-8cdf-0c7017253b58`:

| Vòng | Retrieval | Model / TTFT | Execution | Kết quả |
|---|---:|---:|---|---|
| 1 | 8.033ms | 33.858s /25.934s | `document.find`,4.764ms | Catalog có UUID fixture thật, e1 chưa đáp ứng đọc/nội dung |
| 2 | 2.926ms | 41.214s /33.568s | `document.get`,2.406ms | include_chunks=true,limit10,offset0; e2 đáp ứng đọc+tóm lược trích xuất |
| Final | — | Không model thừa | Không tool thừa | ANSWER,75.126s tổng; nói rõ phạm vi10đoạn |

### Cảm biến + cảnh báo → Markdown

Request `b38a7959-d207-4d3d-9f60-dba79bb26a60` ở lần đạt đầu:

| Vòng | Retrieval | Model / TTFT | Execution |
|---|---:|---:|---|
| 1 |84.702ms|31.433s/27.131s|database.query_sensors352.251ms→e1|
| 2 |5.165ms|42.327s/38.890s|database.get_alarms4.146ms→e2|
| 3 |2.110ms|52.090s/46.008s|report.generate40.436ms→e3, artifact thật trong tmp|

Final126.897s,3model/3execution, không weather thay sensors. Retrieval vòng2 giữ mục report+alarms và farmID nhỏ từe1; vòng3 còn mục tạo artifact. Model nhận cảe1/e2. Lần kiểm chứng cuối bổ sung được lưu riêng vì renderer cảnh báo rỗng và bộ lọc tài khoản vừa được cải thiện.

Lần cuối sau sửa partial-schema/backend-content: request có tiền tố `8a9e1aa7` (định danh đầy đủ trong JSON), `operational_17_qwen_report_verified.json`, **ANSWER80.103s,3model/3execution**. Model lần lượt22.179s/28.432s/29.237s; TTFT17.227s/23.874s/24.426s; execution3.327ms/3.362ms/9.524ms. Dữ liệu cảnh báo rỗng có thông báo theo phạm vi trong artifact. Không model repair thừa. `operational_17_qwen_last_verified.json` giữ nguyên lần trước lỗi `MISSING_ARGUMENT:content_markdown`,4model/2execution174.586s; đó là bằng chứng lý do sửa thứ tự validation, không xóa để che thất bại.

### user.list → trả lời và dừng

Lần đạt đầu có1model/1execution47.384s nhưng còn `search=farmer` ngoài role filter. Vì ràng buộc đó có thể bỏ sót username khác, **không dùng lần này làm bằng chứng bộ lọc hoàn toàn đúng**. Đã thêm SQL test có user farmer tên khác và admin mang username farmer; verifier Qwen cuối dùng `field-worker` và bắt buộc không có search thừa. Kết quả cuối: **ANSWER,1model/1execution,136.273s**, không vòng xác nhận tool lại; xem `operational_17_qwen_last_verified.json`. Latency lần này cao, chưa coi hiệu năng đã được giải quyết.

Các ca đạt khác: user detail2model/2execution57.708s; draft1model→clarify18.455s; email1model→clarify18.653s, registry1 nhưng handler gửi0; unread notifications1model/1execution9.847s. Không dùng số phase trace để suy ra số execution.

Các lần trước có timeout150s/300s, invalid decision, fixture lọc tài khoản không đúng và parser dấu chấm cuối câu; được giữ tại `operational_17_qwen_under_load.json`, `operational_17_qwen_final.json`, `operational_17_qwen_corrected.json`. Các lỗi fixture/parser đã sửa và chạy lại; không xóa lần thất bại hoặc tuyên bố chọn tool đúng chỉ từ mock decision.

## Hình ảnh giao diện

- `backend/reports/operational-17-ui/profile-reloaded-1440.png`, `profile-reloaded-390.png`: profile server còn sau reload, không giả “token đã xác minh”.
- `save-error-1440.png`, `save-error-390.png`: lỗi lưu hiển thị, form giữ nguyên.
- `backend/reports/operational-17-chat/after-approve-then-B-1440.png`, bản390: thẻ A tại owner A sau approve trong lúc B streaming; session/draft/attachment không bị A ghi đè.

## Những phần chưa xác minh / bị chặn

Chưa có kiểm chứng toàn bộ17query qua chat sản xuất với credential người dùng. Chưa xác minh Azure live, Drive OAuth live, SMTP giao thư, phần cứng/RPC, tự dừng một phút, browser discard thật hoặc toàn pipeline tìm kiếm RAG/Qwen của tài liệu Lâm Đồng. Không tự cấu hình các giá trị chưa biết, không nâng profile untimed thành timed. C4 applicability, crop/soil/site calibration và lịch sử lượng tưới vẫn cần dữ liệu quản trị/thực địa.

Backend local đã restart để nạp mã sau khi kiểm thử xong; GET qua Nginx `/api/v1/auth/google-config` trả200. Pending action chỉ giữ trong bộ nhớ trước restart không được tái tạo token hoặc replay; cần yêu cầu/xác nhận mới. Vite helper kiểm chứng riêng port3001 đã dừng, không dừng frontend chính port3000. `git diff --check` theo cấu hình repository không có lỗi whitespace; còn cảnh báo chuyển LF/CRLF, không chuẩn hóa hàng loạt các file WIP.

Official web search hiện ghi provenance issuer claim và domain prior, không chứng minh độc lập cơ quan; nguồn không đủ phải trả giới hạn thay vì nâng thành “chính thức”. Tóm lược tài liệu xác định hiện là trích xuất các đoạn đã đọc, không phải đánh giá toàn bộ cuốn sách. Chưa tối ưu tải/latency bằng tăng timeout.

## Tài liệu chính thức đã đối chiếu

- Open-Meteo: https://open-meteo.com/en/docs — đơn vị wind và daily fields; daily mean variables: https://github.com/open-meteo/open-meteo/blob/main/Sources/App/Controllers/VariableDaily.swift
- FAO56: https://www.fao.org/4/x0490e/x0490e0e.htm — water balance/TAW/RAW và giới hạn diễn giải tham số.
- Google Drive MCP: https://developers.google.com/workspace/drive/api/guides/configure-mcp-server và https://developers.google.com/workspace/drive/api/reference/mcp ; discovery https://developers.google.com/workspace/guides/mcp-server-tools . Health dùng initialize/tools/list, không gọi business search thử để đánh dấu PASS.
