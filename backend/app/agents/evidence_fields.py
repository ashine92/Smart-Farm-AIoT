"""Field-level evidence checks. These never select or execute a tool."""
from app.agents.action_contract import words


def fields_for_part(part, operation):
    q = words(part)
    if operation == 'sensor_read':
        from app.sensors.sensor_registry import extract_requested_metrics
        return [(key,) for key in extract_requested_metrics(part, allow_history_fallback=False)]
    if operation == 'farm_profile':
        groups = []
        if any(p in q for p in ('thong tin trang trai','chi tiet trang trai','farm profile')):
            groups.extend([('id',),('name',)])
        if 'dien tich' in q or 'area' in q.split(): groups.append(('area_m2', 'area_ha'))
        if 'dia chi' in q or 'address' in q.split(): groups.append(('location', 'address'))
        if any(k in q for k in ('toa do', 'gps', 'coordinates', 'latitude', 'longitude')):
            groups.extend([('latitude',), ('longitude',)])
        return groups
    return []


def covers_fields(part, operation, data):
    groups = fields_for_part(part, operation)
    if not groups: return False
    rows = data if isinstance(data, list) else [data]
    if operation == 'sensor_read':
        from app.sensors.sensor_registry import project_sensor_results
        projection = project_sensor_results(rows,requested_metrics=[g[0] for g in groups])
        return not projection['missing_requested_metrics']
    return all(any(isinstance(row, dict) and any(row.get(key) is not None for key in group)
                   for row in rows) for group in groups)
