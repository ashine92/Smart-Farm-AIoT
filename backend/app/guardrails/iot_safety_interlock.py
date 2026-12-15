"""
IoT Control Safety Interlock Guardrail.
Enforces physical and agronomic safety checks before actuation:
- Device permission checks
- Biological and weather interlocks (high soil moisture, heavy rain forecast)
- Mandatory 2-step confirmation for state-changing commands
- Audit logging
"""

import logging
import math
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.core.permissions import has_permission, UserRole

logger = logging.getLogger(__name__)


class IoTSafetyInterlock:
    """Independent Safety Layer for all IoT actuations (FAO-56 Water Balance & Weather Interlock)."""

    MAX_PUMP_RUNTIME_MINUTES = 60.0
    from app.core.config import settings as _settings
    FAO56_MIN_DEPLETION_MM = 0.0  # Dr <= 0.0 mm means soil is at/above Field Capacity (excess water)
    FAO56_SURPLUS_BALANCE_MM = 15.0  # Cumulative climatic water balance B(t) > +15.0 mm (SURPLUS)
    RAIN_LOCKOUT_MM = _settings.safety_rain_limit_mm

    @classmethod
    def evaluate_control_request(
        cls,
        device_id: str,
        device_type: str,
        action: str,
        current_state: Optional[str] = None,
        soil_moisture_pct: Optional[float] = None,
        forecast_rain_mm: Optional[float] = None,
        user_role: Optional[str] = None,
        is_confirmed: bool = False,
        manual_request: bool = False,
        fao56_dr_mm: Optional[float] = None,
        fao56_raw_mm: Optional[float] = None,
        fao56_taw_mm: Optional[float] = None,
        fao56_decision_status: Optional[str] = None,
        fao56_balance_status: Optional[str] = None,
        fao56_cumulative_balance_mm: Optional[float] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """
        Evaluate if an actuation request is safe to execute under FAO-56 water balance rules.
        Note: Raw uncalibrated soil moisture sensor thresholds (>= 38%) are intentionally NOT used
        to block pump actuation; safety is governed by FAO-56 root-zone water balance and rainfall forecast.
        """
        del soil_moisture_pct  # Retained in signature for backward compatibility; never blocks pump control
        interlocks: List[str] = []
        warnings: List[str] = []
        action_norm = action.strip().lower()
        dev_type_norm = device_type.strip().lower()

        # 0. User Role Authorization Check
        if user_role is not None:
            if not has_permission(user_role, "device.control"):
                interlocks.append("UNAUTHORIZED_ROLE")
                logger.warning(
                    f"[SafetyInterlock] Blocked actuation: role '{user_role}' lacks 'device.control' permission."
                )
                return {
                    "allowed": False,
                    "status": "UNAUTHORIZED",
                    "reason": f"QUYỀN TRUY CẬP BỊ TỪ CHỐI: Vai trò '{user_role}' không có thẩm quyền điều khiển thiết bị phần cứng.",
                    "interlocks_triggered": interlocks,
                    "safety_note": "Chính sách kiểm soát quyền truy cập RBAC cấp máy chủ.",
                }

        # 1. Redundant State Check
        if current_state and current_state.lower() == action_norm:
            return {
                "allowed": False,
                "status": "NOOP",
                "reason": f"Thiết bị '{device_id}' hiện đã ở trạng thái '{action_norm}'. Không cần thao tác.",
                "interlocks_triggered": [],
                "safety_note": "Trạng thái không đổi.",
            }

        # 2. FAO-56 Agronomic & Weather Interlocks for Irrigation Pumps & Valves
        is_actuation_on = action_norm in ("on", "start", "bật", "mở", "turn_on", "turn-on", "activate", "open")
        is_irrigation_device = any(k in dev_type_norm for k in ("pump", "valve", "bơm", "van"))

        if is_irrigation_device and is_actuation_on:
            # 2a. Validate numeric FAO-56 inputs if supplied
            for metric_name, metric_val in (
                ("fao56_dr_mm", fao56_dr_mm),
                ("fao56_raw_mm", fao56_raw_mm),
                ("fao56_taw_mm", fao56_taw_mm),
                ("fao56_cumulative_balance_mm", fao56_cumulative_balance_mm),
            ):
                if metric_val is not None and (
                    isinstance(metric_val, bool)
                    or not isinstance(metric_val, (int, float))
                    or math.isnan(metric_val)
                    or math.isinf(metric_val)
                ):
                    interlocks.append("INVALID_FAO56_DATA")
                    logger.warning(
                        "[SafetyInterlock] Blocked pump turn-on: invalid %s='%s'.",
                        metric_name,
                        metric_val,
                    )
                    return {
                        "allowed": False,
                        "status": "BLOCKED_INTERLOCK",
                        "reason": (
                            f"KHÓA AN TOÀN FAO-56: Thông số mô hình cân bằng nước không hợp lệ ({metric_name}={metric_val}). "
                            "Lệnh bật bơm bị chặn."
                        ),
                        "interlocks_triggered": interlocks,
                        "safety_note": "Từ chối dữ liệu FAO-56 phi số/NaN/Infinity.",
                    }

            decision_norm = (fao56_decision_status or "").strip().upper() or None
            balance_norm = (fao56_balance_status or "").strip().upper() or None
            has_fao56_data = any(
                v is not None
                for v in (fao56_dr_mm, decision_norm, balance_norm, fao56_cumulative_balance_mm)
            )

            if not has_fao56_data:
                if manual_request:
                    warnings.append(
                        "Chưa có dữ liệu cân bằng nước FAO-56 thời gian thực (kiểm tra GPS/kết nối thời tiết); "
                        "người vận hành đang yêu cầu bật bơm chủ động."
                    )
                else:
                    interlocks.append("MISSING_FAO56_DATA")
                    logger.warning("[SafetyInterlock] Blocked automated pump turn-on: missing FAO-56 water balance data.")
                    return {
                        "allowed": False,
                        "status": "BLOCKED_INTERLOCK",
                        "reason": (
                            "KHÓA AN TOÀN FAO-56 (FAIL-CLOSED): Chưa có dữ liệu tính toán cân bằng nước vùng rễ FAO-56. "
                            "Hệ thống không tự động bật bơm khi chưa xác minh độ cạn kiệt ẩm (Dr)."
                        ),
                        "interlocks_triggered": interlocks,
                        "safety_note": "Nguyên tắc fail-closed theo mô hình cân bằng nước FAO-56.",
                    }

            if manual_request and forecast_rain_mm is None:
                warnings.append("Chưa có dự báo mưa tin cậy; không suy diễn dữ liệu thiếu thành 0 mm.")

            # 2b. FAO-56 Interlock A: Root-Zone Field Capacity / Excess Water Saturation (Dr <= 0 mm or SURPLUS)
            is_dr_saturated = fao56_dr_mm is not None and fao56_dr_mm <= cls.FAO56_MIN_DEPLETION_MM
            is_decision_excess = decision_norm == "POSSIBLE_EXCESS_WATER"
            is_balance_surplus = (
                balance_norm == "SURPLUS"
                or (
                    fao56_cumulative_balance_mm is not None
                    and fao56_cumulative_balance_mm > cls.FAO56_SURPLUS_BALANCE_MM
                )
            )

            if is_dr_saturated or is_decision_excess or is_balance_surplus:
                interlocks.append("FAO56_EXCESS_WATER_LOCKOUT")
                detail_parts: List[str] = []
                if fao56_dr_mm is not None and fao56_dr_mm <= cls.FAO56_MIN_DEPLETION_MM:
                    detail_parts.append(
                        f"độ cạn kiệt nước tầng rễ Dr = {fao56_dr_mm:.1f} mm <= {cls.FAO56_MIN_DEPLETION_MM:.1f} mm (đạt/vượt sức chứa ẩm đồng ruộng)"
                    )
                elif is_decision_excess:
                    detail_parts.append("trạng thái mô hình FAO-56 báo Dư nước / Bão hòa (POSSIBLE_EXCESS_WATER)")
                if is_balance_surplus:
                    if fao56_cumulative_balance_mm is not None:
                        detail_parts.append(
                            f"cân bằng nước tích lũy B(t) = +{fao56_cumulative_balance_mm:.1f} mm > {cls.FAO56_SURPLUS_BALANCE_MM:.1f} mm (Thặng dư SURPLUS)"
                        )
                    else:
                        detail_parts.append("cân bằng nước tích lũy đang ở mức Thặng dư (SURPLUS)")

                detail_text = "; ".join(detail_parts) or "tầng rễ đang bão hòa ẩm theo FAO-56"
                logger.warning(
                    "[SafetyInterlock] Blocked pump turn-on via FAO-56 excess water interlock: %s",
                    detail_text,
                )
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": (
                        f"KHÓA AN TOÀN FAO-56: Không thể bật máy bơm vì {detail_text}. "
                        "Tạm dừng tưới để ngăn ngừa ngập úng vùng rễ dứa MD2."
                    ),
                    "interlocks_triggered": interlocks,
                    "safety_note": "Ngăn ngừa dư thừa nước tầng rễ theo chuẩn FAO-56 Penman-Monteith.",
                }

            # 2c. FAO-56 Interlock B: Forecast Heavy Rain Lockout (>= 15 mm)
            if forecast_rain_mm is None and not manual_request:
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": "Thiếu dự báo mưa đủ cửa sổ hôm nay và ngày mai (giờ Việt Nam); chưa cho phép tự động bật bơm.",
                    "interlocks_triggered": ["MISSING_WEATHER_DATA"],
                    "safety_note": "Fail-closed; không dùng dự báo thiếu như 0 mm.",
                }
            if forecast_rain_mm is not None:
                if (
                    isinstance(forecast_rain_mm, bool)
                    or not isinstance(forecast_rain_mm, (int, float))
                    or math.isnan(forecast_rain_mm)
                    or math.isinf(forecast_rain_mm)
                    or forecast_rain_mm < 0
                ):
                    interlocks.append("INVALID_WEATHER_DATA")
                    logger.warning(
                        f"[SafetyInterlock] Blocked pump turn-on: invalid forecast rain '{forecast_rain_mm}'."
                    )
                    return {
                        "allowed": False,
                        "status": "BLOCKED_INTERLOCK",
                        "reason": (
                            f"KHÓA AN TOÀN THỜI TIẾT: Dữ liệu dự báo lượng mưa không hợp lệ ({forecast_rain_mm}). Lệnh bị chặn."
                        ),
                        "interlocks_triggered": interlocks,
                        "safety_note": "Từ chối dữ liệu thời tiết phi số/NaN/Infinity.",
                    }

                if forecast_rain_mm >= cls.RAIN_LOCKOUT_MM:
                    interlocks.append("FORECAST_RAIN_LOCKOUT")
                    logger.warning(
                        f"[SafetyInterlock] Blocked pump turn-on: forecasted rain {forecast_rain_mm}mm "
                        f">= {cls.RAIN_LOCKOUT_MM}mm."
                    )
                    return {
                        "allowed": False,
                        "status": "BLOCKED_INTERLOCK",
                        "reason": (
                            f"KHÓA AN TOÀN FAO-56 & THỜI TIẾT: Tổng mưa dự báo đạt {forecast_rain_mm:.1f} mm "
                            f"(>= {cls.RAIN_LOCKOUT_MM:.1f} mm trong hôm nay và ngày mai, giờ Việt Nam). "
                            "Hệ thống hoãn tưới để tận dụng mưa tự nhiên và tránh ngập úng."
                        ),
                        "interlocks_triggered": interlocks,
                        "safety_note": "Tiết kiệm năng lượng, nguồn nước và phòng úng theo FAO-56.",
                    }

        # 3. Two-Step Human Confirmation Requirement
        # Any state-changing actuation MUST have explicit human confirmation
        if not is_confirmed:
            return {
                "allowed": False,
                "status": "PENDING_CONFIRMATION",
                "reason": (
                    f"Thao tác '{action_norm}' đối với thiết bị '{device_id}' là hành động thay đổi trạng thái phần cứng thực địa. "
                    f"Cần người vận hành xác nhận rõ ràng trước khi phát lệnh điều khiển."
                ),
                "interlocks_triggered": interlocks,
                "safety_note": "Bắt buộc xác nhận 2 bước (Human-in-the-loop).",
                "warnings": warnings,
            }

        # 4. Approved
        return {
            "allowed": True,
            "status": "APPROVED",
            "reason": (f"Lệnh '{action_norm}' được xác nhận để vận hành chủ động; điều kiện nông học còn thiếu dữ liệu." if warnings else f"Lệnh '{action_norm}' đã vượt qua toàn bộ các kiểm tra liên động an toàn và xác nhận của người dùng."),
            "interlocks_triggered": interlocks,
            "safety_note": 'Cần người vận hành kiểm tra thực địa; chưa xác minh đầy đủ điều kiện nông học.' if warnings else "Đủ điều kiện an toàn thực thi.",
            "warnings": warnings,
        }
