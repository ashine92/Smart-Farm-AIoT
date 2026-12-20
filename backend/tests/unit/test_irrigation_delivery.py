"""Behavioral ledger and real pyfao56 tests; no hardware or LLM calls."""
import pytest
pytest.skip('D1 (2026-12-19): giữ nhánh hiện tại. Delivery history của master phụ thuộc zone_id/plot_id (đã bỏ, chỉ dùng farm_id) và đổi logic quyết định tưới; module chưa được port.', allow_module_level=True)
from copy import deepcopy
from datetime import date, datetime, timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from app.services.irrigation.delivery_config import (ZoneMapping, mappings, validate_update, flow_l_min, area_m2)
from app.services.irrigation.delivery_history import daily_ledger, select_mapping, milliseconds
from app.services.irrigation import (DailyWeatherRecord, WeatherInputDataset, FAO56IrrigationService, IrrigationDecisionService)
from app.services.irrigation.fao56_service import InsufficientWeatherDataError

DAY = date(2026, 12, 1)
START = datetime.fromisoformat('2026-12-01T00:00:00+07:00')
FARM, DEVICE = uuid4(), uuid4()


def config(**updates):
    row = dict(zone_id='zone-a', version='v1', valid_from='2026-01-01T00:00:00+07:00',
        timezone='Asia/Ho_Chi_Minh', channel_id='pump', state_keys=['relay'], area=dict(value=10, unit='m2', source_reference='survey-A'),
        source_reference='mapping-A', operating_configuration='valve-A-pressure-1', delivery_mode='dedicated',
        max_gap_seconds=120, interpolation='bounded_hold', efficiency=dict(value=.8, source_reference='efficiency-record-A'),
        calibrations=[dict(id='cal-A', version='v1', status='CALIBRATED', value=3, unit='L/min', method='collection tank and stopwatch',
            measured_at='2025-12-31T00:00:00+07:00', valid_from='2026-01-01T00:00:00+07:00',
            operating_configuration='valve-A-pressure-1', source_reference='calibration-record-A')])
    row.update(updates)
    return row


def series(values, key='relay'):
    return {key: [{'ts': milliseconds(START + timedelta(minutes=minute)), 'value': value} for minute, value in values]}


def run(values=None, row=None, *, minutes=10, dates=None, extra=None, rows=None):
    rows = rows or [row or config()]
    device = NS(id=DEVICE, farm_id=FARM, name='Does not determine zone', metadata_={'irrigation_zones': rows})
    zone, selected, _ = select_mapping([device], 'zone-a')
    data = series(values if values is not None else [(i, int(i < 10)) for i in range(11)])
    data.update(extra or {})
    return daily_ledger(farm_id=FARM, zone_id=zone, selected=selected,
        histories={(str(DEVICE), 'pump'): {'_samples': data, 'telemetry_keys': ['relay']}},
        dates=dates or [DAY], as_of=START + timedelta(minutes=minutes))


def meter(**updates):
    return dict(kind='counter', key='liters', unit='L', max_flow_l_min=10, source_reference='meter-commissioning-A', **updates)


def test_three_liters_ten_minutes_area_ten_and_efficiency():
    result = run(); day = result['days'][0]
    assert result['complete'] and day['status'] == 'KNOWN'
    assert day['known_runtime_minutes'] == 10
    assert day['volume_L'] == 30
    assert day['irrigation_gross_mm'] == pytest.approx(3)
    assert day['irrigation_net_mm'] == pytest.approx(2.4)
    assert day['fao56_input_gross_mm'] == pytest.approx(3)
    assert day['fao56_efficiency'] == pytest.approx(.8)
    assert {i['source_type'] for i in day['intervals']} == {'ESTIMATED_FROM_CALIBRATED_FLOW'}
    assert len(day['intervals']) == 1  # no extra sessions for repeated ON


@pytest.mark.parametrize('unit,value,expected', [('L/min', 3, 3), ('m3/h', .18, 3)])
def test_flow_units(unit, value, expected):
    assert flow_l_min(value, unit) == pytest.approx(expected)


