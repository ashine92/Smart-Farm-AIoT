"""Request-scoped observability; never records SQL values or changes tool policy."""
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
import logging
import asyncio
import time
from uuid import uuid4

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.mcp.core.context import current_tool_call_id, current_tool_context

trace_sink = ContextVar("turn_trace_sink", default=None)
_handler_span = ContextVar("handler_trace_span", default=None)
logger = logging.getLogger(__name__)


@contextmanager
def component_span(component):
    """Measure await/CPU sections separately, including cancellation and failure."""
    started = time.monotonic()
    status = 'completed'
    try:
        yield
    except BaseException as error:
        status = 'cancelled' if isinstance(error, asyncio.CancelledError) else 'failed'
        raise
    finally:
        emit('component', component=component, status=status,
             duration_ms=round((time.monotonic()-started)*1000,3))


def emit(phase, **fields):
    fields.setdefault("tool_call_id", current_tool_call_id.get())
    sink = trace_sink.get()
    if sink:
        sink(phase, **fields)
    else:
        ctx = current_tool_context.get()
        logger.info("tool_span %s", {"phase": phase, "event_id": str(uuid4()),
                    "request_id": getattr(ctx, "request_id", None), **fields})


@asynccontextmanager
async def handler_span(tool):
    span_id = f"hdl_{uuid4().hex[:12]}"
    span = {"tool": tool, "queries": 0, "span_id": span_id}
    token = _handler_span.set(span)
    started = time.monotonic_ns()
    status = "completed"
    emit("handler", tool=tool, span_id=span_id, status="started")
    try:
        yield
    except BaseException as error:
        status = "cancelled" if isinstance(error, asyncio.CancelledError) else "failed"
        raise
    finally:
        emit("handler", tool=tool, span_id=span_id, status=status, query_count=span["queries"],
             duration_ms=round((time.monotonic_ns() - started) / 1_000_000, 3))
        _handler_span.reset(token)


@event.listens_for(Engine, "before_cursor_execute")
def before_query(conn, cursor, statement, parameters, context, executemany):
    span = _handler_span.get()
    if span is not None:
        span["queries"] += 1
        context._farm_trace_query = (span, span["queries"], time.monotonic_ns())


@event.listens_for(Engine, "after_cursor_execute")
def after_query(conn, cursor, statement, parameters, context, executemany):
    query = getattr(context, "_farm_trace_query", None)
    if query:
        span, index, started = query
        from app.citations.provenance import record_source, capture, scope_of
        active = capture.get()
        if active:
            compiled = getattr(getattr(context,'compiled',None),'statement',None)
            descriptions = getattr(compiled,'column_descriptions',[]) or []
            resources = list(dict.fromkeys(getattr(d.get('entity'),'__name__','') for d in descriptions if d.get('entity')))[:4]
            record_source('database', 'Bản ghi '+', '.join(resources) if resources else 'Dữ liệu qua truy vấn hệ thống',
                provider=conn.dialect.name, state='queried', scope=scope_of(active['args'],active['ctx']),
                fields=[{'parameter':'operation','value':statement.lstrip().split(None,1)[0].upper()}])
        emit("database", tool=span["tool"], status="completed", query_index=index,
             operation=statement.lstrip().split(None, 1)[0].upper(),
             duration_ms=round((time.monotonic_ns() - started) / 1_000_000, 3))


@event.listens_for(Engine, "handle_error")
def query_error(exception_context):
    context = exception_context.execution_context
    query = getattr(context, "_farm_trace_query", None)
    if query:
        span, index, started = query
        from app.citations.provenance import record_source, capture, scope_of
        active=capture.get()
        if active:
            record_source('database','Truy vấn dữ liệu thất bại',provider=exception_context.engine.dialect.name,
                state='unavailable',scope=scope_of(active['args'],active['ctx']))
        emit("database", tool=span["tool"], status="failed", query_index=index,
             error_type=type(exception_context.original_exception).__name__,
             duration_ms=round((time.monotonic_ns() - started) / 1_000_000, 3))
