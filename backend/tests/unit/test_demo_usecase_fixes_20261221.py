"""Generic fixes found in the 5 demo use cases (2026-12-21): rain totals, input-card text, dose refusal,
parts not covered by the documents, and disease conclusions from environmental data."""
from datetime import datetime, timedelta, timezone

from app.agents.completion_contract import satisfies
from app.agents.diagnosis_limits import _field_checks, asks_diagnosis_from_data, compose, knowledge_passages
from app.agents.knowledge_synthesis import uncovered_terms
from app.agents.operational_results import approval_summary
from app.agents.shared_orchestrator import format_simple_operational_tool_response
from app.agents.stale_assessment import _age, reading_lines, states_dose

VN = timezone(timedelta(hours=7))
AGG_ONLY = {'granularity': 'hourly', 'hours_ahead': 24, 'total_rain_24h_mm': 26.0, 'forecast': [],
            'coverage': {'requested': 24, 'returned': 0, 'complete': False}}


# --- rain totals -------------------------------------------------------------------------------------------
def test_hourly_renderer_shows_source_total_and_no_empty_table():
    text = format_simple_operational_tool_response('weather.get_forecast', AGG_ONLY, '', [])
    assert 'Tổng lượng mưa dự báo 24 giờ tới (nguồn cung cấp): 26.0 mm' in text
    assert '| Thời điểm |' not in text


def test_hourly_renderer_keeps_table_when_rows_exist():
    data = {'granularity': 'hourly', 'forecast': [{'datetime': '08:00', 'precipitation_mm': 0.0}]}
    assert '| Thời điểm |' in format_simple_operational_tool_response('weather.get_forecast', data, '', [])


def test_rain_question_satisfied_by_source_total_covering_horizon():
    assert satisfies('Kiểm tra dự báo mưa 24 giờ tới', 'weather_forecast', AGG_ONLY) is True
    shorter = {k: v for k, v in AGG_ONLY.items() if k != 'total_rain_24h_mm'} | {'total_rain_12h_mm': 5.0}
    assert satisfies('Kiểm tra dự báo mưa 24 giờ tới', 'weather_forecast', shorter) is False


def test_incomplete_series_without_total_is_not_enough_for_rain():
    from app.agents.completion_contract import _rain_total_answers
    assert _rain_total_answers('dự báo mưa 24 giờ tới', AGG_ONLY)
    assert not _rain_total_answers('dự báo mưa 24 giờ tới', {**AGG_ONLY, 'total_rain_24h_mm': 'n/a'})
    assert not _rain_total_answers('dự báo mưa 24 giờ tới', {'coverage': {'requested': 48}, 'total_rain_24h_mm': 3})
    assert not _rain_total_answers('dự báo gió 24 giờ tới', AGG_ONLY)


# --- irrigation input card ---------------------------------------------------------------------------------
def test_input_card_text_names_missing_inputs_and_sends_nothing():
    text = approval_summary({'tool_name': 'irrigation.analyze_need', 'kind': 'input', 'field': 'irrigated_area_m2',
                             'missing': ['irrigated_area_m2', 'flow_rate_m3_h']})
    assert 'diện tích tưới (m²)' in text and 'lưu lượng bơm (m³/giờ)' in text
    assert 'không tự ước lượng' in text and 'Chưa có lệnh bơm nào' in text
    assert 'sau đó hệ thống sẽ hỏi tiếp lưu lượng bơm' in text


def test_input_card_with_only_flow_missing():
    text = approval_summary({'tool_name': 'irrigation.analyze_need', 'kind': 'input', 'field': 'flow_rate_m3_h',
                             'missing': ['flow_rate_m3_h']})
    assert 'cần **lưu lượng bơm (m³/giờ)**' in text and 'diện tích tưới (m²)' not in text and 'giá trị này chưa' in text


def test_device_control_card_unchanged():
    assert 'bật bơm' in approval_summary({'tool_name': 'device.control', 'pump_action': 'on', 'device_name': 'DATA'})


# --- dose refusal ------------------------------------------------------------------------------------------
def test_states_dose_requires_number_with_asked_unit():
    assert states_dose('Bón 120 kg/ha đạm', 'kg/ha')
    assert states_dose('pha 2 g/L', 'g/L')
    assert not states_dose('Hàm lượng Đạm (N) trong đất là 35.0 mg/kg. [1]', 'kg/ha')
    assert not states_dose('120 kg/ha', 'g/L')


