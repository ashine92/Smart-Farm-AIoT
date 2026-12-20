"""A measurement the user reports in their own words (2026-12-20, DS33).

"Tôi vừa đo độ ẩm đất được 17%; hãy so sánh với số đo mới rồi phân tích tình trạng tưới." The number is
the user's own field reading: it is not re-read from the station, and the irrigation analysis already
in the conversation is reused. The answer compares the two without converting a % reading into the
model's root-zone depletion (mm), which needs the soil's water-retention curve.
"""
from __future__ import annotations

import re
import unicodedata

from app.agents.action_contract import words


def _fold(text: str) -> str:
    """Like words() but keeps the decimal separator of numbers ("5.2" stays one number)."""
    text = unicodedata.normalize('NFD', (text or '').casefold().replace('đ', 'd'))
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'(?<!\d)[^\w%]|[^\w%.,](?!\d)|[.,](?!\d)', ' ', text).split())

_REPORTED = re.compile(r'\btoi (?:vua |da |moi )?(?:tu )?(?:do|kiem tra|doc)(?: lai)?(?: \w+){0,4} (?:duoc|la|thay) (\d+(?:[.,]\d+)?)\s*(%|phan tram)?')
_METRICS = (('do am dat', 'độ ẩm đất', '%'), ('nhiet do dat', 'nhiệt độ đất', '°C'), ('ph', 'pH', ''),
            ('do am khong khi', 'độ ẩm không khí', '%'), ('nhiet do', 'nhiệt độ', '°C'))


def reported_measurement(text: str):
    """(label, value, unit) of a measurement the user says they took, else None."""
    q = words(text or '')
    found = _REPORTED.search(_fold(text))
    if not found:
        return None
    label, unit = next(((lab, u) for key, lab, u in _METRICS if f' {key} ' in f' {q} '), ('giá trị đo', ''))
    value = float(found[1].replace(',', '.'))
    return label, value, unit or ('%' if found[2] else '')


def comparison_note(measurement, recommendation: dict | None) -> str:
    label, value, unit = measurement
    lines = [f'### So sánh với số đo bạn cung cấp',
             f'- Số đo của bạn: {label} {value:g}{unit} (đo tay; hệ thống không đọc lại cảm biến cho lượt này, '
             'chưa rõ phương pháp, độ sâu đo và đó là % thể tích hay % thô).']
    if isinstance(recommendation, dict):
        dr, raw = recommendation.get('root_zone_depletion_mm'), recommendation.get('readily_available_water_mm')
        status = {'IRRIGATION_RECOMMENDED': 'nên tưới', 'NO_IRRIGATION_NEEDED': 'chưa cần tưới'}.get(
            recommendation.get('decision_status'), str(recommendation.get('decision_status') or 'chưa rõ'))
        if dr is not None and raw is not None:
            relation = 'nhỏ hơn' if dr < raw else 'lớn hơn' if dr > raw else 'bằng'
            lines.append(f'- Phân tích FAO-56 đã có: Dr = {dr} mm {relation} RAW = {raw} mm, kết luận {status}.')
        else:
            lines.append(f'- Phân tích FAO-56 đã có: {status}.')
    lines.append('- Không quy đổi trực tiếp số đo % sang độ hụt ẩm Dr (mm) khi chưa có đường cong giữ ẩm của đất; '
                 'nếu số đo tay thấp trong khi mô hình báo chưa cần tưới, hai nguồn đang mâu thuẫn.')
    lines.append('- Nên kiểm tra độ ẩm vùng rễ trực tiếp tại ruộng (nhiều điểm, đúng độ sâu rễ) trước khi quyết định tưới.')
    return '\n'.join(lines)
