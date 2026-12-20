import pytest
from app.agents.action_contract import current_action_contract


@pytest.mark.parametrize('query', ['Ghi nhật ký giúp tôi.', 'Tạo draft bón phân.', 'Create a record for today.'])
def test_record_request_does_not_authorize_unrelated_history_or_pump_control(query):
    contract = current_action_contract([query])
    assert contract.acts == frozenset({'record_create'})
    assert not contract.accepts('history_read')
    assert not contract.accepts('pump_control')
    assert not contract.accepts('record_confirm')
    assert contract.accepts(None)  # schema/knowledge prerequisites remain available


def test_record_with_explicit_history_keeps_both_requested_acts():
    contract = current_action_contract(['Tạo draft tưới dựa trên lịch sử bơm.'])
    assert contract.acts == frozenset({'record_create', 'history_read'})
    assert contract.accepts('history_read')
    assert not contract.accepts('pump_control')


def test_existing_explicit_history_read_and_unknown_requests_keep_contract():
    assert current_action_contract(['Xem lịch sử bật tắt của bơm']).accepts('history_read')
    assert current_action_contract(['Trợ giúp việc canh tác']).acts == frozenset()


def test_record_confirmation_remains_registered_for_approval_but_not_model_catalog():
    from app.mcp.tools.vietgap_tool import register_vietgap_tools
    from app.mcp.core.tool_registry import tool_registry
    from app.mcp.core.catalog import HIDDEN_SYSTEM_TOOLS
    register_vietgap_tools()
    assert tool_registry.has_tool('vietgap.confirm_record')
    assert tool_registry.get_tool('vietgap.confirm_record').operation_kind == 'record_confirm'
    # D5 (2026-12-19): the branch keeps confirm_record visible to the model; it is gated by
    # requires_confirmation and an issued single-use draft token instead.
    assert 'vietgap.confirm_record' not in HIDDEN_SYSTEM_TOOLS
    assert tool_registry.get_tool('vietgap.confirm_record').requires_confirmation
    assert 'vietgap.create_draft' not in HIDDEN_SYSTEM_TOOLS
