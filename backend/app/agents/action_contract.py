"""Conservative speech-act validation, never routing or execution authority.

Only literal current-turn clauses are parsed. No tool names, IDs, history,
retrieval scores, model purpose or confidence are inputs to this parser.
Unknown/compound requests retain the normal model-directed workflow.
"""
from dataclasses import dataclass
import re
import unicodedata


def words(text):
    text = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in text
                           if unicodedata.category(c) != 'Mn').split())


def is_weather_forecast_clause(q: str) -> bool:
    if 'du bao' in q and not any(p in q for p in ('san luong', 'nang suat', 'thu hoach', 'yield')):
        return True
    if ('thoi tiet' in q or 'ngoai troi' in q or 'co mua' in q or 'troi mua' in q or 'luong mua' in q) and any(
        p in q for p in (
            'ngay mai', 'sang mai', 'chieu mai', 'toi mai', 'vai ngay toi', 'may ngay toi',
            'ngay toi', 'tuan toi', 'gio toi', 'sap toi', 'tomorrow', 'next days', 'forecast',
        )
    ):
        return True
    if re.search(r'\bthoi tiet\s+\d+\s*(?:ngay|gio)\b', q):
        return True
    return False


def is_weather_current_clause(q: str) -> bool:
    is_fc = is_weather_forecast_clause(q)
    if 'thoi tiet' in q:
        if not is_fc or any(p in q for p in ('hien tai', 'bay gio', 'hom nay va')):
            return True
    if not is_fc and any(p in q for p in ('nhiet do ngoai troi', 'do am ngoai troi', 'current weather')):
        return True
    return False


@dataclass(frozen=True)
class ActionContract:
    acts: frozenset[str]
    has_open_part: bool = False

    def accepts(self, operation):
        # Generic prerequisites (telemetry, weather, knowledge) remain available.
        if operation == 'pump_control':
            return 'pump_control' in self.acts
        if operation == 'farm_location_update':
            return 'farm_location_update' in self.acts
        if 'farm_location_update' in self.acts:
            return operation in {'farm_location_update', 'farm_lookup', 'farm_profile'}
        if self.has_open_part and operation in {'document_lookup', 'document_read', 'document_toc', None}:
            return True
        if self.acts == {'farm_profile'}:
            return operation in {'farm_profile', 'farm_lookup'}
        if self.acts == {'sensor_read'}:
            return operation in {'sensor_read', 'farm_lookup', 'farm_profile'}
        if self.acts == {'alarm_read'}:
            return operation in {'alarm_read', 'farm_lookup', 'farm_profile'}
        if self.acts == {'device_inventory'}:
            return operation in {'device_inventory', 'farm_lookup', 'farm_profile'}
        if self.acts == {'irrigation_analysis'}:
            return operation in {'irrigation_analysis', 'farm_lookup', 'farm_profile'}
        if self.acts == {'history_read'}:
            return operation in {'history_read','farm_lookup','farm_profile','device_inventory',None}
        if self.acts and self.acts <= {'weather_current','weather_forecast'}:
            return operation in self.acts or operation in {'farm_lookup','farm_profile'}
        if not operation:
            return True
        if not self.acts:
            return operation not in {'history_read', 'irrigation_analysis'}
        if operation == 'record_confirm' and 'record_create' in self.acts:
            return False
        if operation in {'history_read', 'irrigation_analysis'}:
            return operation in self.acts
        return True

    def payload(self):
        return {'requested_acts': sorted(self.acts), 'source': 'current_turn_literal_clauses',
                'role': 'proposal_validation_only'}


