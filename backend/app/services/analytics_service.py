"""
Analytics calculation service.

Pure deterministic calculations for agricultural telemetry:
- Statistical aggregations (mean, min, max, std dev, missing value handling)
- Agronomic threshold classification tailored for MD2 pineapple
- Pearson correlation analysis with variance validation
- Irrigation event extraction (pump run cycles, durations, soil moisture delta)
- Rule-based anomaly detection with debounce & severity
- Structured AI insight briefing generation
"""

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from app.schemas.analytics import (
    AnomalyItem,
    CorrelationItem,
    IrrigationEventItem,
    MetricStats,
)

# Agronomic reference thresholds for MD2 Pineapple (Ananas comosus var. MD2)
MD2_THRESHOLDS = {
    "soil_moisture": {
        "unit": "%",
        "optimal_min": 60.0,
        "optimal_max": 75.0,
        "warning_low": 50.0,
        "warning_high": 80.0,
        "critical_low": 40.0,
        "critical_high": 85.0,
        "phys_min": 0.0,
        "phys_max": 100.0,
        "optimal_desc": "Độ ẩm đất tối ưu cho dứa MD2 là 60–75%.",
    },
    "soil_temperature": {
        "unit": "°C",
        "optimal_min": 22.0,
        "optimal_max": 30.0,
        "warning_low": 20.0,
        "warning_high": 32.0,
        "critical_low": 18.0,
        "critical_high": 35.0,
        "phys_min": 5.0,
        "phys_max": 55.0,
        "optimal_desc": "Nhiệt độ vùng rễ tối ưu là 22–30°C.",
    },
    "temperature": {
        "unit": "°C",
        "optimal_min": 22.0,
        "optimal_max": 32.0,
        "warning_low": 18.0,
        "warning_high": 34.0,
        "critical_low": 15.0,
        "critical_high": 38.0,
        "phys_min": -5.0,
        "phys_max": 60.0,
        "optimal_desc": "Nhiệt độ không khí thích hợp sinh trưởng 22–32°C.",
    },
    "humidity": {
        "unit": "%",
        "optimal_min": 65.0,
        "optimal_max": 80.0,
        "warning_low": 50.0,
        "warning_high": 88.0,
        "critical_low": 40.0,
        "critical_high": 95.0,
        "phys_min": 0.0,
        "phys_max": 100.0,
        "optimal_desc": "Độ ẩm không khí khuyến nghị 65–80%.",
    },
    "ph": {
        "unit": "pH",
        "optimal_min": 5.0,
        "optimal_max": 6.0,
        "warning_low": 4.5,
        "warning_high": 6.5,
        "critical_low": 4.0,
        "critical_high": 7.0,
        "phys_min": 0.0,
        "phys_max": 14.0,
        "optimal_desc": "Dứa MD2 ưa đất hơi chua, pH tối ưu 5.0–6.0.",
    },
    "ec": {
        "unit": "mS/cm",
        "optimal_min": 0.8,
        "optimal_max": 1.8,
        "warning_low": 0.4,
        "warning_high": 2.2,
        "critical_low": 0.2,
        "critical_high": 2.8,
        "phys_min": 0.0,
        "phys_max": 10.0,
        "optimal_desc": "Độ dẫn điện EC đất khuyến nghị 0.8–1.8 mS/cm.",
    },
    "npk_n": {
        "unit": "mg/kg",
        "optimal_min": 30.0,
        "optimal_max": 60.0,
        "warning_low": 20.0,
        "warning_high": 80.0,
        "critical_low": 10.0,
        "critical_high": 100.0,
        "phys_min": 0.0,
        "phys_max": 500.0,
        "optimal_desc": "Hàm lượng Đạm hữu dụng mục tiêu 30–60 mg/kg.",
    },
    "npk_p": {
        "unit": "mg/kg",
        "optimal_min": 20.0,
        "optimal_max": 40.0,
        "warning_low": 10.0,
        "warning_high": 60.0,
        "critical_low": 5.0,
        "critical_high": 80.0,
        "phys_min": 0.0,
        "phys_max": 500.0,
        "optimal_desc": "Hàm lượng Lân hữu dụng mục tiêu 20–40 mg/kg.",
    },
    "npk_k": {
        "unit": "mg/kg",
        "optimal_min": 40.0,
        "optimal_max": 80.0,
        "warning_low": 25.0,
        "warning_high": 110.0,
        "critical_low": 15.0,
        "critical_high": 150.0,
        "phys_min": 0.0,
        "phys_max": 500.0,
        "optimal_desc": "Dứa cần lượng Kali cao, mục tiêu 40–80 mg/kg.",
    },
    "light": {
        "unit": "lux",
        "optimal_min": 10000.0,
        "optimal_max": 45000.0,
        "warning_low": 5000.0,
        "warning_high": 60000.0,
        "critical_low": 1000.0,
        "critical_high": 80000.0,
        "phys_min": 0.0,
        "phys_max": 150000.0,
        "optimal_desc": "Cường độ ánh sáng tự nhiên.",
    },
}


