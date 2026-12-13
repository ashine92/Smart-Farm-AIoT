"""Invocation-local RAG budget and spans, without query text or credentials."""
import time
from contextvars import ContextVar
from contextlib import contextmanager
from app.core.turn_trace import emit

deadline = ContextVar("rag_tool_deadline", default=None)


def remaining():
    end = deadline.get()
    return max(0, end-time.monotonic()) if end is not None else None


@contextmanager
def phase(name):
    started = time.monotonic()
    status = "completed"
    try:
        yield
    except BaseException as error:
        status = "cancelled" if type(error).__name__ == "CancelledError" else "failed"
        raise
    finally:
        emit("rag", tool="knowledge.search", rag_phase=name, status=status,
             duration_ms=round((time.monotonic()-started)*1000, 3),
             remaining_ms=round(remaining()*1000, 3) if remaining() is not None else None)