def test_age_under_one_hour_in_minutes():
    now = datetime(2026, 12, 15, 8, 0, tzinfo=VN)
    assert _age(now - timedelta(minutes=20), now) == '20 phút'
    assert _age(now - timedelta(hours=3), now) == '3 giờ'
    assert _age(now - timedelta(hours=30), now) == '1 ngày 6 giờ'


def test_reading_lines_accept_live_local_timestamps():
    lines = reading_lines([{'station_name': 'DATA', 'humidity': 75.2, 'recorded_at': '20-12-2026 23:39:34'}],
                          now=datetime(2026, 12, 20, 23, 49, 34, tzinfo=VN))
    assert lines and '10 phút' in lines[0]


# --- parts not covered by the documents --------------------------------------------------------------------
class _C:
    def __init__(self, snippet):
        self.snippet = snippet


SYMPTOM = _C('Bệnh héo đỏ đầu lá dứa liên quan rệp sáp và virus PMWaV; cần kiểm tra triệu chứng trên lá, rễ và '
             'mật độ rệp sáp tại ruộng.')


def test_uncovered_terms():
    assert uncovered_terms('phòng ngừa bệnh héo đỏ đầu lá dứa', [SYMPTOM]) == {'phong', 'ngua'}
    assert uncovered_terms('triệu chứng bệnh héo đỏ đầu lá dứa', [SYMPTOM]) == set()
    assert uncovered_terms('anything', []) == set()
    fert = _C('Lần 1: Tháng 2 sau trồng, bón 1/3 lượng đạm và 1/3 lượng kali.')
    assert uncovered_terms('Đạm, kali chia thế nào', [fert]) == set()  # secondary word absent: still covered


# --- disease conclusion from environmental data ------------------------------------------------------------
def test_asks_diagnosis_from_data():
    assert asks_diagnosis_from_data('Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không?')
    assert asks_diagnosis_from_data('Dựa vào độ ẩm này có chẩn đoán được cây bị bệnh không?')
    assert not asks_diagnosis_from_data('Độ ẩm không khí tại DATA là bao nhiêu?')
    assert not asks_diagnosis_from_data('Triệu chứng bệnh héo đỏ đầu lá là gì?')


def test_compose_refuses_and_quotes_document_checks():
    prior = {'k': {'tool': 'knowledge.search', 'output': {'documents': [
        {'content': SYMPTOM.snippet, 'metadata': {'title': 'Phòng trừ bệnh héo đỏ'}}]}}}
    passages = knowledge_passages(prior)
    assert _field_checks(passages)
    rows = [{'station_name': 'DATA', 'humidity': 78.0, 'recorded_at': '2026-12-15T07:55:00+07:00'}]
    text = compose('Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không?', rows, passages,
                   lambda r: reading_lines(r, now=datetime(2026, 12, 15, 8, 0, tzinfo=VN)))
    assert text.startswith('**Không thể kết luận** vườn đang bị bệnh héo đỏ đầu lá')
    assert 'Độ ẩm không khí 78.0%' in text
    assert 'Theo tài liệu “Phòng trừ bệnh héo đỏ”: cần kiểm tra triệu chứng trên lá' in text
    assert 'ngưỡng' not in text


# --- conditional pump instructions -------------------------------------------------------------------------
def test_rain_lock_condition_recognised():
    from app.agents.action_contract import words
    from app.agents.qwen_loop import QwenTurn
    said = words('Nếu không bị khóa mưa thì tạo đề xuất bật máy bơm DATA, còn nếu bị khóa thì dừng lại.')
    assert QwenTurn._RAIN_LOCK_CONDITION.match(said)
    assert not QwenTurn._RAIN_LOCK_CONDITION.match(words('Nếu trời mưa thì sao?'))
    assert 'CONDITION_MET_NO_RAIN_LOCK' in QwenTurn.BACKEND_CONTINUATIONS