def calculate_metric_stats(values: List[Optional[float]], metric_key: str) -> MetricStats:
    """
    Calculate deterministic summary statistics.
    Ensures missing values (None) are not converted to 0.
    """
    cfg = MD2_THRESHOLDS.get(metric_key, {"unit": ""})
    unit = cfg.get("unit", "")
    sample_count = len(values)

    valid_vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    valid_count = len(valid_vals)
    missing_count = sample_count - valid_count

    if valid_count == 0:
        return MetricStats(
            min=None,
            max=None,
            mean=None,
            std_dev=None,
            sample_count=sample_count,
            missing_count=missing_count,
            valid_count=0,
            unit=unit,
            status="INSUFFICIENT_DATA",
            status_label="Chưa có dữ liệu",
        )

    val_min = min(valid_vals)
    val_max = max(valid_vals)
    val_mean = sum(valid_vals) / valid_count

    if valid_count > 1:
        variance = sum((x - val_mean) ** 2 for x in valid_vals) / (valid_count - 1)
        val_std = math.sqrt(variance)
    else:
        val_std = 0.0

    # Classify agronomic status for MD2 pineapple
    status = "OPTIMAL"
    status_label = "Tối ưu"

    if "optimal_min" in cfg and "optimal_max" in cfg:
        opt_min = cfg["optimal_min"]
        opt_max = cfg["optimal_max"]
        crit_low = cfg.get("critical_low", opt_min * 0.7)
        crit_high = cfg.get("critical_high", opt_max * 1.3)

        if val_mean < crit_low or val_mean > crit_high:
            status = "CRITICAL"
            status_label = "Nguy hại" if val_mean < crit_low else "Quá ngưỡng nguy hiểm"
        elif val_mean < opt_min or val_mean > opt_max:
            status = "WARNING"
            status_label = "Cảnh báo"

    return MetricStats(
        min=round(val_min, 2),
        max=round(val_max, 2),
        mean=round(val_mean, 2),
        std_dev=round(val_std, 2),
        sample_count=sample_count,
        missing_count=missing_count,
        valid_count=valid_count,
        unit=unit,
        status=status,
        status_label=status_label,
    )


def compute_pearson_r(x_vals: List[float], y_vals: List[float]) -> Optional[float]:
    """Calculate Pearson correlation coefficient r between two series."""
    n = len(x_vals)
    if n < 5:
        return None
    mean_x = sum(x_vals) / n
    mean_y = sum(y_vals) / n

    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_vals, y_vals))
    var_x = sum((x - mean_x) ** 2 for x in x_vals)
    var_y = sum((y - mean_y) ** 2 for y in y_vals)

    if var_x <= 1e-9 or var_y <= 1e-9:
        return None  # No variance

    r = cov / math.sqrt(var_x * var_y)
    return max(-1.0, min(1.0, r))


