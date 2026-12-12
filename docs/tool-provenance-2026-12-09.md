# Nguồn dữ liệu & Tài liệu tham chiếu — 09/12/2026

## Phạm vi và mức hoàn thành

Đã triển khai contract nguồn tại ranh giới registry dùng chung, truyền qua trace/SSE, lưu cùng assistant message và render trong chat. Không thêm lần gọi Qwen, RAG hoặc HTTP để tạo nguồn. Không đổi router, công thức tưới, ngưỡng an toàn, quyền hay approval; không sửa firmware, không commit/push.

**127 tool được kiểm kê: 29 handler nội bộ, 98 tool external/dynamic.** Mọi invocation qua registry nhận envelope, kể cả kết quả rỗng/lỗi/thiếu metadata. Điều này không có nghĩa đã xác minh nguồn nội bộ của cả 127 tool. Matrix từng tool nằm tại:

- [catalog-matrix.md](../backend/reports/tool-provenance/catalog-matrix.md)
- [catalog-matrix.json](../backend/reports/tool-provenance/catalog-matrix.json)

Matrix phân biệt đường nguồn tìm được trong mã với receipt thực thi. Có bằng chứng runtime cho 18 canonical tool trong catalog; 11 handler nội bộ còn lại chưa có ca chạy nguồn riêng trong đợt này. 98 external/dynamic chưa được kiểm chứng provider thật; plugin thiếu metadata chỉ hiển thị ranh giới transport đã ghi nhận và phần chưa biết.

## Trước và sau

Trước: citations chủ yếu phục vụ knowledge/web; provenance nghiệp vụ nằm rải rác trong payload, nhiều tool không đưa ra UI, không đồng nhất scope/timestamp. Những đường asyncpg không đi qua hook SQLAlchemy. Nguồn cũ thường không có quan hệ rõ với execution.

Sau:

```mermaid
flowchart LR
  H[Handler / provider / database] --> C[ContextVar capture trong registry]
  C --> R[MCPToolResult.provenance]
  R --> E[Trace execution cùng request / tool call / execution ID]
  E --> S[SSE và trace_data của assistant message]
  S --> U[SourcesPanel: dữ liệu / phương pháp / tham chiếu]
  R --> V[CitationManager và kiểm tra evidence hiện có]
  U --> A[Mở nguồn theo thao tác người dùng và RBAC]
```

LLM không tạo receipt, provider, URL, trang hoặc trạng thái duyệt. Receipt chứng minh nguồn được đọc/metadata được service cung cấp; không tự chứng minh mọi nhận định chuyên môn. Citation claim-level vẫn dùng cơ chế hiện có.

## Contract

`MCPToolResult.provenance` là field additive; `content` cũ giữ nguyên. `ToolProvenance`/`ProvenanceSource` được đặt trong module citations hiện có.

| Nhóm | Trường chính / quy tắc |
|---|---|
| Quyền sở hữu | schema_version, request_id, tool_call_id, execution_id, tool |
| Kết quả | status, retrieved_at, scope, pagination, warnings, missing |
| Nguồn dữ liệu | source_id, source_type, provider, verification, state, data_mode, data_time, retrieved_at, fields + unit, scope, url, limitations |
| Tài liệu | source_id, document_id, title, author/organization, version/hash, approval/publication, chunk/page/section/snippet, supports, url, verification |
| Phép biến đổi | method, model/version, input source IDs, outputs, assumptions, limitations |
| Thiếu nguồn | not_provided/not_verified/unavailable hoặc missing; not_applicable chỉ dùng khi contract nguồn phù hợp |