# --- operational risk and invalid soil readings ------------------------------------------------------------
LIVE_ZERO = {'station_name': 'DATA', 'is_online': True, 'temperature': 30.9, 'humidity': 75.4, 'soil_moisture': 0.0,
             'soil_temperature': 0.0, 'ph': 0.0, 'ec': 0.0, 'npk_n': 0.0, 'npk_p': 0.0, 'npk_k': 0.0,
             'recorded_at': '21-12-2026 00:39:34'}


def test_invalid_soil_reading():
    from app.agents.sensor_quality import invalid_soil_reading
    assert invalid_soil_reading(LIVE_ZERO)
    assert invalid_soil_reading({'ph': 0.0})
    assert not invalid_soil_reading({'ph': 5.1, 'soil_moisture': 26.0})
    assert not invalid_soil_reading({'soil_moisture': 0.0})  # a single zero is left to the reader


def test_reading_lines_hide_invalid_soil_values_and_keep_latest_only():
    older = dict(LIVE_ZERO, recorded_at='21-12-2026 00:34:34', temperature=30.0)
    lines = reading_lines([LIVE_ZERO, older], now=datetime(2026, 12, 21, 0, 40, tzinfo=VN))
    assert len(lines) == 1 and 'Nhiệt độ không khí 30.9°C' in lines[0]
    assert 'pH đất 0.0' not in lines[0] and 'không phải số đo hợp lệ' in lines[0]


def test_operational_risk_ranks_critical_alarm_first():
    from app.agents.operational_risk import asks_operational_risk, compose
    from app.agents.stale_assessment import latest_per_station
    q = 'Tổng hợp cả hai phần trên: hiện trang trại có rủi ro vận hành nào cần ưu tiên xử lý trước không?'
    assert asks_operational_risk(q) and not asks_operational_risk('Độ ẩm đất bao nhiêu?')
    alarms = [[{'alarm_type': 'device_offline', 'severity': 'CRITICAL', 'status': 'ACTIVE', 'message': 'SENSOR_2 mất kết nối'}]]
    rows = [{'station_name': 'DATA', 'soil_moisture': 26.0, 'ph': 5.1, 'recorded_at': '2026-12-15T07:55:00+07:00'}]
    text = compose(alarms, rows, lambda r: reading_lines(r, now=datetime(2026, 12, 15, 8, 0, tzinfo=VN)), latest_per_station)
    assert text.index('1. **CRITICAL** — SENSOR_2 mất kết nối') > 0
    assert 'Độ ẩm đất 26.0%' in text and 'pH đất 5.1' in text


def test_operational_risk_flags_probe_without_alarms():
    from app.agents.operational_risk import compose
    from app.agents.stale_assessment import latest_per_station
    text = compose([[]], [LIVE_ZERO], lambda r: reading_lines(r, now=datetime(2026, 12, 21, 0, 40, tzinfo=VN)),
                   latest_per_station)
    assert 'đầu đo đất' in text and 'không có cảnh báo đang kích hoạt' in text


def test_diagnosis_limit_uses_documented_symptoms_when_no_check_procedure():
    from app.agents.diagnosis_limits import compose
    passages = [('QD90', 'Ở giai đoạn đầu, chóp rễ bị biến màu, từ trắng ngà chuyển sang nâu nhạt. '
                         'Trên mặt đất, lá cây chuyển từ xanh nhạt sang vàng nhạt, sau đó đỏ tím; mép lá khô. '
                         'Năng suất phụ thuộc giống.')]
    text = compose('Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không?', [],
                   passages, lambda rows: [])
    assert 'chóp rễ bị biến màu' in text and 'đỏ tím' in text
    assert 'Năng suất' not in text and 'chưa nêu cách kiểm tra' not in text


def test_disease_scope_reads_names_with_diacritics():
    from app.agents.disease_scope import disease_names, other_disease
    asked = 'triệu chứng và phòng ngừa bệnh héo đỏ đầu lá dứa'
    assert disease_names(asked) == [('héo', 'đỏ', 'đầu', 'lá')]
    assert not other_disease(asked, '**a) Bệnh héo khô đầu lá dừa** (do *virus*)')
    assert other_disease(asked, '**b) Bệnh thối rễ và thối nón** (do nấm *Phytophthora sp.*)')
    assert other_disease(asked, 'Bệnh héo rũ trên cây con')
    assert other_disease(asked, 'Triệu chứng bệnh thối rễ dứa\nỞ giai đoạn đầu, chóp rễ bị biến màu')
    assert not other_disease(asked, 'Bệnh héo đỏ đầu lá do virus; bệnh thối rễ do nấm')
    assert not other_disease(asked, 'Do virus gây ra nên hiện nay chưa có thuốc đặc trị bệnh, phương pháp phòng là chủ yếu.')
    assert not other_disease(asked, 'bệnh do virus gây ra')
    assert not other_disease('độ ẩm đất bao nhiêu', 'bệnh thối rễ dứa')


