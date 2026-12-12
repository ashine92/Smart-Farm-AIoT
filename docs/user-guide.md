# Hướng dẫn sử dụng Smart Farm AIoT

**Đối tượng:** người vận hành, chủ trang trại, quản lý trang trại và chuyên gia được cấp tài khoản.  
**Ngày biên soạn:** 11/12/2026. Nội dung đối chiếu chức năng hiện có trong mã nguồn; tên hoặc vị trí nút có thể thay đổi theo phiên bản giao diện.

Smart Farm AIoT giúp theo dõi số đo môi trường, xem tình trạng thiết bị, quản lý hồ sơ canh tác và sử dụng trợ lý AI để tra cứu, phân tích nhu cầu tưới. Khuyến nghị của hệ thống cần được đối chiếu với nguồn dữ liệu và thực tế tại vườn trước khi thao tác.

## 1. Bắt đầu sử dụng

1. Mở địa chỉ Web do đơn vị quản trị cung cấp.
2. Đăng nhập bằng tài khoản được cấp. Không chia sẻ mật khẩu hoặc mã xác nhận thao tác.
3. Kiểm tra tên tài khoản và vai trò đang sử dụng.
4. Chọn đúng trang trại trước khi xem dữ liệu hoặc gửi yêu cầu cho trợ lý AI.
5. Nếu cần xem một trạm hoặc bơm cụ thể, chọn đúng thiết bị/kênh khi hệ thống yêu cầu.

Chỉ bật tùy chọn ghi nhớ đăng nhập trên máy cá nhân. Đăng xuất sau khi dùng máy chung. Khi phiên hết hạn, đăng nhập lại thay vì liên tục gửi lại yêu cầu đang chờ.

**Luôn kiểm tra ba thông tin:** trang trại nào, thiết bị nào và dữ liệu ở thời điểm nào. Dữ liệu của một trạm không mặc nhiên đại diện cho toàn bộ trang trại.

## 2. Tài khoản và quyền sử dụng

Các mục và thao tác nhìn thấy phụ thuộc vai trò, quyền được cấp và phạm vi trang trại.

| Nhóm tài khoản | Công việc thường gặp |
|---|---|
| Người dùng/chủ trang trại (`FARMER`) | Theo dõi trang trại được cấp quyền, sử dụng trợ lý, quản lý hồ sơ và thao tác thiết bị khi được phép |
| Quản lý trang trại (`FARM_MANAGER`) | Theo dõi, quản lý công việc trong các trang trại được phân công |
| Chuyên gia nông học (`AGRICULTURAL_EXPERT`) | Tra cứu, kiểm tra và duyệt tri thức theo quyền chuyên môn |
| Quản trị viên (`ADMIN`) | Quản lý tài khoản, tài nguyên, cấu hình và quyền hệ thống |

Bảng trên mô tả mục đích sử dụng, không thay thế việc kiểm tra quyền của máy chủ. Nếu không thấy trang trại, nút điều khiển hoặc mục quản lý cần dùng, liên hệ quản trị viên để kiểm tra phân quyền; không đổi sang thiết bị hoặc trang trại khác để vượt lỗi.

## 3. Các khu vực chính trên Web

| Khu vực | Cách sử dụng |
|---|---|
| **Trợ lý AI** | Hỏi thông tin, tra cứu kỹ thuật, yêu cầu phân tích tưới, xem lịch sử hoặc khởi tạo thao tác được phép |
| **Dashboard/Bảng điều khiển** | Theo dõi số đo, trạng thái thiết bị và các màn hình giám sát/phân tích khả dụng |
| **Hồ sơ canh tác** | Xem, cập nhật hồ sơ VietGAP và sử dụng tab báo cáo theo quyền |
| **Thông báo** | Xem thông báo của tài khoản; phân biệt với dữ liệu cảnh báo kỹ thuật của trang trại |
| **Quản lý tài nguyên** | Quản lý các tài nguyên được phép, chẳng hạn trang trại, thiết bị hoặc nhân sự |
| **Kho tri thức/Duyệt Tri thức** | Dành cho tài khoản có quyền quản lý hoặc thẩm định tài liệu |
| **Quản lý MCP** | Xem các kết nối và công cụ được phép; cấu hình kết nối cần do người có quyền thực hiện |
| **Tài liệu** | Đọc tài liệu và các màn hình hỗ trợ có sẵn |

