"""Station reading vs weather-service value, same metric only (2026-12-20, judge analysis 2b / DS02).

"So sánh dữ liệu cảm biến với nhiệt độ thời tiết" is answered from the verified station row and the verified
weather result: only metrics both sources measure with the same meaning (air temperature, air humidity) are
compared, with the difference written out; soil readings are named as not comparable with air values.
No cause or verdict is invented.
"""
from __future__ import annotations

import re
import unicodedata

_COMPARE = re.compile(r'\b(so sanh|doi chieu|chenh lech|khac nhau|lech nhau)\b')
_STATION = re.compile(r'\b(cam bien|tram|sensor|thiet bi do)\b')
_WEATHER = re.compile(r'\b(thoi tiet|api|open-?meteo|du bao)\b')
# metric key in station rows -> (weather key, label, unit)
_SAME_MEANING = {'temperature': ('temperature', 'nhiệt độ không khí', '°C'),
                 'humidity': ('humidity', 'độ ẩm không khí', '%')}
_NOT_COMPARABLE = {'soil_temperature': 'nhiệt độ đất', 'soil_moisture': 'độ ẩm đất'}


def _fold(text: str) -> str:
    text = unicodedata.normalize('NFD', (text or '').lower().replace('đ', 'd'))
    return ''.join(c for c in text if unicodedata.category(c) != 'Mn')


def asks_station_weather_comparison(text: str) -> bool:
    folded = _fold(text)
    return bool(_COMPARE.search(folded) and _STATION.search(folded) and _WEATHER.search(folded))


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _latest_row(sensor_output):
    rows = sensor_output if isinstance(sensor_output, list) else (
        sensor_output.get('items') or sensor_output.get('data') or [sensor_output] if isinstance(sensor_output, dict) else [])
    rows = [r for r in rows if isinstance(r, dict)]
    if not rows:
        return None
    stamped = [r for r in rows if r.get('timestamp') or r.get('ts') or r.get('recorded_at')]
    return max(stamped, key=lambda r: str(r.get('timestamp') or r.get('ts') or r.get('recorded_at'))) if stamped else rows[-1]


def comparison_answer(question: str, sensor_output, weather_output) -> str | None:
    if not asks_station_weather_comparison(question) or not isinstance(weather_output, dict):
        return None
    row = _latest_row(sensor_output)
    if row is None:
        return None
    station = row.get('device_name') or row.get('device_id') or 'trạm'
    weather_source = weather_output.get('source') or 'dịch vụ thời tiết'
    lines, compared = ['### So sánh số đo trạm với dữ liệu thời tiết'], 0
    for key, (wkey, label, unit) in _SAME_MEANING.items():
        a, b = _num(row.get(key)), _num(weather_output.get(wkey))
        if a is None or b is None:
            continue
        compared += 1
        diff = round(b - a, 2)
        side = 'cao hơn' if diff > 0 else ('thấp hơn' if diff < 0 else 'bằng')
        lines.append(f'- {label.capitalize()}: trạm {station} {a:g}{unit}, {weather_source} {b:g}{unit} — số thời tiết '
                     + (f'{side} {abs(diff):g}{unit if unit != "%" else " điểm %"} so với trạm.' if diff else 'bằng số của trạm.'))
    if not compared:
        return None
    skipped = [label for key, label in _NOT_COMPARABLE.items() if _num(row.get(key)) is not None]
    if skipped:
        lines.append(f"- Không so {', '.join(skipped)} của trạm với số thời tiết: đó là đại lượng khác (đo trong đất), "
                     'không cùng ý nghĩa với số không khí của dịch vụ thời tiết.')
    stamp = row.get('timestamp') or row.get('ts') or row.get('recorded_at')
    observed = weather_output.get('observed_at')
    lines.append('Hai nguồn có thể khác thời điểm và vị trí đo (trạm tại vườn, thời tiết theo tọa độ mô hình'
                 + (f'; trạm lúc {stamp}' if stamp else '') + (f'; thời tiết lúc {observed}' if observed else '')
                 + '); chênh lệch nêu trên chỉ là so sánh số liệu, chưa đủ để kết luận nguyên nhân.')
    return '\n'.join(lines)
