"""'Tổng hợp …: trang trại có rủi ro vận hành nào cần ưu tiên xử lý trước không?' (2026-12-21, DS55).

Answered from the alarm, device and sensor results already read in this conversation, ranked by a fixed
order: active alarms by severity, then stations offline, then readings that are not valid measurements
(sensor_quality), then stale data. Only verified results are used; nothing is read again and no number is
inferred. When nothing qualifies, the answer says so and lists what was checked.
"""
from __future__ import annotations

import re
from typing import Any

from app.agents.action_contract import words

_SEVERITY = {'CRITICAL': 0, 'MAJOR': 1, 'HIGH': 1, 'WARNING': 2, 'MEDIUM': 2, 'MINOR': 3, 'LOW': 3, 'INFO': 4}


def asks_operational_risk(text: str) -> bool:
    q = words(text or '')
    return bool(re.search(r'\brui ro\b', q) and re.search(r'\b(?:uu tien|van hanh|tong hop|xu ly truoc)\b', q))


def _alarm_rows(output: Any) -> list[dict]:
    if isinstance(output, list):
        return [a for a in output if isinstance(a, dict)]
    if isinstance(output, dict):
        rows = output.get('alarms') or output.get('items') or output.get('data') or []
        return [a for a in rows if isinstance(a, dict)] if isinstance(rows, list) else []
    return []


def compose(alarm_outputs: list[Any], sensor_rows: list[dict], reading_lines, latest_per_station) -> str | None:
    from app.agents.sensor_quality import invalid_soil_reading
    checked_alarms = bool(alarm_outputs)
    alarms = [a for out in alarm_outputs for a in _alarm_rows(out)
              if str(a.get('status') or 'ACTIVE').upper() in {'ACTIVE', 'ACTIVE_UNACK', 'ACTIVE_ACK', 'OPEN'}]
    alarms.sort(key=lambda a: _SEVERITY.get(str(a.get('severity') or '').upper(), 5))
    latest = latest_per_station(sensor_rows)
    if not checked_alarms and not latest:
        return None
    risks = []
    for a in alarms:
        sev = str(a.get('severity') or 'không rõ mức').upper()
        what = a.get('message') or a.get('alarm_type') or 'cảnh báo'
        risks.append(f'**{sev}** — {what} (cảnh báo đang kích hoạt'
                     + (f', loại {a["alarm_type"]}' if a.get('alarm_type') and a.get('message') else '') + ').')
    for row in latest:
        station = row.get('station_name') or row.get('device_id') or 'trạm không rõ tên'
        if row.get('is_online') is False:
            risks.append(f'Trạm {station} đang mất kết nối: số đo hiện có không phản ánh hiện trạng.')
        if invalid_soil_reading(row):
            risks.append(f'Trạm {station} gửi các chỉ số đất/hóa lý bằng 0 (pH đất không thể bằng 0): đầu đo đất '
                         'nhiều khả năng chưa kết nối hoặc lỗi, nên hiện không có số đo đất hợp lệ cho tưới/bón.')
        if row.get('data_freshness') == 'STALE_OUT_OF_WINDOW' or row.get('in_requested_window') is False:
            risks.append(f'Dữ liệu trạm {station} đã cũ (ngoài khung truy vấn).')
    parts = ['### Rủi ro vận hành cần ưu tiên']
    if risks:
        parts += [f'{i}. {r}' for i, r in enumerate(risks, 1)]
        parts += ['', 'Thứ tự ưu tiên: cảnh báo đang kích hoạt theo mức độ, rồi thiết bị mất kết nối, rồi số đo không '
                      'hợp lệ hoặc đã cũ.']
    else:
        parts.append('- Chưa thấy rủi ro vận hành nào trong các kết quả đã đọc.')
    parts += ['', '### Đã đối chiếu',
              '- Cảnh báo: ' + (f'{len(alarms)} cảnh báo đang kích hoạt.' if alarms else
                                ('không có cảnh báo đang kích hoạt trong phạm vi đã truy vấn.' if checked_alarms
                                 else 'chưa truy vấn ở các lượt trước.'))]
    lines = reading_lines(sensor_rows)
    parts += (['- Cảm biến (số đo mới nhất mỗi trạm):', *['  ' + l for l in lines]] if lines
              else ['- Cảm biến: chưa có số đo ở các lượt trước.'])
    return '\n'.join(parts).strip()
