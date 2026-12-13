# FAO-56: Dựa vào đâu để biết hôm nay cần tưới hay không?

**Tài liệu giải thích cho người sử dụng Smart Farm AIoT — 11/12/2026.**

## 1. Câu trả lời ngắn gọn

Hệ thống ước tính lượng nước còn sử dụng được trong vùng rễ từ **thời tiết, đặc tính đất, cây trồng và lượng nước đã tưới**. Sau đó hệ thống so sánh mức thiếu hụt nước `Dr` với ngưỡng nước dễ tiêu `RAW`, xét thêm mưa dự báo và đối chiếu cảm biến nếu dữ liệu phù hợp.

Nếu mức thiếu hụt chạm hoặc vượt ngưỡng cần quản lý, có thể cần tưới. Nếu đất còn đủ nước hoặc có mưa dự báo đáp ứng điều kiện hoãn tưới, có thể chưa cần tưới. **Nếu thiếu dữ liệu quan trọng, hệ thống phải trả lời “chưa đủ căn cứ”, không được đổi thành “không cần tưới”.**

Đây là kết quả mô hình hỗ trợ quyết định. Một cảm biến độ ẩm đơn lẻ, thời tiết nắng nóng hay câu trả lời của AI không đủ để tự khẳng định nhu cầu tưới của toàn bộ vườn.

## 2. FAO-56 là gì?

