/**
 * Comprehensive Technical Documentation & Agronomic Specifications
 * for all 30 Model Context Protocol (MCP) Internal Tools in Smart Farm AIoT.
 * Synchronized with backend tool_registry and PostgreSQL mcp_tools table.
 */

export const TOOL_DOCS = {
  // =========================================================================
  // 1. IOT TELEMETRY & DEVICE MANAGEMENT (6 Tools)
  // =========================================================================
  'database.query_sensors': {
    name: 'Truy vấn Cảm biến Vi khí hậu & Đất',
    icon: '📡',
    category: 'IoT Telemetry & Giám sát',
    description: 'Truy vấn dữ liệu snapshot vi khí hậu và cảm biến đất (nhiệt độ, độ ẩm không khí, độ ẩm đất % VWC, EC, pH, NPK, ánh sáng) từ ThingsBoard telemetry cache.',
    usage: 'Được gọi khi người dùng hỏi "Độ ẩm đất hiện tại ở khu A là bao nhiêu?", "Nhiệt độ không khí và độ ẩm đất hiện tại", "Đất có khô không?".',
    details: 'Đọc dữ liệu từ bản chụp telemetry ThingsBoard với cơ chế cache đa tầng, tự động xác định farm_id từ context phiên đăng nhập, hỗ trợ fallback sang PostgreSQL public.telemetry nếu trạm ThingsBoard ngắt kết nối.',
    parameters: 'farm_id (str, optional), hours (int, mặc định 24), sensor_type (str, optional), device_id (str, optional)',
    examples: ['Độ ẩm đất hiện tại ở khu 1 là bao nhiêu?', 'Thông số vi khí hậu và dinh dưỡng đất hôm nay']
  },

  'database.get_devices': {
    name: 'Tra cứu Danh sách Thiết bị IoT',
    icon: '🔌',
    category: 'IoT Telemetry & Giám sát',
    description: 'Lấy danh sách toàn bộ phần cứng (cảm biến, gateway, relay bơm, van điện từ) cùng trạng thái kết nối mạng (ONLINE/OFFLINE).',
    usage: 'Được gọi khi người dùng hỏi "Trang trại có những thiết bị nào?", "Có thiết bị nào đang mất kết nối không?".',
    details: 'Tra cứu trực tiếp từ bảng devices trong PostgreSQL, kết hợp kiểm tra thời điểm gửi telemetry cuối cùng để nhận diện thiết bị mất nguồn hoặc mất sóng.',
    parameters: 'farm_id (str, optional), status (str, optional: ONLINE / OFFLINE)',
    examples: ['Danh sách các thiết bị trong trang trại', 'Kiểm tra xem có thiết bị nào đang offline không']
  },

  'device.get_detail': {
    name: 'Chi tiết Cấu hình Thiết bị IoT',
    icon: '🔍',
    category: 'IoT Telemetry & Giám sát',
    description: 'Xem chi tiết cấu hình phần cứng, địa chỉ Modbus RTU, tần suất gửi tin telemetry và metadata của một thiết bị cụ thể.',
    usage: 'Được gọi khi kỹ thuật viên cần xem thông số kỹ thuật, địa chỉ Modbus hoặc dung lượng pin của một trạm cảm biến cụ thể.',
    details: 'Truy xuất trường metadata JSONB của thiết bị trong PostgreSQL, bao gồm ID phần cứng ThingsBoard, giao thức kết nối và phiên bản firmware.',
    parameters: 'device_id (str, bắt buộc), farm_id (str, optional)',
    examples: ['Xem chi tiết cấu hình cảm biến đất Lô 1', 'Kiểm tra thông số node quan trắc số 2']
  },

  'pump.get_history': {
    name: 'Nhật ký Vận hành Bơm tưới',
    icon: '⏳',
    category: 'IoT Telemetry & Giám sát',
    description: 'Truy xuất lịch sử vận hành bật/tắt của máy bơm tưới, thời gian chạy và ước tính thể tích nước đã tưới trong khoảng thời gian qua.',
    usage: 'Được gọi khi quản lý hỏi "Hôm qua máy bơm khu 1 chạy bao nhiêu lần?", "Tổng thời gian tưới tuần này là bao nhiêu phút?".',
    details: 'Truy vấn bảng audit tool_executions lọc theo tool_name=device.control, tổng hợp số lần chạy, thời lượng từng phiên và nhân lưu lượng bơm để tính thể tích nước (m3, lít).',
    parameters: 'farm_id (str, optional), device_id (str, optional), days (int, mặc định 7), hours (int, optional)',
    examples: ['Lịch sử bật tắt máy bơm 3 ngày qua', 'Hôm qua máy bơm đã chạy mấy lần và tưới bao nhiêu nước?']
  },

  'database.get_alarms': {
    name: 'Truy xuất Cảnh báo Sự cố & Ngưỡng Vi khí hậu',
    icon: '🚨',
    category: 'IoT Telemetry & Giám sát',
    description: 'Lấy danh sách các cảnh báo vi phạm ngưỡng an toàn (hạn hán, ngập úng, pin trạm yếu, sốc nhiệt độ) đang hoạt động.',
    usage: 'Được gọi khi người dùng hỏi "Hôm nay có cảnh báo sự cố gì không?", "Kiểm tra bất thường môi trường".',
    details: 'Phân loại mức độ nghiêm trọng (CRITICAL, WARNING, INFO), đối chiếu giá trị cảm biến thực tế với ngưỡng sinh học chuẩn của giống dứa MD2.',
    parameters: 'farm_id (str, optional), severity (str, optional: CRITICAL / WARNING / INFO)',
    examples: ['Có cảnh báo nguy hiểm nào chưa xử lý không?', 'Kiểm tra cảnh báo độ ẩm đất thấp']
  },

  'device.control': {
    name: 'Điều khiển Thiết bị Phần cứng (Khóa an toàn)',
    icon: '⚡',
    category: 'IoT Telemetry & Giám sát',
    description: 'Gửi lệnh điều khiển bật/tắt máy bơm, van tưới qua ThingsBoard RPC có tích hợp khóa an toàn nông học và cơ chế tự động ngắt (Fail-Safe Watchdog Timer).',
    usage: 'Được gọi khi người dùng ra lệnh bật hoặc tắt máy bơm nước tưới hoặc van điện từ.',
    details: 'Áp dụng khóa an toàn nông học (IoTSafetyInterlock): Tự động chặn bật bơm nếu độ ẩm đất >= 38% (bão hòa) hoặc dự báo mưa lớn >= 15mm. Đính kèm auto_off_in_minutes chạy trên vi điều khiển chống ngập úng khi mất mạng.',
    parameters: 'device_id (str, bắt buộc), action (str, bắt buộc: "on" / "off"), duration_minutes (number, max 60), farm_id (str, optional)',
    examples: ['Bật máy bơm tưới Khu 1 trong 15 phút', 'Tắt máy bơm tưới ngay lập tức']
  },

  // =========================================================================
  // 2. AGRONOMY & COMPUTER VISION AI (3 Tools)
  // =========================================================================
  'classify_pineapple_disease': {
    name: 'Chẩn đoán Bệnh Dứa MD2 (Edge Impulse AI)',
    icon: '🔬',
    category: 'Trí tuệ Nông học & AI',
    description: 'Phân loại 4 nhóm bệnh hại trên dứa MD2 (Fusarium - Thối nõn, Healthy - Khỏe mạnh, Leaf Blight - Cháy lá, Mealybug Wilt - Héo đỏ rệp sáp) qua mô hình CNN Edge Impulse Docker.',
    usage: 'Tự động kích hoạt khi người dùng tải ảnh lá, nõn hoặc thân cây dứa lên màn hình Trợ lý AI.',
    details: 'Mô hình CNN suy luận trong < 50ms, trả về ma trận xác suất 4 lớp, độ tin cậy confidence và cảnh báo độ bất định (uncertainty). Agent dùng kết quả này để truy xuất tiếp RAG VietGAP và đưa ra phác đồ điều trị.',
    parameters: 'image_data (str, base64 hoặc URL ảnh hợp lệ .jpg, .png, .webp), farm_id (str, optional)',
    examples: ['Gửi ảnh kèm câu hỏi: "Cây dứa này bị bệnh gì?"', 'Kiểm tra vết héo đỏ trên chóp lá dứa']
  },

  'irrigation.analyze_need': {
    name: 'Phân tích Nhu cầu Tưới FAO-56 (Dứa MD2)',
    icon: '💧',
    category: 'Trí tuệ Nông học & AI',
    description: 'Tính toán cân bằng nước vùng rễ và khuyến nghị lượng nước, thời gian chạy bơm tưới nhỏ giọt theo chuẩn khoa học FAO-56 Penman-Monteith.',
    usage: 'Được gọi khi nông dân hỏi "Vườn dứa hôm nay có cần tưới không, tưới bao nhiêu mm?", "Thời gian tưới tối ưu hôm nay là bao lâu?".',
    details: 'Tính toán bốc thoát hơi nước tham chiếu ETo, lượng bốc thoát cây dứa ETc (Kc = 0.30 - 0.50), độ hao hụt vùng rễ Dr so với ngưỡng RAW (p = 0.60 * TAW) và dự báo mưa 48h để đưa ra số mm nước và số phút chạy máy bơm.',
    parameters: 'farm_id (str, optional), date (str, YYYY-MM-DD), irrigated_area_m2 (number, optional), flow_rate_m3_h (number, optional)',
    examples: ['Vườn dứa MD2 hôm nay có cần tưới không?', 'Tính toán lượng nước tưới tối ưu cho trang trại']
  },

  'forecast.predict_environment': {
    name: 'Dự báo Vi khí hậu Từng giờ (Open-Meteo)',
    icon: '🌡️',
    category: 'Trí tuệ Nông học & AI',
    description: 'Dự báo biến động nhiệt độ và độ ẩm không khí theo từng giờ trong 24 - 72 giờ tới tại tọa độ GPS của trang trại từ Open-Meteo API, tích hợp đánh giá rủi ro nông học MD2.',
    usage: 'Được gọi khi người dùng muốn biết xu hướng vi khí hậu đêm nay hoặc ngày mai để chủ động bảo vệ vườn dứa.',
    details: 'Truy vấn Open-Meteo Hourly API theo kinh độ/vĩ độ chính xác của trang trại, tự động gắn nhãn cảnh báo nông học: "Cảnh báo nhiệt cao" (> 32°C), "Cảnh báo lạnh" (< 20°C), "Không khí khô hanh" (RH < 55%).',
    parameters: 'farm_id (str, bắt buộc), hours_ahead (int, mặc định 24, max 72)',
    examples: ['Dự báo nhiệt độ và độ ẩm trong 24 giờ tới', 'Đêm nay nhiệt độ trong vườn có xuống thấp dưới 20 độ không?']
  },

  // =========================================================================
  // 3. METEOROLOGY & WEATHER (2 Tools)
  // =========================================================================
  'weather.get_current': {
    name: 'Thời tiết Nông nghiệp Hiện tại',
    icon: '🌤️',
    category: 'Thời tiết & Khí tượng',
    description: 'Lấy dữ liệu thời tiết thực tế tức thời (nhiệt độ, độ ẩm không khí, tốc độ gió, hướng gió, bức xạ mặt trời) tại tọa độ GPS nông trại từ Open-Meteo API.',
    usage: 'Được gọi khi người dùng hỏi "Thời tiết ngoài trời hiện tại thế nào?", "Tốc độ gió và nhiệt độ ngoài vườn".',
    details: 'Kết nối Open-Meteo Current API dựa trên tọa độ GPS cấu hình của trang trại, có cơ chế cache để giảm tải băng thông và phục vụ tính toán ETo.',
    parameters: 'farm_id (str, optional), latitude (number, optional), longitude (number, optional)',
    examples: ['Thời tiết nông trại hiện tại thế nào?', 'Gió ngoài trời có to không?']
  },

  'weather.get_forecast': {
    name: 'Dự báo Thời tiết 1 - 7 ngày',
    icon: '📅',
    category: 'Thời tiết & Khí tượng',
    description: 'Dự báo thời tiết nhiều ngày tới (nhiệt độ min/max, xác suất mưa %, tổng lượng mưa mm) tại trang trại từ Open-Meteo API.',
    usage: 'Được gọi khi nông dân hỏi "3 ngày tới có mưa không để lên lịch bón phân?", "Dự báo thời tiết tuần này".',
    details: 'Lấy dự báo hàng ngày từ Open-Meteo, tự động áp dụng hàm kẹp an toàn clamp(days, 1, 7). Cảnh báo nguy cơ rửa trôi phân bón nếu lượng mưa dự báo >= 15mm.',
    parameters: 'farm_id (str, optional), days (int, mặc định 7, kẹp an toàn 1 - 7), latitude (number, optional), longitude (number, optional)',
    examples: ['3 ngày tới có mưa không?', 'Dự báo thời tiết tuần này tại nông trường']
  },

  // =========================================================================
  // 4. VIETGAP CULTIVATION LOGS - TCVN 11892-1:2026 (4 Tools)
  // =========================================================================
  'vietgap.get_form': {
    name: 'Cấu trúc Biểu mẫu VietGAP Phụ lục C',
    icon: '📋',
    category: 'Nhật ký Canh tác VietGAP',
    description: 'Truy xuất cấu trúc bảng biểu và danh sách cột bắt buộc theo TCVN 11892-1:2026 Phụ lục C (C1: Vật tư đầu vào, C2: Bón phân, C3: Thuốc BVTV, C4: Thu hoạch & tiêu thụ).',
    usage: 'Được gọi khi nông dân hỏi "Biểu mẫu C2 gồm những cột nào?", "Quy định ghi chép biểu mẫu C3 theo chuẩn VietGAP".',
    details: 'Định nghĩa chuẩn 2 tầng tiêu đề, trường bắt buộc, kiểu dữ liệu và chú thích quy chuẩn để Agent hướng dẫn người dùng điền nhật ký đúng luật.',
    parameters: 'form_id (str, bắt buộc: "C1" | "C2" | "C3" | "C4"), farm_id (str, optional)',
    examples: ['Cho tôi xem cấu trúc biểu mẫu bón phân C2', 'Biểu mẫu thuốc BVTV C3 cần ghi những thông tin gì?']
  },

  'vietgap.create_draft': {
    name: 'Tạo Bản ghi Nháp Nhật ký VietGAP',
    icon: '✍️',
    category: 'Nhật ký Canh tác VietGAP',
    description: 'Trích xuất thực thể từ lời nói của người dùng, kiểm tra tính hợp lệ theo TCVN 11892-1:2026, tạo bản ghi nháp (Draft) và cấp confirmation_token.',
    usage: 'Được gọi khi nông dân thông báo "Sáng nay tôi vừa bón 50kg NPK 20-20-15 cho Lô 1, người làm là Nam".',
    details: 'Bảo vệ an toàn dữ liệu bằng cơ chế Human-in-the-Loop: Trả về bản xem trước (preview) và token xác nhận có hiệu lực 15 phút, yêu cầu người dùng bấm nút duyệt trước khi lưu vào DB.',
    parameters: 'form_id (str, bắt buộc: "C1" | "C2" | "C3" | "C4"), record_data (object, bắt buộc), farm_id (str, optional)',
    examples: ['Sáng nay tôi vừa phun thuốc trừ sâu sinh học cho Lô 2', 'Hôm qua bón 100kg vôi bột xử lý đất']
  },

  'vietgap.confirm_record': {
    name: 'Lưu Chính thức Nhật ký VietGAP',
    icon: '✅',
    category: 'Nhật ký Canh tác VietGAP',
    description: 'Xác nhận ghi chính thức bản ghi VietGAP đã được duyệt vào cơ sở dữ liệu kiểm toán sau khi người dùng phê duyệt.',
    usage: 'Được gọi khi người dùng bấm nút "Xác nhận" trên giao diện hoặc chat: "Đúng thông tin rồi, hãy lưu vào sổ nhật ký".',
    details: 'Sử dụng confirmation_token để lưu cố định vào bảng kiểm toán trong PostgreSQL, sinh record_id duy nhất và dấu thời gian persisted_at phục vụ thanh tra.',
    parameters: 'confirmation_token (str, bắt buộc)',
    examples: ['Xác nhận lưu bản ghi bón phân', 'Lưu chính thức vào sổ nhật ký VietGAP']
  },

  'vietgap.check_completeness': {
    name: 'Kiểm tra Tính Đầy đủ Hồ sơ VietGAP',
    icon: '🔍',
    category: 'Nhật ký Canh tác VietGAP',
    description: 'Kiểm tra mức độ đầy đủ của hồ sơ nhật ký mùa vụ trên toàn bộ 4 biểu mẫu C1 - C4 theo chuẩn TCVN 11892-1:2026.',
    usage: 'Được gọi khi quản lý hỏi "Hồ sơ VietGAP vụ này đã đầy đủ chưa, có thiếu khâu nào không?".',
    details: 'Rà soát chéo các ngày canh tác, tính điểm hoàn thiện overall_score_pct, đánh giá cờ is_audit_ready và liệt kê danh sách các lỗ hổng cần khắc phục.',
    parameters: 'farm_id (str, optional), batch_id (str, optional)',
    examples: ['Kiểm tra độ hoàn thiện hồ sơ VietGAP Lô 1', 'Hồ sơ nhật ký đã sẵn sàng để đón đoàn thanh tra chưa?']
  },

  // =========================================================================
  // 5. KNOWLEDGE BASE, RAG & DOCUMENT INTELLIGENCE (4 Tools)
  // =========================================================================
  'knowledge.search': {
    name: 'Tra cứu Cơ sở Tri thức (Hybrid RAG)',
    icon: '📚',
    category: 'Cơ sở Tri thức & RAG',
    description: 'Tìm kiếm ngữ nghĩa và từ khóa kết hợp (Dense BGE-M3 + Sparse BM25) trong cẩm nang kỹ thuật canh tác dứa MD2 và quy trình VietGAP đã được phê duyệt.',
    usage: 'Được gọi đầu tiên (RAG-First Strategy) khi người dùng hỏi về kỹ thuật bón phân NPK, bệnh thối nõn, rệp sáp, mật độ trồng.',
    details: 'Thực hiện Hybrid Search trên Qdrant Vector DB, tự động lọc theo tài liệu đã xuất bản, hỗ trợ lọc theo doc_ids và trích dẫn số trang chuẩn xác.',
    parameters: 'query (str, bắt buộc), limit (int, mặc định 3), doc_ids (array of strings, optional)',
    examples: ['Quy trình bón phân cho dứa MD2 giai đoạn ra hoa', 'Triệu chứng và cách xử lý bệnh héo đỏ rệp sáp']
  },

  'table.query': {
    name: 'Truy vấn Bảng Biểu Kỹ thuật Nông nghiệp',
    icon: '📊',
    category: 'Cơ sở Tri thức & RAG',
    description: 'Truy vấn và tính toán số liệu bảng biểu kỹ thuật một cách XÁC ĐỊNH (LOOKUP, SUM, AVG, MIN, MAX, COMPARE) không qua suy đoán của LLM.',
    usage: 'Được gọi khi người dùng hỏi con số kỹ thuật chính xác: "Tra cứu hệ số Kc giai đoạn giữa vụ", "Định mức bón phân Urê sau trồng 90 ngày".',
    details: 'Truy vấn ma trận JSON của bảng biểu kỹ thuật, trả về giá trị ô chính xác tuyệt đối, kèm tên tài liệu nguồn, số trang và tọa độ ô (cell-level bounding box).',
    parameters: 'query (str, bắt buộc), operation (str, mặc định "lookup"), target_column (str, optional), row_query (str, optional)',
    examples: ['Bảng bón phân dứa MD2 quy định bón bao nhiêu Urê?', 'Tra cứu hệ số Kc của dứa qua các giai đoạn']
  },

  'toc.query': {
    name: 'Điều hướng Mục lục Tài liệu Kỹ thuật',
    icon: '📑',
    category: 'Cơ sở Tri thức & RAG',
    description: 'Tra cứu vị trí chương, mục, tiểu mục và số trang trong Mục lục (Table of Contents) của tài liệu kỹ thuật để định hướng nhanh.',
    usage: 'Được gọi khi người dùng hỏi "Tài liệu có những chương nào?", "Quy trình xử lý ra hoa trái vụ nằm ở mục số mấy, trang nào?".',
    details: 'Truy vấn cấu trúc phân cấp Table of Contents, trả về số hiệu mục, tên mục và khoảng số trang (page_start, page_end) để người dùng lật mở nhanh.',
    parameters: 'query (str, bắt buộc), section_number (str, optional), doc_id (str, optional)',
    examples: ['Sổ tay kỹ thuật dứa MD2 có những chương nào?', 'Quy trình xử lý ra hoa nằm ở mục số mấy?']
  },

  'document.get': {
    name: 'Chi tiết Tài liệu Tri thức & Bằng chứng Chunks',
    icon: '📖',
    category: 'Cơ sở Tri thức & RAG',
    description: 'Lấy metadata tài liệu tri thức (tác giả, ngày ban hành, dung lượng) kèm tùy chọn trích xuất luôn các đoạn phân đoạn (chunks) làm bằng chứng trích dẫn trong 1 lần gọi duy nhất.',
    usage: 'Được gọi khi AI Agent cần đối chiếu thông tin pháp lý của tài liệu hoặc lấy đoạn văn bản gốc làm căn cứ trích dẫn cho câu trả lời.',
    details: 'Đã hợp nhất từ document.get và document.get_chunks để tối ưu 1 round-trip duy nhất. Khi include_chunks=true, trả về các đoạn chunk kèm heading, section_path và text_preview.',
    parameters: 'document_id (str, bắt buộc), include_chunks (boolean, mặc định false), limit (int, mặc định 5), offset (int, mặc định 0)',
    examples: ['Xem thông tin tài liệu quy trình VietGAP', 'Lấy các đoạn trích dẫn chứng cứ của tài liệu']
  },

  // =========================================================================
  // 6. REPORTING & EXECUTIVE SUMMARY (1 Tool)
  // =========================================================================
  'report.generate': {
    name: 'Khởi tạo Báo cáo Nông trại Trực quan',
    icon: '📝',
    category: 'Báo cáo & Tổng hợp',
    description: 'Khởi tạo báo cáo vận hành nông nghiệp dưới dạng Markdown hiển thị trực quan ngay trên khung chat, đồng thời cung cấp đường link tải về (Markdown/PDF/Excel).',
    usage: 'Được gọi khi người dùng yêu cầu "Tổng hợp báo cáo tuần qua", "Xuất báo cáo vi khí hậu và tưới tiêu".',
    details: 'Thay thế cho việc ghi tệp thô vào ổ đĩa. Trả về visual_markdown hiển thị bảng biểu/thẻ chỉ số ngay trong chat, kèm download_url và tên tệp đính kèm timestamp.',
    parameters: 'title (str, bắt buộc), content_markdown (str, bắt buộc), report_format (str, mặc định "markdown", tùy chọn "pdf" | "excel"), summary (str, optional)',
    examples: ['Tổng hợp báo cáo vi khí hậu và nhật ký tưới tuần qua', 'Xuất báo cáo nông trường tháng này']
  },

  // =========================================================================
  // 7. NOTIFICATIONS & ALERTS (3 Tools)
  // =========================================================================
  'notification.send': {
    name: 'Gửi Thông báo Khẩn cấp',
    icon: '🔔',
    category: 'Thông báo & Liên lạc',
    description: 'Gửi email, tin nhắn thông báo hoặc webhook cho nhân sự phụ trách khi xảy ra sự cố nghiêm trọng.',
    usage: 'Được gọi khi phát hiện sự cố nguy cấp (độ ẩm đất chạm ngưỡng khô kiệt, máy bơm kẹt rơ-le) hoặc khi có cảnh báo thời tiết cực đoan.',
    details: 'Hỗ trợ kênh email, webhook, in_app, lưu vết kiểm toán kiểm soát thông báo gửi đi.',
    parameters: 'recipient (str, bắt buộc), channel (str, bắt buộc: "email" | "webhook" | "in_app"), message (str, bắt buộc)',
    examples: ['Gửi thông báo sự cố độ ẩm đất thấp cho quản lý', 'Gửi cảnh báo nhiệt độ cao qua email']
  },

  'notification.list': {
    name: 'Danh sách Thông báo Người dùng',
    icon: '📬',
    category: 'Thông báo & Liên lạc',
    description: 'Tra cứu danh sách thông báo và cảnh báo sự cố gửi cho tài khoản người dùng hiện tại.',
    usage: 'Được gọi khi người dùng hỏi "Tôi có thông báo mới nào không?", "Xem các cảnh báo chưa đọc".',
    details: 'Lấy dữ liệu từ bảng notifications, phân loại trạng thái đã đọc/chưa đọc và sắp xếp theo thứ tự mới nhất.',
    parameters: 'limit (int, mặc định 10), unread_only (boolean, mặc định false)',
    examples: ['Tôi có thông báo hoặc cảnh báo nào mới không?', 'Hiển thị danh sách thông báo chưa đọc']
  },

  'notification.mark_read': {
    name: 'Đánh dấu Đã đọc Thông báo',
    icon: '✔️',
    category: 'Thông báo & Liên lạc',
    description: 'Cập nhật trạng thái một thông báo trong hệ thống là đã đọc.',
    usage: 'Được gọi khi người dùng bấm nút "Đã xem" hoặc bảo: "Đánh dấu thông báo cảnh báo nhiệt độ hôm nay là đã xem".',
    details: 'Cập nhật cờ is_read = true cho bản ghi notification trong cơ sở dữ liệu.',
    parameters: 'notification_id (str, bắt buộc)',
    examples: ['Đánh dấu thông báo vừa rồi là đã đọc']
  },

  // =========================================================================
  // 8. FARM & USER ADMINISTRATION (5 Tools)
  // =========================================================================
  'farm.list': {
    name: 'Danh sách Nông trại Quản lý',
    icon: '🏡',
    category: 'Quản trị Trang trại & Nhân sự',
    description: 'Liệt kê danh sách các trang trại mà tài khoản người dùng hiện tại có quyền truy cập theo phân quyền RBAC.',
    usage: 'Được gọi khi chủ sở hữu hoặc quản lý hỏi "Tôi đang quản lý những trang trại nào?".',
    details: 'Lọc theo danh sách allowed_farm_ids trong Token Context, hỗ trợ phân trang chuẩn SQL (limit, offset).',
    parameters: 'limit (int, mặc định 50), offset (int, mặc định 0)',
    examples: ['Danh sách các nông trại tôi đang phụ trách', 'Tôi có quyền truy cập những trang trại nào?']
  },

  'farm.get': {
    name: 'Chi tiết Nông trại & Vị trí GPS',
    icon: '🗺️',
    category: 'Quản trị Trang trại & Nhân sự',
    description: 'Lấy thông tin chi tiết của một trang trại (diện tích, mô tả, loại cây trồng) kèm tọa độ GPS (kinh độ, vĩ độ) và trạng thái cấu hình vị trí.',
    usage: 'Được gọi khi người dùng hỏi "Xem thông tin chi tiết và vị trí GPS của trang trại Tân Lập".',
    details: 'Đã hợp nhất farm_location_get vào farm.get. Trả về trọn gói thông tin quy mô, số lượng thiết bị và tọa độ WGS84 phục vụ dự báo thời tiết.',
    parameters: 'farm_id (str, optional)',
    examples: ['Xem thông tin chi tiết nông trại hiện tại', 'Vị trí tọa độ GPS của nông trại đang chọn']
  },

  'farm_location_update': {
    name: 'Cập nhật Tọa độ GPS Nông trại',
    icon: '📍',
    category: 'Quản trị Trang trại & Nhân sự',
    description: 'Cập nhật tọa độ GPS (vĩ độ, kinh độ) cho trang trại và tự động làm mới bộ nhớ đệm thời tiết Open-Meteo.',
    usage: 'Được gọi khi quản trị viên dời trạm bơm hoặc cần ghim lại tọa độ chính xác của trang trại trên bản đồ.',
    details: 'Yêu cầu quyền farm.manage và xác nhận an toàn (L2). Tự động xóa weather_cache để nạp lại dữ liệu thời tiết mới nhất theo vị trí mới.',
    parameters: 'latitude (number, bắt buộc [-90, 90]), longitude (number, bắt buộc [-180, 180]), farm_id (str, optional), reason (str, optional)',
    examples: ['Cập nhật tọa độ GPS nông trại thành vĩ độ 10.458, kinh độ 106.289']
  },

  'user.list': {
    name: 'Danh sách Nhân sự Nông trường',
    icon: '👥',
    category: 'Quản trị Trang trại & Nhân sự',
    description: 'Liệt kê danh sách tài khoản người dùng, kỹ thuật viên hoặc công nhân nông trường trong hệ thống.',
    usage: 'Được gọi khi quản trị viên hỏi "Danh sách các kỹ thuật viên đang phụ trách nông trại".',
    details: 'Chỉ đọc an toàn (L0), yêu cầu quyền user.manage, hỗ trợ lọc theo vai trò (role) và trạng thái hoạt động (is_active).',
    parameters: 'search (str, optional), role (str, optional), is_active (boolean, optional), page (int, mặc định 1), page_size (int, mặc định 20)',
    examples: ['Hiển thị danh sách kỹ thuật viên nông trường', 'Tìm kiếm tài khoản nhân viên theo tên']
  },

  'user.get': {
    name: 'Hồ sơ Chi tiết Nhân sự',
    icon: '👤',
    category: 'Quản trị Trang trại & Nhân sự',
    description: 'Xem chi tiết hồ sơ tài khoản người dùng, vai trò phân quyền và danh sách nông trại được phân công.',
    usage: 'Được gọi khi quản trị viên cần xem chi tiết quyền hạn hoặc thông tin liên hệ của một tài khoản.',
    details: 'Truy xuất hồ sơ người dùng trong PostgreSQL, trả về vai trò, email, số điện thoại và danh sách nông trại được cấp quyền.',
    parameters: 'user_id (str, bắt buộc)',
    examples: ['Xem thông tin tài khoản nhân viên USR-002']
  },

  // =========================================================================
  // 9. SYSTEM DYNAMIC SEARCH & CONTROLLED WEB (2 Tools)
  // =========================================================================
  'system.search_tools': {
    name: 'Tìm kiếm Công cụ Hệ thống (Dynamic Selection)',
    icon: '⚙️',
    category: 'Tìm kiếm & Công cụ Động',
    description: 'Khám phá và tra cứu ngữ nghĩa các công cụ trong catalog khi hệ thống kích hoạt chế độ nạp động (Dynamic Tool Selection).',
    usage: 'Được kích hoạt khi Agent cần tự động tìm kiếm các công cụ liên quan đến một bài toán chuyên biệt mà không nạp sẵn toàn bộ schema.',
    details: 'Tìm kiếm trên metadata và catalog của tool_registry, trả về các công cụ có điểm phù hợp cao nhất kèm schema đầu vào.',
    parameters: 'query (str, bắt buộc), top_k (int, mặc định 5), category (str, optional)',
    examples: ['Tìm kiếm các công cụ liên quan đến tưới nước và độ ẩm đất', 'Tra cứu công cụ liên quan đến VietGAP']
  },

  'web.search': {
    name: 'Tìm kiếm Web Có kiểm soát (Controlled Web Search)',
    icon: '🌐',
    category: 'Tìm kiếm & Công cụ Động',
    description: 'Tìm kiếm thông tin động trên Internet (giá cả thị trường, thời tiết vĩ mô, văn bản chính sách mới) với bộ lọc an toàn nông nghiệp nghiêm ngặt.',
    usage: 'Được gọi khi người dùng hỏi về giá thị trường dứa MD2, tin tức nông sản hoặc quy định xuất khẩu mới nhất.',
    details: 'Tuân thủ chính sách Controlled Web Search: Ưu tiên nguồn tin chính thống (.gov.vn, .edu.vn, fao.org, iasvn.org). Tuyệt đối chặn các truy vấn mở về liều lượng thuốc BVTV hoặc hóa chất kích thích ra hoa (buộc chuyển sang knowledge.search).',
    parameters: 'query (str, bắt buộc), max_results (int, mặc định 5)',
    examples: ['Giá thu mua dứa MD2 Tiền Giang tuần này là bao nhiêu?', 'Quy định xuất khẩu dứa sang thị trường EU năm 2026']
  }
};
