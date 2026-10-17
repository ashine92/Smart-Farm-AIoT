# P0 Security Remediation Architecture & Audit Report

## 1. Scope & Security Findings
This document details the architecture and verification evidence for the P0 security findings identified during the Independent Audit:
- **AUDIT-001 (CRITICAL):** WebSocket Authentication Bypass & Privileged ADMIN Fallback.
- **AUDIT-002 (CRITICAL):** Pump RPC Direct Transport Authorization Bypass.
- **AUDIT-009 (HIGH):** IoT Interlock Fail-Open on Missing/NaN Sensor Telemetry.
- **AUDIT-010 (HIGH):** Fabricated Device Acknowledgement (`ACK_RECEIVED`) Telemetry.
- **AUDIT-018 (MEDIUM):** Unbound, Replayable Action Confirmation Tokens.

---

## 2. Centralized Device Command Service (Zero-Trust IoT Pipeline)

Prior to remediation, `POST /api/v1/devices/pump` executed `del current_user` and directly invoked ThingsBoard RPC, completely bypassing farm ownership validation, role checks, and agronomic interlocks.

To permanently eliminate this vulnerability across all transport channels (REST API, WebSocket, AI Agent Tools, MCP Tools, and Scheduled Tasks), a centralized **`DeviceCommandService`** was created in `backend/app/services/device_command_service.py`.

```mermaid
sequenceDiagram
    autonumber
    actor User as Client / AI Agent
    participant Route as API / Tool Handler
    participant DCS as DeviceCommandService
    participant Perm as Server-Side Auth & Scope
    participant Interlock as IoTSafetyInterlock
    participant ActionRegistry as ActionConfirmation
    participant Transport as ThingsBoard RPC
    participant DB as Audit Log DB

    User->>Route: Request Pump Activation (enabled=True)
    Route->>DCS: execute_command(req, current_user, db)
    DCS->>Perm: 1. Validate 'device.control' & Farm Assignment
    alt Unauthorized / Invalid Scope
        Perm-->>DCS: 403 Forbidden / Unauthorized
        DCS-->>Route: 403 Forbidden (0 RPC calls)
    end
    DCS->>ActionRegistry: 2. Check Action Confirmation Token
    alt Token Missing or Invalid
        ActionRegistry-->>DCS: Requires Confirmation (Action Token Generated)
        DCS-->>Route: Status PENDING_CONFIRMATION (0 RPC calls)
    end
    DCS->>Interlock: 3. Agronomic Interlock Evaluation
    alt Soil >= 38% OR Rain >= 15mm OR Sensor Missing/NaN
        Interlock-->>DCS: Interlock Triggered (Fail-Closed)
        DCS-->>Route: 400 Bad Request / Blocked Interlock (0 RPC calls)
    end
    DCS->>ActionRegistry: 4. Atomic Single-Use Token Consumption
    DCS->>Transport: 5. Transmit RPC Command (Mocked in Test)
    Transport-->>DCS: RPC Response (Simulated / Hardware Ack)
    DCS->>DB: 6. Write Tamper-Resistant Audit Log
    DCS-->>Route: Return Granular DeviceCommandResult
```

### Security Properties Enforced
1. **Default Deny:** Anonymous and `VIEWER` roles are rejected with HTTP 403 / 401 with zero RPC transmission.
2. **Tenant / Farm Isolation:** Users cannot actuate devices belonging to unassigned farms.
3. **Session-Bound Action Tokens:** Action confirmation tokens are cryptographically bound to `(user_id, farm_id, device_id, action, session_id)` with a strict 5-minute TTL. Tokens cannot be replayed or used across sessions or devices.
4. **Agronomic Interlock Fail-Closed:** If soil moisture is missing, NaN, infinite, or negative, activation is unconditionally blocked. If soil moisture $\ge 38\%$ or 48h rain forecast $\ge 15\text{ mm}$, activation is locked out to prevent waterlogging.
5. **No Fabricated ACKs:** The system strictly separates `PENDING_CONFIRMATION`, `SIMULATED`, `DISPATCHED`, `TRANSPORT_ACCEPTED`, `DEVICE_ACKNOWLEDGED`, and `DEVICE_REJECTED`.

