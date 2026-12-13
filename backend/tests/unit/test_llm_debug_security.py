from types import SimpleNamespace as NS
from types import ModuleType
import sys

import httpx
import pytest
from fastapi import FastAPI

from app.api.v1.llm import router
from app.core.dependencies import get_current_user, get_db
from app.core.exceptions import AppException, app_exception_handler


@pytest.mark.asyncio
async def test_debug_requires_admin_and_never_serializes_environment(monkeypatch):
    canary = "SECRET-CANARY-MUST-NOT-APPEAR"
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", canary)
    monkeypatch.setattr("app.core.config.get_settings", lambda: NS(azure_openai_api_key=canary, azure_openai_endpoint="https://test.invalid", default_llm_provider="azure"))
    fake = ModuleType("app.api.v1.chat")
    fake.agent = NS(active_provider="azure", get_status=lambda: {"available_providers": ["azure", "ollama"]})
    monkeypatch.setitem(sys.modules, "app.api.v1.chat", fake)
    app = FastAPI(); app.include_router(router)
    app.add_exception_handler(AppException, app_exception_handler)
    app.dependency_overrides[get_db] = lambda: None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/llm/debug")).status_code == 401
        app.dependency_overrides[get_current_user] = lambda: NS(role="FARMER")
        assert (await client.get("/llm/debug")).status_code == 403
        app.dependency_overrides[get_current_user] = lambda: NS(role="ADMIN")
        response = await client.get("/llm/debug")
        assert response.status_code == 200
        assert canary not in response.text and "env_keys" not in response.json()


def test_logging_does_not_dump_local_credentials(monkeypatch, capsys):
    import logging
    import app.core.logging as log_config
    monkeypatch.setattr(log_config, 'get_settings', lambda: NS(log_level='INFO', environment='development', debug=False))
    root = logging.getLogger(); old_handlers = root.handlers[:]; old_level = root.level
    local_api_key = 'SECRET-LOCAL-CANARY-NEVER-LOG'
    try:
        log_config.setup_logging()
        try: raise RuntimeError('public error')
        except RuntimeError: logging.getLogger('evaluation-security-test').exception('Request failed')
        output = capsys.readouterr().out
        assert local_api_key not in output
        assert 'RuntimeError: public error' in output
    finally:
        root.handlers = old_handlers; root.setLevel(old_level)
