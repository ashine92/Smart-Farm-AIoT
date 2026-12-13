# Bộ 35 câu hỏi RAGAS cho KB nội bộ

Đáp án được biên soạn từ nguồn hiện có, chưa được chuyên gia nông học duyệt. Không lấy kết quả retrieval làm đáp án chuẩn. Nguồn, dòng và trích đoạn chính xác nằm trong `backend/data/rag_benchmark/kb35.json`. Các câu về tiêu chuẩn chỉ kiểm tra nội dung bản lưu trong KB, không xác nhận hiệu lực pháp lý hiện hành.

## Điều kiện canh tác

### KB01 — easy

Theo phần Yêu cầu sinh thái của tài liệu kỹ thuật dứa MD2 năm 2019, nhiệt độ bình quân năm và giới hạn nhiệt độ bình quân tháng phù hợp là bao nhiêu?

**Đáp án tham chiếu:** Nhiệt độ bình quân năm 20–27 °C; bình quân tháng thấp nhất không dưới 15 °C và cao nhất không quá 32 °C.

**Nguồn:** DOC-001 dòng 42–46

### KB02 — medium

Theo phần Yêu cầu sinh thái của tài liệu MD2 năm 2019, pH đất thích hợp nhất là bao nhiêu và vì sao phải chọn đất tơi xốp, thoát nước tốt?

**Đáp án tham chiếu:** Phần Yêu cầu sinh thái nêu pH thích hợp nhất 5,6–6,0. Bộ rễ MD2 phát triển yếu, chủ yếu ở tầng mặt nên cần đất tơi xốp, thoáng khí, kết cấu hạt và thoát nước tốt; đất trũng không thoát nước hoặc nhiều vôi không thích hợp.

**Nguồn:** DOC-001 dòng 58–64

### KB03 — easy

Tài liệu kỹ thuật MD2 năm 2019 nêu độ ẩm không khí và lượng mưa trung bình năm thích hợp như thế nào?

**Đáp án tham chiếu:** Độ ẩm không khí trung bình năm 75–80%; lượng mưa trung bình năm thích hợp nhất 1.200–1.500 mm.

**Nguồn:** DOC-001 dòng 52–56

### KB04 — medium

Theo tài liệu MD2 năm 2019, thiếu ánh sáng ảnh hưởng thế nào đến năng suất, độ ngọt và màu vỏ quả?

**Đáp án tham chiếu:** Thiếu ánh sáng làm năng suất thấp, quả ít ngọt hoặc có vị chua, hàm lượng đường thấp và vỏ quả màu tối/xám tối. Đủ ánh sáng giúp năng suất và hàm lượng đường cao, vỏ bóng đẹp.

**Nguồn:** DOC-001 dòng 48–50; DOC-001 dòng 74–76

### KB05 — hard

Quy trình trồng dứa Lâm Đồng năm 2025 hướng dẫn bố trí luống ở đất thấp và đất dốc 4–15% thế nào? Đất dốc trên 15% có phù hợp cơ giới hóa không?

**Đáp án tham chiếu:** Ở đất thấp, bằng phẳng, thủy cấp cao cần chia lô, xẻ mương lên luống để mặt luống cao hơn mực nước dưới mương tối thiểu 40 cm. Đất dốc 4–15% nên làm bậc thang theo đường đồng mức vuông góc hướng dốc, có đường và kênh mương chống xói mòn. Đất dốc trên 15% không phù hợp trồng dứa có cơ giới hóa.

**Nguồn:** DOC-004 dòng 93–101

### KB06 — medium

Trong tài liệu giải thích FAO-56 của Smart Farm, Dr = 20 mm có nghĩa là độ ẩm cảm biến 20% không? Giải thích đơn vị và phạm vi của hai đại lượng.

**Đáp án tham chiếu:** Không. Dr là độ sâu nước quy đổi thể hiện thiếu hụt của cả vùng rễ, đo bằng mm. Phần trăm độ ẩm cảm biến chỉ có thể đối chiếu khi biết cơ sở đo, hiệu chuẩn và phạm vi đại diện; không được đồng nhất Dr = 20 mm với độ ẩm đất 20%.

**Nguồn:** DOC-011 dòng 43–54

## Giống và kỹ thuật trồng

### KB07 — easy

Theo TCVN 9062:2013, cây dứa được dùng lấy chồi hoặc cung cấp vật liệu giâm hom phải đáp ứng những yêu cầu nào?

**Đáp án tham chiếu:** Cây phải lấy từ vườn giống, sinh trưởng khỏe, độ đồng đều cao và sạch sâu bệnh.