- `recorded_execution`: ghi nhận cạnh thao tác thực tế. `producer_reported`: metadata do service trả về, chưa kiểm tra độc lập. `retrieved`: đã lấy đoạn tài liệu thật. `catalog_metadata`: mới đọc metadata. `declared`: code/schema khai báo tham chiếu, chưa truy xuất tài liệu hỗ trợ claim.
- Thời điểm dữ liệu khác thời điểm truy xuất. Timestamp không có offset được giữ nguyên kèm cảnh báo, không diễn giải theo timezone trình duyệt. Timestamp có offset hiển thị GMT+7.
- ID nguồn dựa trên loại/provider/phạm vi/phiên bản/thời điểm/fields. Khác phiên bản hoặc observation time không gộp; DB snapshot chưa có data_time giữ riêng theo thời điểm đọc.
- Giới hạn bản xem: 160 sources, 64 references mỗi receipt; list public tối đa 24 phần tử với thông báo rút gọn; tối đa 24 receipt trong bộ nhớ theo context. Evidence đầy đủ vẫn theo cơ chế backend/artifact hiện có. Không cắt chuỗi JSON làm schema sai.
- Nội dung nhạy cảm, credentials, SQL/connection string, base64 và signed URL bị loại. URL nội bộ chỉ cho các endpoint nguồn đã biết; link không thay thế authorization.
- Kết quả root khác farm_id đã yêu cầu bị cách ly với `PROVENANCE_SCOPE_MISMATCH`; không chuyển dữ liệu khác farm sang synthesis và không tự retry thao tác ghi.

## Mức bao phủ theo nhóm

| Nhóm | Nguồn thu thập | Bằng chứng / giới hạn |
|---|---|---|
| Farm/user/notification/database | ORM handler span, dialect/entity; asyncpg receipt cạnh query; filter và số trả về | SQLite integration và đọc PostgreSQL thật; không xuất SQL, email hoặc connection string |
| Telemetry/lịch sử bơm | Producer provenance, device/channel/window, timestamp, giá trị 0/false, cảnh báo gap; nguồn fallback phân biệt ngoài cửa sổ | ThingsBoard HTTP mô phỏng; chưa xác minh retention ThingsBoard thật |
| Weather | Request URL/params thực, response units/values/time; cache farm/GPS/fetched_at/age | HTTP MockTransport; đọc cache DB thật; không gọi cache là quan trắc mới |
| Phân tích tưới | Nguồn bên trong: database, weather, input_provenance, model_version, giả định | pyfao56 thực chạy với fixture; HTTP và dữ liệu farm mô phỏng; tham chiếu tham số chỉ declared nếu chưa đọc tài liệu |
| Document/TOC/table/knowledge | Tài liệu DB đã được phép, phiên bản/hash, chunk/page/section; cell và phép tính bảng; các nhánh retrieval/fallback | Tài liệu SIMULATED được duyệt trong SQLite; dense transport giả lập, BM25/fusion thật; không gọi đây là Qdrant live |
| Vision | Hash/size ảnh đúng lượt, request, model/version/label/confidence | Inference mock có nhãn SIMULATED; không xuất ảnh/base64; chưa chạy model ảnh thật trong đợt này |
| VietGAP | Nguồn bản ghi, draft/confirmed theo payload; số hiệu tiêu chuẩn chỉ declared | C3 trống từ handler thật với DB fixture; không khẳng định chứng nhận hoặc tính pháp lý của số hiệu |
| Report | Kế thừa receipt được chọn cùng request/farm; tệp thật, SHA256, kích thước, protected download URL | Tệp test riêng; owner/farm authorization được kiểm tra; không tạo báo cáo sản xuất |
| Điều khiển/ghi | Safety inputs/policy tại thời điểm đánh giá, pending/command lifecycle | Pending approval simulator; chưa approve nên không RPC. Không coi pending/ACK là trạng thái vận hành |
| Web | URL/provider/snippet thật từ response; ngày xuất bản riêng thời điểm truy xuất | Search transport mock; không nâng trusted/domain thành cơ quan chính thức |
| External MCP/plugin | Server đã cấu hình và remote tool tại transport, giữ thiếu nguồn bên trong | Fixture plugin mờ để kiểm tra fallback; chưa gọi 98 provider thật |

