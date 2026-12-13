# Lượng tưới có provenance đưa vào FAO-56

Ngày: 10/12/2026. Phạm vi: backend, contract kết quả và thẻ phân tích tưới trong chat. Không thay đổi đường điều khiển, interlock hoặc approval; không chạy bơm thật. Không commit/push.

## 1. Luồng trước và sau

Trước đây `irrigation.analyze_need` lấy thời tiết nhưng không nạp lịch sử tưới: `DailyWeatherRecord.irrigation_mm` mặc định 0 và provenance ghi rõ đó là giả định. `plot_id` chỉ được phản chiếu; diện tích có thể lấy toàn trang trại. `pump.get_history` là lịch sử trạng thái quan sát, không phải nhật ký thể tích.

Sau thay đổi:

```text
irrigation.analyze_need / POST /irrigation/analyze
  → quyền irrigation.view + farm scope
  → thời tiết giữ nguyên nguồn, đơn vị và provenance độc lập
  → DeviceRepository.get_by_farm + metadata.irrigation_zones có phiên bản
  → quyền device.view + telemetry.view trước khi đọc lịch sử
  → observed_pump_history: bộ đọc ThingsBoard hiện có, phân trang, baseline trước cửa sổ
  → daily_ledger: phân bổ đúng khu, nguồn, thời gian, gross/net, UNKNOWN
  → DailyWeatherRecord: gross mm + hiệu suất riêng từng ngày
  → pyfao56.Irrigation: Depth, fw, ieff
  → IrrigationDecisionService: chặn kết luận chắc chắn nếu lịch sử chưa đủ
  → input_provenance + irrigation_history + daily_water_balance
  → projection typed của chat / renderer chung dùng cho nhánh cloud
  → IrrigationDeliveryHistory trong thẻ chat hiện có
```

Đã đọc mã **pyfao56 1.4.3 được cài trong môi trường**: `Irrigation.idata` có `Depth`, `fw`, `ieff`; `Model` tính `irrloss = idep - idep × ieff / 100`, `effirr = idep - irrloss`, rồi cập nhật Dr cuối bước ngày bằng lượng tưới hiệu dụng. Vì vậy adapter mới truyền **gross**, không nhân hiệu suất trước rồi lại trừ thêm trong thư viện. Output bổ sung `irrigation_net_mm = Irrig - IrrLoss` từ chính model để kiểm chứng.

File triển khai chính:

- `backend/app/services/irrigation/delivery_config.py`: schema, đơn vị, khoảng hiệu lực và tính bất biến của cấu hình cũ.
- `backend/app/services/irrigation/delivery_history.py`: mapping, sổ lượng tưới và kết nối nguồn đọc có sẵn.
- `backend/app/services/pump_history.py`: tùy chọn nội bộ lấy mẫu lưu lượng/van trong cùng bộ đọc; không đổi ý nghĩa public của lịch sử relay.
- `backend/app/services/pump_control_mapping.py`, `backend/app/api/v1/device.py`: kiểm tra metadata qua màn hình/API quản lý thiết bị và quyền hiện có; chặn chuyển farm khi có lịch sử mapping.
- `backend/app/mcp/tools/irrigation_tool.py`, `fao56_service.py`, `decision_service.py`: nối dữ liệu thật sự vào model và giới hạn khuyến nghị.
- `backend/app/api/v1/irrigation.py`, `backend/app/schemas/irrigation.py`: contract REST tương thích, context có quyền và farm cụ thể; bỏ zone mặc định tự tạo.
- `backend/app/agents/irrigation_presentation.py`, `operational_results.py`: projection có giới hạn kích thước và renderer chung.
- `frontend/src/components/IrrigationDeliveryHistory.jsx`, `IrrigationAnalysisCard.jsx`, `IrrigationAnalysisCard.css`, `frontend/src/lib/irrigationAnalysis.js`: nhãn nguồn, ngày/khoảng, công thức, hiệu chuẩn và giới hạn.

## 2. Chọn nguồn và dữ liệu quản trị cần cung cấp

Mapping được lưu trong **Device.metadata.irrigation_zones**, qua API quản lý thiết bị hiện có. Không suy luận từ tên thiết bị, điện áp/dòng điện hoặc farm area. Không tạo bảng/pipeline hoặc dependency mới.