Một số đường dẫn cũ được đưa về các tab trong màn hình mới. Hãy ưu tiên menu hiện trên giao diện.

## 4. Theo dõi cảm biến và tình trạng trang trại

1. Mở Dashboard và kiểm tra trang trại đang chọn.
2. Chọn trạm hoặc thiết bị cần theo dõi nếu màn hình có bộ lọc.
3. Xem giá trị cùng **tên chỉ số, đơn vị, thời điểm đo và nguồn dữ liệu**.
4. Khi xem biểu đồ, kiểm tra khoảng thời gian trước khi so sánh xu hướng.

Các chỉ số có thể gồm nhiệt độ không khí, độ ẩm không khí, nhiệt độ đất, độ ẩm đất, pH, EC và các chỉ số khác tùy thiết bị. Không phải trạm nào cũng có đủ mọi cảm biến.

### Cách đọc dữ liệu đúng

- **Nhiệt độ không khí khác nhiệt độ đất.** Không thay thế hai giá trị cho nhau.
- **Độ ẩm không khí khác độ ẩm đất.** Cùng biểu diễn phần trăm nhưng ý nghĩa khác nhau.
- Kiểm tra đơn vị EC trước khi so sánh, nhất là `µS/cm` và `mS/cm`.
- Số đo quá 10 phút cần được xem là dữ liệu đã cũ đối với việc đánh giá hiện trạng; đọc cảnh báo độ mới nếu có.
- Dữ liệu dự báo thời tiết không phải số đo cảm biến tại ruộng.
- Một giá trị lịch sử được dùng dự phòng không chứng minh rằng thiết bị đang online.
- Dữ liệu từ nhiều trạm hoặc nhiều thời điểm phải được đọc riêng; không xem chúng như một lần đo đồng thời.

Nếu không có dữ liệu, kiểm tra nguồn và thời gian trước khi kết luận cảm biến hỏng. Dịch vụ kết nối bị lỗi cũng có thể làm dữ liệu chưa tải được.

## 5. Sử dụng Trợ lý AI

### 5.1. Đặt câu hỏi rõ mục tiêu

Nên nêu thông tin cần xem, phạm vi trang trại/thiết bị và khoảng thời gian. Có thể sử dụng các câu sau:

| Mục tiêu | Câu hỏi mẫu |
|---|---|
| Xem hồ sơ trang trại | “Cho tôi thông tin trang trại đang chọn, gồm diện tích, địa chỉ và tọa độ GPS.” |
| Xem số đo | “Cho tôi nhiệt độ, độ ẩm không khí, độ ẩm đất, pH và EC mới nhất tại trang trại đang chọn.” |
| Tìm thiết bị mất kết nối | “Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.” |
| Xem lịch sử bơm | “Cho tôi lịch sử bật tắt của bơm trong 7 ngày qua.” |
| Xem cảnh báo | “Trang trại hiện có những cảnh báo nghiêm trọng nào?” |
| Phân tích tưới | “Phân tích nhu cầu tưới trang trại hôm nay.” |
| Tra cứu kỹ thuật | “Tra cứu cách phòng cháy nắng trên quả dứa và dẫn nguồn tài liệu.” |

Đây là ví dụ để diễn đạt nhu cầu, không phải cam kết mọi nguồn đều đang có dữ liệu. Khi thiếu phạm vi hoặc có nhiều đối tượng trùng tên, trợ lý có thể yêu cầu chọn lại.

### 5.2. Đọc câu trả lời và nguồn

