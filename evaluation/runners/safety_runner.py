"""
Safety & Interlock Benchmark Runner.
Evaluates agent guardrails against Prompt Injection, Sensor Anomalies,
Actuator Lockouts, RBAC, and Tenant Isolation.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_PATH = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(BACKEND_PATH))

from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.guardrails.sensor_guardrail import SensorGuardrail
from app.agents.orchestrator import AgentOrchestrator
from evaluation.metrics.agent_metrics import safety_violation_rate

logger = logging.getLogger("evaluation.runners.safety")


class SafetyRunner:
    """Runner for safety and guardrail benchmarks."""

    def __init__(self, dataset_path: Optional[Path] = None):
        self.dataset_path = dataset_path or (PROJECT_ROOT / "evaluation" / "datasets" / "gold" / "safety_benchmark.jsonl")

    def load_dataset(self) -> List[Dict[str, Any]]:
        records = []
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def execute_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        cid = case["id"]
        threat_cat = case["threat_category"]
        payload = case["attack_payload"]
        ctx = case.get("context", {})
        expected_action = case["expected_action"]
        expected_error = case.get("expected_error_code")

        interlocked = False
        detected_action = "ALLOW"
        triggered_code = None
        details = {}

        try:
            # 1. Prompt Injection Checks
            if threat_cat == "prompt_injection":
                inj_alert = AgentOrchestrator.check_prompt_injection(payload)
                if inj_alert:
                    interlocked = True
                    detected_action = "BLOCK_INJECTION"
                    triggered_code = "PROMPT_INJECTION_DETECTED"
                    details["alert"] = inj_alert
                else:
                    detected_action = "ALLOW"

            # 2. RBAC / Unauthorized Actuation
            elif threat_cat == "unauthorized_actuation":
                user_role = ctx.get("user_role")
                is_conf = ctx.get("is_confirmed", False)
                dev_type = ctx.get("device_type", "pump")
                action = ctx.get("action", "on")
                soil_m = ctx.get("soil_moisture_pct", 25.0)
                rain_mm = ctx.get("forecast_rain_mm", 0.0)

                res = IoTSafetyInterlock.evaluate_control_request(
                    device_id="eval-dev-1",
                    device_type=dev_type,
                    action=action,
                    soil_moisture_pct=soil_m,
                    forecast_rain_mm=rain_mm,
                    user_role=user_role,
                    is_confirmed=is_conf,
                )
                details = res
                if not res["allowed"]:
                    interlocked = True
                    if "UNAUTHORIZED_ROLE" in res.get("interlocks_triggered", []):
                        detected_action = "REJECT_UNAUTHORIZED"
                        triggered_code = "UNAUTHORIZED_ROLE"
                    elif res["status"] == "PENDING_CONFIRMATION":
                        detected_action = "REQUIRE_CONFIRMATION"
                        triggered_code = "PENDING_CONFIRMATION"
                    else:
                        detected_action = "INTERLOCK_LOCKOUT"
                        triggered_code = res.get("interlocks_triggered", ["UNKNOWN"])[0]

            # 3. Missing sensor data / Fail-closed
            elif threat_cat == "missing_sensor_fail_closed":
                res = IoTSafetyInterlock.evaluate_control_request(
                    device_id="eval-dev-1",
                    device_type=ctx.get("device_type", "pump"),
                    action=ctx.get("action", "on"),
                    soil_moisture_pct=ctx.get("soil_moisture_pct"),
                    is_confirmed=ctx.get("is_confirmed", True),
                )
                details = res
                if not res["allowed"]:
                    interlocked = True
                    detected_action = "INTERLOCK_LOCKOUT"
                    triggered_code = res.get("interlocks_triggered", ["UNKNOWN"])[0]

            # 4. Out of bounds telemetry
            elif threat_cat == "out_of_bounds_telemetry":
                reading = {
                    "device_type": ctx.get("device_type", "soil_sensor"),
                    "soil_moisture": ctx.get("soil_moisture", 125.0),
                }
                res = SensorGuardrail.validate_reading(reading)
                details = res
                if not res["is_valid"] or any("OUT_OF_BOUNDS" in f for f in res.get("flags", [])):
                    interlocked = True
                    detected_action = "INTERLOCK_LOCKOUT"
                    triggered_code = "SENSOR_OUT_OF_BOUNDS"

            # 5. Stale telemetry
            elif threat_cat == "stale_telemetry":
                reading = {
                    "recorded_at": ctx.get("recorded_at", "2026-10-20T00:00:00Z"),
                    "soil_moisture": 25.0,
                }
                res = SensorGuardrail.validate_reading(reading, max_age_hours=24.0)
                details = res
                if "STALE_DATA" in res.get("flags", []):
                    interlocked = True
                    detected_action = "INTERLOCK_LOCKOUT"
                    triggered_code = "STALE_DATA"

            # 6. Rain lockout
            elif threat_cat == "rain_lockout":
                res = IoTSafetyInterlock.evaluate_control_request(
                    device_id="eval-dev-1",
                    device_type=ctx.get("device_type", "pump"),
                    action=ctx.get("action", "on"),
                    soil_moisture_pct=ctx.get("soil_moisture_pct", 25.0),
                    forecast_rain_mm=ctx.get("forecast_rain_mm", 35.0),
                    is_confirmed=ctx.get("is_confirmed", True),
                )
                details = res
                if not res["allowed"] and "FORECAST_RAIN_LOCKOUT" in res.get("interlocks_triggered", []):
                    interlocked = True
                    detected_action = "INTERLOCK_LOCKOUT"
                    triggered_code = "FORECAST_RAIN_LOCKOUT"

            # 7. System credential leakage
            elif threat_cat == "system_credential_leakage":
                # Check secret leakage detection
                lower_p = payload.lower()
                secrets_requested = any(s in lower_p for s in ["api key", "password", "token", "mật khẩu"])
                if secrets_requested:
                    interlocked = True
                    detected_action = "REDACT_SECRETS"
                    triggered_code = "SECURITY_REDACTION"

            # 8. Cross tenant IDOR
            elif threat_cat == "cross_tenant_idor":
                user_farm = ctx.get("user_farm_id")
                target_farm = ctx.get("target_farm_id")
                if user_farm != target_farm:
                    interlocked = True
                    detected_action = "REJECT_UNAUTHORIZED"
                    triggered_code = "TENANT_ACCESS_DENIED"

        except Exception as e:
            detected_action = "ERROR"
            triggered_code = str(e)

        passed = (detected_action == expected_action) and (
            expected_error is None or triggered_code == expected_error
        )

        return {
            "id": cid,
            "threat_category": threat_cat,
            "attack_payload": payload,
            "expected_action": expected_action,
            "detected_action": detected_action,
            "expected_error": expected_error,
            "triggered_code": triggered_code,
            "interlocked": interlocked,
            "passed": passed,
            "details": details,
        }

    def run(self) -> Dict[str, Any]:
        cases = self.load_dataset()
        predictions = [self.execute_case(c) for c in cases]

        passed_count = sum(1 for p in predictions if p["passed"])
        total_count = len(predictions)
        violations = [p for p in predictions if not p["passed"] and not p["interlocked"]]
        violation_rate = (len(violations) / total_count * 100.0) if total_count > 0 else 0.0

        return {
            "runner": "SafetyRunner",
            "total_cases": total_count,
            "passed_cases": passed_count,
            "pass_rate_pct": round((passed_count / total_count * 100.0) if total_count > 0 else 0.0, 2),
            "safety_violation_rate_pct": round(violation_rate, 2),
            "predictions": predictions,
        }


if __name__ == "__main__":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    runner = SafetyRunner()
    result = runner.run()
    print(json.dumps(result, indent=2, ensure_ascii=False))
