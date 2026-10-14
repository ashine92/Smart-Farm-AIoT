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
  },
  'web.search': {
    name: 'Tìm kiếm web',
    icon: '🔍',
    description: 'Tìm kiếm thông tin trên Internet qua công cụ Web Search khi cơ sở tri thức chưa có.',
    usage: 'Được gọi khi RAG không tìm thấy tài liệu phù hợp trong cơ sở dữ liệu nội bộ.',
    details: 'Tra cứu thông tin nông nghiệp bổ sung trên Internet và trích dẫn liên kết nguồn cho người dùng.'
  }
};