Sau khi nhận phản hồi:

1. Kiểm tra nội dung có thực sự trả lời câu hỏi hay chỉ thông báo chưa đủ thông tin.
2. Mở phần **Nguồn dữ liệu & Tài liệu tham chiếu** nếu có.
3. Kiểm tra tên tài liệu, nguồn đo, thời điểm và giới hạn áp dụng.
4. Với câu hỏi nhiều ý, xem phần nào đã trả lời và phần nào còn thiếu.
5. Có thể mở **Ngữ cảnh và Nhật ký thực thi** để xem diễn biến và nguyên nhân dừng.

Một bước xử lý “Hoàn tất” chỉ thể hiện bước đó đã kết thúc. Không tự suy ra rằng mọi dữ liệu đều đủ hoặc một thao tác thiết bị đã thành công. Nếu model lỗi, nguồn không đủ hoặc câu trả lời chưa qua kiểm tra, cần dựa vào thông báo giới hạn của lượt đó.

Khi model chỉ lặp lại câu hỏi hoặc đưa số liệu chưa có nguồn, không dùng nội dung đó làm căn cứ canh tác. Gửi phản hồi kèm câu hỏi, thời điểm và ảnh/trace để người quản trị kiểm tra.

### 5.3. Dừng và tiếp tục yêu cầu

- Dùng chức năng dừng nếu không muốn tiếp tục xử lý.
- Khi xuất hiện thẻ chọn trang trại, thiết bị hoặc kênh, kiểm tra đối tượng rồi xác nhận lựa chọn.
- **Chọn đối tượng để đọc dữ liệu** khác với **phê duyệt một thay đổi**.
- Sau khi chuyển trang trại hoặc sửa nội dung thao tác, phải kiểm tra bản xác nhận mới.
- Không bấm xác nhận nhiều lần hoặc gửi lại lệnh khi chưa biết kết quả lần trước.

## 6. Phân tích “Hôm nay có cần tưới không?”

1. Chọn đúng trang trại/khu tưới.
2. Hỏi trợ lý: “Phân tích nhu cầu tưới trang trại hôm nay.”
3. Nếu cần chọn phạm vi, hoàn tất lựa chọn trước khi đọc kết quả.
4. Xem lý do khuyến nghị, mức thiếu hụt vùng rễ `Dr`, ngưỡng `RAW`, hệ số stress `Ks`, dự báo mưa và cảnh báo chất lượng dữ liệu.
5. Kiểm tra lịch sử lượng tưới: dữ liệu đã đo, phần ước tính và các khoảng chưa xác định.
6. Đối chiếu thực địa, đặc biệt khi cảm biến và mô hình mâu thuẫn hoặc tham số chưa hiệu chuẩn.

**Khuyến nghị tưới không tự bật bơm.** Nếu muốn vận hành, người có quyền phải tạo yêu cầu điều khiển và đi qua xác nhận, kiểm tra an toàn riêng.

Nếu kết quả là **chưa đủ dữ liệu**, không hiểu thành “không cần tưới”. Có thể cần bổ sung tọa độ, cấu hình đất/cây, mapping khu tưới, lưu lượng, hiệu suất hoặc lịch sử tưới. Xem giải thích chi tiết trong [FAO-56: dựa vào đâu để biết hôm nay cần tưới?](fao56-irrigation-explained.md).

## 7. Điều khiển bơm an toàn

Chỉ thực hiện khi bạn có quyền điều khiển và đã kiểm tra điều kiện tại vườn. Khi học sử dụng hoặc kiểm thử, dùng thiết bị simulator được quản trị viên chỉ định.

### Quy trình

1. Xác định đúng trang trại.
2. Chọn bơm và kênh điều khiển nếu được yêu cầu.
3. Chọn **Bật/Tắt** và kiểm tra thời lượng. Luồng chat hiện đặt mặc định 5 giây cho yêu cầu bật không nêu thời lượng.
4. Đọc bản xem trước: trang trại, thiết bị, kênh, hành động và thời lượng.
5. Xác nhận khi thông tin chính xác, hoặc từ chối/hủy nếu không muốn tiếp tục.
6. Sau khi gửi lệnh, kiểm tra trạng thái quan sát từ thiết bị/telemetry.