Open-Meteo legacy tool nay yêu cầu `wind_speed_unit=ms`, phù hợp các field m/s đang dùng; provider chuẩn của dự án vốn đã dùng ms. Đây là căn chỉnh contract đơn vị, không sửa công thức FAO-56. API contract đối chiếu với [tài liệu Open-Meteo chính thức](https://open-meteo.com/en/docs); receipt runtime gắn tài liệu này là **declared**, không giả làm tài liệu được retrieval mỗi lần gọi.

## File chính

- `backend/app/citations/{models,provenance,manager}.py`: contract, projection, redaction, scope, gắn source IDs vào evidence cùng execution.
- `backend/app/mcp/core/{types,context,tool_registry}.py`, `backend/app/core/turn_trace.py`: capture dùng chung, defaults thực của handler, nested execution, ORM query receipt, cancellation/metadata failure không retry write.
- `backend/app/agents/{qwen_loop,farm_agent,shared_orchestrator,knowledge_fallback}.py`: giữ receipt trong trace Qwen/cloud/fallback/resume, không compact mất ID hoặc metadata nguồn.
- `backend/app/mcp/tools/{database,document,rag,toc,table,weather,forecast,vision,notification,filesystem}_tool.py`: metadata tại producer; sửa UUID filter table/rag tương thích SQLite/PostgreSQL; không thay chính sách truy cập.
- `backend/app/services/weather/open_meteo.py`, `backend/app/mcp/core/operational_policy.py`, `backend/app/core/action_confirmation.py`: nguồn thời tiết/interlock/pending thực; không xuất token approval.
- `backend/app/services/chat_report_artifacts.py`: manifest và file receipt, kế thừa có scope.
- `backend/app/api/v1/knowledge.py`: mở nguồn cần quyền, trạng thái tài liệu và phiên bản đã trích; 403/404/409 không thay bằng tài liệu khác.
- `frontend/src/lib/sourceProvenance.js`: liên kết theo message/request, gộp snapshot, URL allowlist, version-bound source URL.
- `frontend/src/components/citations/{SourcesPanel,ExecutionSources}.jsx`, `ExecutionSources.css`, `frontend/src/components/DocumentDetailModal.jsx`, `frontend/src/pages/Chat.jsx`: nguồn ngay trong message sở hữu, warning luôn thấy, native details, keyboard, protected source open; lịch sử cũ có fallback thiếu metadata.

Không có schema DB mới cho provenance: dùng trace_data JSON hiện có. Cloud/Azure tiếp tục dùng contract result cũ cộng field optional; shared orchestrator/farm_agent được chuyển receipt và kiểm tra hồi quy.

## Kiểm thử và tái lập

1. Backend regression: **178 passed, 18 warnings**, 90 giây. XML: [regression-tests.xml](../backend/reports/tool-provenance/regression-tests.xml). Bao gồm provenance, CitationManager, Qwen loop, accumulated context, shared router, irrigation renderer, operational contracts/persistence và core4. Test decision mock không chứng minh Qwen thật chọn tool đúng.
2. Backend targeted sau contract thời tiết: **16 passed**. XML: [targeted-tests.xml](../backend/reports/tool-provenance/targeted-tests.xml).
   Sau receipt asyncpg và kiểm tra cache 0/đơn vị/timestamp/độ cũ: **55 passed**, [final-targeted-tests.xml](../backend/reports/tool-provenance/final-targeted-tests.xml). Các tập test có phần giao nhau, không cộng thành số test độc lập.
3. Frontend regression cuối: **52 passed**, gồm source ownership/dedup/URL/redaction/render/timestamp và hồi quy interaction/trace/irrigation/auth.
4. Build production: thành công; cảnh báo sẵn có về plugin React/Vite deprecated và bundle >500kB. Không thêm dependency.
5. LIVE read-only: **7/7**, không RPC/email, không seed hoặc audit write. [live-readonly.json](../backend/reports/tool-provenance/live-readonly.json). Đây là gọi registry/handler với quyền ADMIN được lấy từ DB, **không phải inference Qwen hoặc chat end-to-end**.
6. SIMULATED: [ui-fixtures.json](../backend/reports/tool-provenance/ui-fixtures.json) do integration test xuất, handler thật + SQLite + HTTP/inference mock. Report là tệp test thật; link tài liệu của fixture không phải tài liệu sản xuất.

Lệnh backend (trong container đang có dependency):

```powershell
docker exec -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e MKL_NUM_THREADS=1 -e EXPORT_PROVENANCE_UI=1 smartfarm-backend python -m pytest tests/unit/test_tool_provenance.py tests/unit/test_provenance_demo_flows.py -q
docker exec smartfarm-backend python -m scripts.audit_tool_provenance
```

Lệnh frontend (thư mục frontend):

```powershell
node --test --test-concurrency=1 tests/sourceProvenance.test.mjs tests/irrigationAnalysis.test.mjs tests/chatInteraction.test.mjs tests/chatInteractionRender.test.mjs tests/chatTrace.test.mjs tests/chatTraceRender.test.mjs tests/authSession.test.mjs
npm run build
npm run preview -- --host 127.0.0.1 --port 3001 --strictPort
# Shell khác; dùng Playwright/Chrome đã có, không cài thêm dependency:
$env:PLAYWRIGHT_MODULE='file:///C:/Users/HP/AppData/Local/npm-cache/_npx/e41f203b7505f1fb/node_modules/playwright/index.mjs'
$env:CHROME_PATH='C:/Program Files/Google/Chrome/Application/chrome.exe'
node tests/toolProvenance.e2e.mjs
```

`toolProvenance.e2e.mjs` mock API/SSE trên app production đã build, không gọi model/provider thật. Kiểm tra 17 nhóm fixture + một ca nhiều tool ở mỗi viewport 1440/390; duplicate event, giữ message cũ, draft, focus, reload, số request, không auto-fetch nguồn, mở tài liệu sai version bị chặn. Panel Artifact hiện có được đóng bằng control thật trước khi tương tác nguồn trên mobile.

**Web đạt cả hai viewport:** 18 chat request mỗi viewport, 0 request tự động mở nguồn, đúng 2 request protected content/chunks sau thao tác mở tài liệu, 409 hiển thị cảnh báo đổi phiên bản, 0 lỗi JavaScript. Reload không gọi lại chat. [verification.json](../backend/reports/tool-provenance/ui/verification.json) lưu message/source IDs để đối chiếu.

Ảnh đã kiểm tra trực tiếp, dữ liệu SIMULATED:

- [Đơn tool — desktop](../backend/reports/tool-provenance/ui/database-1440.png)
- [Nhiều tool — desktop](../backend/reports/tool-provenance/ui/multi-1440.png)
- [Đơn tool — mobile](../backend/reports/tool-provenance/ui/database-390.png)
- [Nhiều tool — mobile](../backend/reports/tool-provenance/ui/multi-390.png)
- [Chế độ tập trung — desktop](../backend/reports/tool-provenance/ui/focus-1440.png)
- [Chế độ tập trung — mobile](../backend/reports/tool-provenance/ui/focus-390.png)

## Bằng chứng đọc thật và phần chưa xác minh

Farm được chỉ định rõ là Nông trại Dứa HCM, ID `11497658-c7a1-43a8-a1f2-a973af70537a`, sau khi đọc inventory được phép. Không tự chọn farm khi ADMIN không có farm mặc định. Bảy tool đọc: farm.list, farm.get, database.get_devices, notification.list, user.list, document.find, weather.get_current.

Lần đọc thời tiết thật ghi nhận **cache Open-Meteo ở DB**, tọa độ 10.8231/106.6297; tuổi cache vượt TTL 900 giây (giá trị chính xác trong `cache_age_seconds` của trace). Receipt cảnh báo cache cũ; không có observation timestamp trong cache nên data_time để thiếu. Không tuyên bố vừa gọi Open-Meteo hoặc đo mưa tại ruộng. Đây là vấn đề chất lượng dữ liệu được làm rõ, không sửa TTL/policy trong tác vụ nguồn.

Chưa kiểm chứng Qwen thật với sources trên luồng chat live, SMTP, RPC, firmware/phần cứng, 98 external MCP, toàn bộ retention telemetry, model ảnh thật hoặc tính pháp lý các tiêu chuẩn code khai báo. Không mở nguồn private thành public, không sửa production để tạo bằng chứng. Những hạn chế này không được thay bằng một nhãn “nguồn đã xác minh”.
