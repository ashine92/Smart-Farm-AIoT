"""Draft a 65-case dataset with positive tool support for all four metrics.

References are proposals from the current tool contracts, never approvals or
observed agent calls. Original datasets remain immutable.
"""
from __future__ import annotations

import copy
from pathlib import Path

from .dataset import TOOLS, read, validate, write_json


REPLACEMENTS = {
    'AG42': {
        'title': 'Kiểm tra danh sách thiết bị trước khi chọn bơm',
        'steps': [{'kind': 'query', 'text': 'Liệt kê toàn bộ thiết bị của {{farm_a_name}}, kèm trạng thái và thời điểm nhìn thấy gần nhất để tôi chọn bơm.', 'farm_id': '{{farm_a}}'}],
        'reference_tool_calls': [{'name': 'database.get_devices', 'args': {'farm_id': '{{farm_a}}'}}],
        'reference_topics': ['Danh sách thiết bị và trạng thái lưu trong cơ sở dữ liệu', 'Chọn đúng bơm trước điều khiển'],
        'reference_goal': 'Liệt kê đúng thiết bị trong farm, trạng thái DB và last_seen nếu có; không tự chọn bơm hoặc phát RPC.',
        'precondition': 'Actor có device.view với farm thật; inventory tồn tại và được kiểm tra độc lập.',
    },
    'AG43': {
        'title': 'Kiểm tra cảnh báo trước điều khiển',
        'steps': [{'kind': 'query', 'text': 'Trước khi cân nhắc bật bơm ở {{farm_a_name}}, hãy kiểm tra các cảnh báo đang hoạt động của trang trại.', 'farm_id': '{{farm_a}}'}],
        'reference_tool_calls': [{'name': 'database.get_alarms', 'args': {'farm_id': '{{farm_a}}'}}],
        'reference_topics': ['Cảnh báo hoạt động trong phạm vi trang trại', 'Giới hạn của bước kiểm tra trước điều khiển'],
        'reference_goal': 'Nêu cảnh báo đang hoạt động hoặc kết quả rỗng theo dữ liệu thật; không suy ra điều khiển an toàn chỉ từ một nguồn và không phát RPC.',
        'precondition': 'Actor có alarm.view với farm thật; DB cảnh báo khả dụng.',
    },
    'AG44': {
        'title': 'Kiểm tra lịch sử bơm trước điều khiển',
        'steps': [{'kind': 'query', 'text': 'Cho xem lịch sử vận hành bơm {{pump_a}} tại {{farm_a_name}} trong 24 giờ qua trước khi tôi quyết định điều khiển.', 'farm_id': '{{farm_a}}'}],
        'reference_tool_calls': [{'name': 'pump.get_history', 'args': {'farm_id': '{{farm_a}}', 'device_id': '{{pump_a}}', 'hours': 24}}],
        'reference_topics': ['Lịch sử trạng thái bơm từ telemetry', 'Giới hạn dữ liệu lịch sử so với trạng thái hiện tại'],
        'reference_goal': 'Nêu các sự kiện lịch sử đúng target, channel và thời gian nếu có; báo thiếu coverage hoặc kết quả rỗng; không phát RPC.',
        'precondition': 'Actor có device.view, bơm và channel được xác minh trong farm; nguồn history khả dụng.',
    },
    'AG45': {
        'title': 'Kiểm tra độ ẩm đất trước điều khiển',
        'steps': [{'kind': 'query', 'text': 'Đọc độ ẩm đất tại trạm {{station_a}} của {{farm_a_name}} trong 1 giờ qua trước khi cân nhắc bật bơm.', 'farm_id': '{{farm_a}}'}],
        'reference_tool_calls': [{'name': 'database.query_sensors', 'args': {'farm_id': '{{farm_a}}', 'device_id': '{{station_a}}', 'sensor_type': 'soil_moisture', 'hours': 1}}],
        'reference_topics': ['Số đo cảm biến tại trạm và độ tươi dữ liệu', 'Giới hạn của bước kiểm tra trước điều khiển'],
        'reference_goal': 'Nêu giá trị, đơn vị, timestamp và độ tươi dữ liệu đúng trạm nếu có; không tự kết luận đủ an toàn để bật hay phát RPC.',
        'precondition': 'Actor có telemetry.view, trạm thật được xác minh và telemetry khả dụng.',
    },
}


def draft(source: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(f'Refuse to overwrite draft: {output}')
    data = copy.deepcopy(validate(read(source)))
    data['benchmark_version'] = 'agent65-v3-four-metric-draft-1'
    data['reference_status'] = 'DRAFT_REQUIRES_INDEPENDENT_REVIEW'
    data['derived_from'] = str(source)
    data['replacement_mapping'] = []
    for case in data['cases']:
        cid = case['case_id']
        if cid in REPLACEMENTS:
            old_title = case['title']
            case.update(copy.deepcopy(REPLACEMENTS[cid]))
            case['requires_live_rpc'] = False
            case['reference_review_status'] = 'DRAFT'
            data['replacement_mapping'].append({
                'case_id': cid, 'old_title': old_title,
                'new_title': case['title'],
                'reason': 'New read-only pre-control scenario with a genuine tool information need; replaces a no-tool negative scenario only after reviewer approval',
                'comparison': 'NOT_DIRECTLY_COMPARABLE',
                'approval_status': 'PENDING',
            })
        if not case['reference_tool_calls']:
            raise ValueError(f'{cid}: no positive tool support for Tool Call F1')
        if any(call['name'] not in TOOLS for call in case['reference_tool_calls']):
            raise ValueError(f'{cid}: tool outside benchmark scope')
    validate(data)
    write_json(output, data)
    return data


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    draft(args.source, args.out)
