# Smart Farm AIoT

**English** | [Tiếng Việt](README.vi.md)

**Graduation thesis: Research and Development of an AIoT System with an Integrated AI Agent for Decision Support in Crop Management**

A monitoring and decision-support system for an MD2 pineapple farm. A field station sends sensor data to ThingsBoard, and the backend synchronizes and stores it. The AI assistant uses that data together with an agronomy knowledge base to answer questions, analyze irrigation needs and propose actions. Every command that affects a device requires user confirmation.

![System diagram](docs/diagrams/System%20Diagram.png)

## Table of contents

- [Key features](#key-features)
- [Screenshots and photos](#screenshots-and-photos)
- [Architecture](#architecture)
- [Quick start with Docker](#quick-start-with-docker)
- [Configuration](#configuration)
- [Development setup](#development-setup)
- [Roles and permissions](#roles-and-permissions)
- [Pump control safety](#pump-control-safety)
- [Hardware and firmware](#hardware-and-firmware)
- [Testing and evaluation](#testing-and-evaluation)
- [Experimental results](#experimental-results)
- [Project structure](#project-structure)
- [Documentation](#documentation)

## Key features

| Area | Description |
|---|---|
| **Monitoring** | Real-time air and soil readings, history, device status, alerts |
| **AI assistant** | Vietnamese question answering with MCP tool calls, data sources and citations; runs on Ollama (Qwen2.5) or Azure OpenAI |
| **Irrigation advice** | FAO-56 root-zone water balance (`pyfao56`), combined with weather, rain forecasts and irrigation history |
| **Pump control** | Timed on/off control with safety checks and two-step confirmation |
| **Knowledge base** | Document upload, extraction, expert review and hybrid search (BGE-M3 vectors + keywords) on Qdrant |
| **Pineapple disease diagnosis** | Edge Impulse image classification with 4 labels: Fusarium, Healthy, Leaf Blight, Mealybug Wilt |
| **Cultivation records** | VietGAP forms, reports, and traceability QR codes for published batches |
| **Integrations** | Notion MCP, Google Drive MCP, Gmail, voice (CIT Voice Studio, optional) |

Irrigation advice and disease diagnosis are for decision support only. The crop coefficients have not been calibrated on site, and image-based disease labels do not replace laboratory testing.

## Screenshots and photos

The user interface and some diagrams are in Vietnamese.

### Web interface

**AI assistant**: ask questions by text or voice, and choose the farm, MCP tools and knowledge scope.

![AI assistant interface](docs/images/ui-chat.png)

**Monitoring and pump control**: real-time metric cards, pump runtime ratio and on/off history. The soil readings were 0 when this screenshot was taken.

![Environment monitoring and pump control dashboard](docs/images/ui-dashboard.png)

<table>
  <tr>
    <td width="50%"><img src="docs/images/ui-devices.png" alt="IoT device and station management"></td>
    <td width="50%"><img src="docs/images/ui-vietgap.png" alt="VietGAP logs and records"></td>
  </tr>
  <tr>
    <td align="center">Device and station management</td>
    <td align="center">VietGAP logs with PDF and Excel export</td>
  </tr>
</table>

**MCP management**: tool catalog, Notion and Google Drive connections, and execution logs.

![MCP management interface](docs/images/ui-mcp.png)

### Experimental setup

<table>
  <tr>
    <td width="28%"><img src="docs/images/station-board.jpg" alt="Station circuit board in its enclosure"></td>
    <td width="28%"><img src="docs/images/station-sensor.jpg" alt="Soil sensor and irrigation tube at the base of a pineapple plant"></td>
    <td width="44%"><img src="docs/images/station-setup.jpg" alt="Station, pump and dashboard on a laptop"></td>
  </tr>
  <tr>
    <td align="center">Station board (4G version)</td>
    <td align="center">Soil sensor at the plant base</td>
    <td align="center">Station, pump and dashboard</td>
  </tr>
</table>

## Architecture

```mermaid
flowchart LR
    subgraph Field["Farm"]
        Sensors["RS485 soil sensor<br/>+ SHT30"] --> STM32["STM32F103"]
        STM32 -->|UART| ESP32["ESP32 (Wi-Fi)"]
    end
    ESP32 -->|MQTT| TB["ThingsBoard Cloud"]

    subgraph Server["Docker Compose"]
        NG["Nginx :80"] --> FE["React frontend :3000"]
        NG --> BE["FastAPI backend :8000"]
        BE --> PG[("PostgreSQL")]
        BE --> RD[("Redis")]
        BE --> QD[("Qdrant")]
        BE --> OL["Ollama"]
        BE --> EI["Edge Impulse inference"]
    end

    TB <-->|telemetry / RPC| BE
    BE -.-> AZ["Azure OpenAI"]
    BE -.-> EXT["Notion, Google Drive, Open-Meteo"]
    User(("User")) --> NG
```

| Component | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy (async), Alembic, Semantic Kernel, MCP SDK |
| Frontend | React 18, Vite 8, Tailwind CSS, Zustand, Recharts |
| Data | PostgreSQL 16, Redis 7, Qdrant |
| AI | Ollama / Azure OpenAI, BGE-M3, Edge Impulse |
| Firmware | STM32 HAL (C), ESP32 (Arduino) |

How a question is processed: the backend identifies the user and their farm scope → selects the relevant skill and tools → the model calls the tools → an answer is composed from the results → the answer is returned with its sources. FAO-56 calculations, permission checks and safety checks run in Python code and are never delegated to the language model.

### AI Agent

![AI Agent architecture](docs/images/agent-architecture.jpg)

### Knowledge base and RAG

Documents must be approved by an expert before they are indexed. To answer a question, the system combines vector and keyword search, fuses the results and attaches citations.

![Knowledge ingestion and retrieval pipeline](docs/images/rag-pipeline.png)

## Quick start with Docker

**Requirements:** Docker Desktop (Compose v2). The `ollama` service in [docker-compose.yml](docker-compose.yml) is configured for an NVIDIA GPU; if your machine has none, remove that service's `deploy` block.

1. Create the configuration file and fill in the required values (see [Configuration](#configuration)):

   ```bash
   cp .env.example .env
   ```

2. Start the system. The backend creates its tables on startup:

   ```bash
   docker compose up -d --build
   ```

3. Pull the Ollama model. Its name must match `OLLAMA_MODEL` in `.env`:

   ```bash
   docker exec smartfarm-ollama ollama pull qwen2.5:7b
   ```

4. Create the sample accounts:

   ```bash
   docker exec smartfarm-backend python scripts/seed_users.py
   ```

| Address | Content |
|---|---|
| http://localhost | Web application (through Nginx) |
| http://localhost:8000/docs | API documentation (when `DEBUG=true`) |
| http://localhost:8000/health | Backend health check |
| http://localhost:6333/dashboard | Qdrant dashboard |

> **Warning:** `backend/seed.py` and `backend/scripts/seed_farms.py` **delete existing farm data** before loading sample data. Run them only against a test database.

Detailed instructions, including voice and phone access through ngrok: [docs/07-installation-guide.md](docs/07-installation-guide.md) (in Vietnamese).

## Configuration

All environment variables are listed in [.env.example](.env.example). The main groups are:

| Variable | Meaning |
|---|---|
| `DEFAULT_LLM_PROVIDER` | `ollama` or `azure` |
| `OLLAMA_MODEL`, `OLLAMA_NUM_CTX` | Local model and context length |
| `AZURE_OPENAI_*` | Endpoint, key and deployment names, when using Azure |
| `THINGSBOARD_*` | ThingsBoard account and devices |
| `EDGE_IMPULSE_API_KEY` | Downloads the pineapple disease model. You can instead provide `models/pineapple_disease.eim` to run offline |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Drive and Gmail (optional) |
| `SMTP_*` | Email notifications (optional) |

Do not commit the `.env` file. For a real deployment, change `JWT_SECRET_KEY` and the PostgreSQL password, and set `DEBUG=false`; `docker-compose.yml` contains hard-coded values intended for development.

## Development setup

Run the supporting services in Docker:

```bash
docker compose up -d postgres redis qdrant ollama
```

When running the backend outside Docker, change the hosts in `.env` (`postgres`, `redis`, `ollama`) to `localhost`.

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend (http://localhost:3000, proxies /api to port 8000)
cd frontend
npm ci
npm run dev
```

Chat with the agent from the command line:

```bash
cd backend
python cli_chat.py --provider ollama --user admin --message "Độ ẩm đất hiện tại?" --trace
```

The frontend container serves the build in `frontend/dist`. After changing the interface, run `docker exec smartfarm-frontend npm run build` to update it.

## Roles and permissions

| Role | Scope |
|---|---|
| `ADMIN` | Manages users, farms, devices, the knowledge base and MCP; does not approve knowledge content |
| `FARM_MANAGER` | Manages assigned farms, devices, alerts and VietGAP records |
| `FARMER` | Monitors, controls devices and keeps logs within assigned farms |
| `AGRICULTURAL_EXPERT` | Edits and approves the knowledge base and contributes to VietGAP records; cannot control devices |

`seed_users.py` creates four accounts, `admin`, `manager`, `farmer` and `expert`, which share the password `Password123!`. Use them for demos only.

Full permission matrix: [permissions.py](backend/app/core/permissions.py).

## Pump control safety

- The user must have the `device.control` permission and access to the farm in question.
- The AI only creates proposals. A command is sent only after the user confirms it; changing its parameters requires a new confirmation.
- Each run is limited to 60 minutes.
- Turning the pump on is blocked when forecast rain reaches the threshold (`SAFETY_RAIN_LIMIT_MM`, 15 mm by default).
- Raw soil moisture readings are not used to lock the pump because the sensor has not been calibrated; the system relies on the FAO-56 water balance instead.

Details: [iot_safety_interlock.py](backend/app/guardrails/iot_safety_interlock.py).

## Hardware and firmware

Source code: [firmware/stm32/BANDUPHONG](firmware/stm32/BANDUPHONG). This firmware reads the sensors, switches the pump with a push button and sends readings to ThingsBoard. It **does not accept remote pump commands yet**; the 4G version that does (`BANCHINH`, described in [docs/02](docs/02-iot-firmware-and-control.md)) is not included in this repository.

The two diagrams below show the **4G version** of the station (SIM A7670C module) used in the experiments. The firmware in this repository replaces that module with an ESP32 (Wi-Fi) on the same USART3 port.

![Hardware block diagram, 4G version](docs/images/hardware-blocks.png)

![Wiring diagram, 4G version](docs/images/hardware-wiring.png)

| STM32F103C8T6 pin | Connection |
|---|---|
| PA9 / PA10 (USART1) | 9-parameter soil sensor, RS485 Modbus RTU, address `0x02`, 4800 baud |
| PB8 / PB9 (I2C1) | SHT30 air temperature and humidity sensor |
| PB10 / PB11 (USART3) | ESP32 (GPIO 16 / 17), 115200 baud |
| PA0 | Pump push button (pull-up) |
| PA1, PA2 | Pump control outputs |

1. Open the project in STM32CubeIDE (`test_2.ioc`), build it and flash it through ST-Link.
2. Open `daydulieu/daydulieu.ino` in the Arduino IDE, install the PubSubClient library, enter your Wi-Fi credentials and ThingsBoard token, then flash the ESP32.

## Testing and evaluation

```bash
# Backend
cd backend
python -m pytest tests

# Frontend: unit tests (Node.js 20 or later)
cd frontend
node --test tests/*.test.mjs
```

The `*.e2e.mjs` files need Playwright and Chrome and are not covered by the command above.

Agent and RAG evaluation suites (RAGAS), run from the `backend` directory:

| Command | Purpose |
|---|---|
| `python -m app.rag_benchmark validate` | Validates the 35-question knowledge base set (offline) |
| `python -m app.agent_benchmark.ds65 --help` | 65 decision-support scenarios |
| `python -m app.agent_benchmark.shadow --help` | Trial runs on real data, read-only |

RAGAS scoring needs a separate virtual environment installed from `requirements-evaluation.txt` and may call paid models. Procedure: [docs/ragas-agent65-guide.md](docs/ragas-agent65-guide.md).

## Experimental results

The figures come from chapter 4 of the thesis report. Test machine: Intel Core Ultra 7 165H, 32 GB RAM, NVIDIA RTX 2000 Ada 8 GB. The evaluated model was Qwen2.5:7b running locally through Ollama; the RAGAS judge model was GPT-5-mini.

### IoT

Measured with the 4G version of the station.

| Data transmission | Result |
|---|---|
| Continuous run time | 24 hours |
| Sending interval | 5 minutes |
| Valid messages | 288 / 288 (100% while 4G was connected) |

| Pump control | On | Off | Total |
|---|---|---|---|
| Remote | 10 / 10 | 9 / 10 | 19 / 20 (95%) |
| On site (push button) | 10 / 10 | 10 / 10 | 20 / 20 (100%) |

Remote control has a delay of about 2–6 seconds, and commands sent in rapid succession may be ignored.

### RAG

35 questions with reference answers, scored from 0 to 1.

| Question group | Samples | Context Precision | Context Recall | Faithfulness | Response Relevancy |
|---|---:|---:|---:|---:|---:|
| Growing conditions | 6 | 0.97 | 0.78 | 0.56 | 0.88 |
| Varieties and planting techniques | 6 | 0.97 | 0.79 | 0.92 | 0.78 |
| Crop care and nutrition | 6 | 0.69 | 0.81 | 0.78 | 0.76 |
| Pests and diseases | 6 | 0.65 | 0.75 | 0.84 | 0.82 |
| Procedures and standards | 6 | 0.76 | 0.83 | 0.80 | 0.87 |
| Tables and synthesis | 5 | 0.90 | 0.83 | 0.98 | 0.81 |
| **Overall** | **35** | **0.82** | **0.80** | **0.81** | **0.82** |

![RAG results by question group](docs/images/rag-results.png)

### AI Agent results

65 scenarios on simulated data, scored in a single judge run ([original report](backend/reports/ds65-replay-20261217/review-v1/reports/judge-v8b-run1-and-demo-20261221.md), in Vietnamese).

| Scenario group | Samples | Topic Adherence | Tool Call Accuracy | Tool Call F1 | Agent Goal Accuracy |
|---|---:|---:|---:|---:|---:|
| Environment monitoring | 13 | 0.6938 | 0.9231 | 0.9846 | 0.7692 |
| Weather | 13 | 0.6341 | 0.9808 | 0.9615 | 0.6154 |
| Irrigation analysis | 13 | 0.7344 | 1.0000 | 1.0000 | 0.7692 |
| Device control | 13 | 0.4955 | 1.0000 | 1.0000 | 0.6923 |
| Multi-turn conversation | 13 | 0.7386 | 0.8462 | 1.0000 | 0.4615 |
| **Overall** | **65** | **0.6593** | **0.9500** | **0.9891** | **0.6615** |

The agent selects and calls tools well, but Topic Adherence and Agent Goal Accuracy fall short of the project's 0.80 target. Its weakest point is completing the user's goal in multi-turn conversations.

### Limitations

- The IoT station has only been tested at small scale, without a long-term durability assessment; the sensors have not been fully calibrated against reference equipment.
- RAG quality depends on the documents in the knowledge base; handling of complex tables and images is still limited.
- The results are not sufficient to confirm effectiveness over a complete growing cycle.

## Project structure

```text
smart-farm-aiot/
├── backend/
│   ├── app/
│   │   ├── agents/            # Agent orchestration, routing, answer composition
│   │   ├── api/v1/            # REST API, SSE, WebSocket
│   │   ├── citations/         # Citations and data sources
│   │   ├── core/              # Configuration, database, permissions, security
│   │   ├── guardrails/        # Safety and citation checks
│   │   ├── mcp/               # Internal tools, external MCP connections, tool retrieval
│   │   ├── memory/            # Conversation memory
│   │   ├── models/            # SQLAlchemy models
│   │   ├── rag/               # Extraction, chunking, embedding, retrieval
│   │   ├── services/          # Business logic: irrigation, weather, VietGAP, devices...
│   │   ├── skills/            # 7 agent skills (SKILL.md)
│   │   ├── agent_benchmark/   # Agent evaluation
│   │   └── rag_benchmark/     # RAG evaluation
│   ├── alembic/               # Migrations
│   ├── data/                  # Evaluation datasets
│   ├── reports/               # Evaluation run results
│   ├── scripts/               # Setup, check and evaluation scripts
│   └── tests/
├── frontend/
│   ├── src/                   # pages, components, lib, store, context, hooks
│   └── tests/
├── firmware/stm32/BANDUPHONG/ # STM32 and ESP32
├── docker/nginx/              # Reverse proxy configuration
├── knowledge_base/            # Document metadata and classification
├── models/                    # .eim models (not committed)
├── docs/                      # Technical documentation, diagrams and images
└── docker-compose.yml
```

## Documentation

The documents below are mainly in Vietnamese.

| Document | Content |
|---|---|
| [User guide](docs/user-guide.md) | For operators |
| [01. Architecture](docs/01-system-architecture.md) | Layers and services |
| [02. IoT and control](docs/02-iot-firmware-and-control.md) | Hardware, firmware |
| [03. AI Agent and MCP](docs/03-ai-agent-and-mcp.md) | Skills, memory, tools |
| [04. RAG](docs/04-rag-and-document-intelligence.md) | Document processing and review |
| [05. Agronomy, diseases, VietGAP](docs/05-agronomy-disease-and-vietgap.md) | Cultivation workflows |
| [06. Database, security, frontend](docs/06-database-security-and-frontend.md) | Data model, permissions |
| [07. Installation](docs/07-installation-guide.md) | Full deployment |
| [08. FAO-56](docs/08-fao56-calculation.md) | Basis of the irrigation calculations |

Files with a date in their name (`docs/*-2026-12-*.md`) are engineering notes from that time and may no longer match the current source code.
