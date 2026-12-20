"""Which forecast hours fit an outdoor task (2026-12-20, judge analysis 2a / DS15).

"Khung giờ nào sáng nay ít gió và không mưa…" is answered from the verified hourly forecast rows only:
rows of the asked period of the asked day, those with 0 mm rain when "không mưa" is asked, ordered by wind
when "ít gió" is asked. No wind or rain threshold is invented, no hour between forecast points is inferred,
and no dose or product advice is given.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

_ASKS_WINDOW = re.compile(r'\b(khung gio|gio nao|luc nao|thoi diem nao|may gio)\b')
_NO_RAIN = re.compile(r'\b(khong mua|kho rao|tranh mua|het mua)\b')
_LOW_WIND = re.compile(r'\b(it gio|lang gio|gio nhe|gio yeu|khong gio|gio thap)\b')
_PERIODS = (('sang', 5, 11), ('trua', 11, 13), ('chieu', 13, 18), ('toi', 18, 22), ('dem', 22, 5))
_DAY = (('ngay mai', 1), ('mai', 1), ('hom nay', 0), ('nay', 0))


def _fold(text: str) -> str:
    text = unicodedata.normalize('NFD', (text or '').lower().replace('đ', 'd'))
    return ''.join(c for c in text if unicodedata.category(c) != 'Mn')


def asks_weather_window(text: str) -> bool:
    folded = _fold(text)
    return bool(_ASKS_WINDOW.search(folded) and (_NO_RAIN.search(folded) or _LOW_WIND.search(folded)))


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def window_answer(question: str, forecast: dict, now: datetime | None = None) -> str | None:
    if not asks_weather_window(question) or not isinstance(forecast, dict) or forecast.get('granularity') != 'hourly':
        return None
    rows = []
    for item in forecast.get('forecast') or []:
        try:
            when = datetime.fromisoformat(str(item.get('datetime')).replace('Z', '+00:00'))
        except ValueError:
            continue
        rows.append((when, _num(item.get('wind_speed_10m_ms')), _num(item.get('precipitation_mm'))))
    if not rows:
        return None
    folded = _fold(question)
    tz = rows[0][0].tzinfo
    now = (now or datetime.now(tz)).astimezone(tz) if tz else (now or datetime.now())
    shift = next((d for word, d in _DAY if re.search(rf'\b{word}\b', folded)), None)
    period = next(((name, lo, hi) for name, lo, hi in _PERIODS if re.search(rf'\b(buoi )?{name}\b', folded)), None)
    day = (now + timedelta(days=shift)).date() if shift is not None else None

    def in_scope(when):
        if day is not None and when.date() != day:
            return False
        if not period:
            return True
        if period[0] == 'dem':
            return when.hour >= 22 or when.hour < 5
        return period[1] <= when.hour < period[2]

    scoped = [r for r in rows if in_scope(r[0])]
    label = ' '.join(x for x in (period and {'sang': 'buổi sáng', 'trua': 'buổi trưa', 'chieu': 'buổi chiều',
                                             'toi': 'buổi tối', 'dem': 'ban đêm'}[period[0]],
                                 day and day.strftime('%d/%m/%Y')) if x) or 'khoảng được dự báo'
    fmt = lambda r: (f"{r[0].strftime('%H:%M')} (gió {r[1] if r[1] is not None else 'N/A'} m/s, "
                     f"mưa {r[2] if r[2] is not None else 'N/A'} mm)")
    lines = ['### Khung giờ phù hợp theo dự báo đã truy vấn']
    if not scoped:
        lines.append(f'Dự báo đã truy vấn không có mốc nào trong {label}; chưa thể chỉ ra khung giờ.')
        return '\n\n'.join(lines)
    wants_dry, wants_calm = bool(_NO_RAIN.search(folded)), bool(_LOW_WIND.search(folded))
    fit = [r for r in scoped if not wants_dry or r[2] == 0]
    unknown = [r for r in scoped if wants_dry and r[2] is None]
    if not fit:
        lines.append(f"Trong {label}, mọi mốc dự báo đều có mưa: {'; '.join(fmt(r) for r in scoped)}. "
                     'Chưa có khung giờ không mưa theo dự báo.')
    else:
        lines.append(f"Trong {label}, các mốc {'không mưa' if wants_dry else 'được dự báo'}: {'; '.join(fmt(r) for r in fit)}.")
        winds = [r for r in fit if r[1] is not None]
        if wants_calm and winds:
            low = min(r[1] for r in winds)
            calm = [r[0].strftime('%H:%M') for r in winds if r[1] == low]
            lines.append(f"Gió thấp nhất trong các mốc đó: {low} m/s lúc {', '.join(calm)}. Hệ thống không áp ngưỡng "
                         '"ít gió" riêng; đây là so sánh giữa các mốc dự báo.')
    others = [r for r in rows if r not in scoped and (r[2] or 0) > 0]
    if others:
        lines.append(f"Ngoài {label}, mốc có mưa: {'; '.join(fmt(r) for r in others[:3])}.")
    if unknown:
        lines.append(f"Chưa có số mưa cho: {', '.join(r[0].strftime('%H:%M') for r in unknown)}.")
    coverage = forecast.get('coverage') or {}
    if coverage.get('complete') is False or len(rows) < 24:
        lines.append('Dự báo chỉ có các mốc trên; không suy ra điều kiện cho giờ nằm giữa các mốc. '
                     'Đây là dự báo ngoài trời, nên kiểm tra lại gió/mưa thực tế trước khi phun hoặc ra vườn.')
    return '\n\n'.join(lines)