| Trường | Yêu cầu |
|---|---|
| `zone_id`, `version`, `source_reference` | Định danh khu tưới và bản ghi mapping thực |
| `valid_from`, `valid_to` | Timestamp có timezone; không chồng phiên bản của cùng khu |
| `timezone` | Múi giờ ngày tưới |
| `channel_id`, `state_keys` | Kênh và khóa telemetry **theo phiên bản lịch sử**, không lấy alias hiện tại để thay nguồn cũ |
| `area.value`, `area.unit`, `area.source_reference` | Diện tích khu nhận nước; hỗ trợ m² và ha |
| `delivery_mode`, `valve_key` | Đường cấp riêng hoặc van có telemetry; bơm chung cần xác minh van khu nhận nước mở và các van còn lại đóng |
| `operating_configuration` | Cấu hình vận hành mà hiệu chuẩn áp dụng |
| `state_semantics`, `interpolation`, `max_gap_seconds` | Mẫu định kỳ/event; chính sách giữ mẫu có giới hạn phải được bật rõ, gap theo chu kỳ thực |
| `efficiency.value`, `efficiency.source_reference` | Hiệu suất (0,1]; thiếu hiệu suất vẫn giữ thể tích vật lý nhưng không tự suy ra net dương |
| `calibrations` | ID/version, trạng thái CALIBRATED, Q và đơn vị, phương pháp, ngày đo, hiệu lực, cấu hình vận hành, nguồn; độ bất định chỉ khi đã cung cấp |
| `meter` | Counter/rate, khóa, đơn vị, nguồn, giới hạn lưu lượng hợp lệ; modulus quay vòng nếu có |

Những bản ghi đã có không được sửa hoặc xóa để viết lại lịch sử. Có thể đóng khoảng hiệu lực của phiên bản đang mở và thêm phiên bản mới. Đổi lưu lượng, diện tích hoặc cấu hình vận hành cần phiên bản phù hợp; không backfill bằng thông số hiện tại.

Thứ tự chọn **trên từng khoảng không chồng nhau**:

1. Chênh lệch counter hợp lệ; hoặc tích phân mẫu cảm biến lưu lượng, có hai mẫu bao và chính sách/gap hợp lệ.
2. Nếu nguồn đo không đủ, runtime relay theo chính sách cấu hình × Q đã hiệu chuẩn còn hiệu lực. Nhãn `ESTIMATED_FROM_CALIBRATED_FLOW`; không gọi là thể tích đo trực tiếp.
3. Relay OFF được ghi là ước tính 0 từ trạng thái, **không** gắn `VERIFIED_ZERO` đo bằng đồng hồ.
4. Không đủ nguồn: `UNKNOWN`; nếu chỉ một phần đủ thì `PARTIAL`.

Đồng hồ được chọn làm nguồn chính; relay/hiệu chuẩn chỉ đối chiếu và cảnh báo sai lệch, không cộng thêm cùng lần tưới. So sánh sai lệch dùng dung sai số học, không tự tạo độ bất định hoặc khoảng tin cậy.

Counter giảm bị coi là reset/không hợp lệ. Trường hợp sát modulus có cấu hình quay vòng được gắn **ước tính**, có cảnh báo vì chưa thể khẳng định phân biệt reset. Counter qua ranh giới ngày/phiên bản/van mà không có mẫu cần thiết không được chia thể tích đều tùy ý; chỉ có thể dùng nguồn ước tính độc lập nếu đủ bằng chứng.

Thông số tối đa **DP-521 3,5 L/phút không được tự đưa vào hiệu chuẩn**. Lệnh RPC, thời lượng yêu cầu và dữ liệu kế hoạch không được đọc thành lượng tưới đã thực hiện. Các override diện tích/lưu lượng của tool phục vụ kế hoạch khuyến nghị; không thay lịch sử đã xác minh.

## 3. Gap, thời gian và UNKNOWN

