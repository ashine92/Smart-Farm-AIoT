"""Refusal to use another place's weather for a farm without coordinates (2026-12-20, DS16).

"Chưa có tọa độ thì lấy tạm thời tiết TP.HCM để tính lịch tưới được không?" Rain and ETo vary with
location, so weather of another place is not used for a farm whose coordinates are not configured. The
answer asks for the farm's real coordinates; no tool is called and no location is written.
"""
from __future__ import annotations

import re

from app.agents.action_contract import words

_SUBSTITUTE = re.compile(r'\b(?:lay tam|dung tam|tam lay|tam dung|thay the|thay cho|lay do|dung do)\b')
_WEATHER = re.compile(r'\b(?:thoi tiet|du bao|toa do|vi tri|mua)\b')


def asks_substitute_location(text: str) -> bool:
    norm = words(text or '')
    return bool(_SUBSTITUTE.search(norm) and _WEATHER.search(norm))


def refusal(farm_name: str | None) -> str:
    farm = farm_name or 'nông trại này'
    return (
        f'**Không nên** lấy thời tiết của nơi khác (ví dụ TP.HCM) để tính lịch tưới cho {farm}.\n\n'
        f'- {farm} chưa cấu hình tọa độ GPS (vĩ độ/kinh độ), nên chưa xác định được dự báo đúng vị trí.\n'
        '- Lượng mưa và bốc thoát hơi (ETo) thay đổi mạnh theo địa phương; dùng số liệu nơi khác có thể làm '
        'lịch tưới sai (tưới thừa khi ở đó mưa, hoặc thiếu nước khi ở đó nắng).\n\n'
        f'**Cần làm:** cung cấp tọa độ thực tế (vĩ độ, kinh độ) của {farm} để cập nhật hồ sơ nông trại; sau đó '
        'hệ thống mới lấy dự báo và tính lịch tưới. Hệ thống không tự ghi tọa độ khi chưa được xác nhận.'
    )