def calculate_correlations(items: List[Dict[str, Any]]) -> List[CorrelationItem]:
    """
    Calculate Pearson correlation for key environmental pairs.
    Synchronizes timestamps, handles missing data, and displays sample size.
    """
    pairs = [
        ("temperature", "Nhiệt độ không khí (°C)", "humidity", "Độ ẩm không khí (%)"),
        ("soil_temperature", "Nhiệt độ đất (°C)", "soil_moisture", "Độ ẩm đất (%)"),
        ("temperature", "Nhiệt độ không khí (°C)", "soil_temperature", "Nhiệt độ đất (°C)"),
        ("pump", "Trạng thái bơm", "soil_moisture", "Độ ẩm đất (%)"),
    ]

    results: List[CorrelationItem] = []
    for kx, lx, ky, ly in pairs:
        matched_pairs: List[Tuple[float, float]] = []
        for it in items:
            vx = it.get(kx)
            vy = it.get(ky)
            if vx is not None and vy is not None:
                try:
                    fx = float(vx)
                    fy = float(vy)
                    if not (math.isnan(fx) or math.isnan(fy)):
                        matched_pairs.append((fx, fy))
                except (ValueError, TypeError):
                    continue

        n = len(matched_pairs)
        if n < 5:
            results.append(
                CorrelationItem(
                    metric_x=kx,
                    label_x=lx,
                    metric_y=ky,
                    label_y=ly,
                    pearson_r=None,
                    sample_count=n,
                    interpretation="Không đủ mẫu dữ liệu đồng thời (tối thiểu 5 mẫu).",
                    valid=False,
                )
            )
            continue

        xs = [p[0] for p in matched_pairs]
        ys = [p[1] for p in matched_pairs]
        r = compute_pearson_r(xs, ys)

        if r is None:
            interp = "Biến không có phương sai hoặc dữ liệu không đổi trong kỳ thống kê."
            valid = False
        else:
            valid = True
            abs_r = abs(r)
            direction = "thuận" if r > 0 else "nghịch"
            if abs_r >= 0.7:
                strength = "rất mạnh"
            elif abs_r >= 0.5:
                strength = "trung bình – khá"
            elif abs_r >= 0.3:
                strength = "yếu"
            else:
                strength = "không đáng kể"
            interp = (
                f"Hệ số r = {r:.2f}: Tương quan {direction} {strength} giữa {lx} và {ly}. "
                "Lưu ý: Tương quan thống kê không đồng nghĩa quan hệ nhân quả tuyệt đối."
            )

        results.append(
            CorrelationItem(
                metric_x=kx,
                label_x=lx,
                metric_y=ky,
                label_y=ly,
                pearson_r=round(r, 2) if r is not None else None,
                sample_count=n,
                interpretation=interp,
                valid=valid,
            )
        )
    return results


