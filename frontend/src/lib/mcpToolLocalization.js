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
  // 1. AGRONOMY & IRRIGATION (FAO-56)
  // =========================================================================
  'irrigation.analyze_need': {
    displayName: 'Phân tích Nhu cầu Tưới FAO-56 (Dứa MD2)',
    description: 'Tính toán cân bằng nước vùng rễ, mức bốc thoát hơi nước ET0 và khuyến nghị thời gian chạy bơm tưới nhỏ giọt theo chuẩn FAO-56 Penman-Monteith.',
    category: 'Nông học & Tưới tiêu',
    provider: 'Farm AI Core',
    capability: 'Mô phỏng cân bằng ẩm tầng rễ dứa MD2 (10-30cm), tra cứu hệ số Kc (0.30 - 0.50) và dự báo lượng mưa 48h để tối ưu chu kỳ tưới.',
    isMutating: false,
  },
  'fao56.calculate_et0': {
    displayName: 'Tính Bốc thoát Hơi nước Tham chiếu (ET0)',
    description: 'Tính toán bốc thoát hơi nước tham chiếu ET0 hàng ngày theo công thức chuẩn FAO-56 Penman-Monteith và bức xạ mặt trời Hargreaves-Samani.',
    category: 'Nông học & Tưới tiêu',
    provider: 'Farm AI Core',
    capability: 'Tích hợp dữ liệu nhiệt độ cực trị, độ ẩm tương đối, bức xạ và tốc độ gió tại cao độ 2m.',
    isMutating: false,
  },
  'fao56.calculate_irrigation': {
    displayName: 'Tính toán Lịch tưới & Lượng nước Cần bù',
    description: 'Xác định lượng nước tưới tịnh (Inet), lượng nước tổng (Igross) và thời gian vận hành máy bơm phân lô dứa MD2.',
    category: 'Nông học & Tưới tiêu',
    provider: 'Farm AI Core',
    capability: 'Đánh giá ngưỡng suy giảm nước dễ tiêu (RAW, p=0.60) để ngăn ngừa hiện tượng stress nước trên cây trồng.',
    isMutating: false,
  },
  'fao56.crop_coefficient': {
    displayName: 'Tra cứu Hệ số Cây trồng Kc (Dứa MD2)',
    description: 'Truy xuất hệ số phát triển cây trồng Kc theo 4 giai đoạn sinh trưởng dứa MD2 (chu kỳ 14 - 16 tháng).',
    category: 'Nông học & Tưới tiêu',
    provider: 'Farm AI Core',
    capability: 'Điều chỉnh hệ số bay hơi phù hợp điều kiện phủ màng nilon nông nghiệp đen và cơ chế quang hợp CAM.',
    isMutating: false,
  },

  // =========================================================================
  // 2. COMPUTER VISION & EDGE IMPULSE AI
  // =========================================================================
  'classify_pineapple_disease': {
    displayName: 'Chẩn đoán Bệnh hại Dứa MD2 (Edge Impulse AI)',
    description: 'Chẩn đoán 4 nhóm bệnh hại trên dứa MD2 (Fusarium, Thối lá, Rệp sáp héo đỏ, Cây khỏe) qua mô hình CNN Edge Impulse Docker.',
    category: 'Thị giác Máy tính & AI',
    provider: 'Edge Impulse Container',
    capability: 'Suy luận phân loại ảnh trong < 50ms, bảo toàn điểm xác suất tự tin và tự động kích hoạt truy xuất RAG khi có độ bất định.',
    isMutating: false,
  },
  'vision.detect_disease': {
    displayName: 'Nhận diện Sâu bệnh Cây trồng (Vision Legacy)',
    description: 'Bí danh tương thích ngược (Legacy Alias) chuyển tiếp yêu cầu chẩn đoán hình ảnh đến container Edge Impulse.',
    category: 'Thị giác Máy tính & AI',
    provider: 'Edge Impulse Container',
    capability: 'Duy trì khả năng tương thích cho các workflow hoặc API phiên bản cũ.',
    isMutating: false,
  },

  // =========================================================================
  // 3. IOT TELEMETRY & DEVICE MANAGEMENT
  // =========================================================================
  'database.query_sensors': {
    displayName: 'Truy vấn Cảm biến Vi khí hậu & Đất',
    description: 'Truy xuất dữ liệu đo thời gian thực từ trạm quan trắc IoT (Nhiệt độ, Độ ẩm không khí, Độ ẩm đất 3 tầng, EC, pH, NPK).',
    category: 'Dữ liệu IoT & Cảm biến',
    provider: 'ThingsBoard Telemetry',
    capability: 'Đọc dữ liệu vi khí hậu mới nhất với bộ đệm cache đa tầng và phát hiện cảnh báo vượt ngưỡng an toàn.',
    isMutating: false,
  },
  'database.get_devices': {
    displayName: 'Tra cứu Danh sách & Trạng thái Thiết bị IoT',
    description: 'Liệt kê danh sách các node cảm biến, van điện từ và tủ điều khiển bơm cùng trạng thái kết nối mạng (Heartbeat).',
    category: 'Quản lý Thiết bị IoT',
    provider: 'ThingsBoard Gateway',
    capability: 'Kiểm tra trạng thái trực tuyến / ngoại tuyến và lịch sử phản hồi cuối cùng của thiết bị.',
    isMutating: false,
  },
  'database.get_alarms': {
    displayName: 'Truy xuất Cảnh báo Sự cố & Ngưỡng Nguy cơ',
    description: 'Lấy danh sách các cảnh báo vi khí hậu đang hoạt động (hạn hán, ngập úng, pin trạm yếu, sốc nhiệt độ).',
    category: 'Giám sát & Cảnh báo',
    provider: 'ThingsBoard Rule Engine',
    capability: 'Phân loại mức độ nghiêm trọng (CRITICAL, MAJOR, MINOR) và gợi ý biện pháp xử lý nông học.',
    isMutating: false,
  },
  'thingsboard.telemetry': {
    displayName: 'Đọc Telemetry ThingsBoard (Bí danh)',
    description: 'Bí danh tương thích trỏ về công cụ database.query_sensors.',
    category: 'Dữ liệu IoT & Cảm biến',
    provider: 'ThingsBoard Telemetry',
    capability: 'Đồng bộ tự động với database.query_sensors.',
    isMutating: false,
  },

  // =========================================================================
  // 4. IOT ACTUATION & SAFETY INTERLOCK
  // =========================================================================
  'device.control': {
    displayName: 'Điều khiển Bơm & Van (Chốt An toàn 2 bước)',
    description: 'Thực thi lệnh bật/tắt thiết bị điều khiển vật lý (máy bơm, van điện từ) qua ThingsBoard RPC có bảo vệ chốt an toàn.',
    category: 'Điều khiển Thiết bị IoT',
    provider: 'ThingsBoard RPC',
    capability: 'BẮT BUỘC xác nhận qua Token thử thách; tự động từ chối nếu độ ẩm đất >= 38% hoặc sắp có mưa lớn >= 15mm.',
    isMutating: true,
  },
  'iot.actuation_control': {
    displayName: 'Điều khiển Phần cứng IoT (Bí danh)',
    description: 'Bí danh tương thích trỏ về công cụ device.control.',
    category: 'Điều khiển Thiết bị IoT',
    provider: 'ThingsBoard RPC',
    capability: 'Đồng bộ tự động với device.control.',
    isMutating: true,
  },

  // =========================================================================
  // 5. KNOWLEDGE BASE & HYBRID RAG
  // =========================================================================
  'knowledge.search': {
    displayName: 'Tra cứu Cơ sở Tri thức Nông nghiệp (Agentic RAG)',
    description: 'Tìm kiếm ngữ nghĩa kết hợp từ khóa (Dense BGE-M3 + Sparse BM25) trong kho tài liệu kỹ thuật dứa MD2 đã thẩm định.',
    category: 'Cơ sở Tri thức & RAG',
    provider: 'Qdrant Vector DB',
    capability: 'Truy xuất tài liệu nông nghiệp chuẩn VietGAP/GlobalGAP với trích dẫn minh bạch theo cấp bằng chứng Level A/B/C/D.',
    isMutating: false,
  },

  // =========================================================================
  // 6. METEOROLOGY & WEATHER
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
    displayName: 'Dự báo Khí hậu Nông nghiệp 3-7 ngày',
    description: 'Dự báo xác suất mưa, lượng mưa tích lũy (mm) và nhiệt độ cực trị trong 3 đến 7 ngày tới tại nông trường.',
    category: 'Khí tượng & Dự báo',
    provider: 'Open-Meteo API',
    capability: 'Hỗ trợ hoãn tưới đón mưa để tiết kiệm chi phí điện năng và bảo vệ bộ rễ chống thối nấm Phytophthora.',
    isMutating: false,
  },
  'weather.current': {
    displayName: 'Thời tiết Hiện tại (Bí danh)',
    description: 'Bí danh tương thích trỏ về weather.get_current.',
    category: 'Khí tượng & Dự báo',
    provider: 'Open-Meteo API',
    capability: 'Đồng bộ tự động với weather.get_current.',
    isMutating: false,
  },
  'weather.forecast': {
    displayName: 'Dự báo Thời tiết (Bí danh)',
    description: 'Bí danh tương thích trỏ về weather.get_forecast.',
    category: 'Khí tượng & Dự báo',
    provider: 'Open-Meteo API',
    capability: 'Đồng bộ tự động với weather.get_forecast.',
    isMutating: false,
  },

  // =========================================================================
  // 7. PREDICTIVE AI MODELS
  // =========================================================================
  'forecast.predict_yield': {
    displayName: 'Dự báo Sản lượng Thu hoạch (XGBoost AI)',
    description: 'Dự đoán năng suất quả dứa MD2 (tấn/ha) theo mô hình máy học XGBoost dựa trên mật độ trồng, tuổi cây và chỉ số NDVI.',
    category: 'Mô hình Dự báo AI',
    provider: 'Farm AI Core',
    capability: 'Tích hợp lượng phân bón NPK và nhiệt tích lũy GDD để ước tính sản lượng xuất khẩu chính xác.',
    isMutating: false,
  },
  'forecast.predict_environment': {
    displayName: 'Dự báo Vi khí hậu Nhà màng (LSTM Time-series)',
    description: 'Dự báo xu hướng nhiệt độ và độ ẩm nhà màng trong 6 - 24 giờ tới bằng mạng nơ-ron hồi quy chuỗi thời gian LSTM.',
    category: 'Mô hình Dự báo AI',
    provider: 'Farm AI Core',
    capability: 'Cảnh báo sớm nguy cơ đọng sương và quá nhiệt để chủ động kích hoạt quạt thông gió hoặc cắt nắng.',
    isMutating: false,
  },

  // =========================================================================
  // 8. COMMUNICATION, REPORTING & SYSTEM
  // =========================================================================
  'notification.send': {
    displayName: 'Gửi Thông báo & Cảnh báo Nông trường',
    description: 'Gửi email, tin nhắn thông báo hoặc webhook khẩn cấp cho kỹ sư quản lý khi xuất hiện nguy cơ vi khí hậu vượt ngưỡng.',
    category: 'Thông báo & Liên lạc',
    provider: 'Notification Service',
    capability: 'Hỗ trợ mẫu email HTML chuyên nghiệp, phân loại mức độ khẩn và lưu vết kiểm toán (Audit Trail).',
    isMutating: true,
  },
  'filesystem.write_report': {
    displayName: 'Xuất & Lưu trữ Báo cáo Canh tác',
    description: 'Tạo và lưu trữ tệp báo cáo tổng hợp kỹ thuật, phân tích tưới tiêu hoặc nhật ký nông vụ vào hệ thống lưu trữ.',
    category: 'Báo cáo & Tệp tin',
    provider: 'Local Storage Service',
    capability: 'Hỗ trợ định dạng Markdown, Excel (OpenPyXL), PDF và JSON với cơ chế bảo vệ phân quyền thư mục.',
    isMutating: true,
  },
  'filesystem.read_file': {
    displayName: 'Đọc Tệp Báo cáo & Tài liệu Lưu trữ',
    description: 'Đọc nội dung tệp báo cáo canh tác hoặc tài liệu nông nghiệp đã lưu trữ trước đó trong phạm vi an toàn.',
    category: 'Báo cáo & Tệp tin',
    provider: 'Local Storage Service',
    capability: 'Bảo vệ nghiêm ngặt chống tấn công Path Traversal, chỉ đọc các tệp tin trong phân vùng storage được cấp phép.',
    isMutating: false,
  },
  'filesystem.list_reports': {
    displayName: 'Liệt kê Danh mục Báo cáo Canh tác',
    description: 'Liệt kê danh sách các tệp tin báo cáo kỹ thuật và nhật ký canh tác hiện có trong hệ thống lưu trữ.',
    category: 'Báo cáo & Tệp tin',
    provider: 'Local Storage Service',
    capability: 'Trả về metadata gồm dung lượng, ngày tạo, định dạng và người tạo báo cáo.',
    isMutating: false,
  },
  'web.search': {
    displayName: 'Tìm kiếm Web Mở rộng (DuckDuckGo Fallback)',
    description: 'Truy vấn tài liệu kỹ thuật nông nghiệp bổ sung trên Internet khi cơ sở tri thức nội bộ không tìm thấy tài liệu.',
    category: 'Tìm kiếm Web',
    provider: 'DuckDuckGo API',
    capability: 'Chỉ được gọi sau khi knowledge.search không có kết quả phù hợp (Chính sách Fallback nghiêm ngặt).',
    isMutating: false,
  },
  'system.request_tool_creation': {
    displayName: 'Đề xuất Mở rộng / Tạo Công cụ Mới',
    description: 'Gửi yêu cầu tích hợp công cụ mới đến kỹ sư hệ thống khi AI Agent nhận diện một nhu cầu nghiệp vụ chưa được hỗ trợ.',
    category: 'Hệ thống & Meta',
    provider: 'Farm AI Core',
    capability: 'Ngăn chặn hiện tượng tự bịa công cụ (Anti-Hallucination), tạo phiếu yêu cầu kỹ thuật vào hàng đợi xét duyệt.',
    isMutating: true,
  },
  'qr.generate': {
    displayName: 'Tạo Mã QR Truy xuất Lô Dứa MD2',
    description: 'Sinh mã QR Code chuẩn hóa liên kết đến cổng thông tin công khai truy xuất nguồn gốc lô hàng xuất khẩu.',
    category: 'Truy xuất & Nhãn dán',
    provider: 'QR Generator Service',
    capability: 'Tạo ảnh mã QR SVG/PNG chứa đường dẫn tra cứu thông tin nhật ký phân bón, kiểm nghiệm và thu hoạch.',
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
  // 10. NOTION OFFICIAL MCP SERVER
  // =========================================================================
  'notion_search': {
    displayName: 'Tìm kiếm Trang & Cơ sở dữ liệu Notion',
    description: 'Tìm kiếm không gian làm việc Notion theo từ khóa để định vị nhật ký canh tác, nhiệm vụ nhân công hoặc quy trình nông học.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Truy vấn bảng dữ liệu và trang ghi chú trong Workspace được kết nối qua giao thức MCP.',
    isMutating: false,
  },
  'notion-search': {
    displayName: 'Tìm kiếm Trang & Cơ sở dữ liệu Notion',
    description: 'Tìm kiếm không gian làm việc Notion theo từ khóa để định vị nhật ký canh tác, nhiệm vụ nhân công hoặc quy trình nông học.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Truy vấn bảng dữ liệu và trang ghi chú trong Workspace được kết nối qua giao thức MCP.',
    isMutating: false,
  },
  'notion_fetch': {
    displayName: 'Truy xuất Nội dung Khối Notion',
    description: 'Đọc chi tiết nội dung các khối (blocks), đoạn văn bản, bảng dữ liệu và danh sách công việc từ một trang Notion.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất văn bản có cấu trúc từ Notion để làm ngữ cảnh hỗ trợ ra quyết định.',
    isMutating: false,
  },
  'notion-fetch': {
    displayName: 'Truy xuất Nội dung Khối Notion',
    description: 'Đọc chi tiết nội dung các khối (blocks), đoạn văn bản, bảng dữ liệu và danh sách công việc từ một trang Notion.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Trích xuất văn bản có cấu trúc từ Notion để làm ngữ cảnh hỗ trợ ra quyết định.',
    isMutating: false,
  },
  'notion_create_page': {
    displayName: 'Tạo Trang Nhật ký Mới trên Notion',
    description: 'Tạo một trang ghi chép nhật ký nông vụ, lịch bón phân hoặc báo cáo kiểm tra sâu bệnh mới trong Notion Workspace.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Tự động tạo biên bản nông nghiệp từ khuyến nghị của Farm AI Agent.',
    isMutating: true,
  },
  'notion-create-page': {
    displayName: 'Tạo Trang Nhật ký Mới trên Notion',
    description: 'Tạo một trang ghi chép nhật ký nông vụ, lịch bón phân hoặc báo cáo kiểm tra sâu bệnh mới trong Notion Workspace.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Tự động tạo biên bản nông nghiệp từ khuyến nghị của Farm AI Agent.',
    isMutating: true,
  },
  'notion_update_page': {
    displayName: 'Cập nhật Trang / Thuộc tính Notion',
    description: 'Sửa đổi thuộc tính trạng thái (Status), ngày tháng hoặc bổ sung nội dung khối vào trang ghi chép Notion đã có.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Cập nhật tiến độ hoàn thành các công việc đồng ruộng hoặc ghi nhận kết quả xử lý bệnh.',
    isMutating: true,
  },
  'notion-update-page': {
    displayName: 'Cập nhật Trang / Thuộc tính Notion',
    description: 'Sửa đổi thuộc tính trạng thái (Status), ngày tháng hoặc bổ sung nội dung khối vào trang ghi chép Notion đã có.',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Cập nhật tiến độ hoàn thành các công việc đồng ruộng hoặc ghi nhận kết quả xử lý bệnh.',
    isMutating: true,
  },
  'notion_query_database': {
    displayName: 'Truy vấn Cơ sở dữ liệu Notion',
    description: 'Truy vấn có lọc và sắp xếp các bản ghi từ bảng dữ liệu Notion (ví dụ: Danh sách lô dứa, Lịch bón phân NPK).',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Lọc bản ghi theo các điều kiện ngày tháng, người phụ trách hoặc mức độ ưu tiên.',
    isMutating: false,
  },
  'notion-query-database': {
    displayName: 'Truy vấn Cơ sở dữ liệu Notion',
    description: 'Truy vấn có lọc và sắp xếp các bản ghi từ bảng dữ liệu Notion (ví dụ: Danh sách lô dứa, Lịch bón phân NPK).',
    category: 'Notion Workspace',
    provider: 'Notion MCP Server',
    capability: 'Lọc bản ghi theo các điều kiện ngày tháng, người phụ trách hoặc mức độ ưu tiên.',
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
