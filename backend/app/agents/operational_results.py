"""Public operational responses contain only tool observations and retrieved evidence."""
import json
import re
import logging
import time
from app.agents.knowledge_fallback import parse_tool_result
from app.mcp.tools.vision_tool import CLASS_VIETNAMESE_NAMES

logger = logging.getLogger(__name__)

LABEL_TERMS = {
    'Fusarium': ('fusarium',),
    'Healthy': ('khỏe mạnh', 'healthy', 'cây khỏe'),
    'Leaf Blight': ('leaf blight', 'cháy lá', 'curvularia'),
    'Mealybug Wilt': ('mealybug', 'pmwav', 'héo đỏ', 'rệp sáp'),
}


def _format_window_days_vi(days_val, hours_val=None):
    if isinstance(days_val, (int, float)) and not isinstance(days_val, bool):
        if abs(days_val - round(days_val)) < 1e-6 and round(days_val) >= 1:
            return f"{int(round(days_val))} ngày"
        if isinstance(hours_val, (int, float)) and not isinstance(hours_val, bool) and abs(hours_val - round(hours_val)) < 1e-6:
            return f"{int(round(hours_val))} giờ"
        return f"{round(float(days_val), 2):g} ngày"
    if isinstance(hours_val, (int, float)) and not isinstance(hours_val, bool):
        if abs(hours_val - round(hours_val)) < 1e-6:
            return f"{int(round(hours_val))} giờ"
        return f"{round(float(hours_val), 2):g} giờ"
    if days_val is not None and str(days_val).strip():
        return f"{str(days_val).strip()} ngày"
    return "khoảng đã chọn"


def _format_vn_timestamp(ts=None, iso_str=None):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    vn_tz = ZoneInfo('Asia/Ho_Chi_Minh')
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        return datetime.fromtimestamp(ts / 1000.0, vn_tz).strftime('%d/%m/%Y %H:%M:%S')
    if isinstance(iso_str, str) and iso_str.strip():
        cleaned = iso_str.strip()
        if cleaned.endswith('Z'):
            cleaned = cleaned[:-1] + '+00:00'
        try:
            dt = datetime.fromisoformat(cleaned)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(vn_tz).strftime('%d/%m/%Y %H:%M:%S')
        except ValueError:
            return cleaned
    return 'chưa rõ'


def _pump_state_vi(state_val):
    s = str(state_val or '').strip().upper()
    if s in {'ON', '1', 'TRUE', 'BẬT'}:
        return 'Bật'
    if s in {'OFF', '0', 'FALSE', 'TẮT'}:
        return 'Tắt'
    return str(state_val or 'Chưa rõ')


def control_receipt(result):
    """Transport acknowledgment is not an observed hardware state."""
    if result is None or result.isError:return None
    _, control = parse_tool_result(result)
    if not isinstance(control,dict) or not (control.get('state_lifecycle') or {}).get('acknowledged'):return None
    receipt = {k:control.get(k) for k in ('state_lifecycle','execution_state','duration_minutes','action')}
    receipt['rpc_accepted_at'] = (control.get('provenance') or {}).get('executed_at')
    receipt['cycle']=control.get('cycle')
    if receipt['cycle']:receipt['rpc_accepted_at']=receipt['cycle']['rpc_accepted_at']
    return receipt


