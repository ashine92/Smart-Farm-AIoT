/**
 * MCP Tool Vietnamese Localization & Metadata Dictionary
 * 
 * Provides centralized Vietnamese translations, capability explanations,
 * and category mapping for all Model Context Protocol (MCP) tools in Smart Farm AIoT.
 * 
 * NOTE: Strictly preserves original machine-readable tool identifiers (e.g. 'irrigation.analyze_need')
 * to ensure zero modification to the MCP Tool calling contract and JSON-RPC payloads.
 */

export const MCP_TOOL_DICTIONARY = {
  // =========================================================================
  // 1. IOT TELEMETRY & DEVICE MANAGEMENT (6 Tools)
  // =========================================================================
  'database.query_sensors': {
    displayName: 'Truy vấn Cảm biến Vi khí hậu & Đất',
    description: 'Truy xuất dữ liệu đo thời gian thực từ trạm quan trắc IoT (Nhiệt độ, Độ ẩm không khí, Độ ẩm đất % VWC, EC, pH, NPK).',
    category: 'Dữ liệu IoT & Cảm biến',
    provider: 'ThingsBoard Telemetry',
    capability: 'Đọc dữ liệu vi khí hậu mới nhất với bộ đệm cache đa tầng và phát hiện cảnh báo vượt ngưỡng an toàn.',
    isMutating: false,
  },
  'database.get_devices': {
    displayName: 'Tra cứu Danh sách Thiết bị IoT',
    description: 'Liệt kê danh sách các node cảm biến, van điện từ và tủ điều khiển bơm cùng trạng thái kết nối mạng (Heartbeat).',
    category: 'Quản lý Thiết bị IoT',
    provider: 'ThingsBoard Gateway',
    capability: 'Kiểm tra trạng thái trực tuyến / ngoại tuyến và lịch sử phản hồi cuối cùng của thiết bị.',
    isMutating: false,
  },
  'device.get_detail': {
    displayName: 'Chi tiết Cấu hình Thiết bị IoT',
    description: 'Xem chi tiết cấu hình phần cứng, địa chỉ Modbus RTU, tần suất gửi tin telemetry và metadata của một thiết bị cụ thể.',
    category: 'Quản lý Thiết bị IoT',
    provider: 'PostgreSQL Device Registry',
    capability: 'Truy xuất địa chỉ Modbus công nghiệp, phiên bản firmware và chu kỳ gửi dữ liệu.',
    isMutating: false,
  },
  'pump.get_history': {
    displayName: 'Nhật ký Vận hành Máy bơm Tưới',
    description: 'Truy xuất lịch sử vận hành bật/tắt của máy bơm tưới, thời gian chạy và ước tính thể tích nước đã tiêu thụ.',
    category: 'Quản lý Thiết bị IoT',
    provider: 'Audit Tool Executions',
    capability: 'Tổng hợp số lần chạy, thời lượng từng phiên và nhân lưu lượng bơm để tính thể tích nước (m3, lít).',
    isMutating: false,
  },
  'database.get_alarms': {
    displayName: 'Truy xuất Cảnh báo Sự cố & Ngưỡng Nguy cơ',
    description: 'Lấy danh sách các cảnh báo vi khí hậu đang hoạt động (hạn hán, ngập úng, pin trạm yếu, sốc nhiệt độ).',
    category: 'Giám sát & Cảnh báo',
    provider: 'ThingsBoard Rule Engine',
    capability: 'Phân loại mức độ nghiêm trọng (CRITICAL, WARNING, INFO) và gợi ý biện pháp xử lý nông học.',
    isMutating: false,
  },
  'device.control': {
    displayName: 'Điều khiển Bơm & Van (Khóa an toàn)',
    description: 'Thực thi lệnh bật/tắt thiết bị điều khiển vật lý (máy bơm, van điện từ) qua ThingsBoard RPC có bảo vệ chốt an toàn nông học.',
    category: 'Điều khiển Thiết bị IoT',
    provider: 'ThingsBoard RPC',
    capability: 'Khóa an toàn tự động chặn nếu độ ẩm đất >= 38% hoặc sắp có mưa lớn >= 15mm; tích hợp timer tự ngắt chống ngập.',
    isMutating: true,
  },

  // =========================================================================
  // 2. AGRONOMY & COMPUTER VISION AI (3 Tools)
  // =========================================================================
  'classify_pineapple_disease': {
    displayName: 'Chẩn đoán Bệnh hại Dứa MD2 (Edge Impulse AI)',
    description: 'Chẩn đoán 4 nhóm bệnh hại trên dứa MD2 (Fusarium - Thối nõn, Healthy - Khỏe mạnh, Leaf Blight - Cháy lá, Mealybug Wilt - Héo đỏ rệp sáp) qua mô hình CNN Edge Impulse Docker.',
    category: 'Thị giác Máy tính & AI',
    provider: 'Edge Impulse Container',
    capability: 'Suy luận phân loại ảnh trong < 50ms, bảo toàn điểm xác suất tự tin và tự động kích hoạt truy xuất RAG khi có độ bất định.',
    isMutating: false,
  },
  'irrigation.analyze_need': {
    displayName: 'Phân tích Nhu cầu Tưới FAO-56 (Dứa MD2)',
    description: 'Tính toán cân bằng nước vùng rễ, mức bốc thoát hơi nước ETo/ETc và khuyến nghị thời gian chạy bơm tưới nhỏ giọt theo chuẩn FAO-56 Penman-Monteith.',
    category: 'Nông học & Tưới tiêu',
    provider: 'FAO-56 pyfao56 Engine',
    capability: 'Mô phỏng cân bằng ẩm tầng rễ dứa MD2, tra cứu hệ số Kc (0.30 - 0.50) và dự báo lượng mưa 48h để tối ưu chu kỳ tưới.',
    isMutating: false,
  },
  'forecast.predict_environment': {
    displayName: 'Dự báo Vi khí hậu Từng giờ (Open-Meteo)',
    description: 'Dự báo biến động nhiệt độ và độ ẩm không khí theo từng giờ trong 24 - 72 giờ tới tại tọa độ GPS của trang trại từ Open-Meteo API, tích hợp đánh giá rủi ro nông học MD2.',
    category: 'Mô hình Dự báo Khí tượng',
    provider: 'Open-Meteo Hourly API',
    capability: 'Cảnh báo sớm nguy cơ sốc nhiệt (>32°C), quá lạnh (<20°C) hoặc không khí khô hanh (RH < 55%).',
    isMutating: false,
  },

  // =========================================================================
  // 3. METEOROLOGY & WEATHER (2 Tools)
  // =========================================================================
  'weather.get_current': {
    displayName: 'Thời tiết Nông nghiệp Tức thời',
    description: 'Lấy dữ liệu khí tượng quan trắc tại tọa độ nông trường (nhiệt độ, độ ẩm, bức xạ mặt trời, áp suất, tốc độ gió u2).',
    category: 'Khí tượng & Dự báo',
    provider: 'Open-Meteo API',
    capability: 'Cung cấp thông số khí quyển đầu vào trực tiếp cho thuật toán FAO-56 Penman-Monteith.',
    isMutating: false,
  },
  'weather.get_forecast': {
    displayName: 'Dự báo Thời tiết 1 - 7 ngày',
    description: 'Dự báo xác suất mưa, lượng mưa tích lũy (mm) và nhiệt độ cực trị trong 1 đến 7 ngày tới tại nông trường.',
    category: 'Khí tượng & Dự báo',
    provider: 'Open-Meteo API',
    capability: 'Hỗ trợ hoãn tưới đón mưa để tiết kiệm chi phí điện năng và bảo vệ bộ rễ chống thối nấm Phytophthora.',
    isMutating: false,
  },

  // =========================================================================
  // 4. VIETGAP CULTIVATION LOGS - TCVN 11892-1:2026 (4 Tools)
  // =========================================================================
  'vietgap.get_form': {
    displayName: 'Cấu trúc Biểu mẫu VietGAP Phụ lục C',
    description: 'Truy xuất cấu trúc bảng biểu và danh sách cột bắt buộc theo TCVN 11892-1:2026 Phụ lục C (C1: Vật tư đầu vào, C2: Bón phân, C3: Thuốc BVTV, C4: Thu hoạch & tiêu thụ).',
    category: 'Nhật ký Canh tác VietGAP',
    provider: 'VietGAP Core Engine',
    capability: 'Định nghĩa chuẩn cấu trúc 2 tầng tiêu đề, trường bắt buộc và quy chuẩn pháp lý.',
    isMutating: false,
  },
  'vietgap.create_draft': {
    displayName: 'Tạo Bản ghi Nháp Nhật ký VietGAP',
    icon: '✍️',
    description: 'Trích xuất thực thể từ lời nói của người dùng, kiểm tra tính hợp lệ theo TCVN 11892-1:2026, tạo bản ghi nháp (Draft) và cấp confirmation_token.',
    category: 'Nhật ký Canh tác VietGAP',
    provider: 'VietGAP Core Engine',
    capability: 'Cơ chế Human-in-the-Loop tạo preview và token xác nhận trước khi lưu cố định vào sổ.',
    isMutating: true,
  },
  'vietgap.confirm_record': {
    displayName: 'Lưu Chính thức Nhật ký VietGAP',
    description: 'Xác nhận ghi chính thức bản ghi VietGAP đã được duyệt vào cơ sở dữ liệu kiểm toán sau khi người dùng phê duyệt.',
    category: 'Nhật ký Canh tác VietGAP',
    provider: 'VietGAP Core Engine',
    capability: 'Lưu vết kiểm toán cố định với dấu thời gian hệ thống persisted_at phục vụ thanh tra.',
    isMutating: true,
  },
  'vietgap.check_completeness': {
    displayName: 'Kiểm tra Tính Đầy đủ Hồ sơ VietGAP',
    description: 'Kiểm tra mức độ đầy đủ của hồ sơ nhật ký mùa vụ trên toàn bộ 4 biểu mẫu C1 - C4 theo chuẩn TCVN 11892-1:2026.',
    category: 'Nhật ký Canh tác VietGAP',
    provider: 'VietGAP Core Engine',
    capability: 'Rà soát chéo các biểu mẫu, chấm điểm hoàn thiện % và chỉ ra các thiếu sót cần bổ sung.',
    isMutating: false,
  },

  // =========================================================================
  // 5. KNOWLEDGE BASE, RAG & DOCUMENT INTELLIGENCE (4 Tools)
  // =========================================================================
  'knowledge.search': {
    displayName: 'Tra cứu Cơ sở Tri thức (Hybrid RAG)',
    description: 'Tìm kiếm ngữ nghĩa kết hợp từ khóa (Dense BGE-M3 + Sparse BM25) trong cẩm nang kỹ thuật dứa MD2 đã thẩm định.',
    category: 'Cơ sở Tri thức & RAG',
    provider: 'Qdrant Vector DB',
    capability: 'Truy xuất tài liệu nông nghiệp chuẩn VietGAP với trích dẫn minh bạch tên tài liệu và số trang.',
    isMutating: false,
  },
  'table.query': {
    displayName: 'Truy vấn Bảng Biểu Kỹ thuật Nông nghiệp',
    description: 'Truy vấn và tính toán số liệu bảng biểu kỹ thuật một cách XÁC ĐỊNH (LOOKUP, SUM, AVG, MIN, MAX, COMPARE) không qua suy đoán của LLM.',
    category: 'Cơ sở Tri thức & RAG',
    provider: 'Table QA Engine',
    capability: 'Trích xuất giá trị ô chính xác tuyệt đối kèm bounding box, tên bảng và số trang tài liệu nguồn.',
    isMutating: false,
  },
  'toc.query': {
    displayName: 'Điều hướng Mục lục Tài liệu Kỹ thuật',
    description: 'Tra cứu vị trí chương, mục, tiểu mục và số trang trong Mục lục (Table of Contents) của tài liệu kỹ thuật để định hướng nhanh.',
    category: 'Cơ sở Tri thức & RAG',
    provider: 'Document Intelligence',
    capability: 'Duyệt cây mục lục phân cấp, trả về số hiệu mục và khoảng số trang để lật xem nhanh.',
    isMutating: false,
  },
  'document.get': {
    displayName: 'Chi tiết Tài liệu Tri thức & Bằng chứng Chunks',
    description: 'Lấy metadata tài liệu tri thức kèm tùy chọn trích xuất luôn các đoạn phân đoạn (chunks) làm bằng chứng trích dẫn trong 1 lần gọi duy nhất.',
    category: 'Cơ sở Tri thức & RAG',
    provider: 'Knowledge Base DB',
    capability: 'Hợp nhất metadata và trích xuất chứng cứ chunks (heading, section_path, text_preview) tối ưu 1 round-trip.',
    isMutating: false,
  },

  // =========================================================================
  // 6. REPORTING & EXECUTIVE SUMMARY (1 Tool)
  // =========================================================================
  'report.generate': {
    displayName: 'Khởi tạo Báo cáo Nông trại Trực quan',
    description: 'Khởi tạo báo cáo vận hành nông nghiệp dưới dạng Markdown hiển thị trực quan ngay trên khung chat, đồng thời cung cấp đường link tải về (Markdown/PDF/Excel).',
    category: 'Báo cáo & Tổng hợp',
    provider: 'Report Service',
    capability: 'Kết xuất báo cáo trực quan dạng bảng biểu/thẻ trong chat, tự động tạo tệp lưu trữ và sinh download_url.',
    isMutating: true,
  },

  // =========================================================================
  // 7. NOTIFICATIONS & ALERTS (3 Tools)
  // =========================================================================
  'notification.send': {
    displayName: 'Gửi Thông báo Khẩn cấp',
    description: 'Gửi email, tin nhắn thông báo hoặc webhook cho nhân sự phụ trách khi xảy ra sự cố nghiêm trọng.',
    category: 'Thông báo & Liên lạc',
    provider: 'Notification Service',
    capability: 'Hỗ trợ mẫu email HTML, phân cấp ưu tiên và lưu vết kiểm toán (Audit Trail).',
    isMutating: true,
  },
  'notification.list': {
    displayName: 'Danh sách Thông báo Người dùng',
    description: 'Tra cứu danh sách thông báo và cảnh báo sự cố gửi cho tài khoản người dùng hiện tại.',
    category: 'Thông báo & Liên lạc',
    provider: 'Notification Service',
    capability: 'Lọc thông báo chưa đọc, hiển thị thời điểm tạo và mức độ nghiêm trọng.',
    isMutating: false,
  },
  'notification.mark_read': {
    displayName: 'Đánh dấu Đã đọc Thông báo',
    description: 'Cập nhật trạng thái một thông báo trong hệ thống là đã đọc.',
    category: 'Thông báo & Liên lạc',
    provider: 'Notification Service',
    capability: 'Đánh dấu is_read=true để xóa cờ thông báo chưa đọc trên giao diện người dùng.',
    isMutating: true,
  },

  // =========================================================================
  // 8. FARM & USER ADMINISTRATION (5 Tools)
  // =========================================================================
  'farm.list': {
    displayName: 'Danh sách Nông trại Quản lý',
    description: 'Liệt kê danh sách các trang trại mà tài khoản người dùng hiện tại có quyền truy cập theo phân quyền RBAC.',
    category: 'Quản trị Trang trại & Nhân sự',
    provider: 'Farm Repository',
    capability: 'Bảo vệ cách ly dữ liệu đa người dùng (Multi-tenant), hỗ trợ phân trang SQL.',
    isMutating: false,
  },
  'farm.get': {
    displayName: 'Chi tiết Nông trại & Vị trí GPS',
    description: 'Lấy thông tin chi tiết của một trang trại (diện tích, mô tả, loại cây trồng) kèm tọa độ GPS (kinh độ, vĩ độ) và trạng thái cấu hình vị trí.',
    category: 'Quản trị Trang trại & Nhân sự',
    provider: 'Farm Repository',
    capability: 'Hợp nhất lấy thông tin trang trại và tọa độ WGS84 phục vụ dự báo khí tượng.',
    isMutating: false,
  },
  'farm_location_update': {
    displayName: 'Cập nhật Tọa độ GPS Nông trại',
    description: 'Cập nhật tọa độ GPS (vĩ độ, kinh độ) cho trang trại và tự động làm mới bộ nhớ đệm thời tiết Open-Meteo.',
    category: 'Quản trị Trang trại & Nhân sự',
    provider: 'Farm Repository',
    capability: 'Yêu cầu quyền farm.manage; tự động làm mới cache thời tiết theo vị trí mới.',
    isMutating: true,
  },
  'user.list': {
    displayName: 'Danh sách Nhân sự Nông trường',
    description: 'Liệt kê danh sách tài khoản người dùng, kỹ thuật viên hoặc công nhân nông trường trong hệ thống.',
    category: 'Quản trị Trang trại & Nhân sự',
    provider: 'User Repository',
    capability: 'Chỉ đọc an toàn, hỗ trợ lọc theo vai trò (role) và trạng thái hoạt động.',
    isMutating: false,
  },
  'user.get': {
    displayName: 'Hồ sơ Chi tiết Nhân sự',
    description: 'Xem chi tiết hồ sơ tài khoản người dùng, vai trò phân quyền và danh sách nông trại được phân công.',
    category: 'Quản trị Trang trại & Nhân sự',
    provider: 'User Repository',
    capability: 'Truy xuất vai trò RBAC, email và danh sách trang trại được ủy quyền.',
    isMutating: false,
  },

  // =========================================================================
  // 9. SYSTEM DYNAMIC SEARCH & CONTROLLED WEB (2 Tools)
  // =========================================================================
  'system.search_tools': {
    displayName: 'Tìm kiếm Công cụ Hệ thống (Dynamic Selection)',
    description: 'Khám phá và tra cứu ngữ nghĩa các công cụ trong catalog khi hệ thống kích hoạt chế độ nạp động (Dynamic Tool Selection).',
    category: 'Tìm kiếm & Công cụ Động',
    provider: 'MCP Registry Search',
    capability: 'Tìm kiếm ngữ nghĩa danh mục tool khi cần tiết kiệm context window cho mô hình.',
    isMutating: false,
  },
  'web.search': {
    displayName: 'Tìm kiếm Web Có kiểm soát (Controlled Web Search)',
    description: 'Tìm kiếm thông tin động trên Internet (giá cả thị trường, thời tiết vĩ mô, văn bản chính sách mới) với bộ lọc an toàn nông nghiệp nghiêm ngặt.',
    category: 'Tìm kiếm & Công cụ Động',
    provider: 'DuckDuckGo Engine',
    capability: 'Ưu tiên tên miền chính thống (.gov.vn, .edu.vn, fao.org); tự động chặn tra cứu liều lượng thuốc BVTV mở.',
    isMutating: false,
  },

  // =========================================================================
  // 9. GOOGLE DRIVE OFFICIAL MCP SERVER (drivemcp.googleapis.com)
  // =========================================================================
  'search_files': {
    displayName: 'Tìm kiếm Tệp tin Google Drive',
    description: 'Tìm kiếm tài liệu, bảng tính Google Sheets và tệp PDF nghiên cứu nông học trong Google Drive theo từ khóa hoặc câu truy vấn ngữ nghĩa.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Lọc tệp tin theo tên, định dạng MIME và nội dung văn bản trên máy chủ drivemcp.googleapis.com.',
    isMutating: false,
  },
  'gdrive-search-files': {
    displayName: 'Tìm kiếm Tệp tin Google Drive',
    description: 'Tìm kiếm tài liệu, bảng tính Google Sheets và tệp PDF nghiên cứu nông học trong Google Drive theo từ khóa hoặc câu truy vấn ngữ nghĩa.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Lọc tệp tin theo tên, định dạng MIME và nội dung văn bản trên máy chủ drivemcp.googleapis.com.',
    isMutating: false,
  },
  'read_file_content': {
    displayName: 'Đọc Nội dung Tệp Google Drive',
    description: 'Trích xuất và đọc nội dung văn bản thô từ tài liệu Google Docs, bảng tính Google Sheets hoặc tệp PDF nông nghiệp.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Tự động chuyển đổi tài liệu Google Workspace sang định dạng văn bản để cung cấp ngữ cảnh cho AI Agent.',
    isMutating: false,
  },
  'gdrive-read-file-content': {
    displayName: 'Đọc Nội dung Tệp Google Drive',
    description: 'Trích xuất và đọc nội dung văn bản thô từ tài liệu Google Docs, bảng tính Google Sheets hoặc tệp PDF nông nghiệp.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Tự động chuyển đổi tài liệu Google Workspace sang định dạng văn bản để cung cấp ngữ cảnh cho AI Agent.',
    isMutating: false,
  },
  'get_file_metadata': {
    displayName: 'Lấy Siêu dữ liệu Tệp Google Drive',
    description: 'Xem thông tin chi tiết của tệp tin bao gồm kích thước, định dạng MIME, thời gian sửa đổi gần nhất và quyền sở hữu.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Hỗ trợ kiểm tra phiên bản mới nhất của quy trình canh tác hoặc bảng số liệu thí nghiệm.',
    isMutating: false,
  },
  'gdrive-get-file-metadata': {
    displayName: 'Lấy Siêu dữ liệu Tệp Google Drive',
    description: 'Xem thông tin chi tiết của tệp tin bao gồm kích thước, định dạng MIME, thời gian sửa đổi gần nhất và quyền sở hữu.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Hỗ trợ kiểm tra phiên bản mới nhất của quy trình canh tác hoặc bảng số liệu thí nghiệm.',
    isMutating: false,
  },
  'list_folder_contents': {
    displayName: 'Duyệt Thư mục Google Drive',
    description: 'Liệt kê danh sách tất cả các thư mục con và tệp tin chứa bên trong một thư mục cụ thể trên Google Drive.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Điều hướng cây thư mục lưu trữ tài liệu kỹ thuật theo lô nông trường hoặc mùa vụ.',
    isMutating: false,
  },
  'gdrive-list-folder-contents': {
    displayName: 'Duyệt Thư mục Google Drive',
    description: 'Liệt kê danh sách tất cả các thư mục con và tệp tin chứa bên trong một thư mục cụ thể trên Google Drive.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Điều hướng cây thư mục lưu trữ tài liệu kỹ thuật theo lô nông trường hoặc mùa vụ.',
    isMutating: false,
  },
  'get_file_permissions': {
    displayName: 'Kiểm tra Quyền Truy cập Tệp Drive',
    description: 'Kiểm tra danh sách người dùng được chia sẻ quyền xem/chỉnh sửa và vai trò truy cập đối với tệp tin trên Google Drive.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Xác thực an toàn thông tin và quyền hạn truy cập tài liệu canh tác nội bộ.',
    isMutating: false,
  },
  'gdrive-get-file-permissions': {
    displayName: 'Kiểm tra Quyền Truy cập Tệp Drive',
    description: 'Kiểm tra danh sách người dùng được chia sẻ quyền xem/chỉnh sửa và vai trò truy cập đối với tệp tin trên Google Drive.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Xác thực an toàn thông tin và quyền hạn truy cập tài liệu canh tác nội bộ.',
    isMutating: false,
  },
  'list_recent_files': {
    displayName: 'Liệt kê Tệp tin Truy cập Gần đây',
    description: 'Liệt kê danh sách các tệp tin và báo cáo được mở hoặc chỉnh sửa gần đây nhất trên Google Drive của người dùng.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Nhanh chóng nắm bắt tài liệu kỹ thuật hoặc bảng ghi nhận nhật ký vừa được cập nhật.',
    isMutating: false,
  },
  'gdrive-list-recent-files': {
    displayName: 'Liệt kê Tệp tin Truy cập Gần đây',
    description: 'Liệt kê danh sách các tệp tin và báo cáo được mở hoặc chỉnh sửa gần đây nhất trên Google Drive của người dùng.',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Nhanh chóng nắm bắt tài liệu kỹ thuật hoặc bảng ghi nhận nhật ký vừa được cập nhật.',
    isMutating: false,
  },
  'create_file': {
    displayName: 'Tạo Tệp Mới trên Google Drive',
    description: 'Tạo tài liệu mới hoặc tải tệp báo cáo canh tác lên thư mục chỉ định trong Google Drive (Có tác động ghi dữ liệu).',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Tự động đồng bộ báo cáo nông học và khuyến nghị tưới tiêu lên đám mây của nông trường.',
    isMutating: true,
  },
  'gdrive-create-file': {
    displayName: 'Tạo Tệp Mới trên Google Drive',
    description: 'Tạo tài liệu mới hoặc tải tệp báo cáo canh tác lên thư mục chỉ định trong Google Drive (Có tác động ghi dữ liệu).',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Tự động đồng bộ báo cáo nông học và khuyến nghị tưới tiêu lên đám mây của nông trường.',
    isMutating: true,
  },
  'copy_file': {
    displayName: 'Sao chép Tệp trên Google Drive',
    description: 'Tạo bản sao của tài liệu mẫu quy trình VietGAP hoặc bảng tính tiêu chuẩn trên Google Drive (Có tác động ghi dữ liệu).',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Nhân bản biểu mẫu canh tác hoặc báo cáo định kỳ mà không ảnh hưởng tệp gốc.',
    isMutating: true,
  },
  'gdrive-copy-file': {
    displayName: 'Sao chép Tệp trên Google Drive',
    description: 'Tạo bản sao của tài liệu mẫu quy trình VietGAP hoặc bảng tính tiêu chuẩn trên Google Drive (Có tác động ghi dữ liệu).',
    category: 'Google Drive',
    provider: 'Google Drive MCP Server',
    capability: 'Nhân bản biểu mẫu canh tác hoặc báo cáo định kỳ mà không ảnh hưởng tệp gốc.',
    isMutating: true,
  },

  // =========================================================================
  // 10. NOTION OFFICIAL HOSTED MCP SERVER (65 Official Tools)
  // =========================================================================
  // 10.1 Tìm kiếm & Điều hướng Không gian làm việc
  'notion_search': {
    displayName: 'Tìm kiếm Trang & Cơ sở dữ liệu (notion-search)',
    description: 'Tìm kiếm các trang, cơ sở dữ liệu và người dùng trong không gian làm việc Notion theo từ khóa hoặc câu truy vấn có bộ lọc.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Truy vấn các trang và cơ sở dữ liệu mà tích hợp Notion được người dùng chia sẻ quyền truy cập.',
    isMutating: false,
  },
  'notion-search': {
    displayName: 'Tìm kiếm Trang & Cơ sở dữ liệu (notion-search)',
    description: 'Tìm kiếm các trang, cơ sở dữ liệu và người dùng trong không gian làm việc Notion theo từ khóa hoặc câu truy vấn có bộ lọc.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Truy vấn các trang và cơ sở dữ liệu mà tích hợp Notion được người dùng chia sẻ quyền truy cập.',
    isMutating: false,
  },
  'notion_memory_search': {
    displayName: 'Tìm kiếm Bộ nhớ Ngữ cảnh (notion-memory-search)',
    description: 'Tìm kiếm các thông tin ghi nhớ ngữ cảnh, sở thích, sửa đổi và quyết định mà các Agent đã lưu trong các phiên làm việc trước trên Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất các đoạn ký ức phù hợp nhất để duy trì tính liên tục của ngữ cảnh hỗ trợ ra quyết định.',
    isMutating: false,
  },
  'notion-memory-search': {
    displayName: 'Tìm kiếm Bộ nhớ Ngữ cảnh (notion-memory-search)',
    description: 'Tìm kiếm các thông tin ghi nhớ ngữ cảnh, sở thích, sửa đổi và quyết định mà các Agent đã lưu trong các phiên làm việc trước trên Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất các đoạn ký ức phù hợp nhất để duy trì tính liên tục của ngữ cảnh hỗ trợ ra quyết định.',
    isMutating: false,
  },
  'notion_fetch': {
    displayName: 'Truy xuất Chi tiết Thực thể Notion (notion-fetch)',
    description: 'Lấy thông tin chi tiết về một thực thể trong Notion (trang, cơ sở dữ liệu, nguồn dữ liệu hoặc chế độ xem đã lưu) bằng URL hoặc ID.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất cấu trúc văn bản Markdown chuẩn Notion, siêu dữ liệu chỉnh sửa và đường dẫn phân cấp.',
    isMutating: false,
  },
  'notion-fetch': {
    displayName: 'Truy xuất Chi tiết Thực thể Notion (notion-fetch)',
    description: 'Lấy thông tin chi tiết về một thực thể trong Notion (trang, cơ sở dữ liệu, nguồn dữ liệu hoặc chế độ xem đã lưu) bằng URL hoặc ID.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất cấu trúc văn bản Markdown chuẩn Notion, siêu dữ liệu chỉnh sửa và đường dẫn phân cấp.',
    isMutating: false,
  },
  'notion_list_page_backlinks': {
    displayName: 'Liệt kê Liên kết Ngược Trỏ đến Trang (notion-list-page-backlinks)',
    description: 'Liệt kê các trang khác trong Workspace có chứa liên kết hoặc nhắc đến (mention) trang chỉ định.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đánh giá mức độ ảnh hưởng của quy trình canh tác đối với các kế hoạch liên quan.',
    isMutating: false,
  },
  'notion-list-page-backlinks': {
    displayName: 'Liệt kê Liên kết Ngược Trỏ đến Trang (notion-list-page-backlinks)',
    description: 'Liệt kê các trang khác trong Workspace có chứa liên kết hoặc nhắc đến (mention) trang chỉ định.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đánh giá mức độ ảnh hưởng của quy trình canh tác đối với các kế hoạch liên quan.',
    isMutating: false,
  },
  'notion_list_private_pages': {
    displayName: 'Liệt kê Trang Riêng tư (notion-list-private-pages)',
    description: 'Liệt kê danh sách các trang thuộc khu vực cá nhân riêng tư của người dùng được tích hợp cấp quyền.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xem nhanh các tài liệu nháp cá nhân trước khi phát hành ra không gian chung.',
    isMutating: false,
  },
  'notion-list-private-pages': {
    displayName: 'Liệt kê Trang Riêng tư (notion-list-private-pages)',
    description: 'Liệt kê danh sách các trang thuộc khu vực cá nhân riêng tư của người dùng được tích hợp cấp quyền.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xem nhanh các tài liệu nháp cá nhân trước khi phát hành ra không gian chung.',
    isMutating: false,
  },
  'notion_list_shared_pages': {
    displayName: 'Liệt kê Trang Chia sẻ Chung (notion-list-shared-pages)',
    description: 'Liệt kê danh sách các trang được chia sẻ chung trong toàn bộ không gian làm việc Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Định vị kho tài liệu quy chuẩn kỹ thuật và sổ tay nông nghiệp dùng chung.',
    isMutating: false,
  },
  'notion-list-shared-pages': {
    displayName: 'Liệt kê Trang Chia sẻ Chung (notion-list-shared-pages)',
    description: 'Liệt kê danh sách các trang được chia sẻ chung trong toàn bộ không gian làm việc Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Định vị kho tài liệu quy chuẩn kỹ thuật và sổ tay nông nghiệp dùng chung.',
    isMutating: false,
  },
  'notion_list_favorite_pages': {
    displayName: 'Liệt kê Trang Đánh dấu Yêu thích (notion-list-favorite-pages)',
    description: 'Liệt kê các trang tài liệu được người dùng gắn sao yêu thích (Favorites) để truy cập nhanh.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Truy xuất ngay các bảng chỉ số quan trọng hoặc quy trình canh tác thường dùng.',
    isMutating: false,
  },
  'notion-list-favorite-pages': {
    displayName: 'Liệt kê Trang Đánh dấu Yêu thích (notion-list-favorite-pages)',
    description: 'Liệt kê các trang tài liệu được người dùng gắn sao yêu thích (Favorites) để truy cập nhanh.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Truy xuất ngay các bảng chỉ số quan trọng hoặc quy trình canh tác thường dùng.',
    isMutating: false,
  },
  'notion_list_recent_pages': {
    displayName: 'Liệt kê Trang Truy cập Gần đây (notion-list-recent-pages)',
    description: 'Liệt kê danh sách các trang được xem hoặc chỉnh sửa gần nhất trong tài khoản Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nắm bắt các cập nhật nhật ký hoặc biên bản mới nhất trong ngày.',
    isMutating: false,
  },
  'notion-list-recent-pages': {
    displayName: 'Liệt kê Trang Truy cập Gần đây (notion-list-recent-pages)',
    description: 'Liệt kê danh sách các trang được xem hoặc chỉnh sửa gần nhất trong tài khoản Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nắm bắt các cập nhật nhật ký hoặc biên bản mới nhất trong ngày.',
    isMutating: false,
  },

  // 10.2 Quản lý Trang & Khối nội dung (Pages & Blocks)
  'notion_create_pages': {
    displayName: 'Tạo Trang Mới (notion-create-pages)',
    description: 'Tạo một hoặc nhiều trang Notion mới với thuộc tính, biểu tượng, ảnh bìa và khối nội dung chỉ định.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Tự động tạo các trang nhật ký nông hộ, quy trình VietGAP hoặc biên bản kiểm tra thực địa.',
    isMutating: true,
  },
  'notion-create-pages': {
    displayName: 'Tạo Trang Mới (notion-create-pages)',
    description: 'Tạo một hoặc nhiều trang Notion mới với thuộc tính, biểu tượng, ảnh bìa và khối nội dung chỉ định.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Tự động tạo các trang nhật ký nông hộ, quy trình VietGAP hoặc biên bản kiểm tra thực địa.',
    isMutating: true,
  },
  'notion_update_page': {
    displayName: 'Cập nhật Trang & Khối nội dung (notion-update-page)',
    description: 'Cập nhật các thuộc tính, nội dung khối, biểu tượng hoặc ảnh bìa của một trang Notion đã tồn tại.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Sửa đổi trạng thái, bổ sung kết quả kiểm tra hoặc cập nhật thông số sinh trưởng vào trang.',
    isMutating: true,
  },
  'notion-update-page': {
    displayName: 'Cập nhật Trang & Khối nội dung (notion-update-page)',
    description: 'Cập nhật các thuộc tính, nội dung khối, biểu tượng hoặc ảnh bìa của một trang Notion đã tồn tại.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Sửa đổi trạng thái, bổ sung kết quả kiểm tra hoặc cập nhật thông số sinh trưởng vào trang.',
    isMutating: true,
  },
  'notion_delete_pages': {
    displayName: 'Chuyển Trang vào Thùng rác (notion-delete-pages)',
    description: 'Di chuyển một hoặc nhiều trang Notion vào Thùng rác (Trash). Có thể khôi phục lại bằng công cụ restore_pages.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xóa an toàn các trang nháp hoặc tài liệu trùng lặp có thể hoàn tác.',
    isMutating: true,
  },
  'notion-delete-pages': {
    displayName: 'Chuyển Trang vào Thùng rác (notion-delete-pages)',
    description: 'Di chuyển một hoặc nhiều trang Notion vào Thùng rác (Trash). Có thể khôi phục lại bằng công cụ restore_pages.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xóa an toàn các trang nháp hoặc tài liệu trùng lặp có thể hoàn tác.',
    isMutating: true,
  },
  'notion_restore_pages': {
    displayName: 'Khôi phục Trang & Cơ sở dữ liệu (notion-restore-pages)',
    description: 'Khôi phục các trang hoặc cơ sở dữ liệu Notion từ Thùng rác trở lại vị trí lưu trữ ban đầu trước khi bị xóa.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Phục hồi dữ liệu bị xóa nhầm một cách nhanh chóng và an toàn.',
    isMutating: true,
  },
  'notion-restore-pages': {
    displayName: 'Khôi phục Trang & Cơ sở dữ liệu (notion-restore-pages)',
    description: 'Khôi phục các trang hoặc cơ sở dữ liệu Notion từ Thùng rác trở lại vị trí lưu trữ ban đầu trước khi bị xóa.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Phục hồi dữ liệu bị xóa nhầm một cách nhanh chóng và an toàn.',
    isMutating: true,
  },
  'notion_move_pages': {
    displayName: 'Di chuyển Trang (notion-move-pages)',
    description: 'Di chuyển các trang Notion đến một trang cha hoặc cơ sở dữ liệu đích khác trong cùng Workspace.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Sắp xếp lại cấu trúc phân cấp thư mục và lưu trữ tài liệu theo lô nông trường.',
    isMutating: true,
  },
  'notion-move-pages': {
    displayName: 'Di chuyển Trang (notion-move-pages)',
    description: 'Di chuyển các trang Notion đến một trang cha hoặc cơ sở dữ liệu đích khác trong cùng Workspace.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Sắp xếp lại cấu trúc phân cấp thư mục và lưu trữ tài liệu theo lô nông trường.',
    isMutating: true,
  },
  'notion_duplicate_page': {
    displayName: 'Nhân bản Trang (notion-duplicate-page)',
    description: 'Tạo một bản sao chính xác của trang Notion hiện có bao gồm tất cả các khối nội dung bên trong.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nhân bản nhanh biểu mẫu nhật ký nông vụ để áp dụng cho các lô canh tác mới.',
    isMutating: true,
  },
  'notion-duplicate-page': {
    displayName: 'Nhân bản Trang (notion-duplicate-page)',
    description: 'Tạo một bản sao chính xác của trang Notion hiện có bao gồm tất cả các khối nội dung bên trong.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nhân bản nhanh biểu mẫu nhật ký nông vụ để áp dụng cho các lô canh tác mới.',
    isMutating: true,
  },

  // 10.3 Cơ sở dữ liệu & Chế độ xem (Databases & Views)
  'notion_create_database': {
    displayName: 'Tạo Cơ sở dữ liệu Mới (notion-create-database)',
    description: 'Tạo một bảng cơ sở dữ liệu Notion mới với tiêu đề và định nghĩa các cột thuộc tính (Schema).',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Xây dựng cấu trúc bảng quản lý vật tư, theo dõi sâu bệnh hoặc lịch tưới phân.',
    isMutating: true,
  },
  'notion-create-database': {
    displayName: 'Tạo Cơ sở dữ liệu Mới (notion-create-database)',
    description: 'Tạo một bảng cơ sở dữ liệu Notion mới với tiêu đề và định nghĩa các cột thuộc tính (Schema).',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Xây dựng cấu trúc bảng quản lý vật tư, theo dõi sâu bệnh hoặc lịch tưới phân.',
    isMutating: true,
  },
  'notion_delete_databases': {
    displayName: 'Chuyển Cơ sở dữ liệu vào Thùng rác (notion-delete-databases)',
    description: 'Di chuyển cơ sở dữ liệu Notion vào Thùng rác (Trash). Có thể khôi phục lại khi cần thiết.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Xóa các bảng dữ liệu thử nghiệm hoặc không còn sử dụng.',
    isMutating: true,
  },
  'notion-delete-databases': {
    displayName: 'Chuyển Cơ sở dữ liệu vào Thùng rác (notion-delete-databases)',
    description: 'Di chuyển cơ sở dữ liệu Notion vào Thùng rác (Trash). Có thể khôi phục lại khi cần thiết.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Xóa các bảng dữ liệu thử nghiệm hoặc không còn sử dụng.',
    isMutating: true,
  },
  'notion_query_data_sources': {
    displayName: 'Truy vấn Nguồn Dữ liệu Notion (notion-query-data-sources)',
    description: 'Truy vấn, lọc và sắp xếp các hàng bản ghi từ một nguồn dữ liệu cơ sở dữ liệu Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Lọc theo điều kiện phân lô canh tác, ngưỡng sâu bệnh hoặc khoảng thời gian bón phân.',
    isMutating: false,
  },
  'notion-query-data-sources': {
    displayName: 'Truy vấn Nguồn Dữ liệu Notion (notion-query-data-sources)',
    description: 'Truy vấn, lọc và sắp xếp các hàng bản ghi từ một nguồn dữ liệu cơ sở dữ liệu Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Lọc theo điều kiện phân lô canh tác, ngưỡng sâu bệnh hoặc khoảng thời gian bón phân.',
    isMutating: false,
  },
  'notion_query_multiple_data_sources': {
    displayName: 'Truy vấn Đa Nguồn Dữ liệu (notion-query-multiple-data-sources)',
    description: 'Thực thi truy vấn đồng thời trên nhiều nguồn dữ liệu bảng trong cùng một yêu cầu.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Tổng hợp đối chiếu số liệu canh tác giữa bảng nhật ký tưới và bảng phân tích mẫu đất.',
    isMutating: false,
  },
  'notion-query-multiple-data-sources': {
    displayName: 'Truy vấn Đa Nguồn Dữ liệu (notion-query-multiple-data-sources)',
    description: 'Thực thi truy vấn đồng thời trên nhiều nguồn dữ liệu bảng trong cùng một yêu cầu.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Tổng hợp đối chiếu số liệu canh tác giữa bảng nhật ký tưới và bảng phân tích mẫu đất.',
    isMutating: false,
  },
  'notion_update_data_source': {
    displayName: 'Cập nhật Nguồn Dữ liệu (notion-update-data-source)',
    description: 'Cập nhật cấu hình hoặc định nghĩa thuộc tính của nguồn dữ liệu cơ sở dữ liệu trong Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Điều chỉnh trường thông tin thuộc tính nhằm đồng bộ với các tiêu chuẩn dữ liệu mới.',
    isMutating: true,
  },
  'notion-update-data-source': {
    displayName: 'Cập nhật Nguồn Dữ liệu (notion-update-data-source)',
    description: 'Cập nhật cấu hình hoặc định nghĩa thuộc tính của nguồn dữ liệu cơ sở dữ liệu trong Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Điều chỉnh trường thông tin thuộc tính nhằm đồng bộ với các tiêu chuẩn dữ liệu mới.',
    isMutating: true,
  },
  'notion_create_view': {
    displayName: 'Tạo Chế độ xem Cơ sở dữ liệu (notion-create-view)',
    description: 'Tạo một chế độ xem mới (Bảng, Bảng Kanban, Danh sách, Lịch, Bộ sưu tập) cho cơ sở dữ liệu Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Trực quan hóa dữ liệu nông nghiệp theo góc nhìn tiến độ công việc hoặc mùa vụ.',
    isMutating: true,
  },
  'notion-create-view': {
    displayName: 'Tạo Chế độ xem Cơ sở dữ liệu (notion-create-view)',
    description: 'Tạo một chế độ xem mới (Bảng, Bảng Kanban, Danh sách, Lịch, Bộ sưu tập) cho cơ sở dữ liệu Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Trực quan hóa dữ liệu nông nghiệp theo góc nhìn tiến độ công việc hoặc mùa vụ.',
    isMutating: true,
  },
  'notion_update_view': {
    displayName: 'Cập nhật Chế độ xem Cơ sở dữ liệu (notion-update-view)',
    description: 'Cấu hình bộ lọc, sắp xếp, nhóm dữ liệu hoặc bố cục hiển thị của một chế độ xem Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Lọc nhanh các bản ghi khẩn cấp (như cảnh báo độ ẩm thấp hoặc lịch tưới sắp tới).',
    isMutating: true,
  },
  'notion-update-view': {
    displayName: 'Cập nhật Chế độ xem Cơ sở dữ liệu (notion-update-view)',
    description: 'Cấu hình bộ lọc, sắp xếp, nhóm dữ liệu hoặc bố cục hiển thị của một chế độ xem Notion.',
    category: 'Manage databases and views',
    provider: 'Notion MCP Server',
    capability: 'Lọc nhanh các bản ghi khẩn cấp (như cảnh báo độ ẩm thấp hoặc lịch tưới sắp tới).',
    isMutating: true,
  },

  // 10.4 Thảo luận, Bình luận & Tương tác
  'notion_create_comment': {
    displayName: 'Thêm Bình luận Thảo luận (notion-create-comment)',
    description: 'Thêm bình luận mới vào một trang hoặc khối nội dung cụ thể trong Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Ghi chú ý kiến nông học, phản hồi kỹ thuật hoặc phân công việc trực tiếp trên trang.',
    isMutating: true,
  },
  'notion-create-comment': {
    displayName: 'Thêm Bình luận Thảo luận (notion-create-comment)',
    description: 'Thêm bình luận mới vào một trang hoặc khối nội dung cụ thể trong Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Ghi chú ý kiến nông học, phản hồi kỹ thuật hoặc phân công việc trực tiếp trên trang.',
    isMutating: true,
  },
  'notion_get_comments': {
    displayName: 'Lấy Danh sách Bình luận (notion-get-comments)',
    description: 'Lấy danh sách các bình luận và phản hồi trên một trang hoặc khối nội dung Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi lịch sử trao đổi, ý kiến chuyên gia và ghi nhận giải quyết vấn đề.',
    isMutating: false,
  },
  'notion-get-comments': {
    displayName: 'Lấy Danh sách Bình luận (notion-get-comments)',
    description: 'Lấy danh sách các bình luận và phản hồi trên một trang hoặc khối nội dung Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi lịch sử trao đổi, ý kiến chuyên gia và ghi nhận giải quyết vấn đề.',
    isMutating: false,
  },
  'notion_update_comment': {
    displayName: 'Sửa Nội dung Bình luận (notion-update-comment)',
    description: 'Chỉnh sửa nội dung văn bản của một bình luận đã đăng trước đó trong Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Bổ sung thông tin chính xác hoặc đính chính nội dung nhận xét kỹ thuật.',
    isMutating: true,
  },
  'notion-update-comment': {
    displayName: 'Sửa Nội dung Bình luận (notion-update-comment)',
    description: 'Chỉnh sửa nội dung văn bản của một bình luận đã đăng trước đó trong Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Bổ sung thông tin chính xác hoặc đính chính nội dung nhận xét kỹ thuật.',
    isMutating: true,
  },
  'notion_delete_comment': {
    displayName: 'Xóa Bình luận (notion-delete-comment)',
    description: 'Xóa bỏ một bình luận không còn phù hợp khỏi trang Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Dọn dẹp các phản hồi thừa hoặc thông tin trùng lặp.',
    isMutating: true,
  },
  'notion-delete-comment': {
    displayName: 'Xóa Bình luận (notion-delete-comment)',
    description: 'Xóa bỏ một bình luận không còn phù hợp khỏi trang Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Dọn dẹp các phản hồi thừa hoặc thông tin trùng lặp.',
    isMutating: true,
  },
  'notion_set_discussion_resolved': {
    displayName: 'Đánh dấu Giải quyết Thảo luận (notion-set-discussion-resolved)',
    description: 'Đánh dấu chuỗi bình luận thảo luận là đã giải quyết xong (Resolve) hoặc mở lại (Unresolve).',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Quản lý trạng thái xử lý sự cố sâu bệnh hoặc hoàn tất thắc mắc nông học.',
    isMutating: true,
  },
  'notion-set-discussion-resolved': {
    displayName: 'Đánh dấu Giải quyết Thảo luận (notion-set-discussion-resolved)',
    description: 'Đánh dấu chuỗi bình luận thảo luận là đã giải quyết xong (Resolve) hoặc mở lại (Unresolve).',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Quản lý trạng thái xử lý sự cố sâu bệnh hoặc hoàn tất thắc mắc nông học.',
    isMutating: true,
  },
  'notion_set_comment_reaction': {
    displayName: 'Thả Biểu tượng Cảm xúc (notion-set-comment-reaction)',
    description: 'Thêm hoặc gỡ bỏ biểu tượng cảm xúc (emoji reaction) cho một bình luận trên Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Tương tác nhanh nhằm xác nhận đã đọc hoặc đồng thuận với ý kiến kỹ thuật.',
    isMutating: true,
  },
  'notion-set-comment-reaction': {
    displayName: 'Thả Biểu tượng Cảm xúc (notion-set-comment-reaction)',
    description: 'Thêm hoặc gỡ bỏ biểu tượng cảm xúc (emoji reaction) cho một bình luận trên Notion.',
    category: 'Work together in Notion',
    provider: 'Notion MCP Server',
    capability: 'Tương tác nhanh nhằm xác nhận đã đọc hoặc đồng thuận với ý kiến kỹ thuật.',
    isMutating: true,
  },

  // 10.5 Tệp đính kèm & Tải lên (Attachments & Files)
  'notion_create_attachment': {
    displayName: 'Tạo Tệp Đính kèm (notion-create-attachment)',
    description: 'Tạo tệp đính kèm văn bản hoặc liên kết và tải lên một khối nội dung trong trang Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Đính kèm tài liệu tham khảo kỹ thuật hoặc liên kết ngoài vào tài liệu canh tác.',
    isMutating: true,
  },
  'notion-create-attachment': {
    displayName: 'Tạo Tệp Đính kèm (notion-create-attachment)',
    description: 'Tạo tệp đính kèm văn bản hoặc liên kết và tải lên một khối nội dung trong trang Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Đính kèm tài liệu tham khảo kỹ thuật hoặc liên kết ngoài vào tài liệu canh tác.',
    isMutating: true,
  },
  'notion_create_file_upload': {
    displayName: 'Khởi tạo URL Tải tệp lên (notion-create-file-upload)',
    description: 'Tạo URL tải lên ngắn hạn để tải trực tiếp tệp cục bộ từ máy tính lên hệ thống lưu trữ của Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Cung cấp liên kết tải tệp an toàn trước khi tạo khối đính kèm.',
    isMutating: true,
  },
  'notion-create-file-upload': {
    displayName: 'Khởi tạo URL Tải tệp lên (notion-create-file-upload)',
    description: 'Tạo URL tải lên ngắn hạn để tải trực tiếp tệp cục bộ từ máy tính lên hệ thống lưu trữ của Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Cung cấp liên kết tải tệp an toàn trước khi tạo khối đính kèm.',
    isMutating: true,
  },
  'notion_download_attachment': {
    displayName: 'Tải Tệp Đính kèm Văn bản (notion-download-attachment)',
    description: 'Tải nội dung tệp đính kèm văn bản UTF-8 dung lượng nhỏ được tạo bởi máy chủ Notion MCP.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Đọc dữ liệu văn bản thô từ tệp đính kèm để đưa vào ngữ cảnh phân tích của AI.',
    isMutating: false,
  },
  'notion-download-attachment': {
    displayName: 'Tải Tệp Đính kèm Văn bản (notion-download-attachment)',
    description: 'Tải nội dung tệp đính kèm văn bản UTF-8 dung lượng nhỏ được tạo bởi máy chủ Notion MCP.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Đọc dữ liệu văn bản thô từ tệp đính kèm để đưa vào ngữ cảnh phân tích của AI.',
    isMutating: false,
  },
  'notion_get_file_download_urls': {
    displayName: 'Lấy URL Tải tệp có Chữ ký (notion-get-file-download-urls)',
    description: 'Lấy danh sách các đường dẫn tải tệp có chữ ký bảo mật cho các tệp tin được trích dẫn trong kết quả truy xuất Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Tạo liên kết an toàn có thời hạn để xem hoặc tải xuống hình ảnh và tài liệu đính kèm.',
    isMutating: false,
  },
  'notion-get-file-download-urls': {
    displayName: 'Lấy URL Tải tệp có Chữ ký (notion-get-file-download-urls)',
    description: 'Lấy danh sách các đường dẫn tải tệp có chữ ký bảo mật cho các tệp tin được trích dẫn trong kết quả truy xuất Notion.',
    category: 'Work with files',
    provider: 'Notion MCP Server',
    capability: 'Tạo liên kết an toàn có thời hạn để xem hoặc tải xuống hình ảnh và tài liệu đính kèm.',
    isMutating: false,
  },

  // 10.6 Thư mục, Nhóm & Phân quyền Workspace
  'notion_create_folder': {
    displayName: 'Tạo Thư mục Mới (notion-create-folder)',
    description: 'Tạo thư mục hoặc không gian nhóm để phân loại và tổ chức các trang tài liệu trong Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nhóm các tài liệu kỹ thuật theo chuyên đề như Đất, Nước, Phân bón và Bảo vệ thực vật.',
    isMutating: true,
  },
  'notion-create-folder': {
    displayName: 'Tạo Thư mục Mới (notion-create-folder)',
    description: 'Tạo thư mục hoặc không gian nhóm để phân loại và tổ chức các trang tài liệu trong Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Nhóm các tài liệu kỹ thuật theo chuyên đề như Đất, Nước, Phân bón và Bảo vệ thực vật.',
    isMutating: true,
  },
  'notion_update_folder': {
    displayName: 'Cập nhật Thư mục (notion-update-folder)',
    description: 'Đổi tên hoặc cập nhật vị trí của thư mục quản lý tài liệu trong Workspace.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Cập nhật tên phân loại hoặc tái cấu trúc cây tài liệu nông trường.',
    isMutating: true,
  },
  'notion-update-folder': {
    displayName: 'Cập nhật Thư mục (notion-update-folder)',
    description: 'Đổi tên hoặc cập nhật vị trí của thư mục quản lý tài liệu trong Workspace.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Cập nhật tên phân loại hoặc tái cấu trúc cây tài liệu nông trường.',
    isMutating: true,
  },
  'notion_get_teams': {
    displayName: 'Lấy Danh sách Nhóm Teamspaces (notion-get-teams)',
    description: 'Lấy danh sách các không gian làm việc nhóm (Teamspaces) có trong Workspace Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Định vị khu vực làm việc của các tổ chuyên môn: Tổ bảo vệ thực vật, Tổ tưới tiêu, Tổ thu hoạch.',
    isMutating: false,
  },
  'notion-get-teams': {
    displayName: 'Lấy Danh sách Nhóm Teamspaces (notion-get-teams)',
    description: 'Lấy danh sách các không gian làm việc nhóm (Teamspaces) có trong Workspace Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Định vị khu vực làm việc của các tổ chuyên môn: Tổ bảo vệ thực vật, Tổ tưới tiêu, Tổ thu hoạch.',
    isMutating: false,
  },
  'notion_get_groups': {
    displayName: 'Lấy Danh sách Nhóm Người dùng (notion-get-groups)',
    description: 'Truy xuất danh sách các nhóm người dùng được phân quyền trong không gian làm việc.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Hỗ trợ chia sẻ tài liệu và gán quyền theo nhóm vai trò kỹ sư hoặc nông dân.',
    isMutating: false,
  },
  'notion-get-groups': {
    displayName: 'Lấy Danh sách Nhóm Người dùng (notion-get-groups)',
    description: 'Truy xuất danh sách các nhóm người dùng được phân quyền trong không gian làm việc.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Hỗ trợ chia sẻ tài liệu và gán quyền theo nhóm vai trò kỹ sư hoặc nông dân.',
    isMutating: false,
  },
  'notion_get_users': {
    displayName: 'Tra cứu Danh sách Người dùng (notion-get-users)',
    description: 'Lấy danh sách thông tin thành viên và khách mời có trong không gian làm việc Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu email, định danh người dùng để gán người phụ trách vào trang nhật ký.',
    isMutating: false,
  },
  'notion-get-users': {
    displayName: 'Tra cứu Danh sách Người dùng (notion-get-users)',
    description: 'Lấy danh sách thông tin thành viên và khách mời có trong không gian làm việc Notion.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu email, định danh người dùng để gán người phụ trách vào trang nhật ký.',
    isMutating: false,
  },
  'notion_get_self': {
    displayName: 'Định danh Người dùng & Workspace Notion (notion-get-self)',
    description: 'Lấy thông tin tài khoản người dùng đã xác thực, tên không gian làm việc và Workspace ID đang liên kết.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xác nhận trạng thái kết nối hợp lệ và không gian làm việc mục tiêu.',
    isMutating: false,
  },
  'notion-get-self': {
    displayName: 'Định danh Người dùng & Workspace Notion (notion-get-self)',
    description: 'Lấy thông tin tài khoản người dùng đã xác thực, tên không gian làm việc và Workspace ID đang liên kết.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Xác nhận trạng thái kết nối hợp lệ và không gian làm việc mục tiêu.',
    isMutating: false,
  },
  'notion_get_tool_access': {
    displayName: 'Kiểm tra Quyền Khả dụng Công cụ (notion-get-tool-access)',
    description: 'Lấy danh sách trạng thái khả dụng, các tham số bị giới hạn và đường dẫn nâng cấp gói dịch vụ cho kết nối Notion hiện tại.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đánh giá quyền truy cập tính năng (như AI search) trước khi thực thi các công cụ nâng cao.',
    isMutating: false,
  },
  'notion-get-tool-access': {
    displayName: 'Kiểm tra Quyền Khả dụng Công cụ (notion-get-tool-access)',
    description: 'Lấy danh sách trạng thái khả dụng, các tham số bị giới hạn và đường dẫn nâng cấp gói dịch vụ cho kết nối Notion hiện tại.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đánh giá quyền truy cập tính năng (như AI search) trước khi thực thi các công cụ nâng cao.',
    isMutating: false,
  },

  // 10.7 Kỹ năng & Mở rộng Agent (Skills & Extensions)
  'notion_convert_page_to_skill': {
    displayName: 'Chuyển đổi Trang thành Kỹ năng Agent (notion-convert-page-to-skill)',
    description: 'Đánh dấu một trang Notion hiện có thành một Kỹ năng (Skill) cho AI Agent mà không làm thay đổi nội dung trang.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Biến quy trình canh tác hoặc hướng dẫn chuẩn trong Notion thành tri thức thực thi cho AI.',
    isMutating: true,
  },
  'notion-convert-page-to-skill': {
    displayName: 'Chuyển đổi Trang thành Kỹ năng Agent (notion-convert-page-to-skill)',
    description: 'Đánh dấu một trang Notion hiện có thành một Kỹ năng (Skill) cho AI Agent mà không làm thay đổi nội dung trang.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Biến quy trình canh tác hoặc hướng dẫn chuẩn trong Notion thành tri thức thực thi cho AI.',
    isMutating: true,
  },
  'notion_upload_skill': {
    displayName: 'Tải Kỹ năng lên Notion (notion-upload-skill)',
    description: 'Nhập một thư mục kỹ năng chuẩn Agent Skills vào một trang trong cơ sở dữ liệu Kỹ năng trên Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Đồng bộ hóa tài liệu kỹ năng chuyên môn từ kho lưu trữ vào không gian làm việc.',
    isMutating: true,
  },
  'notion-upload-skill': {
    displayName: 'Tải Kỹ năng lên Notion (notion-upload-skill)',
    description: 'Nhập một thư mục kỹ năng chuẩn Agent Skills vào một trang trong cơ sở dữ liệu Kỹ năng trên Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Đồng bộ hóa tài liệu kỹ năng chuyên môn từ kho lưu trữ vào không gian làm việc.',
    isMutating: true,
  },
  'notion_download_skill': {
    displayName: 'Tải Kỹ năng về Máy (notion-download-skill)',
    description: 'Tải xuống một Kỹ năng Notion chuẩn dưới dạng tệp nén tar.gz hoàn chỉnh chứa mã nguồn và tài liệu SKILL.md.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất gói kỹ năng để kiểm tra, sao lưu hoặc triển khai ngoại tuyến.',
    isMutating: false,
  },
  'notion-download-skill': {
    displayName: 'Tải Kỹ năng về Máy (notion-download-skill)',
    description: 'Tải xuống một Kỹ năng Notion chuẩn dưới dạng tệp nén tar.gz hoàn chỉnh chứa mã nguồn và tài liệu SKILL.md.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất gói kỹ năng để kiểm tra, sao lưu hoặc triển khai ngoại tuyến.',
    isMutating: false,
  },
  'notion_get_enabled_skills': {
    displayName: 'Xem Kỹ năng đang Kích hoạt (notion-get-enabled-skills)',
    description: 'Xem danh sách các Kỹ năng Notion mà người dùng đã kích hoạt cho AI Agent và các công cụ mở rộng khác.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra phạm vi năng lực hiện tại của trợ lý AI đối với các kỹ năng tùy biến.',
    isMutating: false,
  },
  'notion-get-enabled-skills': {
    displayName: 'Xem Kỹ năng đang Kích hoạt (notion-get-enabled-skills)',
    description: 'Xem danh sách các Kỹ năng Notion mà người dùng đã kích hoạt cho AI Agent và các công cụ mở rộng khác.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra phạm vi năng lực hiện tại của trợ lý AI đối với các kỹ năng tùy biến.',
    isMutating: false,
  },
  'notion_update_enabled_skills': {
    displayName: 'Cập nhật Kỹ năng Kích hoạt (notion-update-enabled-skills)',
    description: 'Bật hoặc tắt danh sách các Kỹ năng Notion được cấp phép hoạt động trong không gian làm việc.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Quản lý linh hoạt quyền kích hoạt của các bộ quy trình nông nghiệp.',
    isMutating: true,
  },
  'notion-update-enabled-skills': {
    displayName: 'Cập nhật Kỹ năng Kích hoạt (notion-update-enabled-skills)',
    description: 'Bật hoặc tắt danh sách các Kỹ năng Notion được cấp phép hoạt động trong không gian làm việc.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Quản lý linh hoạt quyền kích hoạt của các bộ quy trình nông nghiệp.',
    isMutating: true,
  },

  // 10.8 Phiên làm việc & Tác vụ không đồng bộ (Sessions & Async Tasks)
  'notion_get_async_task': {
    displayName: 'Kiểm tra Tác vụ Không đồng bộ (notion-get-async-task)',
    description: 'Truy vấn tiến độ và kết quả thực thi của một tác vụ xử lý chạy nền không đồng bộ trong Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi trạng thái hoàn tất của các lệnh xuất dữ liệu hoặc sao chép khối lớn.',
    isMutating: false,
  },
  'notion-get-async-task': {
    displayName: 'Kiểm tra Tác vụ Không đồng bộ (notion-get-async-task)',
    description: 'Truy vấn tiến độ và kết quả thực thi của một tác vụ xử lý chạy nền không đồng bộ trong Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi trạng thái hoàn tất của các lệnh xuất dữ liệu hoặc sao chép khối lớn.',
    isMutating: false,
  },
  'notion_search_agents': {
    displayName: 'Tìm kiếm Agent Tự động (notion-search-agents)',
    description: 'Tìm kiếm danh sách các AI Agent và quy trình tự động hóa có sẵn trong Workspace.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu các agent chuyên môn hóa để phối hợp đa tác vụ.',
    isMutating: false,
  },
  'notion-search-agents': {
    displayName: 'Tìm kiếm Agent Tự động (notion-search-agents)',
    description: 'Tìm kiếm danh sách các AI Agent và quy trình tự động hóa có sẵn trong Workspace.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu các agent chuyên môn hóa để phối hợp đa tác vụ.',
    isMutating: false,
  },
  'notion_search_sessions': {
    displayName: 'Tìm kiếm Phiên làm việc Agent (notion-search-sessions)',
    description: 'Tìm kiếm lịch sử các phiên làm việc và hội thoại của Agent trong Notion theo từ khóa.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra lại các phân tích khuyến nghị đã cung cấp trong các phiên trước.',
    isMutating: false,
  },
  'notion-search-sessions': {
    displayName: 'Tìm kiếm Phiên làm việc Agent (notion-search-sessions)',
    description: 'Tìm kiếm lịch sử các phiên làm việc và hội thoại của Agent trong Notion theo từ khóa.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra lại các phân tích khuyến nghị đã cung cấp trong các phiên trước.',
    isMutating: false,
  },
  'notion_query_sessions': {
    displayName: 'Truy vấn Danh sách Phiên làm việc (notion-query-sessions)',
    description: 'Lấy danh sách các phiên làm việc của Agent với bộ lọc trạng thái và thời gian.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Giám sát mức độ hoạt động và nhật ký thực thi của các tác vụ tự động.',
    isMutating: false,
  },
  'notion-query-sessions': {
    displayName: 'Truy vấn Danh sách Phiên làm việc (notion-query-sessions)',
    description: 'Lấy danh sách các phiên làm việc của Agent với bộ lọc trạng thái và thời gian.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Giám sát mức độ hoạt động và nhật ký thực thi của các tác vụ tự động.',
    isMutating: false,
  },
  'notion_spawn_session': {
    displayName: 'Khởi tạo Phiên làm việc Mới (notion-spawn-session)',
    description: 'Tạo một phiên thực thi mới độc lập trong Notion để chạy một chuỗi tác vụ cụ thể.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Chạy các tác vụ phân tích dữ liệu dài hơi mà không gián đoạn luồng chính.',
    isMutating: true,
  },
  'notion-spawn-session': {
    displayName: 'Khởi tạo Phiên làm việc Mới (notion-spawn-session)',
    description: 'Tạo một phiên thực thi mới độc lập trong Notion để chạy một chuỗi tác vụ cụ thể.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Chạy các tác vụ phân tích dữ liệu dài hơi mà không gián đoạn luồng chính.',
    isMutating: true,
  },
  'notion_get_session_status': {
    displayName: 'Kiểm tra Trạng thái Phiên (notion-get-session-status)',
    description: 'Lấy trạng thái hiện tại (đang chạy, hoàn tất, thất bại) của một phiên làm việc Agent.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi tiến trình hoàn tất công việc tổng hợp dữ liệu canh tác.',
    isMutating: false,
  },
  'notion-get-session-status': {
    displayName: 'Kiểm tra Trạng thái Phiên (notion-get-session-status)',
    description: 'Lấy trạng thái hiện tại (đang chạy, hoàn tất, thất bại) của một phiên làm việc Agent.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Theo dõi tiến trình hoàn tất công việc tổng hợp dữ liệu canh tác.',
    isMutating: false,
  },
  'notion_wait_session': {
    displayName: 'Chờ Hoàn tất Phiên làm việc (notion-wait-session)',
    description: 'Tạm dừng và chờ phiên làm việc trong Notion thực thi xong để nhận kết quả đầu ra.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Đồng bộ kết quả từ các luồng phân tích chuyên sâu trước khi tổng hợp câu trả lời.',
    isMutating: false,
  },
  'notion-wait-session': {
    displayName: 'Chờ Hoàn tất Phiên làm việc (notion-wait-session)',
    description: 'Tạm dừng và chờ phiên làm việc trong Notion thực thi xong để nhận kết quả đầu ra.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Đồng bộ kết quả từ các luồng phân tích chuyên sâu trước khi tổng hợp câu trả lời.',
    isMutating: false,
  },
  'notion_stop_session': {
    displayName: 'Dừng Phiên làm việc (notion-stop-session)',
    description: 'Dừng khẩn cấp một phiên làm việc của Agent đang trong quá trình thực thi trên Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Ngăn chặn kịp thời các tác vụ tính toán sai lệch hoặc vượt ngân sách.',
    isMutating: true,
  },
  'notion-stop-session': {
    displayName: 'Dừng Phiên làm việc (notion-stop-session)',
    description: 'Dừng khẩn cấp một phiên làm việc của Agent đang trong quá trình thực thi trên Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Ngăn chặn kịp thời các tác vụ tính toán sai lệch hoặc vượt ngân sách.',
    isMutating: true,
  },
  'notion_send_message_to_session': {
    displayName: 'Gửi Tin nhắn vào Phiên làm việc (notion-send-message-to-session)',
    description: 'Gửi thêm chỉ thị hoặc dữ liệu bổ sung vào một phiên làm việc đang chạy trong Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Điều chỉnh hướng phân tích nông học dựa trên dữ liệu cảm biến mới nhận.',
    isMutating: true,
  },
  'notion-send-message-to-session': {
    displayName: 'Gửi Tin nhắn vào Phiên làm việc (notion-send-message-to-session)',
    description: 'Gửi thêm chỉ thị hoặc dữ liệu bổ sung vào một phiên làm việc đang chạy trong Notion.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Điều chỉnh hướng phân tích nông học dựa trên dữ liệu cảm biến mới nhận.',
    isMutating: true,
  },
  'notion_show_advanced_analysis_next_steps': {
    displayName: 'Gợi ý Phân tích Chuyên sâu Tiếp theo (notion-show-advanced-analysis-next-steps)',
    description: 'Hiển thị các bước gợi ý hành động hoặc phân tích dữ liệu nâng cao tiếp theo cho người dùng.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đưa ra các khuyến nghị mở rộng liên quan đến tối ưu hóa chu kỳ canh tác.',
    isMutating: false,
  },
  'notion-show-advanced-analysis-next-steps': {
    displayName: 'Gợi ý Phân tích Chuyên sâu Tiếp theo (notion-show-advanced-analysis-next-steps)',
    description: 'Hiển thị các bước gợi ý hành động hoặc phân tích dữ liệu nâng cao tiếp theo cho người dùng.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Đưa ra các khuyến nghị mở rộng liên quan đến tối ưu hóa chu kỳ canh tác.',
    isMutating: false,
  },
  'notion_list_session_events': {
    displayName: 'Liệt kê Sự kiện trong Phiên (notion-list-session-events)',
    description: 'Lấy danh sách các sự kiện và bước xử lý phát sinh trong suốt phiên làm việc của Agent.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm toán chi tiết các bước tính toán và gọi công cụ trung gian.',
    isMutating: false,
  },
  'notion-list-session-events': {
    displayName: 'Liệt kê Sự kiện trong Phiên (notion-list-session-events)',
    description: 'Lấy danh sách các sự kiện và bước xử lý phát sinh trong suốt phiên làm việc của Agent.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Kiểm toán chi tiết các bước tính toán và gọi công cụ trung gian.',
    isMutating: false,
  },
  'notion_read_session_event': {
    displayName: 'Đọc Chi tiết Sự kiện Phiên (notion-read-session-event)',
    description: 'Đọc toàn văn dữ liệu payload của một sự kiện cụ thể trong phiên làm việc.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Phục vụ truy vết lỗi hoặc xem chi tiết phản hồi từ hệ thống chuyên môn.',
    isMutating: false,
  },
  'notion-read-session-event': {
    displayName: 'Đọc Chi tiết Sự kiện Phiên (notion-read-session-event)',
    description: 'Đọc toàn văn dữ liệu payload của một sự kiện cụ thể trong phiên làm việc.',
    category: 'Reuse instructions and delegate work',
    provider: 'Notion MCP Server',
    capability: 'Phục vụ truy vết lỗi hoặc xem chi tiết phản hồi từ hệ thống chuyên môn.',
    isMutating: false,
  },
  'notion_check_mcp_next_steps': {
    displayName: 'Điều hướng Bước tiếp theo Notion (notion-check-mcp-next-steps)',
    description: 'Thực thi lệnh kiểm tra các hành động tiếp theo theo chỉ thị trả về từ máy chủ Notion MCP.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Hoàn thiện chuỗi tương tác thông minh theo chuẩn giao thức MCP của Notion.',
    isMutating: false,
  },
  'notion-check-mcp-next-steps': {
    displayName: 'Điều hướng Bước tiếp theo Notion (notion-check-mcp-next-steps)',
    description: 'Thực thi lệnh kiểm tra các hành động tiếp theo theo chỉ thị trả về từ máy chủ Notion MCP.',
    category: 'Search and read information',
    provider: 'Notion MCP Server',
    capability: 'Hoàn thiện chuỗi tương tác thông minh theo chuẩn giao thức MCP của Notion.',
    isMutating: false,
  },

  // 10.9 Lịch làm việc & Hội họp (Calendar & Meetings)
  'notion_calendar_list_calendars': {
    displayName: 'Liệt kê Lịch Làm việc Kết nối (notion-calendar-list-calendars)',
    description: 'Liệt kê danh sách các lịch làm việc được kết nối theo từng tài khoản trong Notion Calendar.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Xác định lịch nông trường phù hợp trước khi lên kế hoạch sự kiện.',
    isMutating: false,
  },
  'notion-calendar-list-calendars': {
    displayName: 'Liệt kê Lịch Làm việc Kết nối (notion-calendar-list-calendars)',
    description: 'Liệt kê danh sách các lịch làm việc được kết nối theo từng tài khoản trong Notion Calendar.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Xác định lịch nông trường phù hợp trước khi lên kế hoạch sự kiện.',
    isMutating: false,
  },
  'notion_calendar_list_events': {
    displayName: 'Xem Lịch trình Sự kiện Cá nhân (notion-calendar-list-events)',
    description: 'Lấy danh sách các sự kiện trên các lịch được kết nối của người dùng trong khoảng thời gian cụ thể.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra lịch trình công tác thực địa, lịch bón phân hoặc lịch kiểm tra định kỳ.',
    isMutating: false,
  },
  'notion-calendar-list-events': {
    displayName: 'Xem Lịch trình Sự kiện Cá nhân (notion-calendar-list-events)',
    description: 'Lấy danh sách các sự kiện trên các lịch được kết nối của người dùng trong khoảng thời gian cụ thể.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Kiểm tra lịch trình công tác thực địa, lịch bón phân hoặc lịch kiểm tra định kỳ.',
    isMutating: false,
  },
  'notion_calendar_list_coworkers_events': {
    displayName: 'Xem Lịch trình Sự kiện Đồng nghiệp (notion-calendar-list-coworkers-events)',
    description: 'Xem lịch sự kiện chi tiết của các đồng nghiệp trong cùng tổ chức để phối hợp công việc.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Tránh xung đột thời gian khi sắp xếp các buổi tập huấn hoặc kiểm tra nông vụ chung.',
    isMutating: false,
  },
  'notion-calendar-list-coworkers-events': {
    displayName: 'Xem Lịch trình Sự kiện Đồng nghiệp (notion-calendar-list-coworkers-events)',
    description: 'Xem lịch sự kiện chi tiết của các đồng nghiệp trong cùng tổ chức để phối hợp công việc.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Tránh xung đột thời gian khi sắp xếp các buổi tập huấn hoặc kiểm tra nông vụ chung.',
    isMutating: false,
  },
  'notion_calendar_list_calendar_resources': {
    displayName: 'Tra cứu Phòng họp & Tài nguyên Lịch (notion-calendar-list-calendar-resources)',
    description: 'Tra cứu phòng họp hoặc thiết bị hội trường khả dụng trong khung giờ nhất định.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Đặt phòng hội thảo kỹ thuật hoặc thiết bị trình chiếu phục vụ chuyển giao công nghệ.',
    isMutating: false,
  },
  'notion-calendar-list-calendar-resources': {
    displayName: 'Tra cứu Phòng họp & Tài nguyên Lịch (notion-calendar-list-calendar-resources)',
    description: 'Tra cứu phòng họp hoặc thiết bị hội trường khả dụng trong khung giờ nhất định.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Đặt phòng hội thảo kỹ thuật hoặc thiết bị trình chiếu phục vụ chuyển giao công nghệ.',
    isMutating: false,
  },
  'notion_calendar_list_contacts': {
    displayName: 'Tìm kiếm Danh bạ Liên hệ (notion-calendar-list-contacts)',
    description: 'Tìm kiếm thông tin người liên hệ theo tên hoặc địa chỉ email trong danh bạ Lịch.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Xác thực email của chuyên gia hoặc đại diện hộ nông dân trước khi gửi lời mời.',
    isMutating: false,
  },
  'notion-calendar-list-contacts': {
    displayName: 'Tìm kiếm Danh bạ Liên hệ (notion-calendar-list-contacts)',
    description: 'Tìm kiếm thông tin người liên hệ theo tên hoặc địa chỉ email trong danh bạ Lịch.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Xác thực email của chuyên gia hoặc đại diện hộ nông dân trước khi gửi lời mời.',
    isMutating: false,
  },
  'notion_calendar_create_events': {
    displayName: 'Tạo Lịch họp & Sự kiện Mới (notion-calendar-create-events)',
    description: 'Tạo một hoặc nhiều sự kiện mới trên lịch làm việc có quyền ghi và gửi thông báo mời tham gia.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Lên lịch tưới đồng loạt, lịch thu hoạch hoặc hẹn kiểm tra thực địa.',
    isMutating: true,
  },
  'notion-calendar-create-events': {
    displayName: 'Tạo Lịch họp & Sự kiện Mới (notion-calendar-create-events)',
    description: 'Tạo một hoặc nhiều sự kiện mới trên lịch làm việc có quyền ghi và gửi thông báo mời tham gia.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Lên lịch tưới đồng loạt, lịch thu hoạch hoặc hẹn kiểm tra thực địa.',
    isMutating: true,
  },
  'notion_calendar_update_events': {
    displayName: 'Cập nhật Sự kiện Lịch (notion-calendar-update-events)',
    description: 'Sửa đổi thông tin thời gian, danh sách người tham dự, phòng họp hoặc trạng thái RSVP của sự kiện.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Dời lịch thu hoạch do dự báo thời tiết mưa lớn hoặc cập nhật nội dung trao đổi.',
    isMutating: true,
  },
  'notion-calendar-update-events': {
    displayName: 'Cập nhật Sự kiện Lịch (notion-calendar-update-events)',
    description: 'Sửa đổi thông tin thời gian, danh sách người tham dự, phòng họp hoặc trạng thái RSVP của sự kiện.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Dời lịch thu hoạch do dự báo thời tiết mưa lớn hoặc cập nhật nội dung trao đổi.',
    isMutating: true,
  },
  'notion_calendar_cancel_events': {
    displayName: 'Hủy Sự kiện Lịch (notion-calendar-cancel-events)',
    description: 'Hủy một hoặc nhiều sự kiện trên lịch mà người dùng có quyền quản trị.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Hủy lịch công tác và tự động gửi thông báo điều chỉnh cho các thành viên tham gia.',
    isMutating: true,
  },
  'notion-calendar-cancel-events': {
    displayName: 'Hủy Sự kiện Lịch (notion-calendar-cancel-events)',
    description: 'Hủy một hoặc nhiều sự kiện trên lịch mà người dùng có quyền quản trị.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Hủy lịch công tác và tự động gửi thông báo điều chỉnh cho các thành viên tham gia.',
    isMutating: true,
  },
  'notion_query_meeting_notes': {
    displayName: 'Truy vấn Biên bản Cuộc họp (notion-query-meeting-notes)',
    description: 'Truy vấn các tài liệu biên bản họp, tóm tắt giao ban và kết luận kỹ thuật trong Notion.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu nhanh các chỉ đạo nông vụ và giải pháp xử lý đã thống nhất trong các cuộc họp giao ban.',
    isMutating: false,
  },
  'notion-query-meeting-notes': {
    displayName: 'Truy vấn Biên bản Cuộc họp (notion-query-meeting-notes)',
    description: 'Truy vấn các tài liệu biên bản họp, tóm tắt giao ban và kết luận kỹ thuật trong Notion.',
    category: 'Manage your time',
    provider: 'Notion MCP Server',
    capability: 'Tra cứu nhanh các chỉ đạo nông vụ và giải pháp xử lý đã thống nhất trong các cuộc họp giao ban.',
    isMutating: false,
  },
};

