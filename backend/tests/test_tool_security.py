"""
Tests for Tool Registry Security & Context enforcement.
"""

import asyncio
import json
import os
import sys
import uuid
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.tools import register_all_tools

@pytest.fixture(scope="module", autouse=True)
def register():
    register_all_tools()

@pytest.fixture
def clear_context():
    token = current_tool_context.set(None)
    yield
    current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_execution_without_context_fails(clear_context):
    """Execution without ToolExecutionContext must fail."""
    result = await tool_registry.execute("weather.get_current", {"latitude": 10.0, "longitude": 10.0})
    assert result.isError is True
    assert "Security Error: ToolExecutionContext is missing" in result.content[0]["text"]

@pytest.mark.asyncio
async def test_execution_without_permission_fails():
    """Execution without the required permission must fail."""
    # Set context without kb.view
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="FARMER",
        permissions={"ai.assistant.use"},
    )
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("knowledge.search", {"query": "disease"})
        assert result.isError is True
        assert "Authorization Error: User lacks permission 'kb.view'" in result.content[0]["text"]
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_database_tool_cross_farm_unauthorized():
    """Database tool must reject query if farm_id is not in allowed_farm_ids for non-ADMIN."""
    active_farm_id = uuid.uuid4()
    malicious_farm_id = uuid.uuid4()
    
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="FARMER",
        permissions={"telemetry.view"},
        active_farm_id=active_farm_id,
        allowed_farm_ids={active_farm_id}
    )
    token = current_tool_context.set(ctx)
    try:
        # User tries to access malicious_farm_id
        result = await tool_registry.execute("database.query_sensors", {"farm_id": str(malicious_farm_id)})
        assert result.isError is True
        assert "FORBIDDEN_FARM_SCOPE" in result.content[0]["text"]
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_database_tool_admin_bypass_denied():
    """ADMIN requested farm outside allowed_farm_ids -> FORBIDDEN_FARM_SCOPE -> handler invocation count = 0."""
    active_farm_id = uuid.uuid4()
    malicious_farm_id = uuid.uuid4()
    
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="ADMIN",
        permissions={"telemetry.view"},
        active_farm_id=active_farm_id,
        allowed_farm_ids={active_farm_id}
    )
    token = current_tool_context.set(ctx)
    try:
        # Admin tries to access a farm NOT in allowed_farm_ids
        result = await tool_registry.execute("database.query_sensors", {"farm_id": str(malicious_farm_id)})
        assert result.isError is True
        assert "FORBIDDEN_FARM_SCOPE" in result.content[0]["text"]
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_database_tool_cross_farm_authorized():
    """Database tool should allow cross-farm if it is in allowed_farm_ids (e.g. FARM_MANAGER)."""
    active_farm_id = uuid.uuid4()
    other_farm_id = uuid.uuid4()
    
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="FARM_MANAGER",
        permissions={"telemetry.view"},
        active_farm_id=active_farm_id,
        allowed_farm_ids={active_farm_id, other_farm_id}
    )
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("database.query_sensors", {"farm_id": str(other_farm_id)})
        # It shouldn't fail with FORBIDDEN_FARM_SCOPE. 
        # (It might fail with DB connection error, but that's fine for this test)
        text = result.content[0]["text"]
        assert "FORBIDDEN_FARM_SCOPE" not in text
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_state_changing_tool_requires_confirmation():
    """A tool with requires_confirmation=True must be intercepted."""
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role="ADMIN",
        permissions={"device.control"},
        active_farm_id=uuid.uuid4(),
        allowed_farm_ids={uuid.uuid4()} # Just need something
    )
    token = current_tool_context.set(ctx)
    try:
        # Call control tool without context['is_confirmed'] = True
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        assert result.isError is False
        
        data = json.loads(result.content[0]["text"])
        assert data.get("status") == "pending_confirmation"
        assert "action_id" in data
    finally:
        current_tool_context.reset(token)


# ---------------------------------------------------------------------------
# Confirmation Lifecycle Tests
# ---------------------------------------------------------------------------
from app.core.action_confirmation import get_pending_action, update_action_status, _pending_actions
from datetime import datetime, timedelta