def test_area_units_and_same_volume_different_area():
    assert area_m2(.001, 'ha') == pytest.approx(10)
    row = config(area=dict(value=20, unit='m2', source_reference='survey-B'))
    assert run(row=row)['days'][0]['irrigation_gross_mm'] == pytest.approx(1.5)
    row['area'].update(value=.001, unit='ha')
    assert run(row=row)['days'][0]['irrigation_gross_mm'] == pytest.approx(3)


@pytest.mark.parametrize('value', [-1, float('nan'), float('inf'), 0, True])
def test_invalid_flow_and_area(value):
    with pytest.raises(ValueError): flow_l_min(value, 'L/min')
    with pytest.raises(ValueError): area_m2(value, 'm2')


@pytest.mark.parametrize('value', [-.1, 0, 1.01, float('nan'), True])
def test_invalid_efficiency(value):
    with pytest.raises(ValueError): ZoneMapping.model_validate(config(efficiency=dict(value=value, source_reference='record')))


def test_nominal_maximum_never_substitutes_for_calibration():
    row = config(calibrations=[])
    result = run(row=row)
    assert result['days'][0]['status'] == 'UNKNOWN'
    assert result['days'][0]['volume_L'] is None
    assert result['missing_data_policy'] == 'KNOWN_PORTION_ONLY_SCENARIO'
    row['calibrations'] = config()['calibrations']; row['calibrations'][0]['method'] = 'datasheet'
    with pytest.raises(ValueError): ZoneMapping.model_validate(row)


def test_duplicate_out_of_order_and_pre_window_on():
    clean = [(i, int(i < 10)) for i in range(-1, 11)]
    result = run(values=list(reversed(clean + clean)))
    assert result['days'][0]['volume_L'] == 30
    assert result['days'][0]['known_runtime_minutes'] == 10


def test_cross_midnight_is_split_in_farm_timezone():
    data = [(i, int(i >= 1435 and i < 1445)) for i in range(1446)]
    result = run(values=data, minutes=1445, dates=[DAY, DAY + timedelta(days=1)])
    assert result['complete']
    assert [d['volume_L'] for d in result['days']] == [15, 15]
    assert [d['irrigation_gross_mm'] for d in result['days']] == pytest.approx([1.5, 1.5])


@pytest.mark.parametrize('values', [[(0, 1), (10, 0)], [(0, 1)], [(5, 0), (10, 0)]])
def test_missing_edges_sparse_samples_are_not_continuous(values):
    result = run(values=values)
    assert not result['complete']
    assert result['days'][0]['status'] in {'PARTIAL', 'UNKNOWN'}
    assert result['days'][0]['volume_L'] is None
    assert result['days'][0]['unknown_intervals']


def test_missing_off_retains_only_supported_part_and_no_future_sample():
    result = run(values=[(i, 1) for i in range(10)] + [(20, 0)])
    day = result['days'][0]
    assert day['status'] == 'PARTIAL' and day['known_volume_L'] == 27
    assert day['volume_L'] is None and day['coverage_fraction'] == pytest.approx(.9)
    assert day['fao56_input_gross_mm'] == pytest.approx(2.7)


def test_alias_conflict_is_an_unknown_barrier():
    values = [(i, 1) for i in range(11)] + [(5, 0)]
    assert run(values=values)['days'][0]['status'] == 'PARTIAL'


def test_public_state_history_ignores_invalid_timestamps_without_inventing_transitions():
    from app.services.pump_history import state_history
    result = state_history({'relay': [{'ts': ts, 'value': 1} for ts in [float('nan'), float('inf'), -1, True]]},
        ['relay'], 0, 60000, max_gap_ms=120000)
    assert result['sample_count'] == 0 and result['history'] == []
    assert 'INVALID_SAMPLES_IGNORED' in result['warnings']


def test_transition_only_log_does_not_prove_coverage():
    result = run(row=config(state_semantics='transition_events'))
    assert result['days'][0]['status'] == 'UNKNOWN'
    assert 'EVENT_LOG_COMPLETENESS_UNVERIFIED' in result['days'][0]['warnings']


def test_explicit_interpolation_policy_is_required():
    assert not run(row=config(interpolation='none'))['complete']


