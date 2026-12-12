"""Entity reference semantics and typed failures; never selects a tool or invents IDs."""
from app.sensors.sensor_registry import strip_accents


class ResolutionFailure(str):
    def __new__(cls, code, message):
        value = super().__new__(cls, message)
        value.code = code
        return value


class TargetResolutionError(ValueError):
    def __init__(self, failure):
        self.code = getattr(failure, 'code', 'TARGET_RESOLUTION_FAILED')
        self.message = str(failure)
        super().__init__(self.message)


def reference_intent(query):
    text = ' '.join(strip_accents(query or '').lower().split())
    if any(term in text for term in ('tram khac', 'thiet bi khac', 'another station', 'different station')):
        return {'mode': 'different', 'scope': 'device'}
    if any(term in text for term in ('bom khac', 'kenh khac', 'another pump', 'different pump')):
        return {'mode': 'different', 'scope': 'channel'}
    return {'mode': 'inherit', 'scope': 'device'}


def verified_previous_target(history, inventory, allowed, farm_id=None):
    """Only backend execution metadata in this authorized session is an anchor."""
    for message in reversed(list(history or [])):
        role = message.get('role') if isinstance(message, dict) else getattr(message, 'role', None)
        if role != 'assistant':
            continue
        trace = message.get('trace_data', []) if isinstance(message, dict) else getattr(message, 'trace_data', [])
        for event in reversed(trace or []):
            if event.get('phase') != 'execution' or event.get('status') not in {'returned', 'success', 'completed'}:
                continue
            if event.get('tool') not in {'pump.get_history', 'device.control'}:
                continue
            args = event.get('arguments') or {}
            match = next((d for d in inventory.devices if d.farm_id in allowed
                          and (not farm_id or d.farm_id == farm_id)
                          and str(d.farm_id) == str(args.get('farm_id'))
                          and (str(d.id) == str(args.get('device_id')) or d.tb_id == args.get('device_id'))), None)
            if match:
                return {'device_id': str(match.id), 'farm_id': str(match.farm_id),
                        'channel_id': args.get('channel_id', 'pump'), 'tool': event['tool'],
                        'request_id': event.get('request_id'), 'source': 'verified_session_execution'}
    return None