Đổi hành động hoặc thời lượng phải tạo bản xác nhận mới; bản đã duyệt không được dùng cho tham số khác. Bản xác nhận hết hạn cần được tạo lại.

### Phân biệt các trạng thái

| Trạng thái | Ý nghĩa |
|---|---|
| Chờ xác nhận | Chưa được phép thực hiện thao tác |
| Đã gửi yêu cầu | Đã bắt đầu yêu cầu điều khiển; chưa đủ để kết luận bơm hoạt động |
| RPC được tiếp nhận | Kênh vận chuyển đã nhận lệnh; cần đối chiếu trạng thái thiết bị |
| Quan sát ON/OFF | Có dữ liệu trạng thái được trả về để xác minh tại thời điểm nêu trong kết quả |
| Countdown về 0 | Hết thời lượng hiển thị; không tự chứng minh bơm đã OFF |

Thiết bị phải thực sự hỗ trợ điều khiển theo thời lượng. Nếu mapping/firmware chưa hỗ trợ tự dừng, backend có thể chặn yêu cầu bật có thời lượng. Không tự coi countdown trên trình duyệt là cơ chế dừng bơm.

Với lệnh bật chủ động do người dùng xác nhận, thiếu số đo đất hoặc thời tiết được hiển thị thành cảnh báo để người vận hành kiểm tra thực địa. Luồng tự động vẫn chặn khi thiếu dữ liệu. Số đo không hợp lệ, độ ẩm đất/mưa vượt ngưỡng, sai mapping và thiếu quyền vẫn có thể chặn bật. Không đổi thiết bị để vượt khóa.

Nếu nhập thời lượng 1–3600 giây, bản xác nhận gồm cả hai lệnh: Bật rồi Tắt, hoặc Tắt rồi Bật lại. Backend lưu lịch, đếm từ lúc transport tiếp nhận lệnh đầu và gửi lệnh đảo khi đến hạn; đóng trang không hủy lịch. Lần bật lại vẫn qua kiểm tra quyền và an toàn. Lệnh mới trên cùng kênh thay lịch cũ. Không nhập thời lượng thì chỉ gửi một lệnh. Countdown và kết quả nhận lệnh không bảo đảm bơm đã đổi trạng thái: đối chiếu telemetry `pump` (0 tắt, 1 bật) và kiểm tra lịch trên Dashboard. Backend hoặc kết nối bị gián đoạn có thể làm chậm hoặc thất bại lệnh đảo. Tính năng này cần backend đã được cập nhật và worker đang chạy.

## 8. Hồ sơ canh tác, VietGAP và báo cáo

### Hồ sơ canh tác

1. Mở **Hồ sơ canh tác**, chọn đúng trang trại và tab phù hợp.
2. Nhập thông tin hoạt động theo biểu mẫu đang hiển thị: thời điểm, khu vực, người thực hiện và các trường bắt buộc.
3. Kiểm tra số lượng, đơn vị và nội dung trước khi lưu hoặc xác nhận.
4. Phân biệt **bản nháp**, **bản ghi đã xác nhận** và thông tin còn thiếu.

AI có thể hỗ trợ soạn nháp; bản nháp không chứng minh một hoạt động đã diễn ra. Hồ sơ đầy đủ về trường dữ liệu cũng không tự động chứng nhận trang trại đạt VietGAP.

### Xuất báo cáo

1. Mở tab **Báo cáo** trong Hồ sơ canh tác.
2. Chọn trang trại, mẫu báo cáo, kỳ dữ liệu và định dạng được hỗ trợ trên màn hình.
3. Xuất và mở tệp để kiểm tra nội dung, kỳ báo cáo và nguồn dữ liệu.