def test_meter_primary_does_not_add_relay_estimate():
    row = config(meter=meter())
    row['calibrations'][0]['value'] = 6
    result = run(row=row, extra=series([(i, i * 3) for i in range(11)], 'liters'))
    day = result['days'][0]
    assert day['volume_L'] == 30  # not 30 + 60
    assert all(i['source_type'] == 'MEASURED_COUNTER_DELTA' for i in day['intervals'])
    assert 'METER_CALIBRATED_FLOW_DISAGREEMENT' in day['warnings']


def test_verified_meter_zero_is_distinct_from_unknown_and_relay_zero():
    result = run(values=[(i, 0) for i in range(11)], row=config(meter=meter()), extra=series([(i, 0) for i in range(11)], 'liters'))
    assert result['days'][0]['status'] == 'VERIFIED_ZERO'
    assert result['days'][0]['volume_L'] == 0
    assert run(values=[])['days'][0]['status'] == 'UNKNOWN'
    assert run(values=[(i, 0) for i in range(11)])['days'][0]['status'] == 'KNOWN'


def test_counter_reset_invalid_values_and_rollover():
    row = config(meter=meter(), calibrations=[])
    result = run(row=row, minutes=1, values=[(0, 1), (1, 0)], extra=series([(0, 100), (1, 1)], 'liters'))
    assert result['days'][0]['volume_L'] is None
    row['meter']['rollover_modulus'] = 1000
    result = run(row=row, minutes=1, values=[(0, 1), (1, 0)], extra=series([(0, 998), (1, 1)], 'liters'))
    assert result['days'][0]['volume_L'] == 3
    assert result['days'][0]['intervals'][0]['source_type'] == 'ESTIMATED_COUNTER_ROLLOVER'
    for bad in ['NaN', -3, 1e12]:
        result = run(row=row, minutes=1, values=[(0, 1), (1, 0)], extra=series([(0, 0), (1, bad)], 'liters'))
        assert result['days'][0]['volume_L'] is None


def test_rate_integration_requires_valid_bounding_samples():
    row = config(meter=dict(kind='rate', key='flow', unit='L/min', max_flow_l_min=5, source_reference='flow-meter-A'), calibrations=[])
    result = run(row=row, extra=series([(i, 3) for i in range(11)], 'flow'))
    assert result['days'][0]['volume_L'] == 30
    result = run(row=row, extra=series([(0, 3), (10, 3)], 'flow'))
    assert result['days'][0]['volume_L'] is None


def test_meter_units_m3_and_m3_per_hour():
    row = config(meter=dict(kind='counter', key='liters', unit='m3', max_flow_l_min=10, source_reference='meter'))
    result = run(row=row, extra=series([(i, .003 * i) for i in range(11)], 'liters'))
    assert result['days'][0]['volume_L'] == pytest.approx(30)
    row['meter'] = dict(kind='rate', key='flow', unit='m3/h', max_flow_l_min=10, source_reference='meter')
    result = run(row=row, extra=series([(i, .18) for i in range(11)], 'flow'))
    assert result['days'][0]['volume_L'] == pytest.approx(30)


def test_calibration_version_changes_at_its_historical_effective_time():
    row = config()
    first = row['calibrations'][0]; first['valid_to'] = (START + timedelta(minutes=5)).isoformat()
    second = {**first, 'version': 'v2', 'value': 6, 'valid_from': first['valid_to'], 'valid_to': None}
    row['calibrations'].append(second)
    day = run(row=row)['days'][0]
    assert day['volume_L'] == 45 and day['irrigation_gross_mm'] == pytest.approx(4.5)


def test_counter_outside_configured_modulus_is_not_a_wrap():
    row = config(calibrations=[], meter=meter(rollover_modulus=1000))
    result = run(row=row, minutes=1, values=[(0, 1), (1, 0)], extra=series([(0, 1001), (1, 2)], 'liters'))
    assert result['days'][0]['volume_L'] is None


