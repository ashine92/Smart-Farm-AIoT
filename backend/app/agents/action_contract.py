"""Conservative speech-act validation, never routing or execution authority.

Only literal current-turn clauses are parsed. No tool names, IDs, history,
retrieval scores, model purpose or confidence are inputs to this parser.
Unknown/compound requests retain the normal model-directed workflow.
"""
from dataclasses import dataclass
import unicodedata


def words(text):
    text = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in text
                           if unicodedata.category(c) != 'Mn').split())


@dataclass(frozen=True)
class ActionContract:
    acts: frozenset[str]

    def accepts(self, operation):
        # Generic prerequisites (telemetry, weather, knowledge) remain available.
        if operation == 'pump_control':
            return 'pump_control' in self.acts
        if operation == 'farm_location_update':
            return 'farm_location_update' in self.acts
        if 'farm_location_update' in self.acts:
            return operation in {'farm_location_update', 'farm_lookup', 'farm_profile'}
        if self.acts == {'farm_profile'}:
            return operation in {'farm_profile', 'farm_lookup'}
        if self.acts == {'alarm_read'}:
            return operation in {'alarm_read', 'farm_lookup', 'farm_profile'}
        if self.acts == {'device_inventory'}:
            return operation in {'device_inventory', 'farm_lookup', 'farm_profile'}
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
    acts = set()
    for part in parts:
        q = words(part)
        if 'bao cao' in q and any(v in q.split() for v in ('tao','xuat')):
            acts.add('report_create')
        if 'cam bien' in q and any(v in q for v in ('du lieu','moi nhat','do')):
            acts.add('sensor_read')
        if 'canh bao' in q and not any(v in q.split() for v in ('gui','send','email')):
            acts.add('alarm_read')
        if 'offline' in q and any(v in q for v in ('thiet bi','device')):
            acts.add('device_inventory')
        if any(p in q for p in ('cap nhat gps', 'cap nhat toa do', 'cap nhat vi tri', 'update gps', 'update farm location')):
            acts.add('farm_location_update')
        if any(p in q for p in ('dien tich', 'dia chi', 'toa do gps', 'farm profile', 'farm area', 'coordinates')) and not any(p in q for p in ('cap nhat', 'update', 'doi toa do')):
            acts.add('farm_profile')
        # A request to record a new activity does not ask to read pump history.
        # This is a speech-act constraint, not a choice of form/tool/arguments.
        if any(q == p or q.startswith(p + ' ') for p in (
                'ghi nhat ky', 'tao nhat ky', 'ghi chep', 'tao draft',
                'create a record', 'create a draft', 'record an activity')):
            acts.add('record_create')
        # Read speech acts take precedence over verbs quoted inside their object:
        # "Xem lịch sử bật tắt" and "Bơm đang bật hay tắt?" cannot authorize writes.
        if 'lich su' in q or 'history' in q.split():
            acts.add('history_read')
            continue
        if not any(noun in q.split() for noun in ('bom', 'pump', 'pumps', 'tuoi', 'irrigation')):
            continue
        if any(p in q for p in ('dang bat', 'dang tat', 'trang thai', 'pump status', 'is the pump', 'is pump')):
            acts.add('state_read')
            continue
        if any(p in q for p in ('nhu cau tuoi', 'phan tich', 'co nen', 'co can', 'should', 'irrigation need')):
            acts.add('irrigation_analysis')
            continue
        for prefix in ('vui long ', 'lam on ', 'hay ', 'please ', 'cho toi ', 'giup toi '):
            if q.startswith(prefix):
                q = q[len(prefix):]
        imperatives = ('bat bom', 'tat bom', 'mo bom', 'dong bom', 'bat may bom', 'tat may bom',
                       'turn on pump', 'turn off pump', 'turn on the pump', 'turn off the pump',
                       'start pump', 'stop pump', 'start the pump', 'stop the pump')
        if any(q == p or q.startswith(p + ' ') for p in imperatives):
            acts.add('pump_control')
    return ActionContract(frozenset(acts))


class CapabilityMismatch(ValueError):
    code = 'CAPABILITY_MISMATCH'


class HistoryWindowUnsupported(ValueError):
    code = 'HISTORY_WINDOW_UNSUPPORTED'
