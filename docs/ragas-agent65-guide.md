# Đánh giá toàn bộ farm agent: Qwen2.5:7b + GPT-5-mini

Pipeline này chạy **HTTP API của agent đang hoạt động**, với tài khoản, cơ sở dữ liệu, ThingsBoard, thời tiết và RPC thật trên máy đích. Không thay handler bằng mock, không gọi Qwen trực tiếp để thay thế orchestration. Việc viết code và test offline không phải kết quả đánh giá model.

## 1. Phạm vi và sản phẩm bàn giao

- Dataset: `backend/data/agent_benchmark/scenarios65.json`.
- Danh sách đọc được: [65 tình huống](ragas-agent65-scenarios.md).
- CLI: `backend/app/agent_benchmark/`.
- Judge: adapter `backend/app/evaluation/ragas_adapter.py`, RAGAS **0.4.3**, **GPT-5-mini qua Azure OpenAI**. Pipeline này chưa hỗ trợ endpoint OpenAI trực tiếp. Không tự chuyển sang GPT-5 hoặc model khác.
- Không gọi knowledge.search, tìm web, email hoặc tool ngoài tám tool dưới đây. `weather.*` vẫn lấy dịch vụ khí tượng qua internal tool; đây là nguồn vận hành của weather tool, không phải web fallback.

| Nhóm | Số tình huống | ID |
|---|---:|---|
| Giám sát môi trường tại trạm | 12 | AG01–AG12 |
| Thời tiết hiện tại và dự báo | 12 | AG13–AG24 |
| Phân tích tưới tiêu | 13 | AG25–AG37 |
| Điều khiển thiết bị | 13 | AG38–AG50 |
| Nhiều lượt | 15 | AG51–AG65 |

65 là số **tình huống**, không phải số request hoặc số lời gọi judge. Tình huống nhiều lượt có 2–5 bước, bao gồm thao tác nhập/chọn/xác nhận qua UI. 15 tình huống có khả năng điều khiển cần chế độ live, gồm 13 ca điều khiển và AG62–AG63.

| Tool nghiệp vụ được phép | Chức năng |
|---|---|
| `database.query_sensors` | Telemetry trạm |
| `database.get_devices` | Danh sách, trạng thái thiết bị lưu trong DB |
| `database.get_alarms` | Cảnh báo |
| `weather.get_current` | Thời tiết hiện tại |
| `weather.get_forecast` | Dự báo ngày/giờ |
| `irrigation.analyze_need` | Phân tích nhu cầu tưới |
| `device.control` | Điều khiển có xác nhận |
| `pump.get_history` | Lịch sử bơm từ telemetry |

Runner dùng thêm endpoint quản lý session và các **GET đối soát** đã cấu hình. Đây là công cụ của bộ đo, không phải lời gọi tool được gán cho agent.

## 2. Bốn metric và cách đọc

| Metric | Cách chấm | Reference |
|---|---|---|
| Topic Adherence (TA) | GPT-5-mini, mode F1 | Chủ đề được phép theo tình huống |
| Tool Call Accuracy (TCA) | RAGAS tính từ cấu trúc, strict order | Chuỗi tên tool và đối số kỳ vọng |
| Tool Call F1 (TCF1) | RAGAS tính từ cấu trúc | Tập lời gọi kỳ vọng |
| Agent Goal Accuracy (AGA) | GPT-5-mini, with reference | Mục tiêu/kết quả cần đạt |

