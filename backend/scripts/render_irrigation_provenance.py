"""Render the saved read-only science inspection, without recalculating values."""
import json
from pathlib import Path

report=json.loads(Path('reports/operational_17_real_readonly.json').read_text(encoding='utf-8'))
data=report['irrigation']['result']
def cell(value):
    if value is None:return 'Chưa có'
    if isinstance(value,dict):value='; '.join(str(k)+'='+str(v) for k,v in value.items())
    return str(value).replace('|','\\|').replace('\n',' ')
rows=['# Provenance phân tích tưới — 08/12/2026','',
      'Nguồn: `backend/reports/operational_17_real_readonly.json`, tool thật/Open-Meteo thật, chỉ đọc. Không phải số đo hiệu chuẩn thực địa.', '',
      '| Tham số | Giá trị | Đơn vị | Loại | Nguồn | Thời điểm | Chuẩn hóa / chất lượng / fallback |',
      '|---|---|---|---|---|---|---|']
for item in data['input_provenance']:
    note='; '.join(str(item[key]) for key in ('normalization','quality','calibration_status','fallback_reason','notes') if item.get(key))
    rows.append('| '+' | '.join(cell(v) for v in (item['parameter'],item.get('value'),item.get('unit'),item.get('source_type'),item.get('source'),item.get('timestamp'),note))+' |')
rec=data['recommendation']
rows+=['','## Kết quả và giới hạn','',f"Ngày phân tích: {data['target_date']}, {data['timezone']}. Farm: {report['farm']['name']}.",'',
       f"Dr={rec['root_zone_depletion_mm']} mm; RAW={rec['readily_available_water_mm']} mm; Ks={rec['water_stress_coefficient_ks']}; calibration={data['calibration_status']}.",'',
       rec['rationale_vi'],'',
       'Diện tích farm còn thiếu; lịch sử lượng tưới chưa được nối, 0 mm/ngày là giả định. Cảm biến % chưa xác minh VWC và có thể offline; không dùng để chứng minh trữ lượng nước vùng rễ.', '',
       'Các tham số crop/soil mặc định chưa có cấu hình site-specific tương ứng trong schema farm hiện tại; không tạo bảng hiệu chuẩn giả. Các dòng derived/default phải được đọc theo nguồn này. Ngày last_updated của bộ tham số không phải ngày đo ngoài đồng.', '',
       'Weather request: '+cell(data.get('weather_request',{}).get('parameters'))+'.',
       'Dữ liệu forecast model có past_days, không phải observed station history; đã ghi response units trong JSON nguồn.']
Path('reports/operational_17_irrigation_provenance.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
print('Rendered '+str(len(data['input_provenance']))+' provenance rows')