// =========================================================================
// HELPER FUNCTIONS FOR ROBUST CLASSIFICATION & LOCALIZATION
// =========================================================================

/**
 * Check if a tool belongs to Google Drive MCP Server.
 * Uses provider server ID, remote tool name, and strict naming conventions.
 */
export function isGoogleDriveTool(tool) {
  if (!tool) return false;
  const sId = (tool.server_id || '').toLowerCase();
  const name = (tool.name || '').toLowerCase();
  const rName = (tool.remote_tool_name || '').toLowerCase();
  const cat = (tool.category || '').toLowerCase();

  return (
    sId === 'google_drive' ||
    sId === 'google-drive' ||
    sId === 'gdrive' ||
    name.startsWith('gdrive-') ||
    name.startsWith('gdrive_') ||
    name.startsWith('google_drive_') ||
    rName.startsWith('gdrive-') ||
    cat === 'google drive' ||
    cat === 'google_drive' ||
    (sId.includes('drive') && (name.includes('file') || name.includes('folder')))
  );
}

/**
 * Check if a tool belongs to Notion MCP Server.
 */
export function isNotionTool(tool) {
  if (!tool) return false;
  const sId = (tool.server_id || '').toLowerCase();
  const name = (tool.name || '').toLowerCase();
  const rName = (tool.remote_tool_name || '').toLowerCase();
  const cat = (tool.category || '').toLowerCase();

  return (
    sId === 'notion' ||
    name.startsWith('notion_') ||
    name.startsWith('notion-') ||
    rName.startsWith('notion_') ||
    rName.startsWith('notion-') ||
    cat.includes('notion')
  );
}

