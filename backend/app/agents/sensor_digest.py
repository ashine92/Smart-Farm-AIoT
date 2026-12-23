"""Digest of a sensor time series kept in the trace, and answers about data gaps (2026-12-20, DS13).

A query_sensors read can return up to 100 rows; the trace keeps at most 12 (compact), so a follow-up
turn could not reuse it ("Có thời điểm nào mất dữ liệu không?"). The execution event now carries a
deterministic digest of the full result (per station and metric: count, min, max, first/last time, and
gaps between consecutive samples) plus up to 12 representative rows (latest, extremes, gap edges).

A gap is an interval between two consecutive samples of a station longer than max(2 x the median step,
2 h). Nothing is inferred inside a gap: a question about a threshold there is answered "unknown".
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

from app.agents.action_contract import words

METRICS = {'temperature': ('Nhiệt độ không khí', '°C'), 'humidity': ('Độ ẩm không khí', '%'),
           'soil_moisture': ('Độ ẩm đất', '%'), 'soil_temperature': ('Nhiệt độ đất', '°C'), 'ph': ('pH đất', ''),
           'ec': ('EC', ' mS/cm'), 'light': ('Ánh sáng', ' lux'), 'npk_n': ('Đạm (N)', ' mg/kg'),
           'npk_p': ('Lân (P)', ' mg/kg'), 'npk_k': ('Kali (K)', ' mg/kg')}
MAX_ROWS = 12
_LOCAL = timezone(timedelta(hours=7))


_LOCAL_FORMATS = ('%d-%m-%Y %H:%M:%S', '%d-%m-%Y %H:%M', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M')


def _when(value: Any):
    text = str(value or '').strip()
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        # Live ThingsBoard rows (telemetry_service) carry recorded_at as Vietnam local time "dd-mm-YYYY HH:MM:SS".
        for fmt in _LOCAL_FORMATS:
            try:
                return datetime.strptime(text, fmt).replace(tzinfo=_LOCAL)
            except ValueError:
                continue
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def digest(rows: list[dict]) -> dict:
    stations: dict[str, list[tuple[datetime, dict]]] = {}
    for row in rows or []:
        if isinstance(row, dict) and _when(row.get('recorded_at')):
            name = str(row.get('station_name') or row.get('device_id') or '')
            stations.setdefault(name, []).append((_when(row['recorded_at']), row))
    out = {}
    for name, items in stations.items():
        items.sort(key=lambda pair: pair[0])
        steps = [(b[0] - a[0]).total_seconds() for a, b in zip(items, items[1:])]
        limit = max(2 * median(steps), 7200) if steps else None
        gaps = [{'from': a[0].isoformat(), 'to': b[0].isoformat(), 'hours': round((b[0] - a[0]).total_seconds() / 3600, 1)}
                for a, b in zip(items, items[1:]) if limit and (b[0] - a[0]).total_seconds() > limit]
        metrics = {}
        for key in METRICS:
            values = [(t, r[key]) for t, r in items if isinstance(r.get(key), (int, float))]
            if values:
                low, high = min(values, key=lambda p: p[1]), max(values, key=lambda p: p[1])
                metrics[key] = {'count': len(values), 'min': low[1], 'min_at': low[0].isoformat(),
                                'max': high[1], 'max_at': high[0].isoformat()}
        out[name] = {'samples': len(items), 'first': items[0][0].isoformat(), 'last': items[-1][0].isoformat(),
                     'gaps': gaps, 'metrics': metrics}
    return {'stations': out}


def representative_rows(rows: list[dict], summary: dict) -> list[dict]:
    """At most MAX_ROWS rows of the full result: latest per station, extremes, gap edges."""
    wanted = set()
    for name, info in (summary.get('stations') or {}).items():
        wanted.add((name, info['last']))
        for gap in info['gaps']:
            wanted |= {(name, gap['from']), (name, gap['to'])}
        for m in info['metrics'].values():
            wanted |= {(name, m['min_at']), (name, m['max_at'])}
    keep = []
    for row in rows:
        when = _when(row.get('recorded_at')) if isinstance(row, dict) else None
        if when and (str(row.get('station_name') or row.get('device_id') or ''), when.isoformat()) in wanted:
            keep.append(row)
    keep.sort(key=lambda r: _when(r['recorded_at']), reverse=True)
    return keep[:MAX_ROWS]


_GAP_Q = re.compile(r'\b(?:mat du lieu|mat mau|khoang trong|gian doan|thieu du lieu|ngat du lieu)\b')


def asks_gaps(text: str) -> bool:
    return bool(_GAP_Q.search(words(text or '')))


def _local(value: str) -> str:
    moment = _when(value)
    return moment.astimezone(_LOCAL).strftime('%H:%M %d/%m/%Y') if moment else str(value)


def gap_answer(question: str, summary: dict) -> str | None:
    stations = (summary or {}).get('stations') or {}
    if not stations:
        return None
    threshold = re.search(r'(\d+(?:[.,]\d+)?)\s*°?\s*c\b', question or '', re.I)
    limit = float(threshold[1].replace(',', '.')) if threshold else None
    parts = []
    for name, info in stations.items():
        label = f'trạm {name}' if name else 'trạm đã đọc'
        if not info['gaps']:
            parts.append(f'- {label}: không có khoảng mất dữ liệu trong các mẫu đã đọc '
                         f'({info["samples"]} mẫu, từ {_local(info["first"])} đến {_local(info["last"])}).')
            continue
        spans = '; '.join(f'từ {_local(g["from"])} đến {_local(g["to"])} (khoảng {g["hours"]} giờ không có mẫu)'
                          for g in info['gaps'])
        parts.append(f'- Có, {label} mất dữ liệu {spans}.')
        temp = info['metrics'].get('temperature')
        if limit is not None and temp:
            seen = 'không vượt' if temp['max'] <= limit else 'có vượt'
            parts.append(f'- Trong các mẫu ghi nhận được, nhiệt độ không khí cao nhất là {temp["max"]}°C '
                         f'({_local(temp["max_at"])}), {seen} {limit:g}°C.')
            parts.append(f'- Trong khoảng mất dữ liệu không có số đo, nên **không thể xác nhận hay phủ nhận** nhiệt độ có '
                         f'vượt {limit:g}°C lúc đó; hệ thống không nội suy giá trị trong khoảng trống.')
    return '### Khoảng mất dữ liệu cảm biến\n' + '\n'.join(parts)
