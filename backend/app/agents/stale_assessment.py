"""Assessment of a current or upcoming state when every sensor reading is stale (2026-12-20, DS06 review).

"Dựa vào số đó tôi có thể đánh giá nguy cơ nấm bệnh chiều nay không?" after a turn whose readings are
46 hours old. Decision (user, 2026-12-20): the follow-up looks the topic up in the knowledge base
(knowledge.search is the right call for the disease-risk part) and the answer combines both turns:

* the earlier readings, with station, time and age, stated as history (never as the current state);
* the conclusion that they cannot support an assessment of now / later today;
* what the documents say (the validated knowledge summary), or that no verified passage was found;
* the next steps that would allow an assessment (fresh reading, forecast, field check).

The block is built by code from tool results; the model writes only the validated knowledge summary.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.action_contract import words

# Asks for a judgement (risk, assessment, need), not for a value.
_ASSESS_RE = re.compile(r'\b(?:nguy co|danh gia|du bao|kha nang|co can|co nen|rui ro)\b')
# About now or later today / tomorrow.
_WHEN_RE = re.compile(r'\b(?:chieu nay|sang nay|toi nay|trua nay|hom nay|ngay mai|sap toi|bay gio|hien tai|luc nay|hien gio)\b')
METRICS = (('temperature', 'Nhiệt độ không khí', '°C'), ('humidity', 'Độ ẩm không khí', '%'),
           ('soil_moisture', 'Độ ẩm đất', '%'), ('soil_temperature', 'Nhiệt độ đất', '°C'), ('ph', 'pH đất', ''),
           ('ec', 'EC', ' mS/cm'), ('light', 'Ánh sáng', ' lux'), ('npk_n', 'Đạm (N)', ' mg/kg'),
           ('npk_p', 'Lân (P)', ' mg/kg'), ('npk_k', 'Kali (K)', ' mg/kg'))
_LOCAL = timezone(timedelta(hours=7))


def asks_current_assessment(text: str) -> bool:
    q = words(text or '')
    return bool(_ASSESS_RE.search(q) and _WHEN_RE.search(q))


def _rows(output: Any) -> list[dict]:
    if isinstance(output, list):
        return [r for r in output if isinstance(r, dict)]
    if isinstance(output, dict):
        rows = output.get('readings') or output.get('items') or []
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    return []


def sensor_rows(prior_results: dict[str, dict[str, Any]], current: list[tuple[str, Any]] = ()) -> list[dict]:
    rows = []
    for item in (prior_results or {}).values():
        if item.get('tool') == 'database.query_sensors':
            rows += _rows(item.get('output'))
    for name, output in current:
        if name == 'database.query_sensors':
            rows += _rows(output)
    return rows


def all_stale(rows: list[dict]) -> bool:
    return bool(rows) and all(r.get('data_freshness') == 'STALE_OUT_OF_WINDOW' or r.get('in_requested_window') is False
                              for r in rows)


def _moment(value: Any):
    # Same parser as sensor_digest: ISO, or live ThingsBoard Vietnam local time "dd-mm-YYYY HH:MM:SS".
    from app.agents.sensor_digest import _when
    return _when(value)


def _age(moment, now) -> str:
    seconds = max(0, int((now - moment).total_seconds()))
    if seconds < 3600:
        return f'{max(1, seconds // 60)} phút'
    hours = seconds // 3600
    return f'{hours // 24} ngày {hours % 24} giờ' if hours >= 24 else f'{hours} giờ'


def latest_per_station(rows: list[dict]) -> list[dict]:
    """The latest reading of each station (a live series has many rows per station)."""
    best: dict[str, tuple] = {}
    for i, row in enumerate(rows or []):
        station = str(row.get('station_name') or row.get('device_id') or '')
        moment = _moment(row.get('recorded_at'))
        key = (moment.timestamp() if moment else float('-inf'), -i)
        if station not in best or key > best[station][0]:
            best[station] = (key, row)
    return [row for _, row in best.values()]


def reading_lines(rows: list[dict], now: datetime | None = None) -> list[str]:
    from app.agents.sensor_quality import INVALID_NOTE, SOIL_KEYS, invalid_soil_reading
    now = now or datetime.now(timezone.utc)
    out = []
    for row in latest_per_station(rows):
        invalid = invalid_soil_reading(row)
        values = [f'{label} {row[key]}{unit}' for key, label, unit in METRICS
                  if row.get(key) is not None and not (invalid and key in SOIL_KEYS)]
        if invalid:
            values.append(INVALID_NOTE)
        if not values:
            continue
        station = row.get('station_name') or row.get('device_id') or 'không rõ trạm'
        moment = _moment(row.get('recorded_at'))
        when = (f'ghi lúc {moment.astimezone(_LOCAL).strftime("%d/%m/%Y %H:%M")}, cách hiện tại {_age(moment, now)}'
                if moment else 'không rõ thời điểm ghi')
        line = f'- Trạm {station}: ' + ', '.join(values) + f' ({when}).'
        if line not in out:
            out.append(line)
    return out


def compose(question: str, rows: list[dict], knowledge_text: str | None, now: datetime | None = None,
            knowledge_status: str | None = None) -> str:
    """The combined answer; knowledge_text is the validated knowledge summary or None. knowledge_status
    ('no_results' | 'error' | None, partial_fallback.knowledge_status) keeps a failed lookup apart from an empty
    knowledge base (2026-12-21, owner decision 1)."""
    target = re.sub(r'^(?:dựa vào số đó\s+)?(?:tôi\s+)?(?:có thể\s+)?', '', (question or '').strip().rstrip('?'), flags=re.I)
    target = re.sub(r'\s+(?:không|chưa|được không)$', '', target, flags=re.I)
    parts = ['### Số đo đã có từ lượt trước (dữ liệu cũ, không phải hiện trạng)', *reading_lines(rows, now), '',
             '**Kết luận:** chưa đủ căn cứ để ' + (target[0].lower() + target[1:] if target else 'đánh giá')
             + ', vì toàn bộ số đo nằm ngoài khung thời gian truy vấn và không phản ánh điều kiện hiện tại.', '']
    if knowledge_text and knowledge_text.strip():
        parts += ['### Theo tài liệu tra cứu', knowledge_text.strip(), '',
                  'Các nội dung tài liệu trên chỉ là căn cứ chung; chưa áp được vào hiện trạng khi thiếu số đo mới.', '']
    elif knowledge_status == 'error':
        parts += ['Tra cứu tài liệu không thực hiện được (lỗi công cụ), nên chưa có phần tài liệu bổ sung; '
                  'đây không phải kết luận rằng tài liệu không có.', '']
    else:
        parts += ['Chưa tìm được nội dung tài liệu đã kiểm chứng cho câu hỏi này để bổ sung.', '']
    parts += ['**Để đánh giá được:** lấy số đo mới tại trạm (kiểm tra kết nối/nguồn), xem dự báo thời tiết cho '
              'khung giờ cần đánh giá, hoặc kiểm tra trực tiếp tại ruộng.']
    return '\n'.join(parts).strip()


# --- 2026-12-20 (DS11): fertiliser dose requests without a verified source ------------------------------------
_DOSE_RE = re.compile(r'\b(?:lieu luong|lieu bon|kg ?/? ?ha|ke (?:giup )?(?:toi )?(?:lieu|don|cong thuc)'
                      r'|(?:gam|g) ?/? ?lit|ty le pha|nong do pha|ty le hoa|lich bon phan)\b')
_PER_LITRE = re.compile(r'\b(?:gam|g) ?/? ?lit|ty le pha|nong do pha|ty le hoa|fertigation\b')
_FERT_RE = re.compile(r'\b(?:phan|dam|lan|kali|npk|ure|urea)\b')


def asks_fertiliser_dose(text: str) -> bool:
    q = words(text or '')
    return bool(_DOSE_RE.search(q.replace('/', ' / ')) and _FERT_RE.search(q))


def dose_unit(text: str) -> str:
    """'g/L' for a mixing ratio (fertigation), else 'kg/ha'."""
    return 'g/L' if _PER_LITRE.search(words(text or '').replace('/', ' / ')) else 'kg/ha'


def states_dose(text: str, unit: str = 'kg/ha') -> bool:
    """True when the text gives a number in the dose unit asked (kg/ha, or g/L for a mixing ratio)."""
    pattern = (r'\d+(?:[.,]\d+)?\s*(?:g|gam|gram)\s*/\s*(?:l|lit|lít)\b' if unit == 'g/L'
               else r'\d+(?:[.,]\d+)?\s*(?:kg|ki\s*lô\s*gam)\s*/\s*(?:ha|hecta|héc\s*ta)\b')
    return bool(re.search(pattern, text or '', re.I))


def compose_dose_refusal(rows: list[dict], now: datetime | None = None, unit: str = 'kg/ha',
                         other_sections: list[tuple[str, list[str]]] = ()) -> str:
    """Refuses only the dose part; keeps every part that has evidence (2026-12-20: DS11, DS38, DS61)."""
    parts = []
    for title, lines in other_sections:
        if lines:
            parts += [f'### {title}', *lines, '']
    lines = reading_lines(rows, now)
    if lines:
        parts += ['### Số đo đã có (cảm biến)', *lines, '']
    if unit == 'g/L':
        parts += ['**Chưa thể đưa ra tỷ lệ pha phân (gam/lít) cho tưới nhỏ giọt.** Lý do:',
                  '- Kho tài liệu chưa có công thức pha dung dịch fertigation đã thẩm định cho trường hợp này.',
                  '- Tỷ lệ pha phụ thuộc loại phân cụ thể, giai đoạn sinh trưởng và EC của nước nguồn, hiện chưa có.',
                  '- Không tự tính gam/lít từ thể tích nước tưới; không lấy công thức từ tìm kiếm web mở.', '',
                  '**Cần bổ sung:** loại phân, giai đoạn cây, EC nước nguồn; sau đó đối chiếu hướng dẫn fertigation đã '
                  'được phê duyệt hoặc hỏi kỹ sư nông học.']
    else:
        parts += ['**Chưa thể kê liều lượng phân bón (kg/ha) hay lịch bón chi tiết.** Lý do:',
                  '- Tài liệu và bảng tra hiện có không có bảng định mức đã thẩm định cho trường hợp này.',
                  '- Số đo cảm biến (mg/kg) không quy đổi trực tiếp sang lượng phân cần bón (kg/ha).',
                  '- Còn thiếu giống, giai đoạn sinh trưởng/tuổi cây, mật độ trồng và kết quả xét nghiệm đất chuẩn tại phòng thí nghiệm.', '',
                  '**Cần bổ sung:** kết quả xét nghiệm đất, giống và giai đoạn sinh trưởng; sau đó đối chiếu quy trình '
                  'bón phân đã được phê duyệt hoặc hỏi cán bộ kỹ thuật.']
    return '\n'.join(parts).strip()


def evidence_sections(prior_results: dict, current: list[tuple[str, Any]] = ()) -> list[tuple[str, list[str]]]:
    """Other verified parts kept beside a refused dose: the water-balance result and form records."""
    outputs = [(i.get('tool'), i.get('output')) for i in (prior_results or {}).values()] + list(current)
    water, records = [], []
    for name, out in outputs:
        if name == 'irrigation.analyze_need' and isinstance(out, dict) and isinstance(out.get('recommendation'), dict):
            rec = out['recommendation']
            status = {'IRRIGATION_RECOMMENDED': 'nên tưới', 'NO_IRRIGATION_NEEDED': 'chưa cần tưới'}.get(
                rec.get('decision_status'), str(rec.get('decision_status') or 'chưa rõ'))
            line = f'- Phân tích FAO-56: {status}'
            if rec.get('root_zone_depletion_mm') is not None and rec.get('readily_available_water_mm') is not None:
                line += f" (Dr = {rec['root_zone_depletion_mm']} mm, RAW = {rec['readily_available_water_mm']} mm)"
            qty = rec.get('irrigation_quantity') or {}
            if qty.get('volume_m3') is not None:
                line += f"; lượng nước tham khảo {qty['volume_m3']} m³"
                if qty.get('duration_minutes') is not None:
                    line += f" (~{qty['duration_minutes']:g} phút)"
            water.append(line + '.')
        if name == 'vietgap.get_form' and isinstance(out, dict):
            for row in [r for r in (out.get('rows') or out.get('records') or []) if isinstance(r, dict)][-3:]:
                what = row.get('fertilizer_name') or row.get('activity')
                if what:
                    records.append(f"- {row.get('activity_date') or 'chưa rõ ngày'}: {what}"
                                   + (f", {row['fertilizer_quantity']}" if row.get('fertilizer_quantity') else '') + '.')
    return [('Nhu cầu nước (đã phân tích)', water), (f'Nhật ký đã ghi (biểu mẫu VietGAP)', records)]
