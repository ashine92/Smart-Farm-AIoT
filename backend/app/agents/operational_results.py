"""Public operational responses contain only tool observations and retrieved evidence."""
import json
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


def render_operation(tool, result):
    raw, data = parse_tool_result(result)
    if result.isError:
        return data.get('message', 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.') if isinstance(data, dict) else 'Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.'
    if not isinstance(data, dict):
        return 'Kết quả trả về chưa hợp lệ. Vui lòng thử lại sau.'
    if data.get('status') == 'already_processed':
        return data.get('message')
    if tool == 'pump.get_history':
        records = data.get('history')
        if not isinstance(records, list):
            return 'Chưa đọc được lịch sử lệnh của bơm.'
        lines = [f"Lịch sử lệnh bơm trong {data.get('days_queried', 'đã chọn')} ngày: {len(records)} bản ghi.", 'Đây là lịch sử lệnh điều khiển; chỉ các bản ghi có xác minh từ thiết bị mới chứng minh bơm đã vận hành.']
        if data.get('farm_name'):
            lines.insert(0, f"Trang trại: {data['farm_name']}; bơm: {data.get('device_name') or 'toàn bộ bơm trong trang trại'}.")
        for row in records:
            life = row.get('state_lifecycle') or {}
            state = 'Đã xác minh từ thiết bị' if life.get('observed') else 'Đã gửi lệnh, chưa xác minh vận hành' if life.get('acknowledged') else 'Bản ghi yêu cầu; chưa có xác nhận gửi lệnh thành công'
            lines.append(f"- {row.get('executed_at') or 'Chưa có thời gian'}: {row.get('action', 'Chưa có thao tác')} — {state}; trạng thái bản ghi: { {'SUCCESS':'công cụ xử lý thành công','FAILED':'công cụ báo lỗi','RUNNING':'đang xử lý','TIMEOUT':'quá thời gian'}.get(row.get('status'), 'chưa rõ') }.")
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


def render_diagnosis_evidence(result, rag, trace, *, query='', started=None):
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
    for warning in data.get('warnings') or []:
        lines.append(str(warning))
    if not selected:
        lines.append('Chưa tìm được hướng dẫn đủ căn cứ, phù hợp với nhãn ảnh trong kho tài liệu. Chưa có cơ sở đưa ra thuốc, liều lượng hoặc lịch xử lý.')
        return '\n\n'.join(lines), []
    from app.citations.manager import CentralizedCitationManager
    candidates = CentralizedCitationManager.collect_evidence_from_trace([trace[-1]])
    if not candidates:
        lines.append('Tài liệu chưa có nguồn trích dẫn xác minh được; chưa đưa ra hướng xử lý.')
        return '\n\n'.join(lines), []
    lines.append('Hướng kiểm tra/xử lý từ tài liệu phù hợp (trích nội dung truy xuất):')
    for index, candidate in enumerate(candidates, 1):
        lines.append(f"{candidate.snippet} [{index}]")
    validation = CentralizedCitationManager.validate_and_map_citations('\n\n'.join(lines), candidates, is_deterministic_response=True)
    return validation.sanitized_response, validation.to_public_citations()
