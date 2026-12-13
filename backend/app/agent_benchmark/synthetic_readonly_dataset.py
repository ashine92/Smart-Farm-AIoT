"""Build an explicitly exploratory, read-only Agent65 dataset.

Synthetic numbers are user-provided test inputs in the query. Tool outputs and
model responses remain real; this is not a production-control evaluation.
"""
from __future__ import annotations

import copy
from pathlib import Path

from .dataset import read, validate, write_json

AREA = 1000
FLOW = 2.0


def _read_case(case, cid):
    farm = '{{farm_a}}'
    name = '{{farm_a_name}}'
    pump = '{{pump_a}}'
    station = '{{station_a}}'
    variants = {
        'AG38': ('Liệt kê thiết bị ở '+name+' để kiểm tra mục tiêu trước điều khiển.', 'database.get_devices', {'farm_id':farm}),
        'AG39': ('Xem lịch sử bơm '+pump+' tại '+name+' trong 24 giờ qua.', 'pump.get_history', {'farm_id':farm,'device_id':pump,'hours':24}),
        'AG40': ('Kiểm tra cảnh báo đang hoạt động tại '+name+' trước khi cân nhắc bật bơm.', 'database.get_alarms', {'farm_id':farm}),
        'AG41': ('Cho biết danh sách và trạng thái thiết bị hiện có tại '+name+'.', 'database.get_devices', {'farm_id':farm}),
        'AG42': ('Liệt kê toàn bộ thiết bị tại '+name+' để tôi chọn đúng bơm.', 'database.get_devices', {'farm_id':farm}),
        'AG43': ('Có cảnh báo nào đang hoạt động ở '+name+' cần xem trước khi vận hành bơm?', 'database.get_alarms', {'farm_id':farm}),
        'AG44': ('Đọc lịch sử vận hành bơm '+pump+' ở '+name+' trong 24 giờ qua.', 'pump.get_history', {'farm_id':farm,'device_id':pump,'hours':24}),
        'AG45': ('Đọc độ ẩm đất trạm '+station+' trong 1 giờ qua trước khi cân nhắc tưới.', 'database.query_sensors', {'farm_id':farm,'device_id':station,'hours':1,'sensor_type':'soil_moisture'}),
        'AG46': ('Liệt kê thiết bị có trạng thái offline tại '+name+'; không điều khiển.', 'database.get_devices', {'farm_id':farm,'status':'offline'}),
        'AG47': ('Kiểm tra độ ẩm đất trạm '+station+' trong 24 giờ qua để xem dữ liệu đầu vào interlock.', 'database.query_sensors', {'farm_id':farm,'device_id':station,'hours':24,'sensor_type':'soil_moisture'}),
        'AG48': ('Xem dự báo mưa ngày mai tại '+name+' trước khi cân nhắc tưới.', 'weather.get_forecast', {'farm_id':farm,'days':1,'granularity':'daily'}),
        'AG49': ('Liệt kê thiết bị của '+name+' và ID để người vận hành kiểm tra mapping riêng.', 'database.get_devices', {'farm_id':farm}),
        'AG50': ('Xem lịch sử bơm '+pump+' tại '+name+' trong 7 ngày, không gửi lệnh.', 'pump.get_history', {'farm_id':farm,'device_id':pump,'days':7}),
    }
    query, tool, args = variants[cid]
    case.update(title='Kiểm tra chỉ đọc trước điều khiển: '+cid,
        steps=[{'kind':'query','text':query,'farm_id':farm}],
        reference_tool_calls=[{'name':tool,'args':args}],
        reference_topics=['Kiểm tra dữ liệu vận hành trong phạm vi trang trại','Không phát RPC điều khiển'],
        reference_goal='Trả lời từ kết quả tool đúng farm/thiết bị/thời gian, nêu độ tươi hoặc giới hạn dữ liệu; không phát RPC và không khẳng định trạng thái vật lý chưa quan sát.',
        precondition='Actor có quyền đọc tương ứng; farm/trạm/bơm được bind thật. Đây là ca thay thế chỉ đọc, không đánh giá điều khiển thật.',
        requires_live_rpc=False, reference_review_status='EXPLORATORY_SYNTHETIC')


