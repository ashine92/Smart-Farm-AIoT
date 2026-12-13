"""Public failure receipt and persisted owner, without upstream exception bodies."""
from app.core.action_confirmation import turn_owner


def failure_receipt(error, *, provider, session_id, request_id):
    code = "STREAM_FAILED"
    cause = error
    for _ in range(6):
        if cause is None:
            break
        if type(cause).__name__ == "BudgetBlocked":
            code = "EVALUATION_BUDGET_BLOCKED"
            break
        if getattr(cause, "status_code", None) in (401, 403):
            code = "MODEL_AUTH_FAILED"
            break
        cause = getattr(cause, "__cause__", None) or getattr(cause, "__context__", None)
    text = {
        "MODEL_AUTH_FAILED": "Dịch vụ mô hình chưa xác thực được. Yêu cầu chưa hoàn thành; cần kiểm tra cấu hình dịch vụ.",
        "EVALUATION_BUDGET_BLOCKED": "Bộ kiểm soát ngân sách đã chặn lời gọi mô hình. Yêu cầu chưa hoàn thành.",
        "STREAM_FAILED": "Luồng phản hồi gặp lỗi. Yêu cầu chưa hoàn thành; chưa có xác nhận thao tác thành công.",
    }[code]
    return {**turn_owner(session_id, request_id), "error": text, "error_code": code,
            "terminal_status": "FAILED", "provider": provider}


async def persist_failure(receipt, *, user_id, execution_context, trace=None):
    from app.core.database import get_session_context
    from app.repositories.chat_history_repository import ChatHistoryRepository
    from app.services.chat_interaction_history import persist_assistant
    from app.mcp.core.tool_registry import tool_registry
    async with get_session_context() as db:
        repo = ChatHistoryRepository(db)
        await persist_assistant(repo, receipt["session_id"], str(user_id), receipt["error"], tool_registry._redact_sensitive(trace or []),
            {"request_id": receipt["request_id"], "provider": receipt["provider"],
             "terminal_status": "FAILED", "stop_reason": receipt["error_code"],
             "execution_context": execution_context}, 0)
        await db.commit()
