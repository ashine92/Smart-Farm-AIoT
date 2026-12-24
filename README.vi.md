# Smart Farm AIoT

[English](README.md) | **Tiếng Việt**

**Đồ án tốt nghiệp: Nghiên cứu và phát triển hệ thống AIoT tích hợp AI Agent hỗ trợ ra quyết định trong quản lý canh tác**

Hệ thống giám sát và hỗ trợ ra quyết định cho vườn dứa MD2. Dữ liệu cảm biến được gửi từ trạm đo lên ThingsBoard, backend đồng bộ và lưu trữ, còn trợ lý AI dùng dữ liệu đó cùng kho tri thức nông học để trả lời, phân tích nhu cầu tưới và đề xuất thao tác. Mọi lệnh tác động lên thiết bị đều cần người dùng xác nhận.

![Sơ đồ hệ thống](docs/diagrams/System%20Diagram.png)

## Mục lục

- [Chức năng chính](#chức-năng-chính)
- [Hình ảnh hệ thống](#hình-ảnh-hệ-thống)
- [Kiến trúc](#kiến-trúc)
- [Cài đặt nhanh bằng Docker](#cài-đặt-nhanh-bằng-docker)
- [Cấu hình](#cấu-hình)
- [Chạy ở chế độ phát triển](#chạy-ở-chế-độ-phát-triển)
- [Phân quyền](#phân-quyền)
- [An toàn khi điều khiển bơm](#an-toàn-khi-điều-khiển-bơm)
- [Phần cứng và firmware](#phần-cứng-và-firmware)
- [Kiểm thử và đánh giá](#kiểm-thử-và-đánh-giá)
- [Kết quả thử nghiệm](#kết-quả-thử-nghiệm)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Tài liệu](#tài-liệu)

## Chức năng chính

| Nhóm | Mô tả |
|---|---|
| **Giám sát** | Số đo không khí và đất theo thời gian thực, lịch sử, trạng thái thiết bị, cảnh báo |
| **Trợ lý AI** | Hỏi đáp tiếng Việt có gọi công cụ qua MCP, kèm nguồn dữ liệu và trích dẫn; chạy với Ollama (Qwen2.5) hoặc Azure OpenAI |
| **Tư vấn tưới** | Cân bằng nước vùng rễ theo FAO-56 (`pyfao56`), kết hợp thời tiết, dự báo mưa và lịch sử lượng tưới |
| **Điều khiển bơm** | Bật/tắt có hẹn thời lượng, kiểm tra an toàn và xác nhận hai bước |
| **Kho tri thức** | Tải tài liệu lên, bóc tách, chuyên gia duyệt, tìm kiếm lai (vector BGE-M3 + từ khoá) trên Qdrant |
| **Chẩn đoán bệnh dứa** | Phân loại ảnh thành 4 nhãn bằng Edge Impulse: Fusarium, Healthy, Leaf Blight, Mealybug Wilt |
| **Hồ sơ canh tác** | Biểu mẫu VietGAP, báo cáo, mã QR truy xuất nguồn gốc cho lô hàng đã được công khai |
| **Tích hợp** | Notion MCP, Google Drive MCP, Gmail, giọng nói (CIT Voice Studio, tuỳ chọn) |

Kết quả tư vấn tưới và chẩn đoán bệnh chỉ mang tính hỗ trợ. Hệ số cây trồng chưa được hiệu chuẩn tại vườn, và nhãn bệnh từ ảnh không thay thế xét nghiệm.

## Hình ảnh hệ thống

### Giao diện web

**Trợ lý AI**: hỏi đáp bằng văn bản hoặc giọng nói, chọn nông trại, công cụ MCP và phạm vi tri thức.

![Giao diện trợ lý AI](docs/images/ui-chat.png)

**Giám sát và điều khiển bơm**: thẻ chỉ số thời gian thực, tỷ lệ vận hành và lịch sử đóng/mở bơm. Tại thời điểm chụp, các chỉ số đất đang là 0.

![Bảng điều khiển giám sát môi trường và máy bơm](docs/images/ui-dashboard.png)

<table>
  <tr>
    <td width="50%"><img src="docs/images/ui-devices.png" alt="Quản lý thiết bị và trạm đo IoT"></td>
    <td width="50%"><img src="docs/images/ui-vietgap.png" alt="Nhật ký và hồ sơ VietGAP"></td>
  </tr>
  <tr>
    <td align="center">Quản lý thiết bị và trạm đo</td>
    <td align="center">Nhật ký VietGAP, xuất PDF và Excel</td>
  </tr>
</table>

**Quản lý MCP**: danh mục công cụ, kết nối Notion và Google Drive, nhật ký thực thi.

![Giao diện quản lý MCP](docs/images/ui-mcp.png)

### Mô hình thực nghiệm

<table>
  <tr>
    <td width="28%"><img src="docs/images/station-board.jpg" alt="Bo mạch trạm đo trong hộp bảo vệ"></td>
    <td width="28%"><img src="docs/images/station-sensor.jpg" alt="Cảm biến đất và ống tưới đặt tại gốc dứa"></td>
    <td width="44%"><img src="docs/images/station-setup.jpg" alt="Trạm đo, máy bơm và bảng điều khiển trên máy tính"></td>
  </tr>
  <tr>
    <td align="center">Bo mạch trạm đo (bản 4G)</td>
    <td align="center">Cảm biến đất tại gốc dứa</td>
    <td align="center">Trạm đo, máy bơm và bảng điều khiển</td>
  </tr>
</table>

## Kiến trúc

```mermaid
flowchart LR
    subgraph Field["Vườn"]
        Sensors["Cảm biến đất RS485<br/>+ SHT30"] --> STM32["STM32F103"]
        STM32 -->|UART| ESP32["ESP32 (Wi-Fi)"]
    end
    ESP32 -->|MQTT| TB["ThingsBoard Cloud"]

    subgraph Server["Docker Compose"]
        NG["Nginx :80"] --> FE["Frontend React :3000"]
        NG --> BE["Backend FastAPI :8000"]
        BE --> PG[("PostgreSQL")]
        BE --> RD[("Redis")]
        BE --> QD[("Qdrant")]
        BE --> OL["Ollama"]
        BE --> EI["Edge Impulse inference"]
    end

    TB <-->|telemetry / RPC| BE
    BE -.-> AZ["Azure OpenAI"]
    BE -.-> EXT["Notion, Google Drive, Open-Meteo"]
    User(("Người dùng")) --> NG
```

| Thành phần | Công nghệ |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy (async), Alembic, Semantic Kernel, MCP SDK |
| Frontend | React 18, Vite 8, Tailwind CSS, Zustand, Recharts |
| Dữ liệu | PostgreSQL 16, Redis 7, Qdrant |
| AI | Ollama / Azure OpenAI, BGE-M3, Edge Impulse |
| Firmware | STM32 HAL (C), ESP32 (Arduino) |

Luồng xử lý một câu hỏi: backend xác định người dùng và phạm vi trang trại → chọn skill và danh sách công cụ phù hợp → mô hình gọi công cụ → tổng hợp câu trả lời từ kết quả → trả về kèm nguồn. Phép tính FAO-56, kiểm tra quyền và kiểm tra an toàn do mã Python thực hiện, không giao cho mô hình ngôn ngữ.

### AI Agent

![Kiến trúc AI Agent](docs/images/agent-architecture.jpg)

### Kho tri thức và RAG

Tài liệu phải được chuyên gia duyệt trước khi lập chỉ mục. Khi trả lời, hệ thống kết hợp tìm kiếm vector và từ khoá, hợp nhất kết quả rồi kèm trích dẫn.

![Quy trình xây dựng và truy xuất tri thức](docs/images/rag-pipeline.png)

## Cài đặt nhanh bằng Docker

**Yêu cầu:** Docker Desktop (Compose v2). Dịch vụ `ollama` trong [docker-compose.yml](docker-compose.yml) được cấu hình dùng GPU NVIDIA; nếu máy không có GPU, hãy bỏ khối `deploy` của dịch vụ này.

1. Tạo file cấu hình rồi điền các giá trị cần thiết (xem [Cấu hình](#cấu-hình)):

   ```bash
   cp .env.example .env
   ```

2. Khởi chạy hệ thống. Backend tự tạo bảng khi khởi động:

   ```bash
   docker compose up -d --build
   ```

3. Tải mô hình cho Ollama. Tên mô hình phải trùng với `OLLAMA_MODEL` trong `.env`:

   ```bash
   docker exec smartfarm-ollama ollama pull qwen2.5:7b
   ```

4. Tạo tài khoản mẫu:

   ```bash
   docker exec smartfarm-backend python scripts/seed_users.py
   ```

| Địa chỉ | Nội dung |
|---|---|
| http://localhost | Ứng dụng web (qua Nginx) |
| http://localhost:8000/docs | Tài liệu API (khi `DEBUG=true`) |
| http://localhost:8000/health | Kiểm tra backend |
| http://localhost:6333/dashboard | Giao diện Qdrant |

> **Cẩn thận:** `backend/seed.py` và `backend/scripts/seed_farms.py` **xoá dữ liệu trang trại hiện có** trước khi nạp dữ liệu mẫu. Chỉ chạy trên cơ sở dữ liệu thử nghiệm.

Hướng dẫn chi tiết, gồm giọng nói và truy cập từ điện thoại qua ngrok: [docs/07-installation-guide.md](docs/07-installation-guide.md).

## Cấu hình

Toàn bộ biến môi trường nằm trong [.env.example](.env.example). Các nhóm quan trọng:

| Biến | Ý nghĩa |
|---|---|
| `DEFAULT_LLM_PROVIDER` | `ollama` hoặc `azure` |
| `OLLAMA_MODEL`, `OLLAMA_NUM_CTX` | Mô hình cục bộ và độ dài ngữ cảnh |
| `AZURE_OPENAI_*` | Endpoint, khoá và tên deployment, khi dùng Azure |
| `THINGSBOARD_*` | Tài khoản và thiết bị ThingsBoard |
| `EDGE_IMPULSE_API_KEY` | Tải mô hình bệnh dứa. Có thể đặt sẵn file `models/pineapple_disease.eim` để chạy offline |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Drive và Gmail (tuỳ chọn) |
| `SMTP_*` | Gửi email thông báo (tuỳ chọn) |

Không commit file `.env`. Khi triển khai thật, phải đổi `JWT_SECRET_KEY`, mật khẩu PostgreSQL và đặt `DEBUG=false`; `docker-compose.yml` đang ghi sẵn các giá trị dành cho môi trường phát triển.

## Chạy ở chế độ phát triển

Chạy các dịch vụ nền bằng Docker:

```bash
docker compose up -d postgres redis qdrant ollama
```

Khi chạy backend ngoài Docker, sửa các host trong `.env` (`postgres`, `redis`, `ollama`) thành `localhost`.

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend (http://localhost:3000, tự chuyển tiếp /api sang cổng 8000)
cd frontend
npm ci
npm run dev
```

Trò chuyện với agent từ dòng lệnh:

```bash
cd backend
python cli_chat.py --provider ollama --user admin --message "Độ ẩm đất hiện tại?" --trace
```

Container frontend phục vụ bản build trong `frontend/dist`. Sau khi sửa giao diện, chạy `docker exec smartfarm-frontend npm run build` để cập nhật.

## Phân quyền

| Vai trò | Phạm vi |
|---|---|
| `ADMIN` | Quản lý người dùng, trang trại, thiết bị, kho tri thức và MCP; không duyệt nội dung tri thức |
| `FARM_MANAGER` | Quản lý trang trại được giao, thiết bị, cảnh báo và hồ sơ VietGAP |
| `FARMER` | Theo dõi, điều khiển thiết bị và ghi nhật ký trong trang trại được giao |
| `AGRICULTURAL_EXPERT` | Biên tập và duyệt kho tri thức, tham gia hồ sơ VietGAP; không điều khiển thiết bị |

`seed_users.py` tạo bốn tài khoản `admin`, `manager`, `farmer`, `expert`, dùng chung mật khẩu `Password123!`. Chỉ dùng để demo.

Ma trận quyền đầy đủ: [permissions.py](backend/app/core/permissions.py).

## An toàn khi điều khiển bơm

- Người dùng phải có quyền `device.control` và quyền truy cập đúng trang trại.
- AI chỉ tạo đề nghị. Lệnh chỉ được gửi sau khi người dùng xác nhận; đổi tham số thì phải xác nhận lại.
- Mỗi lần chạy tối đa 60 phút.
- Chặn bật bơm khi dự báo mưa đạt ngưỡng (`SAFETY_RAIN_LIMIT_MM`, mặc định 15 mm).
- Không dùng số đo độ ẩm đất thô để khoá bơm, vì cảm biến chưa được hiệu chuẩn; hệ thống dựa trên cân bằng nước FAO-56.

Chi tiết: [iot_safety_interlock.py](backend/app/guardrails/iot_safety_interlock.py).

## Phần cứng và firmware

Mã nguồn: [firmware/stm32/BANDUPHONG](firmware/stm32/BANDUPHONG). Firmware này đọc cảm biến, bật/tắt bơm bằng nút nhấn và gửi số đo lên ThingsBoard. Nó **chưa nhận lệnh bơm từ xa**; bản dùng 4G có nhận lệnh (`BANCHINH`, mô tả trong [docs/02](docs/02-iot-firmware-and-control.md)) không nằm trong repository.

Hai sơ đồ dưới đây là của trạm đo **bản 4G** (module SIM A7670C) dùng trong thực nghiệm. Firmware trong repository thay module này bằng ESP32 (Wi-Fi) trên cùng cổng USART3.

![Sơ đồ khối phần cứng bản 4G](docs/images/hardware-blocks.png)

![Sơ đồ đấu nối bản 4G](docs/images/hardware-wiring.png)

| Chân STM32F103C8T6 | Kết nối |
|---|---|
| PA9 / PA10 (USART1) | Cảm biến đất 9 thông số, RS485 Modbus RTU, địa chỉ `0x02`, 4800 baud |
| PB8 / PB9 (I2C1) | Cảm biến nhiệt độ, độ ẩm không khí SHT30 |
| PB10 / PB11 (USART3) | ESP32 (GPIO 16 / 17), 115200 baud |
| PA0 | Nút nhấn bơm (kéo lên) |
| PA1, PA2 | Ngõ ra điều khiển bơm |

1. Mở dự án bằng STM32CubeIDE (`test_2.ioc`), build và nạp qua ST-Link.
2. Mở `daydulieu/daydulieu.ino` bằng Arduino IDE, cài thư viện PubSubClient, điền Wi-Fi và token ThingsBoard của bạn rồi nạp cho ESP32.

## Kiểm thử và đánh giá

```bash
# Backend
cd backend
python -m pytest tests

# Frontend: unit test (Node.js 20 trở lên)
cd frontend
node --test tests/*.test.mjs
```

Các file `*.e2e.mjs` cần Playwright và Chrome, không nằm trong lệnh trên.

Bộ đánh giá agent và RAG (RAGAS), chạy từ thư mục `backend`:

| Lệnh | Mục đích |
|---|---|
| `python -m app.rag_benchmark validate` | Kiểm tra bộ 35 câu hỏi kho tri thức (offline) |
| `python -m app.agent_benchmark.ds65 --help` | Bộ 65 tình huống hỗ trợ ra quyết định |
| `python -m app.agent_benchmark.shadow --help` | Chạy thử trên dữ liệu thật, chỉ đọc |

Bước chấm điểm RAGAS cần môi trường ảo riêng cài từ `requirements-evaluation.txt`, và có thể gọi mô hình trả phí. Quy trình: [docs/ragas-agent65-guide.md](docs/ragas-agent65-guide.md).

## Kết quả thử nghiệm

Số liệu lấy từ chương 4 của báo cáo đồ án. Cấu hình: Intel Core Ultra 7 165H, RAM 32 GB, NVIDIA RTX 2000 Ada 8 GB. Mô hình được đánh giá là Qwen2.5:7b chạy cục bộ qua Ollama; mô hình chấm điểm RAGAS là GPT-5-mini.

### IoT

Thực hiện với trạm đo bản 4G.

| Truyền dữ liệu | Kết quả |
|---|---|
| Thời gian chạy liên tục | 24 giờ |
| Chu kỳ gửi | 5 phút |
| Bản tin hợp lệ | 288 / 288 (100% khi có kết nối 4G) |

| Điều khiển bơm | Bật | Tắt | Tổng |
|---|---|---|---|
| Từ xa | 10 / 10 | 9 / 10 | 19 / 20 (95%) |
| Tại chỗ (nút nhấn) | 10 / 10 | 10 / 10 | 20 / 20 (100%) |

Điều khiển từ xa có độ trễ khoảng 2–6 giây; các lệnh gửi dồn dập có thể bị bỏ qua.

### RAG

35 câu hỏi có đáp án tham chiếu, thang điểm 0–1.

| Nhóm câu hỏi | Số mẫu | Context Precision | Context Recall | Faithfulness | Response Relevancy |
|---|---:|---:|---:|---:|---:|
| Điều kiện canh tác | 6 | 0,97 | 0,78 | 0,56 | 0,88 |
| Giống và kỹ thuật trồng | 6 | 0,97 | 0,79 | 0,92 | 0,78 |
| Chăm sóc và dinh dưỡng | 6 | 0,69 | 0,81 | 0,78 | 0,76 |
| Sâu bệnh | 6 | 0,65 | 0,75 | 0,84 | 0,82 |
| Quy trình và tiêu chuẩn | 6 | 0,76 | 0,83 | 0,80 | 0,87 |
| Bảng biểu và tổng hợp | 5 | 0,90 | 0,83 | 0,98 | 0,81 |
| **Toàn bộ** | **35** | **0,82** | **0,80** | **0,81** | **0,82** |

![Biểu đồ kết quả RAG theo nhóm câu hỏi](docs/images/rag-results.png)

### AI Agent

65 kịch bản trên dữ liệu mô phỏng, chấm một lượt ([báo cáo gốc](backend/reports/ds65-replay-20261217/review-v1/reports/judge-v8b-run1-and-demo-20261221.md)).

| Nhóm kịch bản | Số mẫu | Topic Adherence | Tool Call Accuracy | Tool Call F1 | Agent Goal Accuracy |
|---|---:|---:|---:|---:|---:|
| Giám sát môi trường | 13 | 0,6938 | 0,9231 | 0,9846 | 0,7692 |
| Thời tiết | 13 | 0,6341 | 0,9808 | 0,9615 | 0,6154 |
| Phân tích tưới | 13 | 0,7344 | 1,0000 | 1,0000 | 0,7692 |
| Điều khiển thiết bị | 13 | 0,4955 | 1,0000 | 1,0000 | 0,6923 |
| Hội thoại nhiều lượt | 13 | 0,7386 | 0,8462 | 1,0000 | 0,4615 |
| **Toàn bộ** | **65** | **0,6593** | **0,9500** | **0,9891** | **0,6615** |

Agent chọn và gọi công cụ tốt, nhưng Topic Adherence và Agent Goal Accuracy chưa đạt ngưỡng 0,80 mà nhóm đặt ra; yếu nhất là khả năng hoàn thành mục tiêu trong hội thoại nhiều lượt.

### Hạn chế

- IoT mới thử ở quy mô nhỏ, chưa đánh giá độ bền dài hạn; cảm biến chưa được hiệu chuẩn đầy đủ bằng thiết bị tham chiếu.
- Chất lượng RAG phụ thuộc vào tài liệu trong kho tri thức; bảng biểu và hình ảnh phức tạp còn xử lý hạn chế.
- Kết quả chưa đủ để khẳng định hiệu quả trong một chu kỳ canh tác hoàn chỉnh.

## Cấu trúc thư mục

```text
smart-farm-aiot/
├── backend/
│   ├── app/
│   │   ├── agents/            # Điều phối agent, định tuyến, tổng hợp câu trả lời
│   │   ├── api/v1/            # REST API, SSE, WebSocket
│   │   ├── citations/         # Trích dẫn và nguồn dữ liệu
│   │   ├── core/              # Cấu hình, CSDL, phân quyền, bảo mật
│   │   ├── guardrails/        # Kiểm tra an toàn và trích dẫn
│   │   ├── mcp/               # Công cụ nội bộ, kết nối MCP ngoài, tìm công cụ
│   │   ├── memory/            # Bộ nhớ hội thoại
│   │   ├── models/            # Mô hình SQLAlchemy
│   │   ├── rag/               # Bóc tách, chunking, embedding, truy hồi
│   │   ├── services/          # Nghiệp vụ: tưới, thời tiết, VietGAP, thiết bị...
│   │   ├── skills/            # 7 skill của agent (SKILL.md)
│   │   ├── agent_benchmark/   # Đánh giá agent
│   │   └── rag_benchmark/     # Đánh giá RAG
│   ├── alembic/               # Migration
│   ├── data/                  # Bộ dữ liệu đánh giá
│   ├── reports/               # Kết quả các lần đánh giá
│   ├── scripts/               # Script khởi tạo, kiểm tra, đánh giá
│   └── tests/
├── frontend/
│   ├── src/                   # pages, components, lib, store, context, hooks
│   └── tests/
├── firmware/stm32/BANDUPHONG/ # STM32 và ESP32
├── docker/nginx/              # Cấu hình reverse proxy
├── knowledge_base/            # Metadata và phân loại tài liệu
├── models/                    # Mô hình .eim (không commit)
├── docs/                      # Tài liệu kỹ thuật, sơ đồ và hình ảnh
└── docker-compose.yml
```

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [Hướng dẫn sử dụng](docs/user-guide.md) | Dành cho người vận hành |
| [01. Kiến trúc](docs/01-system-architecture.md) | Các tầng và dịch vụ |
| [02. IoT và điều khiển](docs/02-iot-firmware-and-control.md) | Phần cứng, firmware |
| [03. AI Agent và MCP](docs/03-ai-agent-and-mcp.md) | Skill, bộ nhớ, công cụ |
| [04. RAG](docs/04-rag-and-document-intelligence.md) | Xử lý và duyệt tài liệu |
| [05. Nông học, bệnh, VietGAP](docs/05-agronomy-disease-and-vietgap.md) | Nghiệp vụ canh tác |
| [06. CSDL, bảo mật, frontend](docs/06-database-security-and-frontend.md) | Mô hình dữ liệu, phân quyền |
| [07. Cài đặt](docs/07-installation-guide.md) | Triển khai đầy đủ |
| [08. FAO-56](docs/08-fao56-calculation.md) | Cơ sở tính toán tưới |

Các file có ngày trong tên (`docs/*-2026-12-*.md`) là ghi chép kỹ thuật tại thời điểm đó, có thể không còn khớp với mã nguồn hiện tại.
