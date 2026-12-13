from types import SimpleNamespace as NS
import pytest
from app.services.chat_stream_failure import failure_receipt
from app.core.evaluation_budget import BudgetBlocked


def test_nested_auth_and_budget_failures_are_public_and_bound_to_origin():
    class UpstreamAuth(Exception):
        status_code = 401
    secret = "SECRET-CANARY-PROMPT-OR-API-KEY"
    inner = UpstreamAuth(secret)
    outer = RuntimeError(secret); outer.__cause__ = inner
    receipt = failure_receipt(outer, provider="azure", session_id="session-A", request_id="request-A")
    assert receipt["error_code"] == "MODEL_AUTH_FAILED"
    assert receipt["session_id"] == "session-A" and receipt["request_id"] == "request-A"
    assert receipt["terminal_status"] == "FAILED"
    assert secret not in str(receipt)
    assert failure_receipt(BudgetBlocked(secret), provider="azure", session_id="A", request_id="B")["error_code"] == "EVALUATION_BUDGET_BLOCKED"
