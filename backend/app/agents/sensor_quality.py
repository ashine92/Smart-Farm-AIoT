"""Readings that cannot be real measurements (2026-12-21, found on the live farm).

A soil pH of 0 does not occur, and every soil/chemistry channel reading exactly 0 at the same time is the
pattern of a probe that is not connected (the node still sends its air sensors). Such values are shown as
received but are never used as measurements in an answer.
"""
from __future__ import annotations

SOIL_KEYS = ('soil_moisture', 'soil_temperature', 'ph', 'ec', 'npk_n', 'npk_p', 'npk_k')


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def invalid_soil_reading(row: dict) -> bool:
    present = [_num(row.get(k)) for k in SOIL_KEYS if _num(row.get(k)) is not None]
    if _num(row.get('ph')) is not None and row['ph'] <= 0:
        return True
    return len(present) >= 3 and all(v == 0 for v in present)


INVALID_NOTE = ('các chỉ số đất/hóa lý (độ ẩm đất, pH, EC, NPK…) đang bằng 0 — không phải số đo hợp lệ '
                '(pH đất không thể bằng 0); nhiều khả năng đầu đo đất chưa kết nối hoặc lỗi')
