export const TOOL_DOCS = {
  'weather.get_current': {
    name: 'Thời tiết hiện tại',
    icon: '🌤️',
    description: 'Lấy dữ liệu thời tiết thực tế ở thời điểm hiện tại tại trang trại.',
    usage: 'Được gọi khi người dùng hỏi về nhiệt độ, thời tiết bên ngoài ngay lúc này.',
    details: 'Trả về các thông tin như nhiệt độ, độ ẩm, tốc độ gió, và tình trạng thời tiết chung (mưa, nắng, nhiều mây).'
  },
  'weather.get_forecast': {
    name: 'Dự báo thời tiết',
    icon: '📅',
    description: 'Lấy thông tin dự báo thời tiết cho các ngày tới.',
    usage: 'Được gọi khi người dùng hỏi về thời tiết ngày mai, hoặc dự báo tuần tới.',
    details: 'Cung cấp nhiệt độ cao/thấp nhất, xác suất có mưa để hệ thống AI lên lịch tưới nước hợp lý.'
  },
  'thingsboard.get_telemetry': {
    name: 'Dữ liệu cảm biến',
    icon: '📊',
    description: 'Truy xuất dữ liệu trực tiếp từ các cảm biến IoT được lắp đặt tại trang trại.',
    usage: 'Được gọi khi người dùng cần kiểm tra nhiệt độ, độ ẩm đất, hoặc ánh sáng trong nhà màng.',
    details: 'Kết nối qua ThingsBoard API, trả về giá trị mới nhất của các thiết bị (ví dụ: Cảm biến khu vực A).'
  },
  'thingsboard.send_command': {
    name: 'Điều khiển thiết bị',
    icon: '⚙️',
    description: 'Gửi lệnh điều khiển (bật/tắt) xuống các thiết bị chấp hành như máy bơm, quạt gió.',
    usage: 'Được gọi khi người dùng yêu cầu bật hệ thống tưới nước hoặc hệ thống làm mát.',
    details: 'AI sẽ xác minh thiết bị và gửi tín hiệu RPC qua ThingsBoard. Yêu cầu tính chính xác cao.'
  },
  'thingsboard.get_devices': {
    name: 'Danh sách thiết bị',
    icon: '📱',
    description: 'Liệt kê tất cả các thiết bị đang hoạt động trên hệ thống IoT.',
    usage: 'Sử dụng để AI biết trang trại đang có những cảm biến và máy bơm nào.',
    details: 'Trả về tên thiết bị, ID, và trạng thái online/offline.'
  },
  'knowledge.search': {
    name: 'Tìm kiếm kiến thức (RAG)',
    icon: '📚',
    description: 'Tìm kiếm thông tin kỹ thuật nông nghiệp từ cơ sở dữ liệu tài liệu (RAG).',
    usage: 'Được gọi khi người dùng hỏi các câu hỏi chuyên môn (VD: Cách trị bệnh thối nõn trên cây dứa MD2).',
    details: 'Sử dụng công nghệ Vector Search để tìm đoạn tài liệu phù hợp nhất và đưa cho LLM tổng hợp câu trả lời.'
  },
  'vision.analyze_disease': {
    name: 'Phân tích hình ảnh sâu bệnh',
    icon: '🐛',
    description: 'Phân tích hình ảnh cây trồng để nhận diện bệnh hại.',
    usage: 'Được gọi khi người dùng tải lên hình ảnh lá cây bị bệnh.',
    details: 'Sử dụng các mô hình Vision AI (GPT-4V / LLaVA) để chuẩn đoán và đưa ra phác đồ điều trị.'
  }
};
