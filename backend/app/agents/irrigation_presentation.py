"""Presentation projection only. Never computes irrigation or authorizes control."""
from copy import deepcopy


def irrigation_presentation(data, *, failed=False):
    if not isinstance(data, dict):
        return None
    rec = data.get('recommendation')
    if not isinstance(rec, dict) and not failed:
        return None
    rec = rec if isinstance(rec, dict) else {}
    fields = ('farm_id', 'farm_name', 'plot_id', 'target_date', 'timezone', 'model_version',
              'calibration_status', 'data_quality_score', 'weather_data_source', 'data_mode')
    view = {key: deepcopy(data[key]) for key in fields if key in data}
    view['schema_version'] = 1
    view['analysis_status'] = 'error' if failed or rec.get('decision_status') == 'MODEL_ERROR' else 'completed'
    view['recommendation'] = {key: deepcopy(rec[key]) for key in (
        'decision_status', 'rationale_vi', 'root_zone_depletion_mm', 'readily_available_water_mm',
        'water_stress_coefficient_ks', 'irrigation_quantity', 'forecast_rain_mm',
        'rain_postpone_applied', 'sensor_conflict_detected', 'sensor_notes',
        'calibration_status', 'data_quality_score') if key in rec}
    # The current decision service deliberately omits quantity for this status.
    # State this applicability explicitly; a legacy null alone never means zero.
    not_applicable = rec.get('decision_status') == 'NO_IRRIGATION_NEEDED' and rec.get('irrigation_quantity') is None
    qty = rec.get('irrigation_quantity')
    qty = qty if isinstance(qty, dict) else {}
    view['quantity_availability'] = {
        'volume': 'available' if qty.get('volume_m3') is not None else 'not_applicable' if not_applicable else 'unavailable',
        'duration': 'available' if qty.get('duration_minutes') is not None else 'not_applicable' if not_applicable else 'unavailable',
        'reason': 'Không đề xuất lượng và thời gian tưới cho kết luận chưa cần tưới.' if not_applicable else qty.get('duration_calculation_note'),
    }
    warnings = []
    for warning in [*(data.get('warnings') or []), *(rec.get('warnings') or [])]:
        if isinstance(warning, str) and warning.strip() and warning.strip() not in warnings:
            warnings.append(warning.strip())
    view['warnings'] = warnings  # keep every distinct warning, even if similar
    view['assumptions'] = deepcopy(data.get('assumptions') or [])
    history = data.get('irrigation_history')
    if isinstance(history, dict):
        view['irrigation_history'] = {key: deepcopy(history[key]) for key in
            ('schema_version', 'farm_id', 'zone_id', 'timezone', 'as_of', 'complete', 'mapping_verified', 'missing_data_policy', 'limitations') if key in history}
        days = []
        for day in (history.get('days') or [])[:30]:
            if not isinstance(day, dict): continue
            row = {key: deepcopy(day[key]) for key in ('date', 'status', 'volume_L', 'known_volume_L',
                'known_runtime_minutes', 'irrigation_gross_mm', 'irrigation_net_mm', 'known_irrigation_gross_mm',
                'known_irrigation_net_mm', 'coverage_fraction', 'fao56_input_gross_mm', 'fao56_input_net_mm', 'warnings') if key in day}
            intervals = day.get('intervals') or []
            allowed = ('start', 'end', 'status', 'source_type', 'device_id', 'channel_id', 'mapping_version',
                'mapping_source', 'area_m2', 'area_source', 'runtime_minutes', 'runtime_semantics', 'volume_L',
                'irrigation_gross_mm', 'irrigation_net_mm', 'calibration', 'efficiency', 'evidence', 'reason')
            row['intervals'] = [{key: deepcopy(interval[key]) for key in allowed if key in interval}
                                for interval in intervals[:128] if isinstance(interval, dict)]
            row['omitted_intervals'] = max(0, len(intervals) - 128)
            days.append(row)
        view['irrigation_history']['days'] = days
    rows = data.get('input_provenance') or []
    if isinstance(rows, dict):
        # The irrigation handler currently emits parameter -> source mapping.
        # Preserve it as structured provenance instead of slicing a dict.
        rows = [{'parameter': key, 'source': value} for key, value in rows.items()]
    elif not isinstance(rows, list):
        rows = []
    allowed = ('parameter', 'value', 'unit', 'source', 'source_type', 'timestamp', 'quality',
               'device_id', 'normalization', 'fallback_reason', 'freshness', 'age_seconds')
    view['input_provenance'] = [{k: deepcopy(row[k]) for k in allowed if k in row}
                                for row in rows[:128] if isinstance(row, dict)]
    view['omitted_provenance_rows'] = max(0, len(rows) - 128)
    # Selected values retain units and provenance, rather than arbitrary JSON previews.
    balance = data.get('latest_daily_water_balance')
    if isinstance(balance, dict):
        view['water_balance'] = {key: deepcopy(balance[key]) for key in (
            'date', 'et0_mm_day', 'etc_mm_day', 'rain_mm', 'effective_rain_mm',
            'irrigation_mm', 'irrigation_net_mm', 'dr_mm', 'raw_mm', 'ks') if key in balance}
    if failed:
        view['error_message'] = data.get('message') or 'Công cụ chưa trả được kết quả phân tích tưới.'
    return view