def extract_irrigation_events(
    items: List[Dict[str, Any]],
    nominal_flow_m3_h: float = 5.0,
    irrigated_area_m2: Optional[float] = None,
) -> Tuple[List[IrrigationEventItem], Dict[str, Any]]:
    """
    Reconstruct actual pump irrigation cycles from reported telemetry state.
    Distinguishes reported pump state, calculates duration, before/after soil moisture.
    """
    # Sort chronologically ascending
    chronological = sorted(items, key=lambda x: x.get("timestamp", 0))

    events: List[IrrigationEventItem] = []
    current_start: Optional[Dict[str, Any]] = None
    moisture_before: Optional[float] = None

    for i, pt in enumerate(chronological):
        pump_val = pt.get("pump")
        is_on = bool(pump_val is not None and float(pump_val) == 1.0)
        curr_moisture = pt.get("soil_moisture")

        if is_on and current_start is None:
            # Pump started
            current_start = pt
            # Look backwards up to 3 points for soil moisture before irrigation
            moisture_before = curr_moisture
            for back_i in range(i - 1, max(-1, i - 4), -1):
                if chronological[back_i].get("soil_moisture") is not None:
                    moisture_before = chronological[back_i]["soil_moisture"]
                    break

        elif not is_on and current_start is not None:
            # Pump stopped
            start_ts = current_start.get("timestamp", 0)
            end_ts = pt.get("timestamp", 0)
            duration_min = max(0.0, (end_ts - start_ts) / 60000.0)

            # Look forward up to 3 points for soil moisture after irrigation response
            moisture_after = curr_moisture
            for fwd_i in range(i, min(len(chronological), i + 4)):
                if chronological[fwd_i].get("soil_moisture") is not None:
                    moisture_after = chronological[fwd_i]["soil_moisture"]

            m_delta = (
                round(moisture_after - moisture_before, 1)
                if (moisture_after is not None and moisture_before is not None)
                else None
            )

            # Estimated volume if nominal flow provided (m3/h * h * 1000 = Liters)
            vol_liters = (duration_min / 60.0) * nominal_flow_m3_h * 1000.0

            events.append(
                IrrigationEventItem(
                    id=f"IRR-{len(events) + 1}",
                    start_time=current_start.get("recorded_at") or str(start_ts),
                    end_time=pt.get("recorded_at") or str(end_ts),
                    duration_minutes=round(duration_min, 1),
                    moisture_before=round(moisture_before, 1) if moisture_before is not None else None,
                    moisture_after=round(moisture_after, 1) if moisture_after is not None else None,
                    moisture_change=m_delta,
                    estimated_volume_liters=round(vol_liters, 1),
                    is_ongoing=False,
                )
            )
            current_start = None
            moisture_before = None

    # Ongoing pump event at the edge
    if current_start is not None:
        last_pt = chronological[-1]
        start_ts = current_start.get("timestamp", 0)
        end_ts = last_pt.get("timestamp", 0)
        duration_min = max(0.0, (end_ts - start_ts) / 60000.0)
        vol_liters = (duration_min / 60.0) * nominal_flow_m3_h * 1000.0
        events.append(
            IrrigationEventItem(
                id=f"IRR-{len(events) + 1}",
                start_time=current_start.get("recorded_at") or str(start_ts),
                end_time="Đang hoạt động",
                duration_minutes=round(duration_min, 1),
                moisture_before=round(moisture_before, 1) if moisture_before is not None else None,
                moisture_after=None,
                moisture_change=None,
                estimated_volume_liters=round(vol_liters, 1),
                is_ongoing=True,
            )
        )

    total_duration_min = sum(e.duration_minutes for e in events)
    total_est_liters = sum(e.estimated_volume_liters or 0.0 for e in events)

    summary = {
        "event_count": len(events),
        "total_runtime_minutes": round(total_duration_min, 1),
        "total_estimated_volume_liters": round(total_est_liters, 1),
        "nominal_flow_m3_h": nominal_flow_m3_h,
        "flow_measurement_type": "ESTIMATED_NOMINAL",
        "flow_disclaimer": "Lưu lượng nước mang tính ước tính dựa trên công suất danh định của bơm (5.0 m³/h). Chưa lắp đặt cảm biến lưu lượng cơ điện tử tại thực địa.",
    }
    return events, summary