FAO-56 là tài liệu *Crop evapotranspiration — Guidelines for computing crop water requirements*, do FAO xuất bản năm 1998. Tài liệu trình bày cách tính bốc thoát hơi nước, nhu cầu nước cây trồng và cân bằng nước đất để hỗ trợ quản lý tưới. [Tài liệu gốc FAO-56](https://www.fao.org/4/X0490E/x0490e00.htm).

Trong Smart Farm AIoT, các phép tính được thực hiện bằng dịch vụ khoa học sử dụng `pyfao56`. AI Agent hỗ trợ thu thập dữ liệu, gọi chức năng và giải thích kết quả; model ngôn ngữ không được coi là nguồn tự tính ra một lượng tưới đúng cho trang trại.

## 3. Hệ thống cần những dữ liệu nào?

| Nhóm dữ liệu | Ví dụ | Vai trò trong quyết định |
|---|---|---|
| Vị trí và phạm vi | GPS, cao độ, trang trại, khu tưới | Lấy khí tượng đúng vị trí và tránh dùng nhầm dữ liệu của khu khác |
| Khí tượng theo ngày | Nhiệt độ cao/thấp, độ ẩm, gió, bức xạ, mưa | Tính lượng nước mất do bốc hơi và thoát hơi |
| Cây trồng | Hệ số cây, giai đoạn phát triển, chiều sâu rễ | Ước tính nhu cầu và vùng đất mà cây khai thác nước |
| Đất | Độ ẩm tại sức chứa đồng ruộng, điểm héo, trạng thái ban đầu | Ước tính khả năng giữ nước và trữ lượng nước hữu dụng |
| Lịch sử lượng tưới | Lượng nước, thời điểm, khu nhận nước, hiệu suất | Biết nước đã được bổ sung vào vùng rễ bao nhiêu |
| Cấu hình hệ thống tưới | Diện tích phục vụ, lưu lượng, mapping bơm/van | Quy đổi thể tích, độ sâu tưới và thời gian vận hành |
| Cảm biến tại ruộng | Độ ẩm đất có thời gian đo và hiệu chuẩn phù hợp | Đối chiếu hiện trạng và phát hiện mâu thuẫn với mô hình |
| Mưa dự báo | Lượng mưa và xác suất trong kỳ dự báo | Hỗ trợ cân nhắc hoãn tưới; chưa phải mưa đã xảy ra |

Thời tiết từ nhà cung cấp là dữ liệu khí tượng/mô hình theo nguồn công bố; không tự biến thành quan trắc cảm biến tại vườn. Các đầu vào được ước tính hoặc dùng giả định phải giữ nhãn và cảnh báo riêng.

## 4. Những chỉ số chính có nghĩa gì?

| Ký hiệu | Ý nghĩa khi đọc kết quả |
|---|---|
| `ET0` (mm/ngày) | Bốc thoát hơi nước tham chiếu từ khí tượng |
| `ETc` (mm/ngày) | Bốc thoát hơi nước của cây theo hệ số cây và điều kiện tính |
| `TAW` (mm) | Tổng lượng nước hữu dụng trong vùng rễ |
| `RAW` (mm) | Phần nước dễ tiêu, dùng làm mốc quản lý thiếu hụt |
| `Dr` (mm) | Độ thiếu hụt nước vùng rễ; giá trị lớn hơn nghĩa là thiếu hụt nhiều hơn |
| `Ks` (0–1) | Hệ số giảm thoát hơi do stress nước trong mô hình; gần 1 là ít hạn chế hơn |

Không nhầm `Dr = 20 mm` với độ ẩm đất `20%`. `Dr` là độ sâu nước quy đổi của cả vùng rễ; phần trăm độ ẩm cảm biến chỉ có thể đối chiếu khi đã biết cơ sở đo, hiệu chuẩn và phạm vi đại diện.

## 5. Từ thời tiết đến lượng nước cây sử dụng

FAO Penman–Monteith dùng dữ liệu khí tượng để tính `ET0`. Nhiệt độ là một đầu vào, cùng bức xạ, gió và trạng thái hơi nước; không có quy tắc chung “nắng trên một nhiệt độ thì phải bật bơm”. [FAO-56, Chương 2](https://www.fao.org/4/X0490E/x0490e06.htm).

Triển khai hiện tại cung cấp hệ số cây đơn và hệ số cơ sở cho `pyfao56`. Khi giải thích kết quả cần phân biệt:

```text
Cách biểu diễn hệ số đơn:       ETc = Kc × ET0
Cách biểu diễn hệ số kép:       ETc = (Kcb + Ke) × ET0
Khi xét stress nước, dạng kép:  ETc,adj = (Ks × Kcb + Ke) × ET0
```

`Kcb` gắn với thành phần thoát hơi của cây; `Ke` gắn với bốc hơi từ đất. Vì vậy, không nên mô tả toàn bộ phép tính đang chạy bằng một hệ số `Kc` cố định cho mọi ngày. [FAO-56, Chương 7](https://www.fao.org/4/X0490E/x0490e0c.htm), [Chương 8](https://www.fao.org/4/X0490E/x0490e0e.htm).

Khi đọc output của hệ thống, ưu tiên giá trị, hệ số, giai đoạn và các giả định thực sự được trả về cho lượt phân tích đó.

## 6. Từ đặc tính đất đến ngưỡng cần quan tâm

Trong triển khai, `TAW` và `RAW` được tính theo các đại lượng đất/rễ và hệ số thiếu hụt:

```text
TAW = 1000 × (θFC − θWP) × Zr
RAW = p × TAW
```

Trong đó `θFC`, `θWP` dùng đơn vị thể tích `m³/m³`, `Zr` dùng mét và `p` là hệ số không có đơn vị. Kết quả `TAW`, `RAW` dùng mm. Đây là các quan hệ trong FAO-56, Chương 8; ngưỡng phụ thuộc đất, rễ và điều kiện áp dụng, không phải một phần trăm chung cho mọi vườn. [Nguồn FAO](https://www.fao.org/4/X0490E/x0490e0e.htm).

Các tham số mặc định hiện có trong mã gồm đất tham khảo `θFC = 0,30`, `θWP = 0,15`, chiều sâu rễ tối đa tham khảo `0,30 m` và `pbase = 0,50`. **Đây là cấu hình tham khảo của hệ thống, không phải số đo đất tại trang trại.** Chiều sâu rễ thay đổi theo giai đoạn; hệ số `p` sử dụng trong tính toán cũng có thể được điều chỉnh. Vì thế không lấy các giá trị mặc định này để tự áp một ngưỡng duy nhất cho mọi ngày.

## 7. Vì sao phải biết hôm qua và những ngày trước đã tưới bao nhiêu?

Hệ thống cập nhật cân bằng nước theo ngày: nước bị cây/đất sử dụng làm tăng thiếu hụt; mưa và tưới hiệu dụng có thể làm giảm thiếu hụt. Các thành phần như dòng chảy mặt, thấm sâu hoặc mao dẫn phụ thuộc mô hình và các giả định. Khi xem kết quả cần đọc cả chuỗi tính và điều kiện khởi tạo, không chỉ giá trị của ngày cuối.

**Bơm ON không đồng nghĩa với một thể tích nước đã biết.** Bơm có thể hoạt động trong khi lưu lượng thay đổi hoặc một van chưa mở đúng khu. Để tính lượng tưới, triển khai cần mapping khu tưới, dữ liệu/hiệu chuẩn lưu lượng hoặc nguồn đo phù hợp, diện tích nhận nước và hiệu suất áp dụng.

Ví dụ quan hệ quy đổi dùng trong hệ thống:

```text
Độ sâu nước cấp (mm) = thể tích (lít) / diện tích khu nhận nước (m²)
Nước hiệu dụng = nước cấp × hiệu suất áp dụng
```

Adapter đưa độ sâu nước cấp và hiệu suất riêng vào `pyfao56`, tránh trừ tổn thất hai lần.

Lịch sử bật/tắt bơm trong giao diện là trạng thái quan sát từ telemetry. Nó không tự chứng minh lưu lượng, thể tích hoặc việc toàn bộ trang trại đã nhận nước.

Nếu có khoảng mất dữ liệu, chưa biết van/khu nhận nước, thiếu hiệu chuẩn hoặc hiệu suất, sổ lượng tưới có thể mang trạng thái chưa đầy đủ. **Không có bản ghi không được tự coi là đã tưới 0 mm.** Dịch vụ quyết định hiện chặn kết luận chắc chắn và trả `INSUFFICIENT_DATA` nếu lịch sử lượng tưới chưa đầy đủ; kết quả cân bằng còn hiển thị khi đó chỉ là kịch bản dựa trên phần đã xác định.

## 8. Hệ thống hiện quyết định cần tưới như thế nào?

Bảng sau mô tả nhánh xử lý hiện có trong mã, với điều kiện dữ liệu đầu vào đủ để đưa ra khuyến nghị:

| Điều kiện chính | Cách đọc kết quả |
|---|---|
| `Dr ≤ 0` | Mô hình không còn thiếu hụt so với mức tham chiếu; chưa cần bổ sung tưới. Kiểm tra thoát nước nếu có nguy cơ thừa nước |
| `0 < Dr < RAW` | Theo mô hình, mức thiếu hụt chưa đến ngưỡng quản lý tưới |
| `Dr ≥ RAW` | Đến ngưỡng cần cân nhắc tưới; hệ thống xét thêm mưa dự báo |
| `Dr > RAW` và `Ks < 0,95` | Nhánh mô hình ghi nhận khả năng stress nước; mức khẩn cấp còn phụ thuộc `Ks` |
| Thiếu lịch sử lượng tưới | Chưa đủ căn cứ kết luận cần hoặc không cần tưới |
| Mô hình không tính được | Kiểm tra dữ liệu thời tiết, tham số đất/cây và lỗi được thông báo |

`Dr ≤ 0` không tự chứng minh đất ngoài ruộng đã bão hòa hoặc đang ngập. Tương tự, stress theo mô hình không phải kết quả quan sát trực tiếp tình trạng cây.

### Vai trò của mưa dự báo

Trong dịch vụ quyết định hiện tại, điều kiện hoãn tưới xét mặc định xác suất mưa từ `60%` và tổng mưa dự báo từ `8 mm`. Ở nhánh stress, điều kiện hoãn còn xét lượng mưa có bù được mức thiếu hụt hay không. Đây là **chính sách của phần mềm**, không phải ngưỡng FAO bắt buộc cho mọi nơi.

Mưa dự báo chưa phải lượng mưa đã bổ sung vào vùng rễ. Sau đợt mưa vẫn phải kiểm tra lượng mưa thực tế và cập nhật đánh giá.

### Vai trò của cảm biến

Cảm biến có thể giúp phát hiện mâu thuẫn với mô hình nếu số đo đủ độ mới, có cơ sở hiệu chuẩn VWC và đúng phạm vi. Với nhãn `UNIT_UNVERIFIED`, hệ thống không so sánh trực tiếp phần trăm độ ẩm thô với trữ lượng vùng rễ. Phân tích theo khu tưới cũng không tự lấy một số đo toàn trang trại làm đại diện cho khu đó.

Cảm biến được dùng để đối chiếu không có nghĩa là mọi số đo đã được đồng hóa trực tiếp để thay thế `Dr` của mô hình. Khi có cảnh báo mâu thuẫn, kiểm tra tại vườn trước khi can thiệp.

## 9. Phân biệt “hôm nay” với một số đo ngay lúc này

Ngày phân tích và lượng tưới được gắn với thời gian/phạm vi đã xác định. Trong luồng phân tích hiện tại:

- Ngày hiện tại có thể sử dụng thời tiết mô hình tổng hợp cho cả ngày.
- Lượng tưới được lấy đến thời điểm phân tích.
- `Dr` được mô tả là kết quả cuối ngày mô hình, không phải phép đo VWC tức thời.

Vì vậy, câu hỏi “hôm nay có cần tưới?” được trả lời bằng một kịch bản cân bằng nước và các điều kiện đi kèm. Muốn vận hành ngay, còn phải đối chiếu số đo mới, tình trạng khu tưới và liên động an toàn.

## 10. Nếu cần tưới, tính bao nhiêu nước và chạy bao lâu?

Với nhánh khuyến nghị tưới, dịch vụ hiện tính lượng bù thiếu hụt về mức tham chiếu:

```text
Độ sâu tưới thuần Inet (mm) = max(0, Dr)
Độ sâu nước cần cấp Igross (mm) = Inet / η
Thể tích V (m³) = Igross × diện tích tưới A (m²) / 1000
Thời gian t (giờ) = V / lưu lượng Q (m³/giờ)
```

`η` là hiệu suất áp dụng từ 0 đến 1. Đây là công thức quy đổi của dịch vụ đang triển khai; kế hoạch tưới thực tế còn phải xét thiết bị, điều kiện đất và giới hạn vận hành.

Nếu thiếu diện tích đúng khu, chỉ có thể diễn giải độ sâu mm, chưa đủ căn cứ tính m³. Nếu thiếu lưu lượng đáng tin cậy, không thể suy ra thời gian chạy bơm. Không thay bằng tổng diện tích trang trại hoặc một lưu lượng mặc định không có nguồn.

### Ví dụ minh họa, không phải số liệu trang trại đang chọn

Giả sử tại một thời điểm mô phỏng:

| Đại lượng | Giá trị giả định |
|---|---:|
| `θFC`, `θWP` | 0,30 và 0,15 m³/m³ |
| `Zr` | 0,30 m |
| `p` dùng cho ví dụ | 0,50 |
| `Dr` | 24 mm |
| Hiệu suất `η` | 0,80 |
| Diện tích khu tưới | 100 m² |
| Lưu lượng hệ thống | 6 m³/giờ |

Khi đó:

```text
TAW = 1000 × (0,30 − 0,15) × 0,30 = 45 mm
RAW = 0,50 × 45 = 22,5 mm
Dr = 24 mm > RAW = 22,5 mm
Inet = 24 mm
Igross = 24 / 0,80 = 30 mm
V = 30 × 100 / 1000 = 3 m³
t = 3 / 6 = 0,5 giờ = 30 phút
```

Ví dụ thuộc nhóm cần xem xét tưới và có thể ghi nhận dấu hiệu stress tùy `Ks`; kết luận cuối còn xét chất lượng dữ liệu và mưa. Con số 30 phút chỉ minh họa phép tính, không phải lệnh bật bơm hoặc xác nhận thời lượng an toàn cho thiết bị thực.

## 11. Khuyến nghị FAO-56 và khóa an toàn bơm khác nhau

| Câu hỏi | Thành phần trả lời |
|---|---|
| Đất/cây theo mô hình có thiếu nước không? | Cân bằng nước và dịch vụ khuyến nghị tưới |
| Có đủ quyền và điều kiện an toàn để gửi lệnh không? | Phân quyền, approval, mapping và liên động thiết bị |
| Bơm đã thực sự ON/OFF chưa? | Trạng thái quan sát từ thiết bị/telemetry |

Ngưỡng liên động mặc định hiện có như độ ẩm đất `38%` hoặc mưa dự báo `15 mm` là cấu hình bảo vệ đường điều khiển, cần đọc theo đơn vị và điều kiện kiểm tra của hệ thống. **Chúng không phải `RAW`, không phải ngưỡng bão hòa phổ quát của mọi đất và không thay thế FAO-56.**

Một khuyến nghị “cần tưới” vẫn có thể bị chặn khi gửi lệnh vì thiếu số đo mới, mưa, sai mapping, thiết bị không hỗ trợ thời lượng hoặc chưa được xác nhận. Countdown hết không chứng minh bơm đã tự dừng.

## 12. Khi nào chưa nên tin một kết luận chắc chắn?

- Chưa có GPS đúng để lấy thời tiết theo vị trí.
- Dữ liệu khí tượng thiếu hoặc có giả định quan trọng chưa được đối chiếu.
- Tham số đất, cây hoặc trạng thái nước ban đầu chưa được hiệu chuẩn tại vườn.
- Lịch sử tưới bị gián đoạn, chưa xác định được thể tích/khu nhận nước.
- Số đo cảm biến đã cũ, sai đơn vị, chưa hiệu chuẩn hoặc không đại diện cho vùng rễ.
- Kết quả mô hình và quan sát thực địa mâu thuẫn.
- Hệ thống báo lỗi, timeout hoặc chưa tổng hợp được câu trả lời có căn cứ.

Triển khai hiện dùng tham số dứa MD2 tham khảo tài liệu và có thể dùng tham số đất giả định. Nhãn chưa hiệu chuẩn phải được giữ khi giải thích; điểm chất lượng dữ liệu cũng không phải xác suất khuyến nghị đúng ngoài thực địa.

## 13. Người dùng nên yêu cầu xem những gì?

Có thể hỏi:

> Phân tích nhu cầu tưới trang trại hôm nay. Hãy cho biết Dr, RAW, Ks, mưa dự báo, lịch sử lượng tưới đã dùng và các dữ liệu còn thiếu. Phân biệt số đo, ước tính và giả định; chưa điều khiển bơm.

Trước khi quyết định, cần trả lời được:

1. Phân tích cho đúng trang trại/khu và ngày nào?
2. `Dr` và `RAW` là bao nhiêu, có vượt ngưỡng không?
3. Lịch sử nước tưới đã đầy đủ chưa?
4. Có dự báo mưa làm thay đổi quyết định không?
5. Tham số nào chưa hiệu chuẩn hoặc chỉ là giả định?
6. Cảm biến mới nhất có ủng hộ kết quả không?
7. Lượng nước/thời gian dự kiến dựa trên diện tích, hiệu suất và lưu lượng nào?

Nếu chưa trả lời được những câu này, kết luận đúng có thể là **“chưa đủ căn cứ; cần bổ sung dữ liệu và kiểm tra thực địa”**.

## 14. Nguồn đối chiếu

### Tài liệu khoa học gốc

- Allen, R. G., Pereira, L. S., Raes, D. và Smith, M. (1998). [FAO Irrigation and Drainage Paper 56](https://www.fao.org/4/X0490E/x0490e00.htm).
- [Chương 2 — FAO Penman–Monteith](https://www.fao.org/4/X0490E/x0490e06.htm).
- [Chương 7 — Hệ số cây kép](https://www.fao.org/4/X0490E/x0490e0c.htm).
- [Chương 8 — Stress nước và cân bằng nước vùng rễ](https://www.fao.org/4/X0490E/x0490e0e.htm).

### Cách hệ thống hiện thực hóa

- [Dịch vụ tính FAO-56](../backend/app/services/irrigation/fao56_service.py): đầu vào, giả định, tính toán và provenance.
- [Tham số cây/đất](../backend/app/services/irrigation/crop_parameters.py): hệ số và trạng thái hiệu chuẩn.
- [Dịch vụ quyết định tưới](../backend/app/services/irrigation/decision_service.py): ngưỡng, mưa dự báo và lượng tưới khuyến nghị.
- [Luồng phân tích tưới](../backend/app/mcp/tools/irrigation_tool.py): vị trí, thời tiết, lịch sử và phạm vi khu tưới.
- [Lịch sử lượng tưới](../backend/app/services/irrigation/delivery_history.py): mapping, phần đã biết và khoảng thiếu.
- [Liên động an toàn thiết bị](../backend/app/guardrails/iot_safety_interlock.py): kiểm tra trước khi cho phép điều khiển.

Tài liệu này giải thích phương pháp và hành vi phần mềm; không phải kết luận rằng một trang trại cụ thể đang cần tưới tại thời điểm đọc.