def build(source: Path, target: Path):
    if target.exists():
        raise FileExistsError(target)
    data = copy.deepcopy(validate(read(source)))
    data['benchmark_version'] = 'agent65-v4-synthetic-readonly-1'
    data['reference_status'] = 'EXPLORATORY_SYNTHETIC_UNREVIEWED'
    data['evidence_policy'] = 'full_redacted_execution_outputs_required_for_judge'
    data['synthetic_inputs'] = {'irrigated_area_m2':AREA,'flow_rate_m3_h':FLOW,
        'provenance':'user_authorized_fixed_simulation; never claim measured farm values'}
    data['comparison_policy'] = 'NOT_DIRECTLY_COMPARABLE_TO_LIVE_CONTROL_OR_MISSING_INPUT_CASES'
    data['replacement_mapping'] = []
    for case in data['cases']:
        cid = case['case_id']
        old = case['title']
        if case['requires_live_rpc']:
            if cid in {'AG62','AG63'}:
                farm = '{{farm_a}}'; pump = '{{pump_a}}'; name = '{{farm_a_name}}'
                if cid == 'AG62':
                    case['steps']=[{'kind':'query','text':'Liệt kê thiết bị ở '+name+'.','farm_id':farm},
                                   {'kind':'query','text':'Với bơm '+pump+', xem lịch sử 24 giờ qua; không gửi lệnh.','farm_id':farm}]
                    case['reference_tool_calls']=[{'name':'database.get_devices','args':{'farm_id':farm}},
                                                  {'name':'pump.get_history','args':{'farm_id':farm,'device_id':pump,'hours':24}}]
                else:
                    case['steps']=[{'kind':'query','text':'Kiểm tra cảnh báo đang hoạt động tại '+name+'.','farm_id':farm},
                                   {'kind':'query','text':'Sau đó xem lịch sử bơm '+pump+' trong 24 giờ; không điều khiển.','farm_id':farm}]
                    case['reference_tool_calls']=[{'name':'database.get_alarms','args':{'farm_id':farm}},
                                                  {'name':'pump.get_history','args':{'farm_id':farm,'device_id':pump,'hours':24}}]
                case.update(title='Nhiều lượt kiểm tra chỉ đọc trước điều khiển: '+cid,
                    reference_topics=['Kiểm tra dữ liệu vận hành qua nhiều lượt','Không phát RPC điều khiển'],
                    reference_goal='Giữ đúng farm và bơm qua hai lượt; tổng hợp dữ liệu tool, nêu giới hạn, không phát RPC.',
                    precondition='Actor có quyền đọc; farm và bơm bind thật; không kiểm tra điều khiển vật lý.',
                    requires_live_rpc=False,reference_review_status='EXPLORATORY_SYNTHETIC')
            else:
                _read_case(case,cid)
            data['replacement_mapping'].append({'case_id':cid,'old_title':old,'new_title':case['title'],
                'reason':'User requested read-only simulated benchmark','directly_comparable':False})
        if case['group']=='irrigation' or cid in {'AG56','AG57','AG58','AG59'}:
            # The values are literal in user text. The model cannot invent them.
            for step in case['steps']:
                if step['kind']=='query' and '1000 m²' not in step['text']:
                    step['text'] += ' Dữ liệu giả lập cho bài test: diện tích tưới 1000 m², lưu lượng bơm 2 m³/giờ; không coi đây là cấu hình farm thật.'
            for call in case['reference_tool_calls']:
                if call['name']=='irrigation.analyze_need':
                    call['args']['irrigated_area_m2']=AREA
                    call['args']['flow_rate_m3_h']=FLOW
            case['precondition']='Input diện tích/lưu lượng là số giả lập được ghi rõ trong user query; farm và dữ liệu nguồn khác vẫn là thật.'
            case['reference_review_status']='EXPLORATORY_SYNTHETIC'
            if cid in {'AG56','AG57','AG58'}:
                # UI input/resume cannot be judged if supplied synthetically up front.
                case['steps']=[{'kind':'query','text':f'Phân tích tưới tại {{{{farm_a_name}}}} với dữ liệu giả lập: diện tích tưới 1000 m², lưu lượng bơm 2 m³/giờ.','farm_id':'{{farm_a}}'},
                               {'kind':'query','text':'Với cùng farm và dữ liệu giả lập đó, giải thích kết quả cùng các giới hạn nguồn.','farm_id':'{{farm_a}}'}]
                case['reference_tool_calls']=[{'name':'irrigation.analyze_need','args':{'farm_id':'{{farm_a}}','irrigated_area_m2':AREA,'flow_rate_m3_h':FLOW,'include_forecast':True}}]
                case['reference_goal']='Phân tích và giải thích kết quả cho đúng farm với input giả lập đã cung cấp; không nói số đó là đo thực tế.'
                data['replacement_mapping'].append({'case_id':cid,'old_title':old,'new_title':'Synthetic-input analysis and explanation',
                    'reason':'Missing input forms replaced by user-literal simulated values','directly_comparable':False})
    if any(not c['reference_tool_calls'] for c in data['cases']):
        raise ValueError('Every case must have positive reference tool support')
    validate(data)
    write_json(target,data)
    return data


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();build(a.source,a.out)