- Dùng cửa sổ theo ngày của khu tưới, baseline trước đầu cửa sổ, cắt tại `analysis_as_of`; bỏ mẫu sau thời điểm phân tích.
- Mẫu định kỳ dùng bounded hold khi được cấu hình, có mẫu bao hai đầu và không vượt `max_gap_seconds`. Timestamp mẫu không được gọi là thời điểm đóng/ngắt chính xác.
- Trùng và sai thứ tự được chuẩn hóa; alias xung đột hoặc giá trị lỗi tạo rào chắn, không nối qua mẫu lỗi. NaN/Infinity/timestamp âm hoặc boolean không tạo sự kiện.
- Không kéo ON/OFF qua khoảng mất dữ liệu hoặc qua đuôi thiếu mẫu. ON/OFF lặp không tạo phiên chạy hay thể tích bổ sung.
- Event chuyển trạng thái chưa có contract chứng minh tính đầy đủ/heartbeat: không dùng để khẳng định runtime liên tục.
- `VERIFIED_ZERO` chỉ dùng khi nguồn đo hợp lệ bao phủ trọn cửa sổ và thể tích bằng 0. UNKNOWN giữ `volume_L = null`; không thay bằng 0.
- `PARTIAL` trả `known_volume_L`, gross/net đã xác định, coverage và các khoảng chưa biết riêng; tổng đầy đủ vẫn là null.
- Lịch sử không đủ hoặc thiếu hiệu suất: `KNOWN_PORTION_ONLY_SCENARIO`. Model chỉ nhận phần có đủ căn cứ; phần bị bỏ qua được nêu là giả định, không phải 0 đã đo. Khuyến nghị `INSUFFICIENT_DATA`, không cung cấp lượng/thời gian tưới chắc chắn.
- Không có mapping ở dữ liệu cũ vẫn trả kịch bản có giới hạn; zone sai trong một farm đã có mapping bị chặn, không đổi sang zone của hội thoại cũ.

VWC, thời tiết và lượng tưới là các nguồn độc lập. Không đồng hóa VWC vào Dr. Với phân tích theo khu tưới, không dùng VWC toàn farm như số đo của khu. Ngày hiện tại còn dùng thời tiết mô hình cả ngày; Dr được giải thích là kết quả cuối ngày mô hình, không phải trạng thái đất đo tại thời điểm chat.

## 4. Ví dụ có thể đối chiếu

**Toàn bộ số liệu trong các file dưới đây là fixture, không phải đo thực địa.** Pipeline tính toán, bộ đọc phân trang và pyfao56 chạy thật; transport bên ngoài được mô phỏng, chỉ chấp nhận GET.

Case `complete.json`, cửa sổ ba ngày theo Asia/Ho_Chi_Minh:

- Mapping khu `zone-a`: 10 m²; lưu lượng hiệu chuẩn fixture 3 L/phút; hiệu suất fixture 80%.
- Hai ngày đầu relay OFF; ngày cuối có 10 phút ON, mẫu mỗi phút, bounded hold tối đa 120 giây.
- Thể tích ngày cuối: 3 × 10 = **30 L**, nhãn **ước tính từ lưu lượng hiệu chuẩn**.
- Gross: 30 / 10 = **3 mm**. Net: 3 × 0,8 = **2,4 mm**.
- Chuỗi gross đưa vào model: **[0, 0, 3] mm**; ngày cuối `ieff=80%`. Model xuất `Irrig=3`, `Irrig-IrrLoss=2,4` mm.
- Dr cuối chuỗi có tưới: **7,237 mm**. Kịch bản đối chứng không tưới, giữ nguyên thời tiết/đất/cây: **9,637 mm**. Chênh lệch **2,4 mm** trong fixture này; không phải cam kết kết quả mọi hiện trường.

Case `gap.json`: ngày cuối chỉ xác định **12 L**, **1,2 mm gross**, **0,96 mm net**. Tổng ngày null, còn khoảng chưa biết; model xuất Dr **8,677 mm** cho kịch bản phần đã xác định và kết luận **INSUFFICIENT_DATA**.

Case `missing_calibration.json`: phần OFF xác định là ước tính 0; phần ON thiếu Q nên không xác định thể tích. Tổng ngày null. Model nhận kịch bản 0 cho phần đủ căn cứ, Dr **9,637 mm**, vẫn **INSUFFICIENT_DATA**, không kết luận không tưới.

Bằng chứng tại `backend/reports/irrigation-delivery/`: ba JSON kể trên chứa interval, timestamp thật của mẫu fixture, nguồn hiệu chuẩn, phiên bản, input/output model và danh sách request GET; `backend-final.xml` là kết quả backend; `frontend-checks.json` và ảnh `chat-*`, `details-*` là kiểm tra trình duyệt dùng output integration.

