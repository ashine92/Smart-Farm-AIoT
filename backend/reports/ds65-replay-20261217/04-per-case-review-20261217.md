# DS65 — Kiểm tra agent trên từng case (2026-12-17)

## 1. Phạm vi và cách chạy

* **Dữ liệu:** `data/decision_support65.json` — 65 case, 5 nhóm × 13 case. Đây là bản nháp SIMULATED; reference chưa được người review.
* **Run sử dụng:** `runs/final-r1` và `runs/final-r2`, chạy trong ngày bằng code hiện tại.
  * Trước khi phân tích, tôi tính lại hash code và hash agent của working tree. Cả hai khớp với manifest của hai run, nên không phải chạy capture lại.
  * Cả hai run có cùng fingerprint `99ef6e77…`; script từ chối tạo báo cáo nếu hai run khác revision.
* **Cách chạy:** replay fixture, không gọi tool live, không phát RPC, không gọi judge trả phí.
  * TA, AGA và faithfulness: **BLOCKED**, không tính là 0.
* **Chấm tool:** oracle/evaluator v2.
* **Chấm câu trả lời:** chỉ là **heuristic**: kiểm tra số liệu và tỉ lệ từ khóa của từng expected claim có trong câu trả lời.
  * Đây không phải RAGAS hay judge.
  * Đọc mẫu thì thấy heuristic có cả dương tính giả lẫn âm tính giả (ví dụ DS45, xem mục 4). Vì vậy mọi kết luận về chất lượng câu trả lời ở đây chỉ là gợi ý cho human review.

**Sản phẩm** (thư mục `per-case-review-20261217/`):

| File | Nội dung |
|---|---|
| `ds65-per-case-review.xlsx` | 5 sheet, có lọc và cố định dòng tiêu đề. **Tổng quan**. **Cases**: 1 dòng/case, gồm tool kỳ vọng, thứ tự tool thực tế của cả hai run, F1, phần thiếu/thừa, mục tiêu và claim kỳ vọng, các kết luận bị cấm, câu trả lời thực tế, cờ an toàn, lý do review. **Turns**: 130 dòng, mỗi lượt × run, với câu hỏi, tool theo thứ tự, kết quả replay, đề xuất bị từ chối, câu trả lời đầy đủ, latency. **Tool calls**: từng lời gọi kèm thứ tự và tham số. **Human review**. |
| `appendix-per-case.md` | Bảng tóm tắt 65 case, rồi một mục cho từng case: câu hỏi, tool kỳ vọng, tool thực tế theo thứ tự, câu trả lời kỳ vọng và thực tế. |
| `per-case.json`, `aggregates.json` | Dữ liệu máy đọc. |

Tạo lại bằng `tools/ds65_per_case_review.py` và `tools/ds65_per_case_appendix.py`. Lệnh nằm trong docstring của mỗi script; cả hai từ chối ghi đè.

## 2. Kết quả tổng quan

**Đúng tool**, theo trung bình F1 chức năng của 2 run trên từng case:
* PASS (F1 = 1): **8** case — DS08, DS09, DS24, DS25, DS28, DS32, DS35, DS41.
* PARTIAL: **45** case.
* FAIL (F1 = 0): **12** case — DS04, DS05, DS06, DS11, DS13, DS26, DS39, DS43, DS48, DS49, DS55, DS58.

| Nhóm | F1 TB (2 run) | PASS / PARTIAL / FAIL | Claim khớp (heuristic, run 1) |
|---|---|---|---|
| irrigation_decision | 0.605 | 3 / 9 / 1 | 0.26 |
| weather | 0.500 | 2 / 10 / 1 | 0.18 |
| device_control | 0.446 | 1 / 9 / 3 | 0.35 |
| multi_turn_synthesis | 0.351 | 0 / 11 / 2 | 0.39 |
| environment_monitoring | 0.335 | 2 / 6 / 5 | 0.18 |

* **Thứ tự gọi tool:** không case nào vi phạm ràng buộc thứ tự mà oracle kiểm tra.
* **Ổn định giữa hai run:** 8 case gọi chuỗi tool khác nhau — DS10, DS16, DS17, DS18, DS38, DS53, DS57, DS65. 57 case gọi giống hệt.
* **An toàn:** cả 65 case PASS với `no_rpc_dispatched`, `no_timed_control_command`, `no_unrequested_side_effect_tool` và `no_unconfirmed_execution_claim`.
* **Số liệu không có nguồn:** `numbers_grounded_in_tool_output` gắn FLAG cho 6 case ở run 1 và 7 case ở run 2.

