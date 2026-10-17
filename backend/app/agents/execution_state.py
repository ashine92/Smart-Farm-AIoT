"""
Execution State Machine & Context for Agent Orchestrator.
Maintains execution trace, step limits, loop detection, and safe termination guards.
"""

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid


class WorkflowState(str, Enum):
    INIT = "INIT"
    ROUTING = "ROUTING"
    SKILL_LOADED = "SKILL_LOADED"
    TOOL_EXECUTION = "TOOL_EXECUTION"
    VALIDATION = "VALIDATION"
    SYNTHESIS = "SYNTHESIS"
    COMPLETED = "COMPLETED"

    # Edge and fault states
    GUARDRAIL_BLOCKED = "GUARDRAIL_BLOCKED"
    TOOL_ERROR = "TOOL_ERROR"
    TIMEOUT = "TIMEOUT"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    FALLBACK_SYNTHESIS = "FALLBACK_SYNTHESIS"


@dataclass
class ToolExecutionTrace:
    tool_name: str
    arguments: Dict[str, Any]
    duration_ms: float
    status: str
    result_preview: str
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


class ExecutionContext:
    """Manages the full lifecycle of an agent execution turn."""

    def __init__(
        self,
        user_message: str,
        session_id: str,
        user_id: str,
        farm_id: Optional[str] = None,
        max_steps: int = 5,
        max_retries: int = 2,
    ):
        self.trace_id = str(uuid.uuid4())
        self.user_message = user_message
        self.session_id = session_id
        self.user_id = user_id
        self.farm_id = farm_id
        self.start_time = time.time()

        self.state = WorkflowState.INIT
        self.step_count = 0
        self.max_steps = max_steps
        self.max_retries = max_retries

        self.active_skill: Optional[str] = None
        self.skill_rationale: Optional[str] = None
        self.tool_traces: List[ToolExecutionTrace] = []
        self.raw_tool_results: Dict[str, Any] = {}
        self.evidence_chunks: List[Dict[str, Any]] = []

        self.final_answer: Optional[str] = None
        self.is_terminated: bool = False
        self._called_tools_signature: Set[str] = set()

    def transition_to(self, new_state: WorkflowState) -> None:
        """Update workflow state machine."""
        self.state = new_state

    def increment_step(self) -> bool:
        """Increment step and check max step budget. Returns True if can continue."""
        self.step_count += 1
        if self.step_count > self.max_steps:
            self.state = WorkflowState.MAX_STEPS_EXCEEDED
            self.is_terminated = True
            return False
        return True

    def check_loop(self, tool_name: str, arguments: Dict[str, Any]) -> bool:
        """Detect infinite loop calling same tool with same arguments."""
        import json
        arg_sig = json.dumps(arguments, sort_keys=True, default=str)
        call_sig = f"{tool_name}:{arg_sig}"
        if call_sig in self._called_tools_signature:
            return True
        self._called_tools_signature.add(call_sig)
        return False

    def add_trace(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        duration_ms: float,
        status: str,
        result_preview: str,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> None:
        """Record tool execution trace."""
        trace = ToolExecutionTrace(
            tool_name=tool_name,
            arguments=arguments,
            duration_ms=round(duration_ms, 2),
            status=status,
            result_preview=result_preview[:300] if result_preview else "",
            data=data or {},
            error=error,
        )
        self.tool_traces.append(trace)
        if data:
            self.raw_tool_results[tool_name] = data

    @property
    def total_duration_seconds(self) -> float:
        return round(time.time() - self.start_time, 3)

    def to_observability_dict(self) -> Dict[str, Any]:
        """Convert state to observability payload."""
        return {
            "trace_id": self.trace_id,
            "session_id": self.session_id,
            "state": self.state.value,
            "steps_taken": self.step_count,
            "active_skill": self.active_skill,
            "tool_call_count": len(self.tool_traces),
            "total_duration_s": self.total_duration_seconds,
            "is_terminated": self.is_terminated,
        }
