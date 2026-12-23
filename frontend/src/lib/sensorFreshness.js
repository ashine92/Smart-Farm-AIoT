export const SENSOR_FRESH_WINDOW_MINUTES = 10;

// Live ThingsBoard rows carry recorded_at as Vietnam local time "dd-mm-YYYY HH:MM:SS"; other paths use ISO.
export function parseSensorTime(value) {
  if (value === null || value === undefined || value === '') return null;
  const text = String(value).trim();
  const local = text.match(/^(\d{2})[-/](\d{2})[-/](\d{4})[ T](\d{2}):(\d{2})(?::(\d{2}))?$/);
  if (local) {
    const [, dd, mm, yyyy, hh, mi, ss = '00'] = local;
    const ms = Date.parse(`${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}+07:00`);
    return Number.isNaN(ms) ? null : ms;
  }
  const ms = Date.parse(text);
  return Number.isNaN(ms) ? null : ms;
}

// Temporal status for a saved trace that has rows but no backend projection: decided from the rows'
// own measurement and query times, never assumed stale.
export function inferSensorTemporalStatus(rawRows) {
  const rows = (rawRows || []).filter((r) => r && typeof r === 'object');
  if (rows.length === 0) return { status: 'NO_DATA', queryTimestamp: null };
  const queryTimestamp = rows.map((r) => r.provenance?.query_timestamp).find(Boolean) || null;
  if (rows.every((r) => r.in_requested_window === false)) {
    return { status: 'NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK', queryTimestamp };
  }
  const queryMs = parseSensorTime(queryTimestamp);
  const latestMs = Math.max(...rows.map((r) => parseSensorTime(r.recorded_at)).filter((x) => x !== null));
  const fresh = queryMs !== null && Number.isFinite(latestMs)
    && queryMs - latestMs <= SENSOR_FRESH_WINDOW_MINUTES * 60 * 1000;
  return { status: fresh ? 'CURRENT_FRESH' : 'IN_WINDOW_HISTORICAL', queryTimestamp };
}
