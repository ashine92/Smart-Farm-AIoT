/**
 * Comprehensive Technical Documentation & Agronomic Specifications
 * for all 19 Model Context Protocol (MCP) Tools in Smart Farm AIoT.
 * Synchronized with backend tool_registry and PostgreSQL mcp_tools table.
 */

export const TOOL_DOCS = {
  // 1. Irrigation & Agronomy (FAO-56)
  'irrigation.analyze_need': {
    name: 'Phân tích Nhu cầu tưới FAO-56 MD2',
    icon: '💧',
    category: 'Agronomy / FAO-56',
    description: 'Phân tích cân bằng nước vùng rễ và khuyến nghị thời gian chạy bơm tưới nhỏ giọt theo chuẩn FAO-56 Penman-Monteith.',
    usage: 'Được gọi khi nông dân hỏi "Lô A có cần tưới không?", "Thời gian tưới hôm nay là bao lâu?", "Độ ẩm đất hiện tại có bị stress nước không?".',
    details: 'Công cụ tổng hợp tích hợp toàn vẹn 3 thuật toán nông học FAO-56 chuyên sâu: (1) Tính bốc thoát hơi nước tham chiếu ET0 (Penman-Monteith & Hargreaves), (2) Tra cứu hệ số cây trồng Kc dứa MD2 (0.30 - 0.50 theo 4 giai đoạn chu kỳ 14-16 tháng), (3) Đánh giá độ suy giảm độ ẩm vùng rễ (Dr) so với ngưỡng RAW (p = 0.60 * TAW) và dự báo mưa 48h để đưa ra thời gian chạy bơm tưới nhỏ giọt tối ưu (Ea = 90%).',
    parameters: 'farm_id (UUID), zone_id (str), soil_moisture (float), days_ahead (int)',
    examples: ['Vườn dứa MD2 có cần tưới không?', 'Tính toán lượng nước tưới hôm nay']
  },

  // 2. Computer Vision & Disease Inference
  'classify_pineapple_disease': {
    name: 'Phân loại Bệnh Dứa MD2 (Edge Impulse AI)',
    icon: '🔬',
    category: 'Computer Vision & AI Inference',
    description: 'Chẩn đoán 4 lớp bệnh hại trên dứa MD2 qua container Edge Impulse HTTP Inference API (Fusarium, Healthy, Leaf Blight, Mealybug Wilt).',
    usage: 'Tự động kích hoạt khi người dùng tải ảnh lá, nõn hoặc thân cây dứa lên màn hình Trợ lý AI hoặc gọi API chẩn đoán bệnh.',
    details: 'Mô hình mạng nơ-ron tích chập (CNN) phân loại 4 lớp với thời gian suy luận < 50ms, bảo toàn điểm xác suất gốc (scores), tự động kích hoạt truy xuất RAG theo bệnh và cảnh báo khi có độ bất định (Uncertainty Margin < 0.15 hoặc Confidence < 0.60).',
    parameters: 'image_url (str), image_data (base64), farm_id (UUID), zone_id (str), crop_type (str)',
    examples: ['Gửi ảnh kèm câu hỏi: "Cây dứa này bị bệnh gì?"', 'Kiểm tra vết đốm trên lá dứa']
  },

  'vision.detect_disease': {
    name: 'Nhận diện Bệnh Cây trồng (Vision Legacy)',
    icon: '📷',
    category: 'Computer Vision & AI Inference',
    description: 'Bí danh tương thích ngược (Legacy Alias) chuyển tiếp xử lý đến classify_pineapple_disease.',
    usage: 'Được gọi bởi các workflow, bot hoặc skill cũ yêu cầu công cụ vision.detect_disease.',
    details: 'Tự động định tuyến sang máy chủ Edge Impulse Docker Inference và giữ nguyên định dạng kết quả phân tích chuẩn hóa.',
    parameters: 'image_url (str), crop_type (str)',
    examples: ['Chẩn đoán bệnh dứa qua URL ảnh']
  },

  // 3. IoT Telemetry & Sensor Query
  'database.query_sensors': {
    name: 'Truy vấn Cảm biến IoT (ThingsBoard Telemetry)',
    icon: '📡',
    category: 'IoT Telemetry',
    description: 'Truy vấn dữ liệu cảm biến vi khí hậu và độ ẩm đất 3 tầng (10cm, 30cm, 50cm) mới nhất từ ThingsBoard Telemetry DB.',
    usage: 'Được gọi khi người dùng muốn biết độ ẩm đất hiện tại, nhiệt độ không khí, độ dẫn điện EC, pH đất hoặc dung lượng pin trạm node.',
    details: 'Đọc dữ liệu từ bản chụp telemetry ThingsBoard với cơ chế cache đa tầng, xác thực ngưỡng vật lý và tự động gắn cờ cảnh báo khi thiết bị ngoại tuyến.',
    parameters: 'farm_id (UUID), keys (array of strings, e.g. ["temperature", "humidity", "soil_moisture_10cm"])',
    examples: ['Độ ẩm đất hiện tại ở lô 1 là bao nhiêu?', 'Nhiệt độ không khí và độ ẩm đất hiện tại']
  },

  'database.get_devices': {
    name: 'Truy vấn Danh sách & Trạng thái Thiết bị',
    icon: '🔌',
    category: 'Device Management',
    description: 'Lấy danh sách các trạm cảm biến, van điện từ và máy bơm IoT cùng trạng thái kết nối (Active / Inactive).',
    usage: 'Được gọi khi người dùng hỏi "Nông trại có những thiết bị nào?", "Trạm quan trắc số 2 còn hoạt động không?".',
    details: 'Tra cứu trực tiếp từ cơ sở dữ liệu thiết bị PostgreSQL, kết hợp kiểm tra thời điểm gửi telemetry cuối cùng để xác định trạng thái sống còn (Heartbeat).',
    parameters: 'farm_id (UUID), device_type (str, optional)',
    examples: ['Danh sách các máy bơm tại nông trường', 'Kiểm tra trạng thái thiết bị ngoại tuyến']
  },

  'database.get_alarms': {
    name: 'Truy xuất Cảnh báo & Ngưỡng Vi khí hậu',
    icon: '🚨',
    category: 'Alert & Monitoring',
    description: 'Truy xuất danh sách các cảnh báo sự cố vi khí hậu và ngưỡng nguy cơ (hạn hán, ngập úng, pin yếu, nhiệt độ cao).',
    usage: 'Được gọi khi người dùng hỏi "Hôm nay có cảnh báo gì không?", "Kiểm tra sự cố nông trại".',
    details: 'Phân loại mức độ nghiêm trọng (CRITICAL, MAJOR, MINOR, WARNING), hiển thị thời điểm kích hoạt và đề xuất hành động khắc phục.',
    parameters: 'farm_id (UUID), status (ACTIVE/CLEARED), limit (int)',
    examples: ['Có cảnh báo nào chưa xử lý không?', 'Kiểm tra cảnh báo độ ẩm đất thấp']
  },

  // 4. IoT Actuation & Safety Control
  'device.control': {
    name: 'Điều khiển Thiết bị (Safety Interlock)',
    icon: '⚡',
    category: 'IoT Actuation',
    description: 'Điều khiển bật/tắt thiết bị vật lý (máy bơm, van điện từ) qua ThingsBoard RPC với cơ chế bảo vệ 2 bước.',
    usage: 'Được gọi khi người dùng ra lệnh bật hoặc tắt máy bơm nước tưới hoặc van phân lô.',
    details: 'BẮT BUỘC tuân thủ rào cản an toàn (Safety Interlock): Nếu độ ẩm đất >= 38% hoặc dự báo mưa lớn >= 15mm thì từ chối bật bơm. Bắt buộc tạo Confirmation Challenge Token yêu cầu người dùng xác nhận trước khi đóng rơ le.',
    parameters: 'device_id (str), action ("on" | "off"), confirmation_token (str, optional)',
    examples: ['Bật máy bơm tưới lô dứa A', 'Tắt hệ thống tưới nhỏ giọt']
  },

  // 5. Knowledge Base & RAG
  'knowledge.search': {
    name: 'Tra cứu Cơ sở Tri thức (Agentic Hybrid RAG)',
    icon: '📚',
    category: 'Knowledge Base',
    description: 'Tìm kiếm ngữ nghĩa và từ khóa kết hợp (Dense BGE-M3 + Sparse BM25) trong kho tài liệu kỹ thuật dứa MD2 đã được phê duyệt.',
    usage: 'Được gọi đầu tiên (RAG-First Strategy) khi người dùng hỏi về kỹ thuật bón phân NPK, bệnh thối nõn, héo đỏ PMWaV, quy trình VietGAP.',
    details: 'Thực hiện Hybrid Search đa ngữ trên Qdrant Vector DB, kết hợp lọc theo metadata (giống cây, độ tuổi, loại tài liệu) và trích dẫn chuẩn hóa cấp bằng chứng Level A/B/C/D.',
    parameters: 'query (str), limit (int), doc_ids (array, optional)',
    examples: ['Quy trình bón phân cho dứa MD2 giai đoạn ra hoa', 'Triệu chứng bệnh thối nõn do nấm Fusarium']
  },

  // 6. Meteorology & Weather
  'weather.get_current': {
    name: 'Thời tiết Nông nghiệp Hiện tại',
    icon: '🌤️',
    category: 'Meteorology',
    description: 'Lấy dữ liệu khí tượng thực tế tại tọa độ nông trường (nhiệt độ, độ ẩm không khí, bức xạ mặt trời, tốc độ gió, áp suất) từ Open-Meteo.',
    usage: 'Được gọi khi phân tích điều kiện môi trường tức thời hoặc làm đầu vào tính toán bốc thoát hơi nước.',
    details: 'Tích hợp Open-Meteo API với tọa độ chính xác của nông trường, quy đổi tốc độ gió chuẩn ở độ cao 2m (u2) theo công thức FAO-56.',
    parameters: 'farm_id (UUID), latitude (float), longitude (float)',
    examples: ['Thời tiết nông trại hiện tại thế nào?', 'Tốc độ gió và nhiệt độ ngoài trời']
  },

  'weather.get_forecast': {
    name: 'Dự báo Thời tiết Nông nghiệp 3-7 ngày',
    icon: '📅',
    category: 'Meteorology',
    description: 'Dự báo xác suất mưa, lượng mưa tích lũy (mm) và nhiệt độ cực trị trong 3 đến 7 ngày tới.',
    usage: 'Được gọi để hoãn lịch tưới nếu sắp có mưa lớn, giúp tiết kiệm chi phí và phòng ngừa nấm rễ Phytophthora.',
    details: 'Phân tích chuỗi dữ liệu dự báo theo giờ và theo ngày, đưa ra cảnh báo nguy cơ rửa trôi phân bón nếu lượng mưa dự kiến >= 20 mm/24h.',
    parameters: 'farm_id (UUID), days (int, mặc định 7)',
    examples: ['Tuần này có mưa không?', 'Dự báo thời tiết 3 ngày tới tại nông trường']
  },

  // 7. Communication & Alerts
  'notification.send': {
    name: 'Gửi Thông báo & Cảnh báo Nông trường',
    icon: '🔔',
    category: 'Communication',
    description: 'Gửi tin nhắn thông báo cảnh báo hoặc báo cáo tình trạng nông trại qua Email, SMS hoặc Webhook.',
    usage: 'Được gọi khi phát hiện sự cố nghiêm trọng (độ ẩm đất chạm ngưỡng chết cây, sâu bệnh bùng phát) hoặc khi hoàn thành xuất báo cáo.',
    details: 'Hỗ trợ định dạng HTML thông báo, phân cấp ưu tiên (High / Normal / Low) và ghi nhật ký kiểm toán (Audit Trail).',
    parameters: 'recipient (str), subject (str), message (str), priority (str)',
    examples: ['Gửi thông báo cảnh báo độ ẩm đất thấp cho quản lý', 'Gửi báo cáo tuần qua email']
  },

  // 8. Filesystem & Reports
  'filesystem.write_report': {
    name: 'Xuất & Lưu trữ Báo cáo Canh tác',
    icon: '📝',
    category: 'Reporting',
    description: 'Ghi và lưu trữ tệp báo cáo tổng hợp kỹ thuật, báo cáo tuần hoặc khuyến nghị nông học vào hệ thống lưu trữ.',
    usage: 'Được gọi khi người dùng yêu cầu "Xuất báo cáo tuần", "Lưu khuyến nghị tưới ra file".',
    details: 'Tạo file an toàn trong thư mục storage với metadata đầy đủ, hỗ trợ các định dạng Markdown, JSON, PDF và Excel (OpenPyXL).',
    parameters: 'filename (str), content (str), report_type (str)',
    examples: ['Xuất báo cáo nông trường tháng này', 'Lưu bảng phân tích tưới tiêu ra tệp']
  },

  'filesystem.read_file': {
    name: 'Đọc Tệp Dữ liệu Báo cáo',
    icon: '📄',
    category: 'Reporting',
    description: 'Đọc nội dung tệp báo cáo kỹ thuật, cấu hình hoặc dữ liệu lưu trữ đã được tạo trước đó.',
    usage: 'Được gọi khi AI Agent cần tham chiếu lại nội dung một báo cáo hoặc tệp nhật ký canh tác đã lưu.',
    details: 'Kiểm soát phạm vi truy cập nghiêm ngặt (Path Traversal Protection), chỉ cho phép đọc các file trong phạm vi storage được cấp phép.',
    parameters: 'file_path (str)',
    examples: ['Đọc nội dung báo cáo tuần trước', 'Kiểm tra tệp nhật ký canh tác']
  },

  'filesystem.list_reports': {
    name: 'Liệt kê Danh mục Báo cáo',
    icon: '🗂️',
    category: 'Reporting',
    description: 'Liệt kê danh sách toàn bộ các tệp báo cáo canh tác và phân tích nông nghiệp hiện có trong hệ thống.',
    usage: 'Được gọi khi người dùng muốn xem danh sách các báo cáo đã tạo.',
    details: 'Trả về danh sách tệp kèm dung lượng, ngày tạo, định dạng và tác giả.',
    parameters: 'farm_id (UUID, optional)',
    examples: ['Hiển thị các báo cáo đã xuất gần đây', 'Có những file báo cáo nào trong hệ thống?']
  },

  // 9. Information Retrieval (Web Fallback)
  'web.search': {
    name: 'Tìm kiếm Web Mở rộng (DuckDuckGo Fallback)',
    icon: '🌐',
    category: 'Information Retrieval',
    description: 'Tìm kiếm thông tin kỹ thuật bổ sung trên Internet khi cơ sở tri thức nội bộ chưa có tài liệu tương ứng.',
    usage: 'CHỈ ĐƯỢC PHÉP gọi sau khi `knowledge.search` không tìm thấy thông tin hoặc dưới ngưỡng tin cậy (Strict Fallback Rule).',
    details: 'Gửi truy vấn an toàn đến DuckDuckGo API, trích xuất đoạn tóm tắt chất lượng cao và ghi chú nguồn tham khảo công khai cho người dùng.',
    parameters: 'query (str), max_results (int, mặc định 3)',
    examples: ['Tìm kiếm giá bán dứa MD2 trên thị trường xuất khẩu hôm nay', 'Tra cứu tiêu chuẩn xuất khẩu dứa sang thị trường EU']
  },

  // 10. System & Meta Tools
  'system.request_tool_creation': {
    name: 'Yêu cầu Mở rộng / Tạo Công cụ Mới',
    icon: '🛠️',
    category: 'System & Meta',
    description: 'Gửi yêu cầu đến hệ thống quản trị khi người dùng cần một tác vụ mà bộ công cụ hiện tại chưa hỗ trợ.',
    usage: 'Được gọi khi AI Agent nhận diện một nhu cầu nghiệp vụ mới vượt ngoài 19 công cụ có sẵn, tuyệt đối không tự bịa công cụ (No Hallucination).',
    details: 'Tạo phiếu yêu cầu tích hợp công cụ (Tool Proposal Ticket) lưu vào hàng đợi đánh giá của kỹ sư hệ thống.',
    parameters: 'tool_name (str), purpose (str), required_inputs (dict)',
    examples: ['Tôi muốn tính toán thuế xuất khẩu dứa sang Nhật Bản']
  },

  // 11. Predictive AI Models
  'forecast.predict_yield': {
    name: 'Dự báo Sản lượng Thu hoạch (XGBoost AI)',
    icon: '📈',
    category: 'Predictive AI',
    description: 'Dự báo năng suất và sản lượng thu hoạch quả dứa MD2 (tấn/ha) dựa trên mô hình Machine Learning XGBoost.',
    usage: 'Được gọi khi người dùng hỏi "Lô dứa này dự kiến thu hoạch bao nhiêu tấn?", "Dự báo năng suất vụ mùa".',
    details: 'Đầu vào gồm mật độ trồng (cây/ha), tuổi cây, tổng nhiệt tích lũy (GDD), lượng phân bón NPK và chỉ số NDVI viễn thám.',
    parameters: 'farm_id (UUID), batch_id (str), plant_density (int)',
    examples: ['Dự báo sản lượng thu hoạch cho lô dứa MD2', 'Năng suất ước tính của vụ dứa hiện tại']
  },

  'forecast.predict_environment': {
    name: 'Dự báo Vi khí hậu Nhà màng (LSTM Time-series)',
    icon: '🌡️',
    category: 'Predictive AI',
    description: 'Dự báo biến động nhiệt độ và độ ẩm trong nhà màng trong 6-24 giờ tới bằng mạng nơ-ron hồi quy LSTM.',
    usage: 'Được gọi khi người dùng muốn dự đoán xu hướng sốc nhiệt hoặc đọng sương trong nhà màng.',
    details: 'Phân tích dữ liệu chuỗi thời gian 48 giờ trước để dự báo xu thế vi khí hậu, phục vụ việc đóng/mở lưới cắt nắng hoặc quạt thông gió.',
    parameters: 'device_id (str), hours_ahead (int, 6-24)',
    examples: ['Dự báo nhiệt độ trong nhà màng đêm nay', 'Xu hướng độ ẩm trong 12 giờ tới']
  },

  // 12. Traceability & QR Code
  'qr.generate': {
    name: 'Tạo Mã QR Truy xuất Nguồn gốc (Traceability)',
    icon: '🏷️',
    category: 'Traceability',
    description: 'Tạo mã QR Code chuẩn hóa liên kết đến trang công khai truy xuất nguồn gốc lô dứa MD2 (Public Traceability Page).',
    usage: 'Được gọi khi đóng gói lô quả xuất khẩu hoặc khi người dùng yêu cầu "Tạo mã QR cho lô dứa B1".',
    details: 'Sinh mã QR hình ảnh PNG/SVG chứa liên kết mã hóa thông tin nhật ký bón phân, phun thuốc, kiểm nghiệm dư lượng và ngày thu hoạch.',
    parameters: 'data (str), title (str, optional), box_size (int)',
    examples: ['Tạo mã QR truy xuất nguồn gốc cho lô dứa thu hoạch', 'Sinh mã QR cho thiết bị cảm biến']
  },

  // --- Aliases & Sub-modules (Backward Compatibility) ---
  'thingsboard.telemetry': {
    name: 'Truy xuất Cảm biến IoT (Alias)',
    icon: '📡',
    category: 'IoT Telemetry',
    description: 'Bí danh trỏ về database.query_sensors để tương thích với các tài liệu cũ.',
    usage: 'Được gọi khi tham chiếu mã cũ thingsboard.telemetry.',
    details: 'Đồng bộ tự động với database.query_sensors.'
  },
  'weather.current': {
    name: 'Thời tiết Nông nghiệp Hiện tại (Alias)',
    icon: '🌤️',
    category: 'Meteorology',
    description: 'Bí danh trỏ về weather.get_current.',
    usage: 'Được gọi khi tham chiếu mã cũ weather.current.',
    details: 'Đồng bộ tự động với weather.get_current.'
  },
  'weather.forecast': {
    name: 'Dự báo Thời tiết (Alias)',
    icon: '📅',
    category: 'Meteorology',
    description: 'Bí danh trỏ về weather.get_forecast.',
    usage: 'Được gọi khi tham chiếu mã cũ weather.forecast.',
    details: 'Đồng bộ tự động với weather.get_forecast.'
  },
  'iot.actuation_control': {
    name: 'Điều khiển Thiết bị (Alias)',
    icon: '⚡',
    category: 'IoT Actuation',
    description: 'Bí danh trỏ về device.control.',
    usage: 'Được gọi khi tham chiếu mã cũ iot.actuation_control.',
    details: 'Đồng bộ tự động với device.control.'
  },
  'fao56.calculate_et0': {
    name: 'Tính bốc thoát hơi nước ET0 (Sub-module)',
    icon: '💧',
    category: 'Agronomy / FAO-56',
    description: 'Thuật toán con trong irrigation.analyze_need để tính ET0 tham chiếu.',
    usage: 'Được tích hợp tự động trong công cụ irrigation.analyze_need.',
    details: 'Chuẩn FAO-56 Penman-Monteith với xử lý bức xạ Hargreaves-Samani.'
  },
  'fao56.calculate_irrigation': {
    name: 'Tính toán Lịch tưới & Nhu cầu nước (Sub-module)',
    icon: '🌱',
    category: 'Agronomy / FAO-56',
    description: 'Thuật toán con trong irrigation.analyze_need để tính Inet, Igross và thời gian chạy bơm.',
    usage: 'Được tích hợp tự động trong công cụ irrigation.analyze_need.',
    details: 'Đánh giá độ suy giảm độ ẩm vùng rễ Dr so với RAW (p=0.60).'
  },
  'fao56.crop_coefficient': {
    name: 'Tra cứu Hệ số Cây trồng Kc (Sub-module)',
    icon: '🍍',
    category: 'Agronomy / FAO-56',
    description: 'Bảng tra cứu hệ số Kc dứa MD2 (0.30 - 0.50) theo chu kỳ sinh trưởng.',
    usage: 'Được tích hợp tự động trong công cụ irrigation.analyze_need.',
    details: 'Phù hợp đặc tính quang hợp CAM của dứa MD2 và màng phủ nilon đen.'
  }
};
