"""
Farm AIoT Evaluation Framework v2.2 — Section 6 (P0-04):
Run Provenance & Latency Auditor.

Audits and categorizes:
1. `ExecutionMode` provenance:
   - `LIVE_MODEL_INFERENCE`: Live model performed API inference.
   - `LIVE_RAGAS_JUDGE`: Live Ragas evaluation with real LLM Judge.
   - `OFFLINE_REPLAY`: Offline evaluation using pre-saved responses.
   - `DETERMINISTIC_VALIDATION`: Algorithmic/rule-based scoring.
   - `MOCK_TOOL_TEST`: Simulated tool dispatcher tests.
   - `SANDBOX_INTEGRATION`: Full integration in an isolated sandbox.
   - `WOKWI_SIMULATION`: Firmware simulation in Wokwi.
   - `PHYSICAL_HARDWARE`: Physical ESP32 hardware device.
   - `NOT_EXECUTED`: Not run / Blocked.

2. Latency Provenance:
   - Clarifies whether reported latency measures network round-trip, local token generation,
     or deterministic retriever execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Sequence


@dataclass
class LatencyProfile:
    """Detailed breakdown of end-to-end execution latency."""
    retrieval_ms: float = 0.0
    rerank_ms: float = 0.0
    generation_ms: float = 0.0
    tool_ms: float = 0.0
    total_wall_clock_ms: float = 0.0
    is_live_network: bool = False
    is_deterministic_local: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "retrieval_ms": round(self.retrieval_ms, 2),
            "rerank_ms": round(self.rerank_ms, 2),
            "generation_ms": round(self.generation_ms, 2),
            "tool_ms": round(self.tool_ms, 2),
            "total_wall_clock_ms": round(self.total_wall_clock_ms, 2),
            "is_live_network": self.is_live_network,
            "is_deterministic_local": self.is_deterministic_local,
            "latency_scope": (
                "LIVE_NETWORK_END_TO_END"
                if self.is_live_network
                else "LOCAL_DETERMINISTIC_TEST_HARNESS"
            ),
        }


class RunProvenanceAuditor:
    """Audits the provenance, checksums, and execution mode of evaluation runs."""

    @staticmethod
    def compute_sha256(file_path: Path) -> str:
        """Computes SHA-256 hash of a file."""
        if not file_path.exists():
            return ""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    @classmethod
    def audit_run_directory(cls, run_dir: Path) -> Dict[str, Any]:
        """
        Scans a run directory and determines:
        - Run completion status (COMPLETED, INCOMPLETE, FAILED).
        - Artifact checksums.
        - Execution mode transparency.
        """
        run_d = Path(run_dir)
        manifest_p = run_d / "manifest.json"
        metrics_p = run_d / "metrics.json"

        if not run_d.exists():
            return {"status": "NOT_FOUND", "run_dir": str(run_d)}

        has_manifest = manifest_p.exists()
        has_metrics = metrics_p.exists()

        manifest_data: Dict[str, Any] = {}
        if has_manifest:
            try:
                manifest_data = json.loads(manifest_p.read_text(encoding="utf-8"))
            except Exception:
                manifest_data = {"error": "CORRUPTED_MANIFEST"}

        # Calculate artifact checksums
        checksums: Dict[str, str] = {}
        for p in run_d.glob("*"):
            if p.is_file():
                checksums[p.name] = cls.compute_sha256(p)

        is_completed = has_manifest and has_metrics and ("error" not in manifest_data)

        return {
            "run_dir": str(run_d),
            "run_id": manifest_data.get("run_id", run_d.name),
            "status": "COMPLETED" if is_completed else "INCOMPLETE",
            "execution_mode": manifest_data.get("config", {}).get("execution_mode", "UNKNOWN"),
            "model": manifest_data.get("config", {}).get("model", "UNKNOWN"),
            "provider": manifest_data.get("config", {}).get("provider", "UNKNOWN"),
            "timestamp_utc": manifest_data.get("timestamp_utc", ""),
            "artifacts_count": len(checksums),
            "artifact_checksums": checksums,
        }

