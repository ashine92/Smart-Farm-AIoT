"""
Sensor Validation Guardrail.
Validates physical plausibility, sensor limits, freshness, and uncalibrated soil moisture.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


PHYSICAL_LIMITS = {
    "temperature": (-10.0, 60.0, "°C"),
    "humidity": (0.0, 100.0, "%"),
    "soil_moisture": (0.0, 100.0, "%"),
    "ph": (0.0, 14.0, "pH"),
    "ec": (0.0, 15.0, "mS/cm"),
    "light": (0.0, 200000.0, "lux"),
    "npk_n": (0.0, 1000.0, "mg/kg"),
    "npk_p": (0.0, 1000.0, "mg/kg"),
    "npk_k": (0.0, 1000.0, "mg/kg"),
}


class SensorGuardrail:
    """Independent validator for raw and processed sensor telemetry."""

    @staticmethod
    def validate_reading(
        reading: Dict[str, Any],
        max_age_hours: float = 24.0,
    ) -> Dict[str, Any]:
        """
        Validate a single telemetry record.
        Returns:
            {
                "is_valid": bool,
                "data_quality": "validated" | "unverified" | "raw",
                "flags": List[str],
                "cleaned_values": Dict[str, Any],
                "warnings": List[str],
                "errors": List[str],
            }
        """
        flags: List[str] = []
        warnings: List[str] = []
        errors: List[str] = []
        cleaned: Dict[str, Any] = {}

        if not reading or not isinstance(reading, dict):
            return {
                "is_valid": False,
                "data_quality": "raw",
                "flags": ["EMPTY_PAYLOAD"],
                "cleaned_values": {},
                "warnings": [],
                "errors": ["Dữ liệu cảm biến trống hoặc không đúng định dạng."],
            }

        import math

        # 1. Freshness & Timestamp Check
        rec_at = reading.get("recorded_at") or reading.get("timestamp")
        if rec_at:
            try:
                if isinstance(rec_at, str):
                    rec_dt = datetime.fromisoformat(rec_at.replace("Z", "+00:00"))
                elif isinstance(rec_at, datetime):
                    rec_dt = rec_at
                else:
                    rec_dt = None

                if rec_dt:
                    if rec_dt.tzinfo is None:
                        rec_dt = rec_dt.replace(tzinfo=timezone.utc)
                    now_utc = datetime.now(timezone.utc)
                    # Future check with 5 min tolerance
                    if (rec_dt - now_utc).total_seconds() > 300.0:
                        flags.append("FUTURE_TIMESTAMP")
                        errors.append("Dấu thời gian ở tương lai (vượt dung sai đồng hồ cho phép).")
                    else:
                        age_h = (now_utc - rec_dt).total_seconds() / 3600.0
                        if age_h > max_age_hours:
                            flags.append("STALE_DATA")
                            warnings.append(f"Dữ liệu cảm biến đã cũ ({age_h:.1f} giờ trước).")
                else:
                    flags.append("INVALID_TIMESTAMP")
                    errors.append("Dấu thời gian không thể phân tích cú pháp.")
            except Exception:
                flags.append("INVALID_TIMESTAMP")
                errors.append("Dấu thời gian không hợp lệ.")
        else:
            flags.append("MISSING_TIMESTAMP")
            warnings.append("Thiếu thông tin dấu thời gian (timestamp/recorded_at).")

        # 2. Unit Check
        unit_spec = str(reading.get("unit") or reading.get("units", "")).lower()
        if unit_spec in ("m3/m3", "fraction", "ratio"):
            flags.append("UNIT_MISMATCH")
            warnings.append(f"Đơn vị đo '{unit_spec}' khác với chuẩn % VWC cho phép.")

        # 3. Physical Limits & Value Plausibility
        for key, (min_val, max_val, unit) in PHYSICAL_LIMITS.items():
            if key in reading and reading[key] is not None:
                val = reading[key]
                try:
                    num_val = float(val)
                    if math.isnan(num_val) or math.isinf(num_val):
                        flags.append(f"{key.upper()}_NON_FINITE")
                        errors.append(f"Chỉ số {key} có giá trị không xác định (NaN/Infinity): {val}")
                    elif num_val < min_val or num_val > max_val:
                        flags.append(f"{key.upper()}_OUT_OF_BOUNDS")
                        errors.append(
                            f"Chỉ số {key} ({num_val} {unit}) vượt ngưỡng vật lý cho phép [{min_val}, {max_val}]."
                        )
                    else:
                        cleaned[key] = num_val
                except (ValueError, TypeError):
                    flags.append(f"{key.upper()}_NON_NUMERIC")
                    errors.append(f"Chỉ số {key} không phải dạng số: {val}")

        # Check if at least one valid measurement was extracted
        if not cleaned:
            flags.append("NO_VALID_DATA")
            errors.append("Không có giá trị đo lường hữu ích hợp lệ nào trong bản ghi.")

        # 4. Critical Soil Moisture Check (MD2 specific)
        if "soil_moisture" in cleaned:
            sm = cleaned["soil_moisture"]
            calibration_meta = reading.get("calibration_metadata")
            if not calibration_meta or not calibration_meta.get("calibrated"):
                flags.append("SOIL_MOISTURE_UNIT_UNVERIFIED")
                warnings.append(
                    "Độ ẩm đất chưa được hiệu chuẩn theo loại đất thực tế (được gán nhãn UNIT_UNVERIFIED). "
                    "Không thể kết luận tuyệt đối về stress nước chỉ dựa trên cảm biến này."
                )

        is_valid = len(errors) == 0
        if not is_valid:
            data_quality = "raw"
        elif any(f in flags for f in ("STALE_DATA", "MISSING_TIMESTAMP", "SOIL_MOISTURE_UNIT_UNVERIFIED", "UNIT_MISMATCH")):
            data_quality = "unverified"
        else:
            data_quality = "validated"

        return {
            "is_valid": is_valid,
            "data_quality": data_quality,
            "flags": flags,
            "cleaned_values": cleaned,
            "warnings": warnings,
            "errors": errors,
        }
