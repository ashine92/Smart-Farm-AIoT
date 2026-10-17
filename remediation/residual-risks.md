# Residual Risks & Deployment Considerations

## 1. Risk Classification & Assessment

While all 20 audit findings have been completely resolved and independently verified, the following residual risks and operational constraints are documented for subsequent phases prior to production field deployment:

### 1.1. Medium Risks

1. **In-Memory Confirmation Registry Concurrency in Multi-Worker Environments:**
   - *Description:* `backend/app/core/action_confirmation.py` uses a thread-safe in-memory dictionary protected by an `asyncio.Lock` for pending action confirmation tokens.
   - *Impact:* In a multi-process or clustered deployment (e.g., Uvicorn running with `workers > 1`), a confirmation token created on worker A will not be accessible on worker B without sticky sessions or distributed caching.
   - *Mitigation:* For multi-worker production deployments, migrate the confirmation token registry to Redis with atomic `SETNX` and key expiration.

2. **Sensor Hardware Failure & Fail-Closed Pump Lockout:**
   - *Description:* Under `IoTSafetyInterlock`, if soil moisture sensors lose power, disconnect from ThingsBoard, or report corrupted data, pump activation is strictly blocked.
   - *Impact:* During a severe drought, an operator relying purely on automated AI triggers could be blocked from irrigating if sensor telemetry is offline.
   - *Mitigation:* The system provides an explicit emergency manual override procedure at the physical switchboard level, isolated from the AI agent API.

### 1.2. Low Risks

1. **Edge Gateway Clock Drift:**
   - *Description:* `SensorGuardrail` enforces a strict 5-minute future tolerance (`FUTURE_TIMESTAMP`) and 24-hour staleness window.
   - *Impact:* Edge gateways without NTP time synchronization could have their telemetry flagged as invalid or unverified.
   - *Mitigation:* Ensure NTP client services are active on all edge microcontroller gateways and ThingsBoard telemetry ingestion bridges.

2. **Conservative Citation Entailment Thresholds:**
   - *Description:* `CitationGuardrail` requires explicit lexical and numerical alignment with retrieved passages.
   - *Impact:* Factual but loosely rephrased statements might receive an ungrounded warning flag if numbers or technical terms are paraphrased.
   - *Mitigation:* Prompt instructions enforce direct citation quoting and conservative technical terminology.

3. **External Weather API Unit Divergence:**
   - *Description:* `WeatherTool` expects standard metric units (°C, m/s, mm).
   - *Impact:* Switching to a third-party weather provider that returns imperial units (mph, inches) without updating configuration could introduce scale errors.
   - *Mitigation:* Unit validation checks are embedded into the data ingestion layer.

---

## 2. Production Deployment Readiness Assessment

- **Current Readiness State:** `CANDIDATE_FOR_SOFTWARE_DEMO`
- **Field Deployment Readiness:** `PENDING_INDEPENDENT_AUDIT_VERIFICATION` (Requires physical hardware soak testing and Redis clustering migration).
