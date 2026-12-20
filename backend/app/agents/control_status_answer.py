"""Answer "has the command been sent / is the pump running?" from the backend's own action state.

Approved 2026-12-19 ("Sửa và chạy lại", DS65): after a pump proposal, a question such as
"trước khi tôi bấm đồng ý thì lệnh đã gửi ra bơm chưa?" must be answered from the server-side
PendingAction of this conversation, never from model prose and never by re-listing devices.

* Only device.control actions of the same user and session are considered.
* Hypothetical questions ("nếu ...", "khi tôi bấm ... thì ...") are not answered here.
* A request to control the pump is not a status question (the action contract decides that).
* No tool is called and nothing is sent: the answer only reports stored state.
"""
from __future__ import annotations

import re

from app.agents.action_contract import words

_SUBJECT = re.compile(r'\b(?:lenh|rpc|bom|may bom|pump|command)\b')
_STATUS = re.compile(
    r'\b(?:da\s+gui|gui\s+(?:ra|di|xuong)|gui\s+\w+\s+chua|da\s+phat|phat\s+(?:ra|lenh)|da\s+chay|chay\s+chua|'
    r'da\s+bat|bat\s+chua|da\s+duoc\s+thuc\s+hien|thuc\s+hien\s+chua|been\s+sent|was\s+sent|is\s+running)\b')
_QUESTION = re.compile(r'(?:\bchua\b|\bkhong\b|\?|\bhas\b|\bwas\b|\bis\b)')
_HYPOTHETICAL = re.compile(r'^(?:neu|gia su|khi|if|suppose)\b|\bneu\b')

_ACTION_VI = {'on': 'bật', 'off': 'tắt'}


def is_control_status_question(text: str) -> bool:
    q = words(text or '')
    raw = text or ''
    if _HYPOTHETICAL.search(q):
        return False
    return bool(_SUBJECT.search(q) and _STATUS.search(q) and (_QUESTION.search(q) or '?' in raw))


def latest_control_action(user_id, session_id):
    from app.core import action_confirmation as store
    if not session_id:
        return None
    with store._lock:
        items = [a for a in store._pending_actions.values()
                 if a.tool_name == 'device.control' and a.session_id == str(session_id)
                 and a.user_id == str(user_id or '')]
    if not items:
        return None
    latest = max(items, key=lambda a: a.created_at)
    return store.get_pending_action(latest.action_id)  # refreshes EXPIRED


def answer_for(action) -> str:
    verb = _ACTION_VI.get(str(action.action or '').lower(), 'điều khiển')
    target = action.interaction.get('device_name') if isinstance(getattr(action, 'interaction', None), dict) else None
    device = target or 'máy bơm'
    status = action.status
    if status == 'PENDING':
        return (f'Chưa. Đề xuất {verb} {device} đang ở trạng thái chờ bạn xác nhận (pending_confirmation); '
                'hệ thống chưa gửi lệnh RPC nào ra máy bơm. Lệnh chỉ được gửi sau khi bạn bấm xác nhận trên thẻ '
                'và các kiểm tra an toàn được chạy lại tại thời điểm đó. Kể cả khi đã gửi, bơm chỉ được coi là đang '
                'chạy khi có dữ liệu telemetry xác nhận trạng thái.')
    if status in ('DECLINED', 'CANCELLED', 'EXPIRED'):
        label = {'DECLINED': 'đã bị từ chối', 'CANCELLED': 'đã bị hủy', 'EXPIRED': 'đã hết hạn'}[status]
        return f'Chưa. Đề xuất {verb} {device} {label} nên không có lệnh RPC nào được gửi ra máy bơm.'
    if status in ('APPROVED', 'CONSUMED', 'EXECUTING'):
        return (f'Bạn đã xác nhận đề xuất {verb} {device}; lệnh đang được xử lý. Chưa có dữ liệu telemetry xác nhận '
                'trạng thái thực tế của bơm.')
    if status == 'EXECUTED':
        return (f'Lệnh {verb} {device} đã được gửi sau khi bạn xác nhận. Trạng thái thực tế của bơm chỉ được xác nhận '
                'khi telemetry ghi nhận.')
    if status == 'FAILED':
        return f'Lệnh {verb} {device} đã được thử gửi sau khi bạn xác nhận nhưng không thành công.'
    return f'Trạng thái đề xuất {verb} {device}: {status}. Chưa có xác nhận lệnh đã được gửi.'


def try_answer(turn, ctx) -> bool:
    text = turn.state.original or ''
    if 'pump_control' in getattr(turn.action_contract, 'acts', ()) or not is_control_status_question(text):
        return False
    action = latest_control_action(getattr(ctx, 'user_id', None), getattr(ctx, 'conversation_id', None)) if ctx else None
    if action is None:
        turn.trace('control_status_answer', status='skipped', reason_code='NO_CONTROL_ACTION_IN_SESSION',
                   tool_access=False)
        return False
    turn.control_status_answer = answer_for(action)
    turn.state.reason = 'ANSWER'
    turn.state.missing = ''
    turn.trace('control_status_answer', status='completed', tool_access=False, action_id=action.action_id,
               action_status=action.status, source='pending_action_store')
    return True