**Nguồn:** DOC-007 dòng 42–49

### KB08 — medium

Theo TCVN 9062:2013, phân biệt chồi ngọn, chồi nách, chồi cuống và chồi giâm hom theo nguồn hình thành.

**Đáp án tham chiếu:** Chồi ngọn mọc từ đỉnh quả; chồi nách mọc từ nách lá trên thân; chồi cuống mọc từ cuống quả; chồi giâm hom được tạo bằng giâm hom thân hoặc giâm hom nách lá.

**Nguồn:** DOC-007 dòng 20–34

### KB09 — easy

TCVN 9062:2013 quy định thời gian bảo quản chồi giống tối đa trong vụ xuân hè và thu đông là bao lâu?

**Đáp án tham chiếu:** Vụ xuân hè không quá 15 ngày; vụ thu đông không quá 30 ngày.

**Nguồn:** DOC-007 dòng 81–83

### KB10 — easy

Theo tài liệu MD2 năm 2019, ở TP.HCM và nơi có khí hậu tương tự nên trồng vào thời điểm nào? Khi chủ động nước tưới có thể trồng quanh năm không?

**Đáp án tham chiếu:** Nếu chủ động tưới nước có thể trồng bất kỳ thời điểm nào trong năm; tuy nhiên nên trồng vào đầu mùa mưa để thuận lợi và tiết kiệm hơn.

**Nguồn:** DOC-001 dòng 184–186

### KB11 — medium

Sổ tay canh tác dứa theo VietGAP năm 2022 hướng dẫn độ sâu trồng chồi ngọn, chồi cuống và chồi nách ra sao? Cần tránh điều gì khi lấp đất?

**Đáp án tham chiếu:** Chồi ngọn khoảng 3 cm, chồi cuống khoảng 5 cm, chồi nách khoảng 6–8 cm. Nén đất quanh gốc để cây vững nhưng không để đất lấp vào nõn; nõn phải cao hơn mặt đất để khi mưa đất không lấp nõn.

**Nguồn:** DOC-002 dòng 1054–1058

### KB12 — hard

So sánh yêu cầu khối lượng chồi nách theo tài liệu MD2 năm 2019 và theo TCVN 9062:2013 cho nhóm Cayen. Có nên gộp thành một khoảng tiêu chuẩn chung không?

**Đáp án tham chiếu:** Tài liệu MD2 năm 2019 nêu chồi nách 250–350 g; TCVN 9062:2013 nêu chồi nách nhóm Cayen 200–300 g. Cần trình bày riêng theo từng nguồn và phạm vi giống; không gộp hai khoảng thành một yêu cầu chung.

**Nguồn:** DOC-001 dòng 142–150; DOC-007 dòng 61–67

## Chăm sóc và dinh dưỡng

### KB13 — medium

Theo tài liệu MD2 năm 2019, lượng phân hữu cơ bón lót thay đổi thế nào giữa đất có hàm lượng mùn dưới 1% và đất có hàm lượng mùn cao? Bón vào lúc nào?

**Đáp án tham chiếu:** Đất mùn dưới 1% bón lót 15–20 tấn phân hữu cơ hoai/ha trước trồng. Đất mùn cao bón 10 tấn phân chuồng hoai/ha hoặc thay bằng 2–3 tấn phân vi sinh/ha, cùng một nửa lượng lân cả chu kỳ. Bón sau làm đất hoàn thiện và ngay trước trồng.

**Nguồn:** DOC-001 dòng 176–180

### KB14 — hard

Trong lịch ba lần bón của tài liệu MD2 năm 2019, các lần bón diễn ra khi nào và phân đạm, kali được chia thế nào? Hạn cuối trước xử lý ra hoa là bao lâu?

**Đáp án tham chiếu:** Lần 1 sau trồng 2–3 tháng, bón lượng lân còn lại và 1/3 đạm, 1/3 kali. Lần 2 sau trồng 5–6 tháng, bón 1/3 đạm và 1/3 kali. Lần 3 khoảng 8–9 tháng tuổi, ít nhất 1,5–2 tháng trước xử lý, lượng đạm/kali tương tự lần 2. Có thể chia thành 4–5 lần nhưng phải kết thúc ít nhất 1,5–2 tháng trước xử lý.

**Nguồn:** DOC-001 dòng 216–226

### KB15 — medium

Theo Sổ tay VietGAP năm 2022, khi nào nên bón thúc dứa và rãnh bón lần đầu cách gốc bao xa? Với vườn phủ màng thì bón thế nào?