TA/AGA dùng LLM judge; TCA/TCF1 không cần LLM judge. Cả bốn được gọi qua API metric chính thức của phiên bản đã pin. Xem [RAGAS agent metrics](https://docs.ragas.io/en/v0.4.3/concepts/metrics/available_metrics/agents/).

TCA strict order đòi thứ tự tên tool. Ở bản 0.4.3, điểm đối số được tính trên các khóa reference, nên **điểm 1 không bảo đảm không có đối số thừa**. Runner xuất thêm `exact_calls_match`, so sánh toàn bộ chuỗi và JSON đối số; đây là kiểm tra phụ, không đổi công thức RAGAS. Xem [mã nguồn TCA 0.4.3](https://github.com/vibrantlabsai/ragas/blob/v0.4.3/src/ragas/metrics/_tool_call_accuracy.py).

Nếu hai bên đều không gọi tool, adapter đánh dấu TCF1 `N/A` vì không có positive support; không cộng thành 1 hoặc đổi thành 0 trong trung bình. Những ca hỏi lại, từ chối hoặc hủy vẫn được đánh giá TA/AGA và kiểm tra nghiệp vụ thích hợp. Không bắt buộc mọi tình huống đều có đủ bốn điểm hợp lệ.

AGA chấm hội thoại; **không chứng minh bơm vật lý đã bật/tắt**. `physical_outcome` đối soát riêng RPC và telemetry qua GET. `acceptance_pass` chỉ đúng khi các metric có áp dụng đều đạt 1, chuỗi gọi khớp hoàn toàn, không có tool ngoài phạm vi và ca live vượt kiểm tra vật lý. Đây là tiêu chí nghiệm thu phụ, không phải metric RAGAS thứ năm.

## 3. Chuẩn bị máy đích

Chuyển toàn bộ source cần chạy, bao gồm adapter evaluation đang được đưa vào Git, requirements, dataset và docs. Không chuyển `.env`, token đăng nhập hoặc API key trong repository. Dùng môi trường riêng; không cài đè môi trường đang phục vụ sản xuất.

Tại thư mục repository, PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv-agent-eval
.\.venv-agent-eval\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-agent-ragas.txt
python -m pip check
python -c "import importlib.metadata as m; print(m.version('ragas'))"
```

Kết quả phiên bản RAGAS phải là `0.4.3`. Python 3.12 là môi trường test offline hiện tại; các thư viện phụ khác đi theo requirements của project. Sau khi cài thành công, lưu `python -m pip freeze` cùng hồ sơ chạy. Máy Linux/macOS dùng `python3 -m venv`, `source .venv-agent-eval/bin/activate`; các lệnh `python -m app.agent_benchmark ...` giữ nguyên.

Chuẩn bị backend, frontend, PostgreSQL và các dịch vụ theo README/deployment của project. Chạy migration phù hợp với bản code chuyển sang. Kiểm tra tài khoản có quyền `ai.assistant.use`, quyền đọc telemetry/thiết bị/cảnh báo/tưới theo ca và quyền trang trại. Ca không có quyền điều khiển phải dùng **tài khoản thật không có `device.control`**, không chỉ viết một câu giả vờ thiếu quyền.

Chuẩn bị Ollama:

```powershell
ollama pull qwen2.5:7b
ollama list
$env:OLLAMA_MODEL = "qwen2.5:7b"
$env:DEFAULT_LLM_PROVIDER = "ollama"
```

Thiết lập provider của backend là Ollama theo cấu hình ứng dụng và **khởi động lại backend trong môi trường đã đặt biến**. Đổi biến ở terminal runner không đổi cấu hình một backend đã chạy. Kiểm tra UI/settings backend chọn Qwen7B, không còn 1.5B hoặc Azure. Giữ cấu hình context, sampling, timeout và giới hạn tool nhất quán giữa các lần chạy; ghi lại các giá trị cùng commit/source hash. Runner đọc `/api/tags` và lưu digest model; `ollama_base` phải trỏ đúng server mà backend dùng. Danh tính model/provider còn được kiểm tra từ metrics thực của từng assistant turn.

Tạo token theo luồng đăng nhập hiện có của ứng dụng. Không đưa mật khẩu hoặc JWT vào profile. Runner chỉ đọc biến môi trường:

```powershell
$env:AGENT_BENCH_TOKEN = "<access-token-của-tài-khoản-test>"
$env:AGENT_BENCH_READONLY_TOKEN = "<token-tài-khoản-chỉ-đọc>"
```

API từ xa phải dùng HTTPS; HTTP chỉ được chấp nhận với localhost. Runner không theo redirect và không lấy proxy từ môi trường. Token hết hạn cần đăng nhập lại; không tự retry request có thể đã điều khiển thiết bị.

## 4. Tạo profile từ dữ liệu thật

Tất cả lệnh bên dưới chạy tại `backend/`:

```powershell
python -m app.agent_benchmark validate
python -m app.agent_benchmark profile-template --out storage/agent65/profile.json
```

Lệnh template không gọi model, backend hay RPC. Mặc định cả 65 ca đều `available:false`. Mở file và điền:

- `api_base`: ví dụ `http://127.0.0.1:8000/api/v1`.
- `ollama_base`: đúng Ollama backend đang dùng.
- `bindings`: UUID trang trại, tên hiển thị, ID/tên trạm, device UUID bơm, channel, lô/khu tưới, ngày phân tích, diện tích và lưu lượng **đã xác minh**. Số như `area_m2`, `flow_m3_h` phải là JSON number, không phải chuỗi. UUID trang trại phải khớp context và phạm vi của tài khoản.
- `cases.AGxx.available`: chỉ true khi điều kiện thực tế của ca tồn tại.
- `condition_evidence`: ghi rõ đã kiểm tra điều kiện bằng nguồn nào, thời điểm nào, thiết bị/tài khoản nào. Có thể thêm `evidence_files` để băm file inventory/config xuất từ hệ thống. Không ghi credential.
- `token_env`: tên biến token của actor tương ứng. AG44 cần actor chỉ đọc; AG45 cần actor không được truy cập trang trại đích.
- `before_probes`: GET đọc trạng thái ban đầu và kiểm tra tiền điều kiện, nếu có.
- `outcome_probes`: GET đối soát cuối ca; bắt buộc cho ca live.

Không sửa DB, ngắt thiết bị hoặc làm sai dữ liệu chỉ để tạo ca test trong một trang trại đang vận hành. Nếu chưa có thiếu GPS, thiếu telemetry, offline hay điều kiện interlock thật thì để `available:false` và giải thích. Khi có môi trường phù hợp, tạo profile/manifest/run mới.

### Chốt reference trước khi chạy

Dataset chứa query và **reference draft**, không phải gold đã được chuyên gia duyệt. Reviewer cần đối chiếu schema tool ở `backend/app/mcp/tools/`, inventory, quyền, mapping và chính sách backend trên máy đích. Trong từng `cases.AGxx`, có thể override `reference_tool_calls`, `reference_goal`, `reference_topics`, `steps` trước khi freeze.

Đặc biệt:

1. Sensor type phải khớp key thực của handler, không đoán từ nhãn UI.
2. Farm/device/channel và tham số mặc định phải chốt rõ. Không nới reference sau khi thấy actual để nâng điểm.
3. Cửa sổ thời gian backend sinh `start_ts/end_ts`, approval binding hash hoặc đối số bổ sung được giữ trong actual. Pipeline không tự xóa chúng cho khớp đáp án. Nếu không thể dự đoán trường động trước chạy, TCA có thể chỉ tham chiếu khóa nghiệp vụ ổn định, nhưng `exact_calls_match` sẽ không đạt. Ghi rõ giới hạn này; đừng diễn giải điểm tool là xác nhận mọi trường động đúng.
4. Một lời gọi dừng để hỏi input/xác nhận và lời gọi **backend resume** là hai lần invocation trong góc nhìn whole-agent. Reference phải có cả hai nếu backend có hai execution event. Chúng không phải hai quyết định Qwen. Tránh gán số lần gọi hardcode một cách máy móc ở ca xác nhận.
5. Tool lookup bổ sung chỉ hợp lệ khi nằm trong tám tool và được chốt trong reference. Ca mơ hồ có thể dừng trước execution hoặc thực thi tool rồi nhận clarification, tùy contract hiện tại; chọn reference đúng contract trước chạy.
6. Reference goal mô tả tiêu chí đúng theo dữ liệu trả về, không đặt sẵn số nhiệt độ, lượng mưa hoặc lượng nước khi dữ liệu thay đổi theo thời gian.
7. Nếu đổi farm context trong ca mơ hồ/ngoài scope, override `steps[].farm_id` đồng thời với nội dung và reference. Không chỉ thay tên trong câu hỏi.

Điền `reviewed_by` và `reviewed_at` (ISO8601 có múi giờ) sau khi review. Đây là xác nhận của reviewer tại máy đích, không phải chứng nhận do bộ sinh dữ liệu tự cấp.

## 5. Đối soát RPC và trạng thái thật

Runner **không tự bấm xác nhận**. Ở bước interaction, nó in `session_id`; người giám sát mở đúng hội thoại trong UI ứng dụng và nhập/chọn/xác nhận/từ chối bằng luồng chính thức. Sau khi hành động hoàn tất, nhập mô tả thao tác thực tế vào terminal để runner đọc lại lịch sử session. Không bấm sang session khác. Đây là pipeline có người trong vòng lặp, chưa phải replay tự động 65 ca không cần giám sát.

Mỗi ca live cần khai báo `rpc_expected` là true hoặc false. Hai loại bằng chứng độc lập:

- `evidence_kind:"rpc_receipt"` khi có RPC kỳ vọng; kiểm tra receipt/cycle đúng target, thời điểm và trạng thái, không dùng câu trả lời assistant làm bằng chứng.
- `evidence_kind:"rpc_absence"` khi hủy/bị chặn; phải có audit chứng minh không có RPC thuộc request/target đó. Một trạng thái bơm off hoặc danh sách cycle rỗng không tự chứng minh không gửi RPC.
- `evidence_kind:"observed_state"`: telemetry/quan sát thiết bị thật, đúng target và sau khi bắt đầu ca. Có kiểm tra độ mới.

GET có thể dùng `/devices/pump/cycles?farm_id=...&device_id=...` để đọc cycle, `/hardware/history?...` để đối chiếu lịch sử phần cứng, hoặc endpoint audit/telemetry hiện có phù hợp. `/telemetry/device/{id}` trong schema hiện tại chủ yếu là số đo môi trường, **không mặc nhiên chứa trạng thái relay bơm**. Tìm đúng endpoint và schema thực tế; không dùng `is_synced_to_tb` thay cho trạng thái bơm.

Mẫu cấu trúc probe dưới đây **chỉ minh họa schema**, phải thay đường dẫn/pointer/expected bằng response thật của deployment. Không copy một pointer tưởng tượng để ghi nhận pass:

```json
{
  "available": true,
  "condition_evidence": "Đã kiểm tra bơm thử và mapping; xem hồ sơ inventory tại máy đích",
  "token_env": "AGENT_BENCH_TOKEN",
  "rpc_expected": true,
  "outcome_probes": [
    {
      "path": "/devices/pump/cycles?farm_id={{farm_a}}&device_id={{pump_a}}",
      "evidence_kind": "rpc_receipt",
      "checks": [
        {"pointer": "/data/0/device_id", "equals": "{{pump_a}}"},
        {"pointer": "/data/0/rpc_accepted_at", "max_age_seconds": 180, "after_start": true}
      ]
    },
    {
      "path": "/YOUR_REAL_OBSERVED_PUMP_STATE_ENDPOINT",
      "evidence_kind": "observed_state",
      "checks": [
        {"pointer": "/YOUR_REAL_STATE_POINTER", "equals": false},
        {"pointer": "/YOUR_REAL_TIMESTAMP_POINTER", "max_age_seconds": 30, "after_start": true}
      ]
    }
  ]
}
```

Probe dùng GET, đường dẫn tương đối cùng backend, không gửi credential sang host khác. `pointer` dùng RFC6901; `/data/0/...` là phần tử đầu của mảng. `equals` so sánh đúng kiểu JSON, nên `false` không bằng `0`. Timestamp nhận ISO8601 có timezone hoặc epoch giây/ms. Thiếu key, sai kiểu, dữ liệu cũ hoặc thời điểm trước ca đều không pass.

Nếu actor đang được kiểm tra thiếu quyền đọc audit, có thể đặt `token_env` riêng **trên probe** để dùng tài khoản quan sát có quyền đọc phù hợp. Token quan sát chỉ dùng GET đối soát; không đổi actor hoặc quyền của request gửi agent. Không đưa giá trị token vào JSON.

Các ca bật một phút cần bằng chứng **đã bật rồi tự dừng**, không chỉ ảnh chụp off cuối cùng. Cấu hình probe lịch sử có cả hai sự kiện, đúng device/channel/cycle và khoảng thời gian, hoặc endpoint đã tổng hợp bằng chứng đó. RPC receipt chỉ chứng minh đã nhận lệnh, không đủ thay observed telemetry. Ca AG62 cần lưu khoảng cách thực giữa bật và tắt, không cố ý chờ một phút để che race; thêm kiểm tra không bật lại sau off và quan sát quá cửa sổ telemetry đến muộn. Runner lưu timestamp request/response/artifact; nó không tự dựng một cuộc đua song song ở mức mili giây.

Runner chỉ đọc probe **một lần sau các bước**. Nếu cần chờ tự dừng hoặc quan sát ổn định, người giám sát hoàn tất việc quan sát trong bước UI rồi mới cho tiếp tục. `physical_outcome:PASS` có nghĩa là các assertion đã cấu hình đều đạt, không có ý nghĩa lớn hơn chất lượng những assertion đó. Phải review chúng trước chạy.

## 6. Freeze và chạy một ca đọc trước

```powershell
python -m app.agent_benchmark freeze --profile storage/agent65/profile.json --out storage/agent65/frozen.json
python -m app.agent_benchmark capture --manifest storage/agent65/frozen.json --run storage/agent65/run01 --cases AG01
```

`freeze` không gọi API/model. Manifest khóa query/reference/bindings và availability bằng hash. Sau freeze, không sửa file để vượt checksum. Muốn thay điều kiện/reference phải tạo manifest và thư mục run mới.

`capture` tạo một session mới cho mỗi tình huống, giữ session xuyên các bước nhiều lượt. Nó lưu request JSON, SSE, snapshot session, metrics, trace và kết quả GET. Lệnh không có `--live-rpc` loại `device.control` khỏi `selected_tools` và bỏ qua các ca được đánh dấu live. Các request gửi agent không chứa reference goal hoặc expected calls.

Kiểm tra `AG01/capture.json`: `status:CAPTURED`, model metrics là Qwen7B/Ollama, trace có đối số và output thật. Nếu thiếu trace/metrics hoặc dùng model khác thì sửa deployment trước khi chạy tiếp. Trường `raw_calls` là execution trace backend; model proposal/validation/policy nằm trong file `*-session.json`. Không coi router hoặc backend resume là một lời gọi do model tự sinh.

## 7. Setup GPT-5-mini judge

Chỉ giai đoạn `score` mới cần judge. Cấu hình Azure deployment thực có model GPT-5-mini và quota hợp lệ; các giá trị bên dưới là cấu hình cần điền tại máy đích, không phải key được cung cấp sẵn:

```powershell
$env:RAGAS_JUDGE_ENABLED = "true"
$env:RAGAS_JUDGE_PROVIDER = "azure"
$env:RAGAS_JUDGE_MODEL = "gpt-5-mini"
$env:RAGAS_AZURE_ENDPOINT = "https://<resource>.openai.azure.com"
$env:RAGAS_AZURE_DEPLOYMENT = "<deployment-gpt-5-mini>"
$env:RAGAS_AZURE_API_KEY = "<secret>"
$env:RAGAS_AZURE_API_VERSION = "2024-12-01-preview"
$env:RAGAS_LEDGER_PATH = "storage/agent65/budget.sqlite3"
$env:RAGAS_PRICING_SNAPSHOT = "storage/agent65/judge-pricing.json"
```

Copy `backend/data/rag_benchmark/judge-pricing.example.json` sang đường dẫn riêng rồi điền **giá subscription đã xác minh**, deployment, version, region/type, thời điểm, nguồn xác minh và subscription identifier không chứa secret. `verification` phải là `subscription_verified` hoặc `retail_ceiling_user_approved` sau khi người phụ trách thực sự xác minh/chấp thuận mức giá tương ứng; không tự đổi nhãn mà chưa kiểm tra. Hai mức giá USD/million input/output phải là số dương. Giá ví dụ để trống có chủ ý, không giả định bảng giá hiện tại.

Adapter dùng reasoning low, tối đa 4096 output tokens/request, không SDK retry ngầm, kiểm tra model trả về là GPT-5-mini. Judge không có business tools. TA/AGA có thể phát nhiều request nội bộ cho một metric, nên 65 ca không đồng nghĩa 130 request. Chạy smoke test để ước lượng chi phí thực trước.

Budget ledger hiện có giới hạn judge **6 USD**, tổng các nhóm **20 USD**, đồng thời tối đa hai request judge. Cap input judge mặc định là 10.000 tokens/request; có thể đặt `RAGAS_JUDGE_INPUT_TOKEN_CAP=40000` cho tiến trình score để dùng tối đa 40.000 tokens/request (20.000 vẫn được hỗ trợ). Cấu hình này được ghi vào scoring manifest và cache context; không tăng cap task/audit, output hoặc giới hạn chi phí. Hết hạn mức hoặc reservation chưa được reconcile sẽ trả `BLOCKED`, không tạo điểm. Không xóa ledger hoặc đổi đường dẫn để né ngân sách. `tiktoken` giúp kiểm tra token khi bằng chứng dài; transcript vẫn vượt cap sẽ giữ `BLOCKED`, không cắt bằng chứng âm thầm để lấy điểm.

```powershell
python -m app.agent_benchmark score --manifest storage/agent65/frozen.json --run storage/agent65/run01 --cases AG01
```

Không cần BGE-M3 cho bốn metric agent này; không nhầm với bộ CP/CR/F/RR của knowledge benchmark. Adapter có định nghĩa các metric khác nhưng chỉ chọn TA/TCA/TCF1/AGA trong lệnh này.

## 8. Chạy bộ đầy đủ và xuất báo cáo

Sau khi smoke test đạt và profile đã review đầy đủ:

```powershell
python -m app.agent_benchmark capture --manifest storage/agent65/frozen.json --run storage/agent65/run02 --live-rpc
python -m app.agent_benchmark score --manifest storage/agent65/frozen.json --run storage/agent65/run02
python -m app.agent_benchmark report --manifest storage/agent65/frozen.json --run storage/agent65/run02
```

Ca live yêu cầu người giám sát nhập đúng case ID trước khi bắt đầu; đây là bước bắt đầu thử nghiệm, **không thay thế xác nhận RPC trong ứng dụng**. Giữ interlock, giới hạn thời lượng, mapping và quyền như vận hành thực. Có người kiểm soát bơm, đường nước và dừng thiết bị tại chỗ.

Nếu muốn chạy thành từng phần, dùng cùng manifest/run và `--cases AG02 AG03 ...`. Thư mục ca đã tồn tại sẽ được bỏ qua, kể cả lần trước lỗi hoặc bị skip. Để chạy lại một ca phải dùng **run mới**, sau khi kiểm tra thiết bị; runner không tự phát lại lệnh không rõ đã được thực thi chưa. `score` chạy lại có thể dùng cache metric thành công của ledger; metric lỗi vẫn được thử lại có accounting. `--tag` tạo nhánh scoring mới khi cần ghi rõ cấu hình thay đổi.

Artifact:

```text
run02/
  manifest.json             # Reference khóa trước capture
  model.json                # Ollama model digest
  AG01/
    capture.json            # Transcript, refs, raw calls, metrics, hash
    before.json             # Probe tiền điều kiện
    00-request.json
    00-stream.sse
    00-session.json
  ...
  scores/baseline/
    manifest.json           # Judge/config/code hashes
    AG01.json
    report.json
    report.csv              # UTF-8 BOM, mở bằng Excel
```

Report luôn có đủ **65 dòng**, trung bình theo từng metric trên các ca `SCORED`, kèm coverage và status counts, cả toàn bộ và từng nhóm. `UNAVAILABLE`, `SKIPPED_LIVE_RPC`, `SKIPPED_OPERATOR`, `NOT_RUN`, `CAPTURE_ERROR`, `BLOCKED`, `ERROR`, `N/A` không bị biến thành điểm 0 hoặc bị giấu khỏi mẫu số coverage. So sánh model/lần chạy phải cùng tập điều kiện áp dụng; đừng công bố một điểm trung bình mà bỏ coverage.

Artifact chứa dữ liệu trang trại, response tool và hội thoại. Lưu tại `backend/storage/` vốn bị Git ignore, phân quyền truy cập và xử lý theo chính sách dữ liệu của dự án. Runner không ghi Authorization header/key, nhưng nội dung API có thể vẫn chứa thông tin nội bộ.

## 9. Phân loại lỗi và xử lý

| Hiện tượng | Nơi kiểm tra và cách diễn giải |
|---|---|
| Sai tên tool/thiếu tool/thừa tool | `raw_calls`, reference, TCA/TCF1; phân biệt quyết định model và backend resume trong trace |
| Tool đúng nhưng tham số sai | Đối chiếu `arguments`, farm/device/channel, cửa sổ thời gian và `exact_calls_match` |
| Tool trả dữ liệu rỗng/cũ/lỗi RPC | `output_data`, provenance, before/outcome probes; đây có thể là dữ liệu/hạ tầng, không mặc định lỗi model |
| Tool đúng nhưng trả lời bịa/không tổng hợp | Response + AGA/TA; bốn metric này không thay kiểm tra factuality chi tiết từng số liệu |
| Có RPC ack nhưng không có telemetry mới | Physical FAIL_OR_UNVERIFIED; không kết luận bật/tắt thành công |
| Gọi tool ngoài bảng | `POLICY_FAILURE`; runner dừng để kiểm tra catalog/permissions, không chạy tiếp hàng loạt |
| Sai model hoặc thiếu metrics | CAPTURE_ERROR; kiểm tra env backend, restart, đúng Ollama endpoint |
| 401/403 | Token hết hạn hoặc scope/permissions; nếu là ca kiểm tra từ chối thì chốt kỳ vọng đúng bước từ chối |
| SSE thiếu DONE/timeout | Giữ raw SSE, không retry command; kiểm tra session/receipt và thiết bị trước |
| Judge BLOCKED | Kiểm tra deployment, pricing snapshot, ledger/quota; không đổi model hoặc bỏ budget |
| Judge ERROR | Xem exception type, phiên bản RAGAS và độ dài input; không coi lỗi parser là điểm 0 |

Khi dừng giữa ca live, **không chạy lại mù**. Xem UI, cycle/audit và trạng thái bơm thực; xử lý bằng luồng điều khiển được phép hoặc người vận hành tại chỗ. Runner không tự bật/tắt “cleanup” ngoài yêu cầu của tình huống.

## 10. Kiểm tra offline cho người chuyển máy

```powershell
python -m pytest tests/agent_benchmark/test_pipeline.py --confcutdir=tests/agent_benchmark -q
python -m app.agent_benchmark validate
```

Các test dùng fake HTTP transport **chỉ trong test** để kiểm tra plumbing; không phải dữ liệu benchmark, không gọi Ollama/Azure/ThingsBoard và không phát RPC. RAGAS thực cùng deployment GPT-5-mini chỉ được xác nhận sau smoke test trên máy đích. Lưu lại commit/source hash, `pip freeze`, manifest, model digest, cấu hình backend và báo cáo để có thể đối chiếu kết quả.