def render_operation(tool, result, args=None, query=''):
    from app.mcp.core.operational_policy import translate_data_warning, translate_data_warnings
    raw, data = parse_tool_result(result)
    if result.isError:
        if tool in {'weather.get_current','weather.get_forecast'} and re.search(r'GPS|tọa độ',raw,re.I):
            return 'Chưa có đủ tọa độ GPS của trang trại để lấy thời tiết đúng vị trí. Vui lòng cập nhật GPS; chưa có kết quả thời tiết được xác minh.'
        return data.get('message', 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.') if isinstance(data, dict) else 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.'
    if tool=='database.get_alarms' and isinstance(data,list):
        if not data:return 'Không có cảnh báo trong phạm vi trang trại/bộ lọc đã truy vấn; chưa suy ra toàn bộ lịch sử.'
        from app.agents.structured_results import table
        return '### Cảnh báo trong phạm vi đã truy vấn\n\n'+table(['ID','Loại cảnh báo','Nội dung','Mức độ','Trạng thái','Thời điểm'],[[r.get('id'),r.get('alarm_type'),r.get('message'),r.get('severity'),r.get('status'),r.get('triggered_at')] for r in data if isinstance(r,dict)])
    if tool=='database.query_sensors' and isinstance(data,(dict,list)):
        from app.sensors.sensor_registry import (
            SENSOR_REGISTRY,
            extract_requested_metrics,
            format_deterministic_sensor_response,
            project_sensor_results,
        )
        args=args or {}
        req_metrics = extract_requested_metrics(query, allow_history_fallback=False) if query else []
        if not req_metrics and args.get('sensor_type'):
            st_val = str(args['sensor_type']).strip().lower()
            if st_val == 'soil_temp':
                st_val = 'soil_temperature'
            if st_val in SENSOR_REGISTRY:
                req_metrics = [st_val]
        projected=project_sensor_results(raw_tool_output=data,requested_metrics=req_metrics,hours_requested=args.get('hours',24),
            target_station=args.get('device_id'),farm_id=str(args.get('farm_id') or ''))
        return format_deterministic_sensor_response(projected,user_query=query)
    if not isinstance(data, dict):
        return None
    from app.agents.structured_results import render_structured
    structured=render_structured(tool,data)
    if structured is not None:return structured
    if data.get('status') == 'already_processed':
        return data.get('message')
    if tool == 'pump.get_history':
        window_label = _format_window_days_vi(data.get('days_queried'), data.get('hours_queried'))
        if (data.get('provenance') or {}).get('data_origin') == 'OBSERVED_TELEMETRY':
            farm_name = data.get('farm_name') or 'Trang trại đã chọn'
            device_name = data.get('device_name') or 'Thiết bị đã chọn'
            channel_id = data.get('channel_id') or 'pump'
            start_vn = _format_vn_timestamp(data.get('start_ts'))
            end_vn = _format_vn_timestamp(data.get('end_ts'))
            sample_count = int(data.get('sample_count', 0) or 0)
            history_rows = data.get('history') if isinstance(data.get('history'), list) else []
            total_records = int(data.get('total_records', len(history_rows)) or 0)

            sections = [
                "### Lịch sử trạng thái bơm",
                (
                    f"**Đối tượng:** {farm_name} · {device_name} · kênh `{channel_id}`\n"
                    f"**Khoảng thời gian:** {start_vn} – {end_vn}, giờ Việt Nam ({window_label})"
                ),
            ]

            outcome_bullets = []
            if data.get('status') in {'NO_HISTORY', 'CURRENT_ONLY_NO_HISTORY'} or sample_count == 0:
                outcome_bullets.append(
                    f"- Không có mẫu trạng thái hợp lệ trong khoảng yêu cầu ({window_label}); không thể kết luận bơm không hoạt động."
                )
            else:
                outcome_bullets.append(f"- Đọc được **{sample_count}** mẫu trạng thái.")
                outcome_bullets.append(f"- Ghi nhận **{total_records}** thay đổi trạng thái quan sát được.")

            initial = data.get('initial_observation')
            if isinstance(initial, dict) and initial.get('timestamp') is not None:
                init_state = _pump_state_vi(initial.get('state'))
                init_vn = _format_vn_timestamp(initial.get('timestamp'))
                outcome_bullets.append(
                    f"- Mẫu đầu trong khoảng: **{init_state}**, lúc {init_vn} (mốc trạng thái ban đầu, bản thân mẫu đầu không tính là một lần bật/tắt)."
                )

            latest = data.get('latest_observation')
            if isinstance(latest, dict) and latest.get('timestamp') is not None:
                latest_state = _pump_state_vi(latest.get('state'))
                latest_vn = _format_vn_timestamp(latest.get('timestamp'))
                if latest.get('in_requested_window'):
                    outcome_bullets.append(f"- Mẫu gần nhất: **{latest_state}**, lúc {latest_vn} (nằm trong khoảng truy vấn).")
                else:
                    outcome_bullets.append(
                        f"- Mẫu gần nhất: **{latest_state}**, lúc {latest_vn} (ngoài khoảng truy vấn, không dùng thay lịch sử {window_label})."
                    )

            sections.append("**Kết quả:**\n" + "\n".join(outcome_bullets))

            if history_rows:
                max_table_rows = 50
                table_lines = [
                    "| Thời điểm quan sát | Trạng thái |",
                    "| --- | --- |",
                ]
                for row in history_rows[:max_table_rows]:
                    if not isinstance(row, dict):
                        continue
                    row_vn = _format_vn_timestamp(row.get('timestamp'), row.get('observed_at'))
                    row_state = _pump_state_vi(row.get('state'))
                    table_lines.append(f"| {row_vn} | {row_state} |")
                if len(history_rows) > max_table_rows:
                    table_lines.append("")
                    table_lines.append(f"*Đang hiển thị {max_table_rows}/{len(history_rows)} sự kiện thay đổi trạng thái đầu tiên.*")
                sections.append("\n".join(table_lines))

            sections.append(
                "**Nguồn:** Telemetry ThingsBoard đã lưu của thiết bị/kênh đã xác minh (không phải nhật ký lệnh điều khiển)."
            )

            raw_warnings = list(data.get('warnings') or [])
            truncated = bool((data.get('pagination') or {}).get('truncated'))
            if truncated and 'HISTORY_TRUNCATED' not in raw_warnings:
                raw_warnings.append('HISTORY_TRUNCATED')
            has_gaps = bool(data.get('gaps')) or 'TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS' in raw_warnings
            if has_gaps and 'TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS' not in raw_warnings:
                raw_warnings.insert(0, 'TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS')

            note_items = []
            seen_notes = set()

            def _add_note(text):
                cleaned = (text or '').strip()
                if cleaned and cleaned not in seen_notes:
                    seen_notes.add(cleaned)
                    note_items.append(f"- {cleaned}")

            if history_rows:
                _add_note("Thời điểm trong bảng là lúc hệ thống nhận mẫu telemetry, có thể chênh lệch nhỏ so với thời điểm chuyển mạch thực tế.")
            for note in translate_data_warnings(raw_warnings):
                _add_note(note)
            if data.get('status') in {'NO_HISTORY', 'CURRENT_ONLY_NO_HISTORY'} or (data.get('coverage') or {}).get('retention_verified') is False:
                if sample_count == 0:
                    _add_note("Chưa xác minh retention trên ThingsBoard; hãy kiểm tra chu kỳ gửi dữ liệu và thời hạn lưu lịch sử của trạm.")
                elif not has_gaps:
                    _add_note("Các mẫu chỉ chứng minh trạng thái tại các thời điểm đã quan sát; chưa xác minh đầy đủ mọi thời điểm liên tục của thiết bị.")

            if note_items:
                sections.append("**Lưu ý:**\n" + "\n".join(note_items))

            return '\n\n'.join(sections)
        records = data.get('history')
        if not isinstance(records, list):
            return 'Chưa đọc được lịch sử lệnh của bơm.'
        lines = [f"Lịch sử lệnh bơm trong {window_label}: {len(records)} bản ghi.", 'Đây là lịch sử lệnh điều khiển; chỉ các bản ghi có xác minh từ thiết bị mới chứng minh bơm đã vận hành.']
        if data.get('farm_name'):
            lines.insert(0, f"Trang trại: {data['farm_name']}; bơm: {data.get('device_name') or 'toàn bộ bơm trong trang trại'}.")
        for row in records:
            life = row.get('state_lifecycle') or {}
            state = 'Đã xác minh từ thiết bị' if life.get('observed') else 'Đã gửi lệnh, chưa xác minh vận hành' if life.get('acknowledged') else 'Bản ghi yêu cầu; chưa có xác nhận gửi lệnh thành công'
            obs_time = _format_vn_timestamp(row.get('timestamp'), row.get('executed_at')) if (row.get('timestamp') or row.get('executed_at')) else 'Chưa có thời gian'
            lines.append(f"- {obs_time}: {row.get('action', 'Chưa có thao tác')} — {state}; trạng thái bản ghi: { {'SUCCESS':'công cụ xử lý thành công','FAILED':'công cụ báo lỗi','RUNNING':'đang xử lý','TIMEOUT':'quá thời gian'}.get(row.get('status'), 'chưa rõ') }.")
        return '\n\n'.join(lines)
    if tool == 'farm_location_update':
        if data.get('database_verified') is not True:
            return 'Đã nhận kết quả cập nhật nhưng chưa xác minh được tọa độ sau khi lưu.'
        return f"Đã cập nhật GPS của {data.get('name')}: vĩ độ {data.get('latitude')}, kinh độ {data.get('longitude')}. Đã đọc lại dữ liệu sau khi lưu."
    if tool == 'device.control':
        life = data.get('state_lifecycle') or {}
        if life.get('observed'):
            return f"Thiết bị đã xác nhận trạng thái: {life.get('observed_state', 'đã cập nhật')}."
        if life.get('acknowledged'):
            return 'Đã gửi lệnh điều khiển thành công. Chưa có dữ liệu xác minh bơm đang chạy hoặc đã dừng.'
        return 'Chưa xác nhận được lệnh đã gửi thành công.'
    if tool == 'irrigation.analyze_need':
        rec = data.get('recommendation')
        if not isinstance(rec, dict):
            return 'Kết quả phân tích tưới chưa đủ dữ liệu để đưa ra khuyến nghị.'
        qty = rec.get('irrigation_quantity') or {}
        status = rec.get('decision_status')
        decision = {
            'NO_IRRIGATION_NEEDED':'chưa cần tưới', 'IRRIGATION_RECOMMENDED':'nên tưới',
            'POSSIBLE_WATER_STRESS':'có thể đang thiếu nước', 'POSSIBLE_EXCESS_WATER':'có thể đang thừa nước',
            'INSUFFICIENT_DATA':'chưa đủ dữ liệu', 'MODEL_UNCALIBRATED':'mô hình chưa được hiệu chuẩn',
            'SENSOR_CONFLICT':'có dữ liệu mâu thuẫn cần kiểm tra', 'MODEL_ERROR':'chưa phân tích được do lỗi mô hình',
        }.get(status, 'chưa xác định')
        lines = [f"Phân tích tưới ngày {data.get('target_date', 'hôm nay')} — {data.get('farm_name', 'trang trại đã chọn')}.", f'Gợi ý từ mô hình: {decision}.', 'Theo mô hình: ' + str(rec.get('rationale_vi') or 'Chưa có kết luận đủ dữ liệu.')]
        if data.get('include_forecast') is False or (args or {}).get('include_forecast') is False:
            lines.append('Phân tích này không tính mưa dự báo (include_forecast=false), theo yêu cầu.')
        for label, key, unit in [('Lượng nước', 'volume_m3', 'm³'), ('Thời gian tưới', 'duration_minutes', 'phút')]:
            value = qty.get(key)
            unavailable = 'mô hình chưa đề xuất cho kết quả này' if status == 'NO_IRRIGATION_NEEDED' else 'chưa đủ dữ liệu để tính'
            lines.append(f"{label}: {value} {unit}." if value is not None else f'{label}: {unavailable}.')
        if data.get('calibration_status') != 'CALIBRATED':
            lines.append('Thông số mô hình chưa được hiệu chuẩn đầy đủ tại trang trại. Cần đối chiếu số đo và kiểm tra thực địa trước khi tưới.')
        if data.get('assumptions'):
            lines.append('Mô hình đang dùng các giả định về đất hoặc cây trồng; kết quả chỉ có giá trị tham khảo trong các giả định đó.')
        if data.get('warnings'):
            lines.append('Công cụ có cảnh báo về chất lượng hoặc giới hạn dữ liệu. Chưa nên coi đây là kết luận chắc chắn về tình trạng thực tế.')
        history = data.get('irrigation_history')
        if isinstance(history, dict):
            if not history.get('complete'):
                lines.append('Giả định: FAO-56 chỉ mô phỏng phần lượng tưới đã xác định; khoảng chưa biết không phải 0 đã đo. Chưa đủ căn cứ kết luận cần hay không cần tưới.')
            labels = {'MEASURED_COUNTER_DELTA':'đo bằng đồng hồ', 'MEASURED_FLOW_INTEGRAL':'tích phân mẫu lưu lượng',
                      'ESTIMATED_FROM_CALIBRATED_FLOW':'ước tính từ lưu lượng hiệu chuẩn',
                      'ESTIMATED_RELAY_OFF':'ước tính relay tắt', 'ESTIMATED_COUNTER_ROLLOVER':'ước tính đồng hồ quay vòng', 'UNKNOWN':'thiếu dữ liệu'}
            for day in (history.get('days') or [])[:30]:
                volume = day.get('known_volume_L')
                source_labels = ', '.join(dict.fromkeys(labels.get(i.get('source_type'), 'thiếu dữ liệu') for i in day.get('intervals', [])))
                lines.append(f"Ngày {day.get('date')}: phần thể tích xác định {volume if volume is not None else 'chưa biết'} L; {source_labels}. "
                    f"Đầu vào FAO-56: {day.get('fao56_input_gross_mm')} mm gross → {day.get('fao56_input_net_mm')} mm net; hiệu suất áp dụng một lần.")
        logger.info('irrigation_result calibration=%s assumptions=%s warnings=%s', data.get('calibration_status'), data.get('assumptions'), data.get('warnings'))
        lines.append('Kết quả hỗ trợ quyết định từ mô hình; chưa phải lệnh bật bơm.')
        return '\n\n'.join(lines)
    return None


async def diagnose_with_evidence(result, user_message, registry, trace):
    _, data = parse_tool_result(result)
    if result.isError or not isinstance(data, dict):
        return 'Chưa thể phân loại ảnh ở lượt này. Vui lòng kiểm tra ảnh hoặc thử lại khi dịch vụ sẵn sàng.', []
    label = data.get('predicted_class')
    confidence = data.get('confidence')
    if label not in LABEL_TERMS or not isinstance(confidence, (float, int)) or not 0 <= confidence <= 1:
        return 'Kết quả phân loại ảnh chưa hợp lệ; chưa thể đưa ra hướng xử lý.', []
    terms = LABEL_TERMS[label]
    # No old image, old farm ID, or preselected disease enters the query.
    query = f"Cây dứa {data.get('crop') or 'MD2'}; nhãn ảnh {label} ({CLASS_VIETNAMESE_NAMES[label]}). Kiểm tra thực địa và hướng xử lý có căn cứ. Dấu hiệu người dùng: {user_message}"
    started = time.monotonic()
    try:
        rag = await registry.execute('knowledge.search', {'query':query,'limit':4}, timeout=30)
    except Exception:
        from app.mcp.core.types import MCPToolResult
        rag = MCPToolResult.error('Knowledge service unavailable')
    return render_diagnosis_evidence(result, rag, trace, query=query, started=started)


def render_diagnosis_evidence(result, rag, trace, *, query='', started=None,
                              knowledge_summary=None, summary_citations=None):
    """Render already executed vision/RAG results without making a hidden tool call."""
    _, data = parse_tool_result(result)
    if result.isError or not isinstance(data, dict):
        return 'Chưa thể phân loại ảnh ở lượt này. Vui lòng kiểm tra ảnh hoặc thử lại khi dịch vụ sẵn sàng.', []
    label, confidence = data.get('predicted_class'), data.get('confidence')
    if label not in LABEL_TERMS or not isinstance(confidence, (float, int)) or not 0 <= confidence <= 1:
        return 'Kết quả phân loại ảnh chưa hợp lệ; chưa thể đưa ra hướng xử lý.', []
    terms = LABEL_TERMS[label]
    started = started if started is not None else time.monotonic()
    raw, payload = parse_tool_result(rag)
    documents = (payload.get('documents') or payload.get('evidence') or []) if isinstance(payload, dict) and not rag.isError else []
    selected = []
    for doc in documents:
        if not isinstance(doc, dict):
            continue
        content = doc.get('content') or doc.get('text') or ''
        if not isinstance(content, str):
            continue
        paragraphs = []
        for paragraph in content.split('\n\n'):
            lowered = paragraph.lower()
            if not any(term in lowered for term in terms):
                continue
            # A high retrieval score cannot make another disease's protocol relevant.
            if any(other != label and any(term in lowered for term in aliases) for other, aliases in LABEL_TERMS.items()):
                continue
            paragraphs.append(paragraph)
        if paragraphs:
            selected.append({**doc, 'content':'\n\n'.join(paragraphs)[:1400]})
    trace.append({'tool':'knowledge.search','args':{'query':query,'limit':4},'status':'error' if rag.isError else 'success','duration_ms':int((time.monotonic()-started)*1000),'output_data':{'documents':selected},'result_preview':'Filtered to classification-matching evidence'})
    uncertain = data.get('is_uncertain') or confidence < 0.7
    lines = [f"Kết quả phân loại ảnh: {label} — độ tin cậy {confidence * 100:.1f}% ({confidence}).", 'Đây là nhận định sơ bộ từ ảnh; chưa thể xác nhận nguyên nhân hoặc bệnh bằng ảnh đơn lẻ. Không thay thế kiểm tra xác nhận tại thực địa.']
    scores = data.get('scores') or {}
    if isinstance(scores, dict):
        for class_name, score in scores.items():
            if class_name in LABEL_TERMS and isinstance(score, (int, float)):
                lines.append(f'{class_name}: {score * 100:.1f}% ({score}).')
    if uncertain:
        lines.append('Mô hình còn chưa chắc chắn. Vui lòng chụp thêm ảnh rõ của toàn cây và vùng có dấu hiệu bất thường để đối chiếu khi kiểm tra thực địa.')
    if data.get('uncertainty_reason'):
        lines.append(str(data['uncertainty_reason']))
    from app.mcp.core.operational_policy import translate_data_warnings
    for warning in translate_data_warnings(data.get('warnings') or []):
        lines.append(str(warning))
    if not selected:
        lines.append('Chưa tìm được hướng dẫn đủ căn cứ, phù hợp với nhãn ảnh trong kho tài liệu. Chưa có cơ sở đưa ra thuốc, liều lượng hoặc lịch xử lý.')
        return '\n\n'.join(lines), []
    from app.citations.manager import CentralizedCitationManager
    candidates = CentralizedCitationManager.collect_evidence_from_trace([trace[-1]])
    if not candidates:
        lines.append('Tài liệu chưa có nguồn trích dẫn xác minh được; chưa đưa ra hướng xử lý.')
        return '\n\n'.join(lines), []
    if knowledge_summary is not None:
        lines.append(knowledge_summary)
        return '\n\n'.join(lines), summary_citations or []
    lines.append('Hướng kiểm tra/xử lý từ tài liệu phù hợp (trích nội dung truy xuất):')
    for index, candidate in enumerate(candidates, 1):
        lines.append(f"{candidate.snippet} [{index}]")
    validation = CentralizedCitationManager.validate_and_map_citations('\n\n'.join(lines), candidates, is_deterministic_response=True)
    return validation.sanitized_response, validation.to_public_citations()