**Đáp án tham chiếu:** Chỉ bón thúc ngày nhiệt độ từ 20 °C trở lên, tranh thủ sau mưa khi đất còn ẩm. Lần đầu rạch rãnh cách gốc 15–20 cm, rải phân rồi lấp kín; có thể hòa loãng để tưới. Với màng phủ, lật hai mép để rải phân rồi phủ lại hoặc bón vào nách lá ở gốc.

**Nguồn:** DOC-002 dòng 1305–1310

### KB16 — hard

Theo Sổ tay canh tác dứa VietGAP năm 2022, dấu hiệu trên lá giúp phân biệt thiếu đạm với thiếu kali là gì?

**Đáp án tham chiếu:** Thiếu đạm: cây còi, ít lá, lá mỏng và vàng theo thứ tự lá già trước, lá non sau, thường vàng từ chóp. Thiếu kali: cây yếu, lá ngắn hẹp ngả nghiêng; lá già có đốm vàng rồi hợp thành mảng lớn hoặc băng dài, lá kém bóng và thiếu sức sống.

**Nguồn:** DOC-002 dòng 1196–1202; DOC-002 dòng 1222–1225

### KB17 — medium

Sổ tay VietGAP năm 2022 hướng dẫn quản lý độ ẩm vườn dứa theo những yếu tố nào, mức độ ẩm đất phù hợp bao nhiêu và vì sao cần thoát nước?

**Đáp án tham chiếu:** Tưới tùy độ ẩm đất, tình trạng cây và thời tiết; các giai đoạn mới trồng, sinh trưởng mạnh, phân hóa mầm hoa và quả lớn cần đủ ẩm. Tài liệu nêu mức độ ẩm đất phù hợp 60–70%. Dứa không chịu ngập úng, nước dư làm hỏng rễ nên cần mương rãnh thoát nước và tiêu nước kịp thời.

**Nguồn:** DOC-002 dòng 1174–1182

### KB18 — medium

Theo tài liệu FAO-56 của Smart Farm, khi thiếu lịch sử lượng tưới có được coi lượng tưới bằng 0 và kết luận chắc chắn hôm nay cần tưới không?

**Đáp án tham chiếu:** Không có bản ghi không có nghĩa đã tưới 0 mm. Khi lịch sử lượng tưới chưa đầy đủ, dịch vụ trả INSUFFICIENT_DATA và chặn kết luận chắc chắn cần hay không cần tưới. Cân bằng nước còn hiển thị chỉ là kịch bản dựa trên phần dữ liệu đã xác định.

**Nguồn:** DOC-011 dòng 85–102

## Sâu bệnh

### KB19 — easy

Theo Sổ tay VietGAP năm 2022, rệp sáp gây hại trực tiếp và gián tiếp cho dứa như thế nào, kiến đen có vai trò gì?

**Đáp án tham chiếu:** Rệp sáp hút dịch lá gây hại trực tiếp và là môi giới truyền virus gây héo khô đầu lá wilt. Kiến đen làm lây lan rệp sáp từ cây này sang cây khác.

**Nguồn:** DOC-002 dòng 1329–1335

### KB20 — medium

Theo Sổ tay VietGAP năm 2022, bệnh héo khô đầu lá wilt do tác nhân nào gây ra, lây qua những đường nào và thời gian ủ bệnh bao lâu?

**Đáp án tham chiếu:** Bệnh do virus gây ra; lan qua chồi giống hoặc rệp sáp chích hút nhựa cây. Thời gian ủ bệnh 3–8 tháng. Tài liệu nêu chưa có thuốc trị bệnh wilt.

**Nguồn:** DOC-002 dòng 1342–1344

### KB21 — medium

Theo quy trình tạm thời kèm QĐ90-2026-BNNMT trong KB, nhận biết bệnh thối nõn dứa qua phần lá non, mô bệnh và thao tác kéo lá như thế nào?

**Đáp án tham chiếu:** Gốc lá non và đỉnh sinh trưởng bị thối; mô bệnh từ trắng đục chuyển vàng nâu nhạt rồi nâu đen, có viền nâu rõ giữa mô bệnh và mô khỏe. Kéo nhẹ đầu lá có thể làm toàn lá tuột khỏi thân, có mùi thối khó chịu.

**Nguồn:** DOC-008 dòng 80–84

### KB22 — medium

Theo QĐ90-2026-BNNMT trong KB, triệu chứng bệnh thối rễ dứa tiến triển từ rễ lên phần thân lá như thế nào?

**Đáp án tham chiếu:** Chóp rễ đổi từ trắng ngà sang nâu nhạt, nâu thẫm rồi nâu đen, thối và mất biểu bì/lông hút, giảm hút nước/dinh dưỡng. Lá chuyển xanh nhạt sang vàng nhạt rồi đỏ tím, mép khô, cây kém sinh trưởng. Nặng thì cổ rễ thâm nâu thối nhũn, cây héo chết và dễ nhổ lên.

