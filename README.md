# Smart Farm AIoT System

Hệ thống quản lý canh tác nông nghiệp thông minh tích hợp IoT, Edge Computing, Computer Vision và AI Agent (Semantic Kernel), chuyên dụng cho canh tác xà lách.

## Kiến trúc 6 Lớp (6-Layer Architecture)

Hệ thống được thiết kế theo tiêu chuẩn Production với 6 lớp rõ ràng:

1. **Thiết bị & Cảm biến (Device Layer)**
   - Vi điều khiển STM32
   - Camera ESP32-CAM / USB Camera
   - Cảm biến môi trường & dinh dưỡng (Nhiệt độ, độ ẩm, pH, EC, NPK)
   - Bộ chấp hành (Bơm nước, Quạt, Rơ-le)

2. **Giao tiếp Dữ liệu (Communication Layer)**
   - **Modbus RTU**: Giao tiếp công nghiệp từ Edge Device xuống các bộ Controller (STM32).
   - **MQTT**: Gửi/nhận bản tin Telemetry và RPC Control giữa Edge và Cloud (ThingsBoard).
   - **RTSP/HTTP**: Stream video từ Camera để Edge phân tích.

3. **Xử lý Biên (Edge Computing Layer)**
   - Triển khai trên Raspberry Pi hoặc Jetson Nano.
   - **Computer Vision (ONNX Runtime)**: Xử lý YOLO object detection để phát hiện bệnh trên lá xà lách trực tiếp tại Edge, không cần gửi hình ảnh gốc lên Cloud.
   - **Service Manager (Python Asyncio)**: Điều phối đồng thời Modbus Polling, MQTT Publishing, và Camera Inference.
   - **Offline Cache (SQLite)**: Lưu tạm dữ liệu khi mất kết nối mạng và tự động đồng bộ lại lên Cloud (Resilience).

4. **Nền tảng Đám mây (Cloud & IoT Platform Layer)**
   - **ThingsBoard CE**: Quản lý thiết bị IoT, nhận Telemetry, lưu trữ chuỗi thời gian (Timeseries Database), xử lý Rule Engine và kích hoạt cảnh báo (Alarms).
   - **PostgreSQL**: Lưu trữ quan hệ (User, RBAC, Farm, Cấu hình).
   - **Redis & Celery**: Background Jobs.
   - **ChromaDB**: Cơ sở dữ liệu Vector cho tính năng RAG.

5. **Trí tuệ nhân tạo (AI Agent Layer)**
   - **Microsoft Semantic Kernel (SK)**: Quản lý Agentic workflows.
   - **FarmAgent**: LLM cục bộ (Ollama - Qwen2.5) hoặc Cloud (Gemini) đóng vai trò Chuyên gia Nông nghiệp.
   - **MCP Bridge Plugin**: Kết nối Agent với Model Context Protocol (MCP) Server để lấy dữ liệu cảm biến, danh sách thiết bị và điều khiển thiết bị thông qua ThingsBoard RPC.
   - **RAG Pipeline**: Tìm kiếm ngữ nghĩa tài liệu kỹ thuật nông nghiệp thông qua PyMuPDF và ChromaDB.

6. **Giao diện & Ứng dụng (Application Layer)**
   - **FastAPI Backend**: Cung cấp REST API cho toàn bộ hệ thống (Auth, CRUD, Chat SSE Streaming).
   - **Vite + React Frontend**: Dashboard quản lý, nhúng ThingsBoard Dashboard và giao diện Chatbot thời gian thực.
   - **Bảo mật**: JWT Bearer token và Role-Based Access Control (RBAC).

## Triển khai (Deployment)

Hệ thống được thiết lập sẵn với Docker Compose và tự động hóa qua GitHub Actions.

### Chạy Cloud Backend (Local/Dev)
```bash
docker compose up -d
```
Hệ thống sẽ tự khởi chạy: PostgreSQL, Redis, ThingsBoard, Ollama, ChromaDB, FastAPI Backend, Celery Worker, và React Frontend.

### Khởi chạy Edge Service
Trên thiết bị Edge (Raspberry Pi/Jetson):
```bash
cd edge_service
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m edge_service.main
```

## Tính Năng Nổi Bật
- **100% Bất đồng bộ (Asynchronous)**: Sử dụng `asyncio`, `aiomqtt`, `asyncpg`, FastAPI.
- **Edge Inference Tối Ưu**: Sử dụng `onnxruntime` cho YOLO để chạy mượt mà trên CPU của Raspberry Pi.
- **Tính Kiên Rỉ (Resilience)**: Edge service tự động cache dữ liệu vào SQLite khi rớt mạng MQTT và đồng bộ sau.
- **Trợ lý AI Đa Công Cụ**: FarmAgent có thể lấy dữ liệu trực tiếp từ Database, hoặc gửi lệnh điều khiển xuống Relay thông qua chuẩn Model Context Protocol (MCP).
- **RAG Tích Hợp**: Upload tài liệu (PDF) canh tác thủy canh/đất để AI học và trả lời chính xác dựa trên ngữ cảnh riêng của trang trại.
