"""
Script to safely update telemetry_service.py with pump runtime analytics and fallback device.
"""

def update():
    file_path = "backend/app/services/telemetry_service.py"
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    pump_func = '''
def compute_pump_runtime_analytics(
    items: list[dict],
    start: datetime,
    end: datetime,
    latest_pump_value: float | None = None,
) -> dict:
    """
    Computes Pump Runtime Ratio (%) and step timeline mathematically based on timestamp intervals.
    Formula:
        Runtime Ratio = (ON Duration / Valid Observation Duration) * 100%
    Never uses sample counting.
    """
    start_ts = int(start.timestamp() * 1000)
    end_ts = int(end.timestamp() * 1000)
    total_window_ms = max(0, end_ts - start_ts)
    total_window_sec = total_window_ms / 1000.0

    pump_pts = []
    for it in items:
        ts = it.get("timestamp")
        val = it.get("pump")
        if ts is not None and val is not None:
            state = 1 if float(val) > 0.5 else 0
            pump_pts.append((int(ts), state))

    pump_pts.sort(key=lambda x: x[0])

    if not pump_pts:
        cur_status = "UNKNOWN"
        if latest_pump_value is not None:
            cur_status = "ON" if float(latest_pump_value) > 0.5 else "OFF"
        return {
            "current_status": cur_status,
            "on_duration_seconds": 0.0,
            "observation_duration_seconds": total_window_sec,
            "runtime_ratio_pct": 0.0,
            "timeline": [],
        }

    last_sample_ts, last_state = pump_pts[-1]
    now_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
    is_stale = (now_ts - last_sample_ts) > 900_000

    current_status = "STALE" if is_stale else ("ON" if last_state == 1 else "OFF")

    clamped_pts = []
    for ts, state in pump_pts:
        t_clamped = max(start_ts, min(end_ts, ts))
        clamped_pts.append((t_clamped, state))

    if clamped_pts[0][0] > start_ts:
        clamped_pts.insert(0, (start_ts, clamped_pts[0][1]))

    on_ms = 0
    timeline = []
    for i in range(len(clamped_pts)):
        t_curr, state_curr = clamped_pts[i]
        timeline.append({
            "timestamp": t_curr,
            "state": state_curr,
            "status": "ON" if state_curr == 1 else "OFF",
        })
        if i < len(clamped_pts) - 1:
            t_next, _ = clamped_pts[i + 1]
            interval = t_next - t_curr
            if interval > 0 and state_curr == 1:
                on_ms += interval
        else:
            interval = end_ts - t_curr
            if interval > 0 and state_curr == 1:
                on_ms += interval

    on_duration_sec = round(on_ms / 1000.0, 1)
    runtime_ratio_pct = round((on_duration_sec / total_window_sec * 100), 2) if total_window_sec > 0 else 0.0
    runtime_ratio_pct = min(100.0, max(0.0, runtime_ratio_pct))

    return {
        "current_status": current_status,
        "on_duration_seconds": on_duration_sec,
        "observation_duration_seconds": total_window_sec,
        "runtime_ratio_pct": runtime_ratio_pct,
        "timeline": timeline,
    }
'''

    if "def compute_pump_runtime_analytics" not in content:
        content = content.replace("async def get_hardware_history(", pump_func + "\n\nasync def get_hardware_history(")

    fallback_code = '''    # Fallback to configured ThingsBoard device if farm has no explicit device mapping in SQL
    if not active_tb_devices and settings.thingsboard_device_id:
        synthetic_dev = Device(
            name=f"Trạm vi khí hậu chính ({str(settings.thingsboard_device_id)[:8]})",
            device_type="sensor_node",
            is_active=True,
        )
        active_tb_devices.append((synthetic_dev, str(settings.thingsboard_device_id)))
'''

    target_dev = "active_tb_devices.append((synthetic_dev, str(tb_device_id)))"
    if "Fallback to configured ThingsBoard device" not in content:
        content = content.replace(target_dev, target_dev + "\n\n" + fallback_code)

    old_return = """    return {
        "source": "thingsboard",
        "farm_id": str(farm_id) if farm_id else None,
        "items": items,
        "latest": latest_merged,
        "devices": [{"id": str(getattr(d, "id", "")), "name": getattr(d, "name", "Station"), "tb_id": tb_id} for d, tb_id in active_tb_devices],
        "is_device_active": len(active_tb_devices) > 0,
    }"""

    new_return = """    pump_analytics = compute_pump_runtime_analytics(
        items, start, end, latest_pump_value=latest_merged.get("pump")
    )
    return {
        "source": "thingsboard",
        "farm_id": str(farm_id) if farm_id else None,
        "items": items,
        "latest": latest_merged,
        "pump_analytics": pump_analytics,
        "devices": [{"id": str(getattr(d, "id", "")), "name": getattr(d, "name", "Station"), "tb_id": tb_id} for d, tb_id in active_tb_devices],
        "is_device_active": len(active_tb_devices) > 0,
    }"""

    content = content.replace(old_return, new_return)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    print("Updated telemetry_service.py successfully!")

if __name__ == "__main__":
    update()