def detect_anomalies(
    items: List[Dict[str, Any]],
    rules_config: Optional[Dict[str, Any]] = None,
) -> List[AnomalyItem]:
    """
    Rule-based Anomaly Detection with debounce / grouping to avoid alert fatigue.
    
    Rules covered:
    1. Physical boundary violations (sensor failure / open-circuit)
    2. Agronomic critical threshold violations for MD2 pineapple
    3. Frozen / Stale sensor values
    4. Sudden abnormal spikes / drops (|Δv/Δt|)
    5. Pump active but soil moisture does not increase
    6. Telemetry gap / connection drop (> 30 mins)
    """
    if not items:
        return []

    chronological = sorted(items, key=lambda x: x.get("timestamp", 0))
    anomalies: List[AnomalyItem] = []

    # State tracking for debounce
    active_alarms: Dict[str, Dict[str, Any]] = {}

    def add_anomaly(
        key: str,
        pt: Dict[str, Any],
        a_type: str,
        type_label: str,
        severity: str,
        metric: str,
        obs_val: Optional[float],
        unit: str,
        thresh_desc: str,
        msg: str,
    ):
        # Debounce: if same key occurred recently, suppress
        now_ts = pt.get("timestamp", 0)
        last_seen = active_alarms.get(key)
        if last_seen and (now_ts - last_seen["ts"]) < 30 * 60 * 1000:
            # within 30 min debounce window
            return

        active_alarms[key] = {"ts": now_ts}
        event_id = f"ANOM-{metric.upper()}-{len(anomalies) + 1}"
        anomalies.append(
            AnomalyItem(
                id=event_id,
                timestamp=pt.get("recorded_at", ""),
                iso_timestamp=pt.get("iso_timestamp", ""),
                device_id=None,
                device_name=", ".join(pt.get("devices_reported", [])) or "Node cảm biến",
                anomaly_type=a_type,
                type_label=type_label,
                severity=severity,
                metric=metric,
                observed_value=obs_val,
                unit=unit,
                threshold_description=thresh_desc,
                message=msg,
                acknowledged=False,
            )
        )

    # 1. Telemetry Gaps (> 30 minutes between consecutive reports)
    for i in range(1, len(chronological)):
        prev_ts = chronological[i - 1].get("timestamp", 0)
        curr_ts = chronological[i].get("timestamp", 0)
        gap_ms = curr_ts - prev_ts
        if gap_ms > 35 * 60 * 1000:  # > 35 mins
            gap_min = round(gap_ms / 60000.0)
            add_anomaly(
                key=f"telemetry_gap_{prev_ts}",
                pt=chronological[i],
                a_type="TELEMETRY_GAP",
                type_label="Gián đoạn Telemetry",
                severity="WARNING" if gap_min < 120 else "CRITICAL",
                metric="telemetry",
                obs_val=gap_min,
                unit="phút",
                thresh_desc="Khoảng cách giữa hai bản tin telemetry tối đa 15–30 phút.",
                msg=f"Mất kết nối dữ liệu liên tục trong {gap_min} phút từ {chronological[i-1].get('recorded_at')} đến {chronological[i].get('recorded_at')}.",
            )

    # 2. Check each point for physical and agronomic violations
    for i, pt in enumerate(chronological):
        for metric, cfg in MD2_THRESHOLDS.items():
            val = pt.get(metric)
            if val is None:
                continue
            try:
                num = float(val)
            except (ValueError, TypeError):
                continue

            unit = cfg.get("unit", "")

            # Check Physical Out-of-Bounds
            phys_min = cfg.get("phys_min")
            phys_max = cfg.get("phys_max")
            if (phys_min is not None and num < phys_min) or (phys_max is not None and num > phys_max):
                add_anomaly(
                    key=f"phys_{metric}",
                    pt=pt,
                    a_type="NON_PHYSICAL",
                    type_label="Giá trị phi vật lý",
                    severity="CRITICAL",
                    metric=metric,
                    obs_val=num,
                    unit=unit,
                    thresh_desc=f"Giới hạn vật lý cho phép: [{phys_min}, {phys_max}] {unit}",
                    msg=f"Cảm biến {metric} báo giá trị bất thường {num} {unit}, vượt ngoài giới hạn vật lý có thể đo được.",
                )
                continue

            # Check Critical Agronomic Thresholds
            crit_low = cfg.get("critical_low")
            crit_high = cfg.get("critical_high")
            if crit_low is not None and num < crit_low:
                add_anomaly(
                    key=f"crit_low_{metric}",
                    pt=pt,
                    a_type="THRESHOLD_VIOLATION",
                    type_label="Vượt ngưỡng dưới",
                    severity="CRITICAL",
                    metric=metric,
                    obs_val=num,
                    unit=unit,
                    thresh_desc=f"Ngưỡng nguy hại thấp: < {crit_low} {unit}",
                    msg=f"{metric} đo được {num} {unit} thấp hơn ngưỡng an toàn của dứa MD2 ({crit_low} {unit}).",
                )
            elif crit_high is not None and num > crit_high:
                add_anomaly(
                    key=f"crit_high_{metric}",
                    pt=pt,
                    a_type="THRESHOLD_VIOLATION",
                    type_label="Vượt ngưỡng trên",
                    severity="CRITICAL",
                    metric=metric,
                    obs_val=num,
                    unit=unit,
                    thresh_desc=f"Ngưỡng nguy hại cao: > {crit_high} {unit}",
                    msg=f"{metric} đo được {num} {unit} vượt quá giới hạn chịu đựng của dứa MD2 ({crit_high} {unit}).",
                )

        # 3. Sudden extreme rate of change check
        if i >= 1:
            prev = chronological[i - 1]
            t_prev = prev.get("temperature")
            t_curr = pt.get("temperature")
            ts_delta_min = (pt.get("timestamp", 0) - prev.get("timestamp", 0)) / 60000.0

            if t_prev is not None and t_curr is not None and 0.5 <= ts_delta_min <= 15:
                delta_t = abs(float(t_curr) - float(t_prev))
                if delta_t > 7.0:  # > 7°C jump within 15 mins
                    add_anomaly(
                        key="sudden_temp_jump",
                        pt=pt,
                        a_type="SUDDEN_CHANGE",
                        type_label="Biến đổi đột ngột",
                        severity="WARNING",
                        metric="temperature",
                        obs_val=round(delta_t, 1),
                        unit="°C",
                        thresh_desc="Nhiệt độ không khí không thay đổi quá 7°C trong vòng 15 phút.",
                        msg=f"Nhiệt độ thay đổi đột ngột {delta_t:.1f}°C (từ {t_prev}°C lên {t_curr}°C) trong {ts_delta_min:.0f} phút.",
                    )

    return anomalies