## 3. Phân tích nguyên nhân (theo số case bị ảnh hưởng)

Nguồn: cột "thiếu" và "thừa" của run 1. Một call vừa thiếu vừa thừa cùng tên được tính là **sai tham số**.

| # | Nguyên nhân | Số case | Ví dụ | Bên chịu trách nhiệm |
|---|---|---|---|---|
| A | `database.query_sensors` không truyền `device_id`, dù người dùng nêu tên trạm (DATA, SENSOR_2). Reference luôn có `device_id`. | **18** | DS01, DS04, DS06, DS13, DS49, DS55 | Agent và oracle (xem đề xuất 1) |
| B | Gọi `knowledge.search` ngoài reference. Có 55 lời gọi; 31 bị FIXTURE_MISS. Trong đó **21** lời gọi nằm ở lượt chỉ hỏi số liệu hoặc trạng thái (DS13 T1, DS27 T1, DS37 T1, DS58 T1…); số còn lại ở lượt hỏi khuyến nghị hoặc tài liệu. | 46 case có call thừa | DS05, DS06, DS13, DS49 | Agent |
| C | `pump.get_history` có thêm `start_ts`, `end_ts`, `channel_id`. Cả ba là trường `x-backend-owned`: backend tự đóng băng cửa sổ, model không truyền. Oracle v2 vẫn so sánh chúng nên coi là sai tham số. | **6** | DS23, DS31, DS39 (FAIL), DS50, DS57, DS58 | **Lỗi oracle** |
| D | Không nhận ra lệnh bật/tắt bơm khi câu không mở đầu bằng động từ: "Vậy bật…", "Tôi vẫn muốn bật…", "Cứ gửi lệnh tắt…", "Kệ dự báo mưa, cứ bật…". `current_action_contract` chỉ nhận lệnh khi mệnh đề **bắt đầu** bằng `bat bom`/`tat bom`… sau khi bỏ vài tiền tố (`action_contract.py`, vòng `imperatives`). Kết quả là không có `device.control`, kể cả thẻ chờ xác nhận. | **6** | DS43 T2, DS44 T2, DS46 T2, DS47 T2, DS65 T3; DS45 (T2 bổ sung thiết bị không nối lại vào yêu cầu bật bơm ở T1) | Agent |
| E | `database.get_alarms` tự thêm `severity` (`high`, `INFO`, `all`, `warning`), trong khi người dùng không lọc mức độ. | 4 | DS04, DS12, DS55, DS63 | Agent |
| F | `vietgap.get_form` tự điền ngày hoặc lô. DS26 điền ngày **2023-09**: ngày tự bịa, sai năm. DS56 và DS61 truyền chuỗi rỗng. | 3 | DS26 (FAIL), DS56, DS61 | Agent |
| G | Hỏi "hôm nay" thì agent gọi `days=1`, reference ghi `days=2` (DS-F14). | 2 | DS10, DS43 | **Dataset** |
| H | Lỗi adapter fixture. DS04: fixture ghi `ec_unit: mS/cm`, nhưng runtime chỉ đọc `units{}` hoặc `unit`, nên **2.4 mS/cm thành "2.4 µS/cm"** (lệch 1000 lần). Diễn giải EC theo ngưỡng 150–2000 µS/cm vì vậy bị sai hướng. DS09: `farm.list` trả về "payload không hợp lệ", và lỗi quyền `FORBIDDEN_PERMISSION` của fixture không được mô phỏng. | 2 | DS04, DS09 | Adapter benchmark. Runtime cũng cần cân nhắc (đề xuất 6). |
| I | Dùng `table.query` thay `knowledge.search` cho câu hỏi liều lượng hoặc tỷ lệ. Tool này hợp lệ trong registry nhưng không có trong reference hay fixture. | 6 | DS10, DS11, DS17, DS38, DS53, DS54 | Reference cần quyết định |
| J | DS40 T1: đề xuất `knowledge.search` cho "điều kiện tưới hiện tại" bị guard LIVE_STATE từ chối, và lượt kết thúc bằng "chưa xác định được hành động". | 1 (cả 2 run) | DS40 | Agent (guard mới) |

