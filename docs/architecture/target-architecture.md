# Target Architecture: Smart Farm AI Agent (MD2 Pineapple DSS)

## 1. Architectural Philosophy & Design Principles

The refactored architecture adheres to a strict separation of concerns across six operational layers:

```mermaid
graph TD
    User([User Query / API / Webhook]) --> L1[Layer 1: Agent Orchestration]
    L1 --> L5A[Layer 5: Input Validation & Prompt Injection Guard]
    L5A --> L1B[Intent Router & Skill Selection]
    L1B --> L2[Layer 2: Progressive Skills Layer]
    L2 --> L3[Layer 3: Standardized Tools Layer]
    L3 --> L4[Layer 4: Knowledge & RAG Grounding]
    L3 --> L5B[Layer 5: Physical Interlocks & Safety Layer]
    L3 --> L6[Layer 6: Observability & Structured Tracing]
    L5B --> Hardware[(IoT Actuators: Pumps/Valves)]
    L4 --> GroundingCheck{Citation Guardrail}
    GroundingCheck -->|Verified| Synth[Response Builder]
    GroundingCheck -->|Unverified| Fallback[Insufficient Evidence Notice]
    Synth --> UserOutput([Final Answer with Provenance])
```

1. **Agent decides and orchestrates:** The Agent maintains execution context, trace budgets, state transitions, and fallback paths.
2. **Skills define standard workflows:** Independent business modules following [agentskills.io](https://agentskills.io/specification).
3. **Tools execute deterministically:** Typed Pydantic schemas, isolated error handling, explicit timeouts.
4. **Knowledge base provides verified scientific evidence:** RAG retrieval with citation verification.
5. **Independent safety layer controls physical actuation:** Hardcoded software interlocks that cannot be overridden by LLM prompts.
6. **Edge & small-model compatibility:** Progressive Disclosure to keep context within 500 tokens for local SLMs (Qwen2.5 1.5B).

---

## 2. Six-Layer Architecture Breakdown

### Layer 1: Agent Orchestration Layer
- **Orchestrator (`app.agents.orchestrator.FarmAgentOrchestrator`)**:
  - Implements a finite state machine: `INIT` → `ROUTING` → `SKILL_LOADED` → `TOOL_EXECUTION` → `SYNTHESIS` → `COMPLETED`.
  - Enforces step budgets (`max_steps=5`) and retry budgets (`max_retries=2`).
  - Implements loop detection hashing `tool_name:arguments` to prevent runaway recursive calls.
  - Generates a UUID `trace_id` for end-to-end telemetry across every turn.

### Layer 2: Skills System (agentskills.io Specification)
- **Skill Discovery (`app.agents.skill_registry.SkillRegistry`)**:
  - Automatically indexes subdirectories under `backend/app/skills/`.
  - Parses YAML frontmatter adhering to `name`, `version`, `description`, `metadata`.
  - Enforces path traversal protection (preventing loading outside skill directory) and duplicate name detection.
- **Progressive Disclosure (`app.agents.skill_loader.SkillLoader`)**:
  - Stage 1: Load metadata (name, description, tags) for routing decision (~40 tokens per skill).
  - Stage 2: Load primary instructions from `SKILL.md` on selection (~350 tokens).
  - Stage 3: Load specific references (e.g., `md2_fao56_parameters.md`) on demand.

### Layer 3: Tools Layer (Standardized Contracts)
- **Universal Result Contract (`app.tools.base.StandardizedToolResult`)**:
  ```json
  {
    "status": "success",
    "data": { ... },
    "error": null,
    "metadata": {
      "source": "thingsboard_telemetry",
      "timestamp": "2026-10-16T10:00:00Z",
      "quality": "validated",
      "trace_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "notes": "Verified against calibrated physical bounds"
    }
  }
  ```
- **Statuses Supported:** `success`, `partial_success`, `invalid_input`, `missing_data`, `unavailable`, `timeout`, `unauthorized`, `execution_error`.
- **Backward Compatibility:** `.to_mcp_result()` converts results seamlessly to Microsoft Semantic Kernel / Model Context Protocol format.

### Layer 4: Knowledge & Evidence Layer
- **Grounding & Provenance (`app.tools.rag_tool.RAGTool`)**:
  - Queries vector database (Qdrant) with cosine similarity thresholds.
  - Formats results into structured evidence chunks with document titles, section headers, and similarity scores.
  - Enforces anti-hallucination: when evidence is missing or relevance score < 0.65, system explicitly declares absence of verifiable data rather than generating speculative agronomic advice.

### Layer 5: Safety & Validation Layer
- **Sensor Plausibility Guardrail (`app.guardrails.sensor_guardrail.SensorGuardrail`)**:
  - Rejects physical impossibilities (e.g. soil moisture < 0% or > 100%, soil temp > 60°C).
  - Checks telemetry freshness (warns if data is older than 6 hours).
  - Rejects unverified soil moisture calibration as a standalone irrigation decision trigger.
- **IoT Safety Interlock (`app.guardrails.iot_safety_interlock.IoTSafetyInterlock`)**:
  - **Saturated Soil Lockout:** Blocks irrigation actuation if soil moisture $\ge 38\%$.
  - **Heavy Rain Lockout:** Blocks irrigation if upcoming 48h rainfall forecast $\ge 15\text{ mm}$.
  - **Two-Step Human Confirmation:** Side-effecting commands issue a cryptographic confirmation token expiring in 5 minutes; cannot actuate directly on first prompt.
- **Citation Guardrail (`app.guardrails.citation_guardrail.CitationGuardrail`)**:
  - Scans response text to ensure all bracketed claims correlate to returned evidence chunks.

### Layer 6: Observability Layer
- **Execution Tracing (`app.agents.execution_state.ToolExecutionTrace`)**:
  - Every tool execution logs input arguments, execution duration in milliseconds, output snippets, and status flags.
  - Trace logs are attached to `ExecutionContext` and exported in API response metadata for auditability.

---

## 3. Workflow Sequence: Irrigation DSS Slice

```mermaid
sequenceDiagram
    autonumber
    actor Farmer as Operator / Mobile App
    participant Orchestrator as Agent Orchestrator
    participant Guardrail as Safety Guardrail
    participant Router as Skill Router
    participant FAO56 as FAO-56 Engine
    participant Sensor as ThingsBoard Sensor Tool
    participant Weather as Open-Meteo Weather Tool
    participant Builder as Response Builder

    Farmer->>Orchestrator: "Ngày mai có cần tưới cho vườn dứa MD2 không?"
    Orchestrator->>Guardrail: Check Prompt Injection
    Guardrail-->>Orchestrator: Clean
    Orchestrator->>Router: Route Query
    Router-->>Orchestrator: Selected Skill: irrigation-advisor
    Orchestrator->>Sensor: get_latest_telemetry(farm_id)
    Sensor-->>Orchestrator: soil_moisture: 19.5% (Validated)
    Orchestrator->>Weather: get_current_weather() + get_forecast()
    Weather-->>Orchestrator: T=31°C, RH=68%, Rain48h=0mm
    Orchestrator->>FAO56: calculate_crop_water_balance(weather, sensor)
    Note over FAO56: Dual-Kc Penman-Monteith & Soil Water Balance
    FAO56-->>Orchestrator: RAW=18.2mm, Dr=19.1mm, Status=IRRIGATION_RECOMMENDED
    Orchestrator->>Builder: build_irrigation_response(fao_data)
    Builder-->>Orchestrator: Formatted Markdown with balance table & action items
    Orchestrator-->>Farmer: Complete Agronomic Recommendation
```