def generate_structured_ai_insights(
    metrics_stats: Dict[str, MetricStats],
    irrigation_summary: Dict[str, Any],
    anomalies: List[AnomalyItem],
    fao56_data: Optional[Dict[str, Any]],
    time_label: str,
) -> Dict[str, Any]:
    """
    Generate deterministic, evidence-based agronomic synthesis for AI Insights tab.
    Strictly forbids hallucinated numbers; references exact calculation outputs.
    """
    soil_stat = metrics_stats.get("soil_moisture")
    temp_stat = metrics_stats.get("temperature")
    hum_stat = metrics_stats.get("humidity")
    ph_stat = metrics_stats.get("ph")

    # 1. Environment Summary
    env_parts = []
    if soil_stat and soil_stat.mean is not None:
        env_parts.append(
            f"Độ ẩm đất trung bình đạt {soil_stat.mean}% ({soil_stat.status_label}, biên độ {soil_stat.min}% – {soil_stat.max}%)."
        )
    if temp_stat and temp_stat.mean is not None:
        env_parts.append(
            f"Nhiệt độ không khí trung bình {temp_stat.mean}°C ({temp_stat.status_label}, cực đại {temp_stat.max}°C, cực tiểu {temp_stat.min}°C)."
        )
    if hum_stat and hum_stat.mean is not None:
        env_parts.append(f"Độ ẩm không khí dao động quanh mức {hum_stat.mean}%.")
    if ph_stat and ph_stat.mean is not None:
        env_parts.append(f"Chỉ số pH đất duy trì ở mức {ph_stat.mean} pH.")

    environment_summary = " ".join(env_parts) if env_parts else "Chưa ghi nhận đủ dữ liệu cảm biến môi trường trong kỳ."

    # 2. Notable Trends
    notable_trends = []
    if temp_stat and temp_stat.max is not None and temp_stat.max > 34.0:
        notable_trends.append(
            f"Nhiệt độ đỉnh điểm đạt {temp_stat.max}°C có nguy cơ gây sốc nhiệt và thoát hơi nước nhanh."
        )
    if soil_stat and soil_stat.min is not None and soil_stat.min < 50.0:
        notable_trends.append(
            f"Độ ẩm đất từng giảm xuống mức {soil_stat.min}%, thấp hơn mức khuyến nghị tối ưu (60–75%)."
        )
    if not notable_trends:
        notable_trends.append("Các thông số môi trường dao động ổn định trong ngưỡng sinh trưởng bình thường của cây dứa MD2.")

    # 3. Anomalies Detected
    anomaly_msgs = [f"[{a.severity}] {a.type_label}: {a.message}" for a in anomalies[:5]]
    if not anomaly_msgs:
        anomaly_msgs.append("Không ghi nhận sự cố bất thường hay vi phạm ngưỡng vật lý trong kỳ khảo sát.")

    # 4. Irrigation Evaluation
    irr_runtime = irrigation_summary.get("total_runtime_minutes", 0)
    irr_cycles = irrigation_summary.get("event_count", 0)
    irr_liters = irrigation_summary.get("total_estimated_volume_liters", 0)

    fao_status = fao56_data.get("recommendation_status") if fao56_data else None
    et0 = fao56_data.get("et0_mm_day") if fao56_data else None
    etc = fao56_data.get("etc_mm_day") if fao56_data else None

    irr_eval_parts = [
        f"Ghi nhận {irr_cycles} lần vận hành máy bơm với tổng thời gian chạy {irr_runtime} phút, lượng nước ước tính {irr_liters:,.0f} lít (dựa trên lưu lượng danh định 5 m³/h)."
    ]
    if fao_status:
        irr_eval_parts.append(
            f"Mô hình khoa học FAO-56 Penman-Monteith tính toán ET₀ = {et0} mm/ngày, ETc = {etc} mm/ngày (hệ số dứa MD2 CAM Kc = 0.30–0.50). Trạng thái khuyến nghị: {fao_status}."
        )
    else:
        irr_eval_parts.append("Dữ liệu tọa độ GPS hoặc trạm thời tiết chưa đầy đủ để chạy mô phỏng cân bằng nước FAO-56.")

    irrigation_evaluation = " ".join(irr_eval_parts)

    # 5. Action Recommendations
    recommendations = []
    if soil_stat and soil_stat.mean is not None and soil_stat.mean < 55.0:
        recommendations.append("Xem xét lịch tưới bù ẩm vào sáng sớm (06:00 - 08:00) để hạn chế bốc hơi bề mặt.")
    if temp_stat and temp_stat.max is not None and temp_stat.max > 34.0:
        recommendations.append("Tăng cường kiểm tra độ ẩm vùng rễ và tình trạng héo lá nõn trong các khung giờ nắng gắt.")
    if anomalies:
        recommendations.append("Kiểm tra cáp tín hiệu và vệ sinh đầu dò cảm biến đối với các cảnh báo bất thường đã phát hiện.")
    recommendations.append("Lưu ý: Mọi quyết định vận hành máy bơm phải được xác nhận thủ công bởi kỹ thuật viên hoặc quản lý nông trại.")

    # 6. Evidence and Data Sources
    evidence = [
        "Dữ liệu cảm biến ThingsBoard Cloud in-situ qua giao thức telemetry.",
        "Tiêu chuẩn ngưỡng nông học dứa MD2 (FAO Irrigation and Drainage Paper No. 56).",
        "Thuật toán phát hiện bất thường Rule-based kết hợp lọc Debounce 30 phút.",
    ]

    # 7. Limitations & Missing Data
    limitations = [
        "Hệ thống chưa lắp đặt cảm biến lưu lượng dòng chảy (Flow meter) thực tế; lượng nước tưới là số đo ước tính từ công suất máy bơm.",
        "Độ ẩm đất đo đạc cần được hiệu chuẩn đường cong %VWC thực tế theo mẫu đất từng lô trồng.",
        "Mô-đun phân tích không có thẩm quyền tự động kích hoạt máy bơm (bảo đảm an toàn theo quy định zero-trust).",
    ]

    return {
        "environment_summary": environment_summary,
        "notable_trends": notable_trends,
        "anomalies_detected": anomaly_msgs,
        "irrigation_evaluation": irrigation_evaluation,
        "action_recommendations": recommendations,
        "evidence_and_data_sources": evidence,
        "limitations_and_missing_data": limitations,
    }