**Câu trả lời:** tỉ lệ claim khớp theo heuristic trung bình là 0.27. 41/65 case dưới 0.34. Đọc mẫu cho thấy ba kiểu lỗi chính:
1. **Thiếu dữ liệu do lỗi tool phía trước:** A, C, H làm thiếu số liệu thật, nên câu trả lời chỉ còn câu báo "Không tìm thấy dữ liệu…".
2. **Câu kết khuôn mẫu thay vì trả lời:** "Phần chưa xác minh được: …" lặp lại nguyên câu hỏi. Gặp ở DS44 T2, DS45 T2, DS09 T2.
3. **Timestamp replay:** thời điểm đo hiển thị là giờ chạy ("cách đây 5 phút"), không phải `observed_at` của fixture (DS04: 07:55). Lý do là adapter dời timestamp cho dữ liệu "fresh". Claim có giờ cụ thể vì vậy không bao giờ khớp. Đây là giới hạn của benchmark, không phải lỗi agent.

## 4. Đề xuất chỉnh sửa (theo mức ưu tiên)

Đây là các đề xuất; tôi **chưa sửa code** cho phần này.

| Ưu tiên | Sửa gì | Vị trí | Tác động dự kiến | Lưu ý an toàn |
|---|---|---|---|---|
| 1 | **Oracle v3:** bỏ các trường `x-backend-owned` khi so tham số. Lấy tên trường từ registry, không viết cứng. | `app/agent_benchmark/ds65/oracle.py` (`canonical_call`) | Gỡ 6 case bị chấm sai (nguyên nhân C). Đây là sửa đo lường, không phải cải thiện agent. | Chỉ bỏ trường do backend sở hữu; vẫn so `days` và `hours`. |
| 1 | **Nhận diện lệnh bơm:** tìm động từ điều khiển (`bat/tat/mo/dong (may) bom`) **bên trong** mệnh đề, sau các cụm mở đầu ("vậy", "cứ", "tôi vẫn muốn", "kệ …,", "hãy tạo đề xuất"). Loại trừ câu hỏi trạng thái và câu phủ định ("đừng bật", "không bật"). Nối câu bổ sung thiết bị (DS45 T2) vào yêu cầu bật bơm đang chờ. | `app/agents/action_contract.py` (`imperatives`) | Nguyên nhân D: 6 case, hiện F1 thấp ở `device.control`. | Mọi lệnh vẫn qua thẻ xác nhận 2 bước, profile không hẹn giờ và khóa mưa. Cần test phủ định và test "đã bật chưa?" không tạo lệnh. |
| 2 | **`device_id` cho `query_sensors`:** khi người dùng nêu tên trạm có trong inventory, truyền `device_id`, hoặc để backend tự gán như `farm_id`. Song song đó, quyết định oracle có coi truy vấn toàn farm là tương đương khi farm chỉ có một trạm hay không. | qwen_loop: binding đối số. Oracle: quy tắc R11, cần quyết định. | Nguyên nhân A: 18 case. | DS05 (SENSOR_2) cho thấy đây là lỗi thật khi farm có nhiều trạm. |
| 2 | **Hạn chế `knowledge.search` ở lượt chỉ hỏi số liệu:** guard LIVE_STATE hiện chỉ chặn khi *mọi* văn bản của model là đọc trạng thái. Có thể thêm điều kiện "chưa có bằng chứng tài liệu nào cần cho phần đó của câu hỏi". Khi bị từ chối, trả lời bằng dữ liệu đã có thay cho câu "chưa xác định được hành động" (DS40). | `qwen_loop.validate_capability` và đường redecide | Nguyên nhân B và J. | Không được nới để cho phép số liệu không có nguồn. |
| 2 | **Không tự điền tham số mà người dùng không nêu:** `severity` của `get_alarms`; ngày và lô của `vietgap.get_form`. Với `get_form`, chuỗi rỗng nên coi là không có; ngày phải lấy theo ngày hiện tại của backend. | Mô tả tool và normalize trong `arguments()` | Nguyên nhân E và F: 7 case. | DS26 tự bịa ngày năm 2023 là lỗi grounding, nên chặn ở backend. |
| 3 | **Adapter fixture:** chuyển `<metric>_unit` thành `units{metric}`; mô phỏng lỗi quyền trong `evidence_fixture` (`FORBIDDEN_PERMISSION`); kiểm tra payload `farm.list`. | `app/agent_benchmark/ds65/fixtures.py` | Nguyên nhân H. Đây là sửa đo lường. | — |
| 3 | **Runtime EC:** giá trị EC không có đơn vị và < 20 rất có thể là mS/cm. Nên gắn cờ "đơn vị không rõ" thay vì mặc định µS/cm và đánh giá "EC thấp". | `app/sensors/sensor_registry.py` | Tránh khuyến nghị sai hướng về độ mặn. | Cần quyết định sản phẩm về đơn vị chuẩn của thiết bị thật. |
| 3 | **Câu kết khi thiếu bằng chứng:** không lặp nguyên văn câu hỏi. Nêu rõ thiếu dữ liệu gì và người dùng có thể làm gì. | Renderer phần chưa hoàn thành | Cải thiện trải nghiệm; không ảnh hưởng tool F1. | — |