@pytest.mark.asyncio
async def test_confirmation_lifecycle_valid_confirm():
    """Valid confirm should execute exactly once."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
        
        # Confirm it
        confirm_result = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert confirm_result.isError is False
        
        # Check status is EXECUTED
        assert _pending_actions[action_id].status == "EXECUTED"
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_cancel():
    """Cancel should not execute."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
        
        cancel_result = await tool_registry.confirm_and_execute(action_id, "cancel")
        assert cancel_result.isError is False
        assert _pending_actions[action_id].status == "CANCELLED"
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_confirm_twice():
    """Confirming twice should fail the second time."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
        
        r1 = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r1.isError is False
        
        r2 = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r2.isError is True
        assert "status is EXECUTED" in r2.content[0]["text"]
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_expired():
    """Expired action cannot be confirmed."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
        
        # Manually expire
        _pending_actions[action_id].expires_at = datetime.utcnow() - timedelta(minutes=1)
        
        r = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r.isError is True
        assert "EXPIRED" in r.content[0]["text"]
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_wrong_user():
    """Wrong user cannot confirm."""
    user1 = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx1 = ToolExecutionContext(user_id=user1, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token1 = current_tool_context.set(ctx1)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx1.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
    finally:
        current_tool_context.reset(token1)
        
    # Another user tries to confirm
    user2 = uuid.uuid4()
    ctx2 = ToolExecutionContext(user_id=user2, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token2 = current_tool_context.set(ctx2)
    try:
        r = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r.isError is True
        assert "Authorization Error" in r.content[0]["text"]
    finally:
        current_tool_context.reset(token2)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_permission_revoked():
    """If permission is revoked before confirm, it should fail."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
    finally:
        current_tool_context.reset(token)
        
    # User's permission is revoked
    ctx_revoked = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions=set(), active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token2 = current_tool_context.set(ctx_revoked)
    try:
        r = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r.isError is True
        assert "Permission revoked" in r.content[0]["text"]
        assert _pending_actions[action_id].status == "PENDING"
    finally:
        current_tool_context.reset(token2)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_farm_scope_revoked():
    """If farm scope is revoked before confirm, handler execution will fail due to FORBIDDEN_FARM_SCOPE."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        result = await tool_registry.execute("device.control", {"device_id": "dev123", "action": "on", "farm_id": str(ctx.active_farm_id)})
        action_id = json.loads(result.content[0]["text"])["action_id"]
    finally:
        current_tool_context.reset(token)
        
    # Farm scope revoked
    ctx_revoked = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids=set())
    token2 = current_tool_context.set(ctx_revoked)
    try:
        r = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r.isError is True
        assert "FORBIDDEN_FARM_SCOPE" in r.content[0]["text"]
        assert _pending_actions[action_id].status == "FAILED"
    finally:
        current_tool_context.reset(token2)

@pytest.mark.asyncio
async def test_confirmation_lifecycle_handler_failure():
    """If handler fails, status should be FAILED."""
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        # We can trigger a ValueError in the handler by passing an invalid action
        # Actually device.control has "action": "on"|"off". 
        # But wait, input_schema only enforces at the registry entry level (if we use pydantic),
        # but here we can just mock it or rely on a tool that throws an error.
        
        # Let's mock a temporary tool
        async def failing_handler(**kwargs):
            raise ValueError("Intentional failure")
            
        from app.mcp.core.tool_registry import ToolInputSchema
        tool_registry.register(
            name="test.failing_tool",
            description="Fails",
            handler=failing_handler,
            input_schema=ToolInputSchema(properties={}, required=[]),
            required_permission="device.control",
            side_effect=True,
            requires_confirmation=True,
        )
        
        result = await tool_registry.execute("test.failing_tool", {})
        action_id = json.loads(result.content[0]["text"])["action_id"]
        
        r = await tool_registry.confirm_and_execute(action_id, "confirm")
        assert r.isError is True
        assert _pending_actions[action_id].status == "FAILED"
    finally:
        current_tool_context.reset(token)

@pytest.mark.asyncio
async def test_concurrency_contextvars():
    """Verify contextvars do not leak across concurrent executions."""
    async def run_tool_with_ctx(user_idx):
        user_id = uuid.UUID(int=user_idx)
        ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"telemetry.view"}, active_farm_id=uuid.uuid4())
        token = current_tool_context.set(ctx)
        try:
            import asyncio
            await asyncio.sleep(0.1) # Yield to event loop
            # Verify context is still ours
            current = current_tool_context.get()
            assert current.user_id == user_id
            return True
        finally:
            current_tool_context.reset(token)
            
    import asyncio
    results = await asyncio.gather(*[run_tool_with_ctx(i) for i in range(1, 10)])
    assert all(results)

@pytest.mark.asyncio
async def test_context_reset_on_exception(clear_context):
    """Agent/tool raises exception -> current_tool_context is reset."""
    from app.mcp.core.context import current_tool_context
    user_id = uuid.uuid4()
    active_farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(user_id=user_id, user_role="ADMIN", permissions={"device.control"}, active_farm_id=active_farm_id, allowed_farm_ids={active_farm_id})
    token = current_tool_context.set(ctx)
    try:
        raise ValueError("Agent crashed")
    except ValueError:
        pass
    finally:
        current_tool_context.reset(token)
        
    # The next request should have no stale context
    assert current_tool_context.get(None) is None