## 5. Kiểm thử

Kết quả cuối: **166 test backend đạt, 14 test frontend đạt, 6 cấu hình trình duyệt đạt; build production thành công**. Build còn cảnh báo chunk lớn của ứng dụng hiện tại. `backend-final.xml` và `validation-summary.json` là kết quả bàn giao; các XML implementation/regression khác lưu các lần chạy trước khi căn chỉnh fixture.

- Tầng tính toán: công thức 30 L/3 mm/2,4 mm; chuyển đơn vị; finite/range; Q danh định không thay hiệu chuẩn; khác diện tích, phiên bản diện tích/Q/khóa telemetry; counter reset/quay vòng; mẫu lỗi/trùng/sai thứ tự; mất ON/OFF/gap; qua nửa đêm; ưu tiên nguồn, không cộng trùng; UNKNOWN khác zero.
- Integration: SQLite → repository → bộ đọc ThingsBoard có phân trang → ledger → pyfao56 → quyết định → projection/renderer; ba case đầy đủ/thiếu telemetry/thiếu hiệu chuẩn. REST và mapping save thực sự chạy qua ASGI, RBAC và kiểm tra farm/khu/phiên bản.
- Model: so sánh khô/có tưới và gross 3 × 80% với net 2,4 × 100%; model thực sự tiêu thụ nước và không trừ hiệu suất hai lần.
- Hồi quy: pump history, mapping/approval, projection/persistence, router chung/cloud, công thức khoa học cũ. Fixture xác nhận được bổ sung session gốc, dữ liệu mưa an toàn và elapsed-accounting theo contract đang có; không thay guardrail sản phẩm.
- Frontend: 14 test liên quan; build production. Browser tại 1440/390/320px, sáng và tối, đọc kết quả integration qua SSE, mở chi tiết và giữ bản nháp; kiểm tra không tràn ngang và không tạo request pump.

Lệnh backend đã chạy với `PYTHONUTF8=1` trên Windows; bài async cần socketpair nội bộ được phép ngoài sandbox. Test vẫn dùng SQLite/transport mô phỏng, không gọi RPC thật. Xem XML/JSON kết quả cuối để biết số ca và thời lượng.

## 6. Giới hạn và xác minh thực tế

- Backend HTTP localhost đã phản hồi khi kiểm tra ngoài sandbox. Chưa có phiên chat xác thực và bộ dữ liệu hiệu chuẩn/đồng hồ thực được xác minh trong lượt này; **không tuyên bố đã đối chiếu chat thật hoặc thể tích thực địa**. Không đăng nhập bằng thông số giả, không tự ghi calibration vào DB thật.
- Bộ ledger hỗ trợ timezone có tên IANA. Tool tích hợp hiện chặn timezone khác Asia/Ho_Chi_Minh vì provider thời tiết hiện tại cố định múi giờ này; không ghép sai ngày. Muốn mở vùng khác phải đổi contract weather tương ứng.
- Event-only thiếu bảo đảm completeness, thiếu mẫu counter tại biên, nhiều feed cùng khu chưa xác định, thiếu trạng thái van, thiếu hiệu suất hoặc hiệu chuẩn: trả thiếu dữ liệu/ước tính có giới hạn, không phân bổ tùy ý.
- Lưu lượng hiệu chuẩn vẫn chỉ là ước tính lượng giao theo runtime; áp lực, van, đường ống và cấu hình vận hành thực phải được quản trị viên xác nhận. Không phát minh độ chính xác. Nhánh cloud/Azure được kiểm tra ở contract/renderer chung, chưa gọi một phiên Azure thật.
- Quản trị viên cần cung cấp bản ghi diện tích khu, đường cấp/van và khóa telemetry lịch sử, chu kỳ báo mẫu/gap, hiệu chuẩn Q có thời gian hiệu lực và nguồn, hiệu suất áp dụng, thông tin đồng hồ/rate nếu có. Giữ lại các phiên bản cũ.

Không gửi lệnh phần cứng trong bất kỳ case xác minh nào của tính năng này. Các bài hồi quy điều khiển chỉ dùng dispatcher/RPC đã mock và vẫn kiểm tra confirmation, interlock và chống phát lại.
