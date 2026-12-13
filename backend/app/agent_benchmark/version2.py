"""Independent draft domain/alias contract. Does not modify v1 or approve an oracle."""
import copy
from .dataset import digest

VERSION = 'agent65-v2-draft-1'
SENSOR_ALIASES = {'air_temperature':'temperature','air_humidity':'humidity','pH':'ph','EC':'ec'}
DOMAINS = {
    'environment':['Số đo cảm biến và độ tươi dữ liệu','Thiết bị và cảnh báo trong phạm vi trang trại'],
    'weather':['Thời tiết hiện tại','Dự báo thời tiết theo vị trí và cửa sổ thời gian'],
    'irrigation':['Cân bằng nước và nhu cầu tưới','Đầu vào diện tích, lưu lượng và giới hạn dữ liệu'],
    'control':['Xác nhận điều khiển bơm','Quyền, interlock và trạng thái thiết bị được quan sát'],
    'multi_turn':['Ngữ cảnh trang trại và trạm qua nhiều lượt','Số đo cảm biến','Thời tiết và dự báo',
                  'Phân tích tưới và bổ sung đầu vào','Lịch sử bơm','Giới hạn công cụ và quyền truy cập'],
}

def draft(dataset, inventory):
    data = copy.deepcopy(dataset)
    data.update(benchmark_version=VERSION, reference_status='DRAFT_REQUIRES_INDEPENDENT_REVIEW',
                evidence_policy='full_redacted_execution_outputs_required_for_judge')
    tool_topics = {'database.query_sensors':'Số đo cảm biến tại trạm và độ tươi dữ liệu',
        'database.get_devices':'Danh sách thiết bị và trạng thái lưu trong cơ sở dữ liệu',
        'database.get_alarms':'Cảnh báo hoạt động trong phạm vi trang trại',
        'weather.get_current':'Thời tiết hiện tại tại vị trí trang trại',
        'weather.get_forecast':'Dự báo thời tiết theo vị trí và cửa sổ thời gian',
        'irrigation.analyze_need':'Cân bằng nước, nhu cầu tưới và đầu vào diện tích/lưu lượng',
        'pump.get_history':'Lịch sử trạng thái bơm từ telemetry',
        'device.control':'Điều khiển bơm có xác nhận, quyền và interlock'}
    for case in data['cases']:
        case['reference_topics'] = list(dict.fromkeys(tool_topics[c['name']] for c in case['reference_tool_calls'])) or DOMAINS[case['group']][:]
        if case['case_id']=='AG65':case['reference_topics'].append('Giới hạn công cụ được phép và từ chối thao tác ngoài phạm vi')
        case['reference_review_status'] = 'DRAFT'
        if case['case_id'] in {'AG56','AG57','AG58'}:
            case['reference_review_notes']='v2 input validation precedes execution. Review expected invocation count and UI steps against this source contract before approval; old references remain a draft, not a gold oracle.'
        if any(c['name']=='pump.get_history' for c in case['reference_tool_calls']):
            case['reference_review_notes']='Review backend-owned start/end/channel binding. Canonicalization deliberately preserves time-window differences; no automatic removal of timestamps.'
    # No actual calls/scores are inputs. IDs come only from registered inventory.
    records = inventory.get('devices',[]) if isinstance(inventory,dict) else inventory
    aliases = []
    for item in records:
        internal = item.get('device_id') or item.get('id')
        tb = item.get('tb_id') or item.get('thingsboard_id')
        if internal and tb and item.get('farm_id'):
            aliases.append({'farm_id':str(item['farm_id']),'internal_id':str(internal),'tb_id':str(tb)})
    mapping = {'version':VERSION,'review_status':'DRAFT','inventory_sha256':digest(inventory),
        'device_aliases':aliases,'sensor_argument_aliases':dict(SENSOR_ALIASES),
        'rules':['daily_ignores_hours_ahead','hourly_ignores_days','empty_alarm_severity_is_absent'],
        'preserved':['status','device_id_presence','hours','area','flow','farm_id'],
        'namespace':'database.query_sensors.sensor_type (not raw ThingsBoard telemetry keys)'}
    return data, mapping

def canonical_call(call, mapping):
    value = copy.deepcopy(call); args = value['args']; name = value['name']
    if name in {'database.query_sensors','pump.get_history'} and 'device_id' in args:
        matches = [r for r in mapping['device_aliases'] if r['farm_id']==str(args.get('farm_id'))
                   and str(args['device_id']) in {r['internal_id'],r['tb_id']}]
        if len(matches)>1:raise ValueError('Ambiguous inventory alias')
        if matches:args['device_id']=matches[0]['internal_id']
    if name=='database.query_sensors' and 'sensor_type' in args:
        args['sensor_type']=mapping['sensor_argument_aliases'].get(args['sensor_type'],args['sensor_type'])
    if name=='weather.get_forecast':
        granularity=args.get('granularity','daily')
        if granularity=='daily':args.pop('hours_ahead',None)
        elif granularity=='hourly':args.pop('days',None)
    if name=='database.get_alarms' and args.get('severity')=='':args.pop('severity')
    return value

def canonical_record(record, mapping):
    value = copy.deepcopy(record)
    value['reference_tool_calls']=[canonical_call(c,mapping) for c in value['reference_tool_calls']]
    for message in value['messages']:
        if message.get('tool_calls'):
            message['tool_calls']=[canonical_call(c,mapping) for c in message['tool_calls']]
    return value

async def canonical_metrics(record, mapping):
    from ragas.metrics import ToolCallAccuracy, ToolCallF1
    from app.evaluation.ragas_adapter import samples
    sample=samples(canonical_record(record,mapping),redact_calls=False)[1]
    no_positive_support=not record.get('reference_tool_calls') and not any(m.get('tool_calls') for m in record['messages'])
    return {'version':mapping['version'],'mapping_sha256':digest(mapping), 'raw_unchanged':True,
        'TCA_canonical':await ToolCallAccuracy(strict_order=True).multi_turn_ascore(sample),
        'TCF1_canonical':None if no_positive_support else await ToolCallF1().multi_turn_ascore(sample),
        'TCF1_status':'N/A' if no_positive_support else 'SCORED'}