/**
 * Check if a tool is an Internal Farm AI Core tool.
 */
export function isInternalTool(tool) {
  if (!tool) return false;
  if (isGoogleDriveTool(tool) || isNotionTool(tool)) return false;
  const st = (tool.source_type || 'INTERNAL').toUpperCase();
  return st === 'INTERNAL' && !tool.server_id;
}

/**
 * Check if a tool is a third-party External MCP tool other than Drive and Notion.
 */
export function isExternalTool(tool) {
  if (!tool) return false;
  if (isGoogleDriveTool(tool) || isNotionTool(tool) || isInternalTool(tool)) return false;
  const st = (tool.source_type || '').toUpperCase();
  return st === 'REMOTE' || st === 'EXTERNAL' || !!tool.server_id;
}

/**
 * Get unified localized tool metadata with clean, robust fallback.
 * Guarantees that even unknown or dynamically created tools display gracefully.
 */
export function getLocalizedTool(tool) {
  if (!tool) {
    return {
      displayName: 'Công cụ không xác định',
      description: 'Không có dữ liệu mô tả.',
      category: 'Chưa phân loại',
      provider: 'Hệ thống',
      capability: 'Chưa có thông tin năng lực.',
      isMutating: false,
      isGoogleDrive: false,
      isNotion: false,
      isInternal: false,
      isExternal: false,
    };
  }

  const lookupKey = tool.name;
  const remoteKey = tool.remote_tool_name;
  const dictEntry = MCP_TOOL_DICTIONARY[lookupKey] || (remoteKey ? MCP_TOOL_DICTIONARY[remoteKey] : null);

  const isGDrive = isGoogleDriveTool(tool);
  const isNotion = isNotionTool(tool);
  const isInt = isInternalTool(tool);
  const isExt = isExternalTool(tool);

  // Default provider resolution
  let defaultProvider = 'Hệ thống';
  if (isGDrive) defaultProvider = 'Google Drive';
  else if (isNotion) defaultProvider = 'Notion';
  else if (isInt) defaultProvider = 'Nội bộ (Farm AI Core)';
  else if (isExt) defaultProvider = tool.server_id || 'Ngoại vi khác';

  // Default category resolution
  let defaultCategory = tool.category || 'Công cụ Mở rộng';
  if (isGDrive) defaultCategory = 'Google Drive';
  else if (isNotion) defaultCategory = 'Notion Workspace';

  const isMutating = dictEntry
    ? dictEntry.isMutating
    : (tool.side_effect || (tool.metadata_config || {}).is_mutating || tool.name.startsWith('device.') || tool.name.startsWith('iot.'));

  return {
    displayName: dictEntry?.displayName || tool.display_name || tool.name,
    description: dictEntry?.description || tool.description || 'Không có mô tả chi tiết.',
    category: dictEntry?.category || defaultCategory,
    provider: dictEntry?.provider || defaultProvider,
    capability: dictEntry?.capability || (isMutating ? 'Thực thi tác vụ có tác động ghi dữ liệu hoặc điều khiển phần cứng.' : 'Truy xuất và đọc dữ liệu an toàn (Chỉ đọc).'),
    isMutating: !!isMutating,
    isGoogleDrive: isGDrive,
    isNotion: isNotion,
    isInternal: isInt,
    isExternal: isExt,
  };
}

/**
 * Standardized status labels in Vietnamese.
 */
export const STATUS_LABELS = {
  CONNECTED: 'Đã kết nối',
  DISCONNECTED: 'Chưa kết nối',
  CONNECTING: 'Đang kết nối',
  BLOCKED_PREVIEW: 'Cần Early Access Preview',
  EXPIRED: 'Phiên hết hạn',
  AVAILABLE: 'Khả dụng',
  UNAVAILABLE: 'Không khả dụng',
  ACTIVE: 'Hoạt động',
  DISABLED: 'Đã tắt',
  SUCCESS: 'Thành công',
  FAILED: 'Thất bại',
  ERROR: 'Lỗi',
  TIMEOUT: 'Quá thời gian',
};
