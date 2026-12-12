"""Per-decision HTTP timing. Never retain headers, request bodies or tokens."""
from contextvars import ContextVar
import time

from ollama import AsyncClient


decision_clock: ContextVar[dict | None] = ContextVar("ollama_decision_clock", default=None)


async def trace_request(request):
    clock = decision_clock.get()
    if clock is None:
        return

    async def trace(event, _info):
        # Capture offsets, not protocol metadata (which may include headers).
        marks = {
            "connection.connect_tcp.started": "connect_start_ms",
            "connection.connect_tcp.complete": "connect_end_ms",
            "http11.send_request_body.complete": "sent_ms",
            "http11.receive_response_headers.complete": "headers_ms",
        }
        if event in marks:
            clock[marks[event]] = round((time.monotonic_ns() - clock["origin"]) / 1e6, 3)

    request.extensions["trace"] = trace


def timed_ollama_client(host):
    return AsyncClient(host=host, event_hooks={"request": [trace_request]})