def test_diagnosis_limit_never_quotes_another_disease():
    from app.agents.diagnosis_limits import compose
    passages = [('QD90', 'Triệu chứng bệnh thối rễ dứa\n\nỞ giai đoạn đầu, chóp rễ bị biến màu, từ trắng ngà chuyển sang nâu nhạt.')]
    text = compose('Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không?', [],
                   passages, lambda rows: [])
    assert 'chóp rễ' not in text and 'Kiểm tra trực tiếp' in text


def test_other_disease_line_names_the_other_disease():
    from types import SimpleNamespace as N
    from app.agents.knowledge_synthesis import other_disease_line
    req = 'Kiểm tra danh sách tài liệu/nội dung nội bộ về triệu chứng và phòng ngừa bệnh héo đỏ đầu lá dứa.'
    rot = N(title='QD90', section='3.1.2. Triệu chứng bệnh thối rễ dứa', snippet='3.1.2. Triệu chứng bệnh thối rễ dứa\n\nỞ giai đoạn đầu, chóp rễ bị biến màu')
    wilt = N(title='Lâm Đồng', section='a) Bệnh héo khô đầu lá dừa', snippet='Do virus gây ra; phòng trừ bằng cây giống sạch bệnh')
    line = other_disease_line(req, 'Kiểm tra danh sách tài liệu/nội dung nội bộ về triệu chứng', [rot, wilt])
    assert line and 'bệnh thối rễ' in line and 'không dùng làm căn cứ' in line
    assert other_disease_line(req, 'phòng ngừa bệnh héo đỏ đầu lá dứa', [rot, wilt]) is None


def test_same_disease_quotes_are_verbatim_and_skip_other_diseases():
    from types import SimpleNamespace as N
    from app.agents.knowledge_synthesis import same_disease_quotes
    req = 'Kiểm tra danh sách tài liệu/nội dung nội bộ về triệu chứng và phòng ngừa bệnh héo đỏ đầu lá dứa.'
    rot = N(title='QD90', section='Triệu chứng bệnh thối rễ dứa',
            snippet='3.1.2. Triệu chứng bệnh thối rễ dứa\n\nTriệu chứng ở rễ: chóp rễ bị biến màu nâu nhạt rồi thối.')
    wilt = N(title='Lâm Đồng', section='a) Bệnh héo khô đầu lá dừa',
             snippet='### QUY TRÌNH > a) Bệnh héo khô đầu lá dừa (do virus)\n\n* Triệu chứng: Bệnh héo khô đầu lá thể '
                     'hiện đầu tiên ở các lá già làm lá bị đổ, đầu lá bị khô.')
    quotes = same_disease_quotes(req, 'Kiểm tra danh sách tài liệu/nội dung nội bộ về triệu chứng', [rot, wilt])
    assert quotes == ['- Triệu chứng: Bệnh héo khô đầu lá thể hiện đầu tiên ở các lá già làm lá bị đổ, đầu lá bị khô. [2]']


def test_symptom_signs_read_diacritics():
    from app.agents.diagnosis_limits import _symptom_signs
    signs = _symptom_signs([('LĐ', 'Do virus gây ra nên hiện nay chưa có thuốc đặc trị bệnh, phương pháp phòng là chủ yếu. '
                                   '* Triệu chứng: Bệnh thể hiện đầu tiên ở các lá già làm lá bị đổ, đầu lá bị khô.')])
    assert len(signs) == 1 and 'lá già' in signs[0] and '*' not in signs[0]


def test_symptom_signs_ignore_season_words():
    from app.agents.diagnosis_limits import _symptom_signs
    assert not _symptom_signs([('LĐ', 'Chuẩn bị đất được thực hiện vào mùa khô, đất trồng cho cây xói sâu 30 cm, nhặt kỹ gốc cổ.')])
