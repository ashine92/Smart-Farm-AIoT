"""Authentication remains responsive while worker TLS transports initialize."""

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.http_client import background_http_client
from app.main import app


@pytest.mark.asyncio
async def test_slow_worker_transport_does_not_block_auth(monkeypatch):
    from app.core import tb_auth

    started = threading.Event()
    release = threading.Event()
    closed = threading.Event()
    constructor_threads = []

    class WorkerClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            closed.set()

        async def post(self, *args, **kwargs):
            return httpx.Response(200, json={"token": "test-worker-token"},
                                  request=httpx.Request("POST", args[0]))

    def slow_constructor(**kwargs):
        constructor_threads.append(threading.get_ident())
        assert "verify" not in kwargs  # Do not bypass TLS to fix latency.
        started.set()
        assert release.wait(5), "Test did not release transport construction"
        return WorkerClient()

    # Create the real ASGI client before replacing the worker's HTTPX factory.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as api:
        monkeypatch.setattr(tb_auth, "get_settings", lambda: SimpleNamespace(
            thingsboard_username="test", thingsboard_password="test",
            thingsboard_url="https://example.invalid"))
        monkeypatch.setattr(tb_auth, "_cached_token", None)
        monkeypatch.setattr(tb_auth, "_token_expires_at", 0)
        monkeypatch.setattr(httpx, "AsyncClient", slow_constructor)
        worker = asyncio.create_task(tb_auth.get_tb_token())
        try:
            assert await asyncio.to_thread(started.wait, 2)
            response = await asyncio.wait_for(api.get("/api/v1/auth/google-config"), 1)
            assert response.status_code == 200
            assert not worker.done()
            assert len(constructor_threads) == 1
            assert constructor_threads[0] != threading.get_ident()
        finally:
            release.set()
            await worker
        assert closed.is_set()


@pytest.mark.asyncio
async def test_client_closes_after_request_error_and_preserves_tls_settings(monkeypatch):
    client = AsyncMock()
    client.__aenter__.return_value = client
    options = {}

    def factory(**kwargs):
        options.update(kwargs)
        return client

    monkeypatch.setattr(httpx, "AsyncClient", factory)
    with pytest.raises(httpx.ConnectError):
        async with background_http_client(timeout=4.0, verify="/custom/ca.pem"):
            raise httpx.ConnectError("upstream unavailable")
    assert options == {"timeout": 4.0, "verify": "/custom/ca.pem"}
    client.__aexit__.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_transport_failure_keeps_auth_available(monkeypatch):
    from app.core import tb_auth

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as api:
        monkeypatch.setattr(tb_auth, "get_settings", lambda: SimpleNamespace(
            thingsboard_username="test", thingsboard_password="test",
            thingsboard_url="https://example.invalid"))
        monkeypatch.setattr(tb_auth, "_cached_token", None)
        monkeypatch.setattr(tb_auth, "_token_expires_at", 0)

        def unavailable(**kwargs):
            raise OSError("CA store unavailable")

        monkeypatch.setattr(httpx, "AsyncClient", unavailable)
        assert await tb_auth.get_tb_token() is None
        response = await api.get("/api/v1/auth/google-config")
        assert response.status_code == 200