def test_valves_require_exclusive_observed_delivery():
    first = config(delivery_mode='valve', valve_key='valve_a')
    second = config(zone_id='zone-b', delivery_mode='valve', valve_key='valve_b')
    extra = {**series([(i, 1) for i in range(11)], 'valve_a'), **series([(i, 0) for i in range(11)], 'valve_b')}
    assert run(rows=[first, second], extra=extra)['complete']
    extra['valve_b'] = series([(i, 1) for i in range(11)], 'valve_b')['valve_b']
    assert run(rows=[first, second], extra=extra)['days'][0]['volume_L'] is None
    with pytest.raises(ValueError): mappings({'irrigation_zones': [config(), config(zone_id='zone-b')]})


def test_exact_zone_selection_and_ambiguous_feeds():
    device = NS(id=DEVICE, metadata_={'irrigation_zones': [config()]})
    with pytest.raises(ValueError, match='ZONE_NOT_FOUND'): select_mapping([device], 'wrong-zone')
    second = NS(id=uuid4(), metadata_=device.metadata_)
    with pytest.raises(ValueError, match='FEED_AMBIGUOUS'): select_mapping([device, second], 'zone-a')


def test_historical_area_calibration_versions_and_immutability():
    first = config(valid_to=(START + timedelta(minutes=5)).isoformat())
    second = config(version='v2', valid_from=first['valid_to'], area=dict(value=20, unit='m2', source_reference='survey-v2'))
    result = run(rows=[first, second])
    assert result['days'][0]['irrigation_gross_mm'] == pytest.approx(2.25)
    old = {'irrigation_zones': [config()]}
    altered = deepcopy(old); altered['irrigation_zones'][0]['area']['value'] = 20
    with pytest.raises(ValueError, match='immutable'): validate_update(old, altered)
    validate_update(old, {'irrigation_zones': [first, second]})
    result = run(row=config(valid_from=(START + timedelta(minutes=5)).isoformat()))
    assert result['days'][0]['status'] == 'PARTIAL'


def test_historical_state_keys_are_versioned_not_taken_from_current_channel_alias():
    row = config(state_keys=['old_relay'])
    result = run(row=row, values=[], extra=series([(i, int(i < 10)) for i in range(11)], 'old_relay'))
    assert result['days'][0]['volume_L'] == 30


def test_efficiency_missing_preserves_physical_volume_but_blocks_model_readiness():
    result = run(row=config(efficiency=None))
    assert result['days'][0]['volume_L'] == 30
    assert result['days'][0]['irrigation_net_mm'] is None
    assert result['complete'] is False


def weather(gross=0, efficiency=1, history=None):
    return WeatherInputDataset(latitude=10.8, records=[DailyWeatherRecord(date=DAY + timedelta(days=i),
        tmax_c=32, tmin_c=24, rhmean_pct=65, solar_radiation_mj_m2=20, rain_mm=0,
        irrigation_mm=gross if i == 2 else 0, irrigation_efficiency=efficiency) for i in range(3)], irrigation_history=history)


def test_real_model_consumes_gross_and_applies_efficiency_once():
    service = FAO56IrrigationService()
    dry = service.calculate(weather())
    wet = service.calculate(weather(3, .8))
    net_equivalent = service.calculate(weather(2.4, 1))
    assert wet.latest_result.irrigation_mm.value == pytest.approx(3)
    assert wet.latest_result.irrigation_net_mm.value == pytest.approx(2.4)
    assert wet.latest_result.dr_mm.value < dry.latest_result.dr_mm.value
    assert wet.latest_result.dr_mm.value == pytest.approx(net_equivalent.latest_result.dr_mm.value)


def test_unknown_is_rejected_by_model_unless_explicit_ledger_scenario():
    data = weather(); data.records[-1].irrigation_mm = None
    with pytest.raises(InsufficientWeatherDataError): FAO56IrrigationService().calculate(data)
    output = FAO56IrrigationService().calculate(weather(history={'complete': False}))
    rec = IrrigationDecisionService().evaluate(output)
    assert rec.decision_status.value == 'INSUFFICIENT_DATA' and rec.irrigation_quantity is None
    assert 'KNOWN_PORTION_ONLY_SCENARIO' in ' '.join(output.assumptions)