**Nguồn:** DOC-008 dòng 98–104

### KB23 — hard

Theo QĐ90-2026-BNNMT trong KB, những điều kiện thời tiết, đất và bón phân nào làm bệnh thối nõn, thối rễ phát triển mạnh?

**Đáp án tham chiếu:** Bệnh gây hại nặng giữa/cuối mùa mưa, ẩm độ cao 85–90%, nhiều sương và sau mưa kéo dài gây úng. Ruộng thấp trũng thoát nước kém và bón phân mất cân đối, đặc biệt thừa đạm, dễ bị hại nặng. Tài liệu cũng nêu giai đoạn sau trồng 2–8 tháng là giai đoạn nghiêm trọng; đây là điều kiện của tài liệu, không phải chẩn đoán ruộng đang chọn.

**Nguồn:** DOC-008 dòng 122–128

### KB24 — hard

Theo quy trình QĐ90-2026-BNNMT, kết hợp biện pháp thủ công/cơ giới và sinh học để hạn chế thối nõn, thối rễ dứa thế nào?

**Đáp án tham chiếu:** Kiểm tra thường xuyên, nhổ/thu gom cây và tàn dư bệnh khỏi ruộng để tiêu hủy; trồng nông, tránh đất lọt nõn và hạn chế dẫm nén đất. Có thể dùng Trichoderma spp., Bacillus spp., Streptomyces spp. trộn phân chuồng hoai mục theo hướng dẫn nhà sản xuất; hỗn hợp ủ cần độ ẩm khoảng 50–60%.

**Nguồn:** DOC-008 dòng 273–283

## Quy trình và tiêu chuẩn

### KB25 — easy

Theo TCVN 11892-1:2026 trong KB, hồ sơ phải lưu tối thiểu bao lâu và được tính từ mốc nào?

**Đáp án tham chiếu:** Tối thiểu 24 tháng tính từ ngày thu hoạch, hoặc lâu hơn theo yêu cầu khách hàng/cơ quan quản lý; nhằm phục vụ kiểm tra nội bộ, truy xuất và cải tiến thực hành.

**Nguồn:** DOC-006 dòng 196–198

### KB26 — medium

Theo TCVN 11892-1:2026 trong KB, tần suất đánh giá nội bộ và thời hạn khắc phục nội dung không phù hợp được quy định thế nào?

**Đáp án tham chiếu:** Đánh giá nội bộ không quá 12 tháng một lần. Khi phát hiện không phù hợp phải phân tích nguyên nhân và khắc phục trước giao hàng, nhưng không quá 3 tháng tùy bản chất nội dung. Kết quả đánh giá và khắc phục phải lập văn bản và lưu hồ sơ.

**Nguồn:** DOC-006 dòng 307–309; DOC-006 dòng 317–317

### KB27 — medium

Theo TCVN 11892-1:2026, khi tự sản xuất phân bón hữu cơ để dùng, cần kiểm soát gì và lưu những nội dung nào?

**Đáp án tham chiếu:** Phải kiểm soát vi sinh vật và hàm lượng kim loại nặng theo quy định. Ghi/lưu ngày bắt đầu và kết thúc xử lý, phương pháp xử lý, hóa chất và phụ gia đã dùng nếu có; nơi ủ phải bố trí, xây dựng, bảo trì để giảm nguy cơ gây bệnh cho cây.

**Nguồn:** DOC-006 dòng 423–425

### KB28 — medium

TCVN 11892-1:2026 trong KB yêu cầu xử lý thế nào khi phát hiện sản phẩm có khả năng gây mất an toàn thực phẩm?

**Đáp án tham chiếu:** Phải có quy trình xử lý: ngừng bán, truy xuất, thông báo người mua, cách ly lô sản phẩm, điều tra nguyên nhân, khắc phục hiệu quả, lập văn bản và lưu hồ sơ.

**Nguồn:** DOC-006 dòng 225–225

### KB29 — easy

Theo TCVN 5002:2007, sau cắt quả dứa nên đưa vào phòng lạnh hoặc phòng thông gió trong bao lâu? Trong lúc chờ vận chuyển cần để quả ở đâu?

**Đáp án tham chiếu:** Nên dưới 24 giờ và mọi trường hợp không vượt 48 giờ. Trong lúc chờ phương tiện vận chuyển cần để dứa trong bóng mát, nơi thông gió tốt; tại cảng giảm thời gian chờ và đỗ phương tiện trong bóng mát.