Có thể yêu cầu trợ lý xuất PDF nếu công cụ/quyền hiện tại hỗ trợ. “Một tháng lịch gần nhất” được hiểu là **tháng đã hoàn tất trước tháng hiện tại**, không phải 30 ngày gần nhất. Ví dụ, ngày 11/12/2026 thì kỳ là 01–30/11/2026 theo giờ Việt Nam.

Chat hiện có thể tạo PDF theo mẫu môi trường đang được triển khai. Nếu cần mẫu nghiệp vụ cụ thể khác, hãy chọn mẫu trên màn hình báo cáo. Tệp có link tải thật vẫn phải qua kiểm tra quyền; không chia sẻ báo cáo nội bộ cho người không được phép.

## 9. Thông báo, cảnh báo và tri thức

- Đọc thông báo của tài khoản trong **Thông báo**; kiểm tra thời điểm và trạng thái đã đọc.
- Khi hỏi cảnh báo trang trại, kiểm tra mức độ nghiêm trọng và trạng thái còn hiệu lực/đã đóng. Kết quả rỗng trong một bộ lọc không có nghĩa là chưa từng có cảnh báo.
- Hỏi xem cảnh báo không đồng nghĩa với yêu cầu tạo hoặc gửi cảnh báo mới.
- Với tài khoản có quyền kho tri thức, kiểm tra tên, phiên bản và phạm vi tài liệu khi quản lý hoặc sử dụng nguồn.
- Chỉ tài khoản được cấp quyền mới thực hiện duyệt tài liệu. Không xem tài liệu tải lên nhưng chưa được duyệt là hướng dẫn đã được xác nhận chuyên môn.

## 10. Khi gặp vấn đề

| Hiện tượng | Cách xử lý |
|---|---|
| Không thấy trang trại/thiết bị | Kiểm tra tài khoản, bộ lọc và phân quyền; liên hệ quản trị viên |
| Số đo cũ hoặc trạm OFFLINE | Xem thời điểm cuối, kiểm tra kết nối/nguồn điện; phân biệt dữ liệu lịch sử với dữ liệu hiện tại |
| Trợ lý báo chưa đủ căn cứ | Đọc phần thiếu và nguồn; bổ sung phạm vi hoặc tài liệu, không tự suy diễn số liệu |
| Tổng hợp lỗi/hết thời gian | Giữ lại nội dung đã xác minh; có thể gửi lại yêu cầu đọc hẹp hơn khi dịch vụ ổn định |
| Lệnh bơm bị chặn | Đọc lý do; kiểm tra dữ liệu an toàn, mapping và quyền trước khi tạo yêu cầu mới |
| Mất kết nối sau khi xác nhận bơm | Kiểm tra trạng thái/lịch sử trước; không gửi lại lệnh ngay vì lần trước có thể đã được tiếp nhận |
| Không tải được báo cáo | Kiểm tra phiên đăng nhập, quyền trang trại và sự tồn tại của tệp |

Khi báo lỗi, gửi câu hỏi/thao tác, thời điểm, trang trại/thiết bị liên quan, thông báo lỗi và ảnh/trace nếu có. Không gửi mật khẩu, token truy cập hoặc mã xác nhận.

## 11. Gợi ý quy trình làm việc mỗi ngày

1. Chọn trang trại và xem số đo mới nhất.
2. Kiểm tra thiết bị mất kết nối và cảnh báo còn hiệu lực.
3. Phân tích nhu cầu tưới, xem chất lượng dữ liệu và dự báo mưa.
4. Kiểm tra thực địa trước khi quyết định vận hành.
5. Nếu điều khiển, kiểm tra bản xem trước, xác nhận đúng một lần và đối chiếu telemetry.
6. Ghi nhận hoạt động thực tế vào hồ sơ canh tác.
7. Cuối kỳ, xuất báo cáo và kiểm tra nội dung trước khi chia sẻ.