def current_action_contract(parts):
    from app.agents.intent_router import is_agronomic_knowledge_query
    from app.sensors.sensor_registry import extract_requested_metrics

    parts_list = list(parts)
    acts = set()
    open_parts = 0
    for part in parts_list:
        part_before = len(acts)
        q = words(part)
        from app.agents.operational_requests import irrigation_request
        if irrigation_request(part):
            acts.add('irrigation_analysis')
            continue
        if is_weather_forecast_clause(q):
            acts.add('weather_forecast')
        if is_weather_current_clause(q):
            acts.add('weather_current')
        if 'bao cao' in q and any(v in q.split() for v in ('tao','xuat')):
            acts.add('report_create')
        is_device_list_cue = any(p in q for p in (
            'liet ke', 'danh sach', 'co nhung', 'bao nhieu thiet bi', 'bao nhieu cam bien',
            'thiet bi nao', 'cam bien nao', 'list devices', 'show devices',
        )) or ('offline' in q and any(v in q for v in ('thiet bi', 'cam bien', 'device', 'tram')))
        is_knowledge_cue = ('chia' in q.split() and any(w in q.split() for w in ('dam','kali','phan'))) or is_agronomic_knowledge_query(part) or any(p in q for p in (
            'thich hop', 'phu hop', 'ly tuong', 'toi uu', 'tieu chuan', 'khuyen nghi',
            'tu van', 'so sanh', 'cach trong', 'ky thuat', 'quy trinh', 'nguyen nhan',
            'tai sao', 'vi sao', 'giai thich', 'nen o muc', 'compare', 'ideal', 'suitable',
            'optimal', 'recommended',
        ))
        is_sensor_cue = (
            any(k in q for k in ('cam bien', 'quan trac', 'telemetry'))
            and any(v in q for v in (
                'du lieu', 'moi nhat', 'hien tai', 'thong so', 'chi so', 'so do', 'so lieu',
                'do duoc', 'do', 'readings', 'latest', 'current', 'gio qua', 'ngay qua',
            ))
        ) or (
            'thong so' in q
            and any(k in q for k in ('nong trai', 'trang trai', 'moi truong', 'quan trac'))
            and 'hien tai' in q
            and not any(p in q for p in ('dien tich', 'dia chi', 'toa do', 'gps', 'farm profile'))
        ) or (
            bool(extract_requested_metrics(part, allow_history_fallback=False))
            and any(v in q for v in (
                'hien tai', 'moi nhat', 'gan nhat', 'bay gio', 'hom nay', 'hom qua',
                'do tai', 'do duoc', 'gio qua', 'tieng qua', 'ngay qua', 'tram',
                'sensor', 'nong trai', 'trang trai', 'cho toi', 'bao nhieu',
                'the nao', 'ra sao', 'current', 'latest', 'now', 'today', 'readings',
            ))
            and not any(w in q.split() for w in ('tuoi', 'fao', 'bom', 'pump', 'pumps', 'irrigation'))
            and 'thoi tiet' not in q
            and 'du bao' not in q
        )
        if is_sensor_cue and not is_device_list_cue and not is_knowledge_cue:
            acts.add('sensor_read')
        if 'canh bao' in q and not any(v in q.split() for v in ('gui','send','email')):
            acts.add('alarm_read')
        if 'offline' in q and any(v in q for v in ('thiet bi','device')):
            acts.add('device_inventory')
        if any(p in q for p in (
                'cap nhat gps', 'cap nhat toa do', 'cap nhat vi tri',
                'doi gps', 'doi toa do', 'doi vi tri',
                'sua gps', 'sua toa do', 'chinh gps', 'chinh toa do',
                'thay doi gps', 'thay doi toa do', 'thay doi vi tri',
                'update gps', 'update farm location', 'change gps', 'change farm location')):
            acts.add('farm_location_update')
        if any(p in q for p in ('dien tich', 'dia chi', 'toa do gps', 'farm profile', 'farm area', 'coordinates')) and not any(p in q for p in (
                'cap nhat', 'update', 'doi toa do', 'doi gps', 'doi vi tri', 'sua gps', 'chinh gps', 'thay doi gps', 'thay doi toa do', 'change gps')):
            acts.add('farm_profile')
        # A request to record a new activity does not ask to read pump history.
        # This is a speech-act constraint, not a choice of form/tool/arguments.
        if any(q == p or q.startswith(p + ' ') for p in (
                'ghi nhat ky', 'tao nhat ky', 'ghi chep', 'tao draft',
                'create a record', 'create a draft', 'record an activity')):
            acts.add('record_create')
        # Read speech acts take precedence over verbs quoted inside their object:
        # "Xem lịch sử bật tắt" and "Bơm đang bật hay tắt?" cannot authorize writes.
        if any(n in q.split() for n in ('bom','pump','pumps')) and ('lich su' in q or 'history' in q.split() or 'xem lai' in q):
            acts.add('history_read')
            continue
        if not any(noun in q.split() for noun in ('bom', 'pump', 'pumps', 'tuoi', 'irrigation')):
            if len(acts) == part_before:
                open_parts += 1
            continue
        if any(p in q for p in ('dang bat', 'dang tat', 'trang thai', 'pump status', 'is the pump', 'is pump')):
            acts.add('state_read')
            continue
        if any(p in q for p in ('nhu cau tuoi', 'phan tich', 'co nen', 'co can', 'khi nao', 'bao gio', 'can tuoi', 'nen tuoi', 'should', 'when', 'irrigation need')):
            acts.add('irrigation_analysis')
            continue
        changed = True
        while changed:
            changed = False
            for prefix in ('vui long ', 'lam on ', 'hay ', 'please ', 'cho toi ', 'giup toi ', 'ban ', 'toi muon '):
                if q.startswith(prefix):
                    q = q[len(prefix):]
                    changed = True
        imperatives = ('bat bom', 'tat bom', 'mo bom', 'dong bom', 'bat may bom', 'tat may bom', 'mo may bom', 'dong may bom',
                       'bat nut bom', 'tat nut bom', 'mo nut bom', 'dong nut bom',
                       'bat cong tac bom', 'tat cong tac bom', 'mo cong tac bom', 'dong cong tac bom',
                       'turn on pump', 'turn off pump', 'turn on the pump', 'turn off the pump',
                       'start pump', 'stop pump', 'start the pump', 'stop the pump')
        if any(q == p or q.startswith(p + ' ') for p in imperatives):
            acts.add('pump_control')
        if len(acts) == part_before:
            open_parts += 1
    return ActionContract(frozenset(acts), has_open_part=(len(parts_list) > 1 and open_parts > 0))


class CapabilityMismatch(ValueError):
    code = 'CAPABILITY_MISMATCH'


class HistoryWindowUnsupported(ValueError):
    code = 'HISTORY_WINDOW_UNSUPPORTED'