---

## 3. WebSocket Authentication Hardening (AUDIT-001)

In `backend/app/websocket/handlers.py`:
- All WebSocket connections must provide a valid bearer token either in the connection query parameters (`?token=...`) or within the initial connection handshake frame.
- Unauthenticated or expired tokens cause immediate socket termination with code `4001 (Unauthorized)`.
- Server-side permissions and farm tenant assignments are resolved from the database.
- The `FarmAgent` default fallback role was changed from `ADMIN` to `VIEWER` (read-only, zero device control permissions). Missing `tool_context` will never grant privileged execution rights.

---

## 4. Verification Evidence & Test Summary

All P0 security mechanisms were verified using independent regression tests in `backend/tests/remediation/test_p0_security.py`:

| Test ID | Objective | Expected Result | Actual Result |
|---|---|---|---|
| `test_audit_001_anonymous_websocket_rejected` | Anonymous WS connection attempt | Rejected with close code 4001 | **PASSED** |
| `test_audit_001_invalid_token_websocket_rejected` | Malformed JWT token on WS connect | Rejected with close code 4001 | **PASSED** |
| `test_audit_001_expired_token_websocket_rejected` | Expired JWT token on WS connect | Rejected with close code 4001 | **PASSED** |
| `test_audit_001_missing_tool_context_never_grants_admin` | Chat without tool context | Resolves role to VIEWER, never ADMIN | **PASSED** |
| `test_audit_002_viewer_cannot_control_pump` | VIEWER issues `POST /devices/pump` | HTTP 403, exactly 0 RPC calls | **PASSED** |
| `test_audit_002_missing_confirmation_returns_pending_status` | Command issued without confirmation | Returns `pending_confirmation`, 0 RPC calls | **PASSED** |
| `test_audit_002_forged_or_invalid_confirmation_rejected` | Fake confirmation token | HTTP 400, 0 RPC calls | **PASSED** |
| `test_audit_002_replayed_confirmation_token_rejected` | Replaying consumed token | HTTP 400 on replay, exactly 1 RPC call on first use | **PASSED** |
| `test_audit_002_confirmation_for_device_a_cannot_control_device_b` | Token for Device A applied to Device B | HTTP 400, 0 RPC calls | **PASSED** |
| `test_audit_002_sensor_unavailable_blocks_unsafe_activation` | Activation requested without sensor telemetry | Interlock fails closed, 0 RPC calls | **PASSED** |
| `test_audit_009_missing_soil_moisture_blocked` | `IoTSafetyInterlock` with missing telemetry | `allowed = False`, reason explicit | **PASSED** |
| `test_audit_009_nan_infinity_soil_moisture_blocked` | Telemetry with NaN / Infinity | `allowed = False`, reason explicit | **PASSED** |
| `test_audit_009_negative_soil_moisture_blocked` | Telemetry with negative soil moisture | `allowed = False`, reason explicit | **PASSED** |
| `test_audit_009_high_soil_moisture_lockout` | Soil moisture >= 38% | `allowed = False`, lockout triggered | **PASSED** |
| `test_audit_009_forecast_rain_lockout` | 48h Rain forecast >= 15mm | `allowed = False`, lockout triggered | **PASSED** |
| `test_audit_009_viewer_role_unauthorized` | VIEWER role passed to interlock | `allowed = False`, role unauthorized | **PASSED** |
| `test_audit_010_pending_confirmation_not_reported_as_ack` | Pending action in IoTControlTool | `status = PENDING_CONFIRMATION`, not ACK | **PASSED** |
| `test_audit_010_simulated_rpc_reported_as_simulated` | Mock/simulated control | `data_source = SIMULATED`, `is_simulated = True` | **PASSED** |
| `test_audit_010_hardware_ack_properly_validated` | Real telemetry ACK from actuator | Granular status recorded | **PASSED** |

**Total Phase 1 Tests:** 19 passed, 0 failed, 0 skipped in 1.84s.
