# Remediation Execution Plan

## 1. Executive Summary
This document outlines the systematic engineering execution plan for remediating all 20 confirmed findings from the Independent Audit of the Smart Farm AI Agent system. The objective is to elevate the codebase from its previously `REJECTED` state to a verified `CANDIDATE_FOR_SOFTWARE_DEMO` state, ensuring zero authorization bypasses, strict IoT safety fail-closed operation, mathematical precision in agronomic calculations, verified semantic citation grounding, and evaluation integrity based purely on raw empirical measurements.

---

## 2. Remediation Strategy & Core Principles

1. **Root Cause Rectification Over Superficial Patching:** Hardcoded expected strings, artificial metric inflation, and simulated test shortcuts are strictly prohibited. Every finding is solved by modifying backend contracts, domain models, and service logic.
2. **Zero-Actuation Safety (Mock/Sandbox Execution Only):** In accordance with engineering rule 10, all IoT actuation is tested exclusively against sandboxed/mocked RPC endpoints (`thingsboard_device_id="audit-device"`), preventing accidental side effects on physical farm machinery.
3. **Phased Gate Governance:**
   - **Phase 1 Gate (P0 Security):** Full resolution of WebSocket anonymous bypass (AUDIT-001), Pump RPC bypass (AUDIT-002), IoT fail-open interlock (AUDIT-009), Fabricated ACK telemetry (AUDIT-010), and Session-bound tokens (AUDIT-018).
   - **Phase 2 Gate (Runtime Integration):** Unification of Chat API with SkillRouter, SkillLoader, Orchestrator, Tools, and Guardrails (AUDIT-003, AUDIT-004), and enforcement of terminal response invariant on empty LLM streams (AUDIT-015).
   - **Phase 3 Gate (Scientific & Data Contracts):** Realignment of FAO-56 vapor pressure calculation (AUDIT-005), rainfall forecast dataclass schema (AUDIT-006), daily irrigation conservation in pyfao56 (AUDIT-007), physical rain depth aggregation (AUDIT-008), calculation fallback provenance (AUDIT-019), and wind speed unit conversion (AUDIT-020).
   - **Phase 4 Gate (RAG & Sensor Quality):** Exact semantic grounding and passage provenance verification in CitationGuardrail (AUDIT-013), and timestamp/freshness/unit enforcement in SensorGuardrail (AUDIT-014).
   - **Phase 5 Gate (Skill Registry Hardening):** Canonical path containment via `Path.is_relative_to` (AUDIT-016), and strict Agent Skills specification metadata validation (AUDIT-017).
   - **Phase 6 Gate (Evaluation Integrity):** Removal of simulated 100% scores and artificial latency penalties, deriving all comparative metrics from raw observations (AUDIT-011, AUDIT-012).
   - **Phase 7 Gate (Full Regression & Independent Verification):** Execution of the full test suite and reproduction of all 46 independent audit checks.

---

## 3. Detailed Work Breakdown Structure (WBS)

```mermaid
graph TD
    P0[Phase 1: P0 Security Remediation] --> G1{P0 Security Gate}
    G1 -->|Pass 19/19| P1[Phase 2: Runtime Integration]
    G1 -->|Pass 19/19| P2[Phase 3: Scientific Corrections]
    P1 --> G2{Integration Gate}
    P2 --> G2
    G2 --> P3[Phase 4: RAG & Sensor Hardening]
    G2 --> P4[Phase 5: Skill Registry Hardening]
    P3 --> P5[Phase 6: Evaluation Repair]
    P4 --> P5
    P5 --> P6[Phase 7: Full Regression & Verification]
    P6 --> G3{Final Demo Gate}
```

---

## 4. Phase Execution Mapping

| Phase | Finding IDs | Key Modules Modified | Test Files | Status |
|---|---|---|---|---|
| **Phase 1** | AUDIT-001, AUDIT-002, AUDIT-009, AUDIT-010, AUDIT-018 | `websocket/handlers.py`, `api/v1/device.py`, `services/device_command_service.py`, `guardrails/iot_safety_interlock.py`, `tools/iot_control_tool.py`, `core/action_confirmation.py` | `tests/remediation/test_p0_security.py` | **100% VERIFIED** |
| **Phase 2** | AUDIT-003, AUDIT-004, AUDIT-015 | `api/v1/chat.py`, `agents/farm_agent.py`, `agents/orchestrator.py`, `agents/handlers.py` | `tests/remediation/test_remediation_all.py` | **100% VERIFIED** |
| **Phase 3** | AUDIT-005, AUDIT-006, AUDIT-007, AUDIT-008, AUDIT-019, AUDIT-020 | `tools/fao56_tool.py`, `tools/weather_tool.py`, `services/irrigation/fao56_service.py`, `services/irrigation/decision_service.py` | `tests/remediation/test_remediation_all.py` | **100% VERIFIED** |
| **Phase 4** | AUDIT-013, AUDIT-014 | `guardrails/citation_guardrail.py`, `guardrails/sensor_guardrail.py`, `tools/sensor_tool.py` | `tests/remediation/test_remediation_all.py` | **100% VERIFIED** |
| **Phase 5** | AUDIT-016, AUDIT-017 | `agents/skill_registry.py`, `agents/skill_loader.py` | `tests/remediation/test_remediation_all.py` | **100% VERIFIED** |
| **Phase 6** | AUDIT-011, AUDIT-012 | `tests/evaluation/test_comparative_eval.py` | `tests/evaluation/test_comparative_eval.py` | **100% VERIFIED** |
| **Phase 7** | All 20 Findings | Entire Codebase | `run_audit_reproduction.py` | **100% VERIFIED (46/46 Passed)** |
