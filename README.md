# Smart Farm AIoT Platform 🌱

> A production-ready, 6-layer architecture system that blends Edge Computing, IoT telemetry, and Agentic AI to automate and optimize hydroponic farming.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.2.0-61DAFB.svg)](https://reactjs.org/)


Link demo: https://smart-farm-aiot.vercel.app/login
## Why This Exists

Traditional smart farms collect massive amounts of telemetry data but leave the cognitive load of decision-making entirely on the farmer. This platform solves that by introducing an **Agentic AI layer (FarmAgent)** powered by the Model Context Protocol (MCP). The AI doesn't just read data—it actively queries sensors, interprets anomalies, references agricultural RAG databases, and can autonomously trigger irrigation and climate control systems.

## 🚀 Quick Start

The fastest way to get the Cloud Backend running locally for development.

**Prerequisites**: Docker Desktop, Python 3.10+, Node.js 18+

```bash
# 1. Clone the repository
git clone https://github.com/yourname/smart-farm-aiot.git
cd smart-farm-aiot

# 2. Start the core infrastructure (PostgreSQL, Redis, ThingsBoard, ChromaDB)
docker compose up -d

# 3. Start the FastAPI Backend
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

# (Optional) Seed the database with dummy data
python seed.py

uvicorn app.main:app --reload --port 8000

# 4. Start the React Frontend
cd ../frontend
npm install
npm run dev
```

Your dashboard will be available at `http://localhost:5173`.

## 🏗️ Architecture Report

This project implements a strict 6-layer separation of concerns to ensure scalability from a single greenhouse to a multi-farm enterprise.

```mermaid
graph TD
    subgraph Device Layer
        STM[STM32 Microcontrollers]
        Sensors[pH, EC, Temp, Humidity]
        Camera[ESP32-CAM / USB]
        Relays[Pumps & Fans]
    end

    subgraph Edge Computing Layer
        Pi[Raspberry Pi / Jetson]
        Modbus[Modbus RTU Master]
        YOLO[ONNX Vision Inference]
        Cache[(Offline SQLite)]
    end

    subgraph Communication Layer
        MQTT[MQTT Broker]
        RTSP[RTSP Stream]
    end

    subgraph Cloud & IoT Platform
        TB[ThingsBoard CE]
        PG[(PostgreSQL)]
        RD[(Redis)]
        Chroma[(ChromaDB)]
    end

    subgraph AI Agent Layer
        SK[Semantic Kernel]
        LLM[Qwen2.5 / GPT-5]
        MCP[MCP Tool Registry]
    end

    subgraph Application Layer
        API[FastAPI Backend]
        UI[React Dashboard]
    end

    Sensors --> STM
    STM <-->|Modbus RTU| Modbus
    Camera -->|RTSP| YOLO
    
    Modbus --> Pi
    YOLO --> Pi
    Pi <-->|MQTT| MQTT
    Pi --- Cache
    
    MQTT <--> TB
    TB <--> API
    PG <--> API
    RD <--> API
    Chroma <--> SK
    
    API <--> SK
    SK <--> LLM
    SK <--> MCP
    MCP <--> TB
    
    UI <-->|REST / WebSockets| API
```

### 1. Device & Edge Layer
We use **STM32** for deterministic, hard-real-time sensor polling (pH, EC, NPK) and actuator control. Edge processing is handled by a Raspberry Pi running a Python `asyncio` Service Manager. 
* **Computer Vision at the Edge**: YOLO models run via `onnxruntime` directly on the Edge, analyzing leaf health without streaming heavy video payloads to the cloud.
* **Resilience**: A local SQLite cache guarantees zero data loss during MQTT network outages.

### 2. Cloud & IoT Platform Layer
**ThingsBoard CE** handles raw telemetry ingestion, time-series storage, and rule engine evaluations. **PostgreSQL** handles relational business logic (RBAC, Farm metadata), while **Redis** powers Celery background jobs and WebSockets.

### 3. Agentic AI Layer (The Brain)
Built on **Microsoft Semantic Kernel**, the `FarmAgent` can operate via Local LLMs (Ollama) or Cloud APIs (Azure OpenAI).
* **Model Context Protocol (MCP)**: Instead of hardcoded integrations, the Agent has access to an extensible registry of tools (Database queries, Weather API, ThingsBoard RPC commands).
* **RAG Pipeline**: PDF manuals for hydroponic farming are vectorized into **ChromaDB**, allowing the AI to provide hyper-contextualized agricultural advice.

### 4. Application Layer
A **FastAPI** backend serves the business logic through REST and Server-Sent Events (SSE) for real-time agent chatting. The **React + Vite** frontend uses a modern Bento-grid UI design with dark mode, semantic CSS, and Framer Motion micro-animations.

## 📡 API Reference

The backend provides comprehensive OpenAPI documentation out of the box. Once the backend is running, navigate to:

👉 **[http://localhost:8000/docs](http://localhost:8000/docs)**

### Highlight: Chat Completion Endpoint
```http
POST /api/v1/chat/completions
Content-Type: application/json
Authorization: Bearer <token>

{
  "message": "Nhiệt độ nhà màng số 1 hiện tại là bao nhiêu? Có cần bật quạt không?",
  "farm_id": "uuid-1234"
}
```
*The Agent will autonomously call the `thingsboard.get_telemetry` tool, analyze the temperature, and optionally invoke `thingsboard.send_command` before replying.*

## 🤝 Contributing

We welcome contributions! Please follow our standard process:
1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