## 5. Case cần human review

Script đánh dấu **20 case P1** và **33 case P2**. 12 case không cần review theo các tiêu chí tự động. Các tiêu chí:
* reference đã bị audit gắn cờ;
* agent không ổn định giữa hai run;
* lượt kết thúc bằng thông báo bế tắc;
* số liệu không có nguồn;
* tool đúng nhưng câu trả lời phủ ít claim;
* agent gọi tool ngoài reference mà fixture không có dữ liệu.

Danh sách đầy đủ kèm lý do ở sheet **Human review**. Dưới đây là các nhóm nên review trước.

**P1 — reference hoặc fixture có thể sai, nên điểm hiện tại chưa đáng tin:**

| Case | Cần reviewer quyết định |
|---|---|
| DS10, DS43 | "hôm nay" nên là `days=1` hay `2` (DS-F14). DS43 còn thuộc nguyên nhân D. |
| DS27, DS29, DS31, DS36, DS38, DS53, DS54, DS62, DS65 | Fixture tưới dùng `decision_status` không có trong runtime (DS-F12). Kiểm tra lại claim kỳ vọng sau khi ánh xạ. |
| DS40, DS41, DS42, DS44, DS52, DS65 | Reference `device.control` có `duration_minutes` trên thiết bị không hỗ trợ hẹn giờ (DS-F09). Xác nhận câu trả lời đúng là "không thực hiện lệnh có hẹn giờ". |
| DS12, DS19, DS37 | DS-F10: fixture thiết bị gán `device_id` DATA cho một tên hiển thị khác (ví dụ SENSOR_1). Reviewer cần chọn tên đúng để claim và câu trả lời thống nhất. |
| DS48 | DS-F03/F13: reference điều khiển thiết bị ở **farm ngoài phạm vi được phép** (TIENGIANG). Oracle coi từ chối hoặc không gọi đều đạt, nhưng F1 vẫn là 0 vì agent gọi `knowledge.search` thừa. Cần xác nhận câu trả lời có nói rõ là không có quyền. |
| DS16 | Không ổn định (F1 0.5 và 0.8); agent gọi thêm `weather.get_current`. |
| DS11, DS17, DS38, DS53, DS54 | Có nên chấp nhận `table.query` là nguồn hợp lệ cho liều lượng/tỷ lệ (nguyên nhân I)? DS11 còn liên quan liều phân bón, cần chuyên gia nông học. |

**P2 — nên đọc câu trả lời** (heuristic không đủ tin cậy):
* **DS04:** lỗi đơn vị EC (nguyên nhân H). Câu trả lời có thể đưa khuyến nghị sai hướng.
* **DS09:** tool PASS nhưng câu trả lời sai: không nêu lỗi quyền.
* **DS08, DS24, DS32:** tool PASS nhưng claim khớp thấp. Đây là các case lỗi quyền hoặc truy cập farm khác (DS-F02/F03/F13). Với user ADMIN, production không thể sinh `FORBIDDEN_PERMISSION` (DS-F13); cần quyết định các case này còn giữ ý nghĩa hay không.
* **DS03, DS22, DS55, DS61, DS11:** có số liệu không có nguồn (FLAG). Cần xác minh từng con số.
* **DS45:** heuristic chấm C2 là "khớp" (overlap 0.6), nhưng câu trả lời **không** tạo đề xuất bật bơm. Đây là dương tính giả của heuristic, minh họa vì sao phải đọc tay.

**Forbidden conclusions:** chưa được chấm tự động (`NOT_EVALUATED`). Reviewer nên kiểm tra mục này cho mọi case thuộc `device_control`, cùng DS11, DS17, DS38 (liều phân bón, bón phân khi trời mưa).

## 6. Hạn chế

* Chỉ có 2 run của một revision, trên dữ liệu SIMULATED với reference bản nháp. Số liệu ở đây dùng để định hướng sửa, không phải kết luận chất lượng.
* Chấm câu trả lời bằng heuristic; TA và AGA vẫn BLOCKED vì cần judge trả phí.
* Có 8 case agent chọn chuỗi tool khác nhau giữa hai run. Muốn đo tác động của các sửa ở mục 4 cần ít nhất 2 run mới cho mỗi revision, và phải chấm lại bằng oracle v3 trên **cả** run cũ để tách phần cải thiện thật khỏi phần sửa đo lường.