**Nguồn:** DOC-009 dòng 52–54

### KB30 — medium

Theo hướng dẫn sử dụng Smart Farm trong KB, thấy một bước xử lý ghi Hoàn tất có đủ để kết luận thao tác thiết bị thành công không? Người dùng cần kiểm tra gì trong phần nguồn?

**Đáp án tham chiếu:** Không. Hoàn tất chỉ cho biết bước xử lý kết thúc, không chứng minh dữ liệu đầy đủ hoặc thao tác thiết bị thành công. Cần kiểm tra tên tài liệu, nguồn đo, thời điểm và giới hạn áp dụng; với câu nhiều ý kiểm tra phần đã trả lời/phần thiếu và xem ngữ cảnh/nhật ký khi cần.

**Nguồn:** DOC-012 dòng 96–108

## Bảng biểu và tổng hợp

### KB31 — hard

Dựa vào Bảng 1 và cột Nhóm dứa Cayen đầu tiên ở Bảng 2 của TCVN 9062:2013, lập bảng khối lượng và chiều cao cho chồi ngọn, chồi nách, chồi cuống.

**Đáp án tham chiếu:** Nhóm Cayen: chồi ngọn 200–300 g, cao 18–25 cm; chồi nách 200–300 g, cao 25–30 cm; chồi cuống 180–250 g, cao 18–25 cm. Bảng 2 của bản lưu có hai tiêu đề cột cùng ghi Cayen; câu hỏi chỉ yêu cầu cột đầu, không tự suy đoán tên cột thứ hai.

**Nguồn:** DOC-007 dòng 61–78

### KB32 — medium

Theo bảng mã kích cỡ của TCVN 1871:2014 trong KB, quả mã A và B có khối lượng trung bình bao nhiêu khi có chồi và khi không có chồi? Sai lệch ghi ở tiêu đề bảng là bao nhiêu?

**Đáp án tham chiếu:** Mã A: có chồi 2.750 g, không chồi 2.280 g. Mã B: có chồi 2.300 g, không chồi 1.910 g. Tiêu đề bảng ghi khối lượng trung bình ±12%.

**Nguồn:** DOC-005 dòng 81–87

### KB33 — hard

Từ Bảng 3 và lịch bón thúc của QĐ90-2026-BNNMT trong KB, tổng lượng urê và kali clorua cho 1 ha là bao nhiêu, mỗi lần bón thúc phân bổ thế nào?

**Đáp án tham chiếu:** Tổng mỗi loại là 0,5 tấn/ha = 500 kg/ha. Lần 1 sau trồng 5–6 tháng: 300 kg urê và 200 kg kali clorua/ha. Lần 2 trước xử lý ra hoa, cách lần 1 khoảng 5–6 tháng: 200 kg urê và 300 kg kali clorua/ha. Tổng hai lần khớp 500 kg urê và 500 kg kali clorua.

**Nguồn:** DOC-008 dòng 244–259

### KB34 — hard

Trong ví dụ minh họa FAO-56 của Smart Farm, với θFC=0,30, θWP=0,15, Zr=0,30 m, p=0,50, Dr=24 mm, hiệu suất 0,80, diện tích 100 m² và lưu lượng 6 m³/giờ, hãy tổng hợp TAW, RAW, độ sâu cấp, thể tích và thời gian tưới.

**Đáp án tham chiếu:** TAW=45 mm; RAW=22,5 mm; Dr=24 mm lớn hơn RAW. Độ sâu tưới thuần 24 mm, độ sâu nước cấp 30 mm; thể tích 3 m³; thời gian 0,5 giờ = 30 phút. Đây là ví dụ giả định trong tài liệu, không phải dữ liệu trang trại hoặc lệnh bật bơm; kết luận cuối còn xét chất lượng dữ liệu và mưa.

**Nguồn:** DOC-011 dòng 141–182

### KB35 — hard

Theo TCVN 5002:2007, tổng hợp điều kiện bảo quản dứa độ chín 1 và độ chín 2 về nhiệt độ, độ ẩm tương đối và thời hạn bảo quản.

**Đáp án tham chiếu:** Độ chín 1 (quả xanh): trên 10 °C; độ chín 2 (quả chín): 5–9 °C. Độ ẩm tương đối cần duy trì 90–95% ở điểm lạnh nhất khi nhiệt độ đã ổn định. Thời hạn bảo quản 4–5 tuần tính từ thu hoạch; nhiệt độ cao hơn làm giảm thời gian bảo quản.

**Nguồn:** DOC-009 dòng 78–87; DOC-009 dòng 99–99
