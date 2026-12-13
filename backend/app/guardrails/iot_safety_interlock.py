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
    """Independent Safety Layer for all IoT actuations."""

    MAX_PUMP_RUNTIME_MINUTES = 60.0
    from app.core.config import settings as _settings
    HIGH_SOIL_MOISTURE_THRESHOLD = _settings.safety_soil_moisture_limit_pct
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
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """
        Evaluate if an actuation request is safe to execute.
        Returns:
            {
                "allowed": bool,
                "status": "APPROVED" | "PENDING_CONFIRMATION" | "BLOCKED_INTERLOCK" | "UNAUTHORIZED" | "NOOP",
                "reason": str,
                "interlocks_triggered": List[str],
                "safety_note": str,
            }
        """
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

        # 2. Agronomic Interlocks for Irrigation Pumps & Valves
        is_actuation_on = action_norm in ("on", "start", "bật", "mở", "turn_on", "turn-on", "activate", "open")
        is_irrigation_device = any(k in dev_type_norm for k in ("pump", "valve", "bơm", "van"))

        if is_irrigation_device and is_actuation_on:
            if manual_request and soil_moisture_pct is None:
                warnings.append('Chưa có số đo độ ẩm đất tin cậy; người vận hành đang yêu cầu bật chủ động, chưa xác minh điều kiện nông học.')
            if manual_request and forecast_rain_mm is None:
                warnings.append('Chưa có dự báo mưa tin cậy; không suy diễn dữ liệu thiếu thành 0 mm.')
            # 2a. Fail-closed on Missing Critical Soil Moisture
            if soil_moisture_pct is None and not manual_request:
                interlocks.append("MISSING_CRITICAL_SENSOR_DATA")
                logger.warning(
                    f"[SafetyInterlock] Blocked pump turn-on: missing soil moisture telemetry."
                )
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": (
                        "KHÓA AN TOÀN NÔNG HỌC (FAIL-CLOSED): Thiếu dữ liệu đo độ ẩm đất (soil_moisture_pct). "
                        "Hệ thống không cho phép bật bơm tưới khi chưa có dữ liệu cảm biến tin cậy."
                    ),
                    "interlocks_triggered": interlocks,
                    "safety_note": "Nguyên tắc fail-closed bảo vệ vườn cây.",
                }

            # 2b. Reject NaN, Infinity, or Non-numeric soil moisture
            if soil_moisture_pct is not None and (isinstance(soil_moisture_pct,bool) or not isinstance(soil_moisture_pct, (int, float)) or math.isnan(soil_moisture_pct) or math.isinf(soil_moisture_pct)):
                interlocks.append("INVALID_SENSOR_DATA")
                logger.warning(
                    f"[SafetyInterlock] Blocked pump turn-on: invalid soil moisture value '{soil_moisture_pct}'."
                )
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": (
                        f"KHÓA AN TOÀN NÔNG HỌC: Giá trị độ ẩm đất không hợp lệ ({soil_moisture_pct}). "
                        "Cảm biến có thể bị lỗi hoặc ngắt kết nối. Lệnh bị chặn."
                    ),
                    "interlocks_triggered": interlocks,
                    "safety_note": "Từ chối dữ liệu phi số/NaN/Infinity.",
                }

            # 2c. Physical boundaries (0% to 100%)
            if soil_moisture_pct is not None and (soil_moisture_pct < 0.0 or soil_moisture_pct > 100.0):
                interlocks.append("SENSOR_OUT_OF_BOUNDS")
                logger.warning(
                    f"[SafetyInterlock] Blocked pump turn-on: soil moisture {soil_moisture_pct}% outside physical bounds [0, 100]."
                )
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": (
                        f"KHÓA AN TOÀN NÔNG HỌC: Độ ẩm đất nằm ngoài phạm vi vật lý ({soil_moisture_pct}%). "
                        "Cảm biến đang báo giá trị bất thường. Lệnh bị chặn."
                    ),
                    "interlocks_triggered": interlocks,
                    "safety_note": "Ngăn ngừa kích hoạt dựa trên cảm biến lỗi.",
                }

            # 2d. Interlock A: Saturated Soil Moisture
            if soil_moisture_pct is not None and soil_moisture_pct >= cls.HIGH_SOIL_MOISTURE_THRESHOLD:
                interlocks.append("HIGH_SOIL_MOISTURE_LOCKOUT")
                logger.warning(
                    f"[SafetyInterlock] Blocked pump turn-on: soil moisture {soil_moisture_pct}% "
                    f">= {cls.HIGH_SOIL_MOISTURE_THRESHOLD}%."
                )
                return {
                    "allowed": False,
                    "status": "BLOCKED_INTERLOCK",
                    "reason": (
                        f"KHÓA AN TOÀN NÔNG HỌC: Độ ẩm đất hiện tại đang ở mức cao ({soil_moisture_pct:.1f}%). "
                        "Đã đạt ngưỡng khóa vận hành được cấu hình; chưa phải kết luận sinh học hoặc chẩn đoán bệnh. Lệnh bị chặn."
                    ),
                    "interlocks_triggered": interlocks,
                    "safety_note": "Ngăn ngừa úng nước rễ dứa.",
                }

            # 2e. Weather Interlock: Validate & Check Forecast Rain
            if forecast_rain_mm is None and not manual_request:
                return {'allowed':False,'status':'BLOCKED_INTERLOCK','reason':'Thiếu dự báo mưa đủ cửa sổ hôm nay và ngày mai (giờ Việt Nam); chưa cho phép bật bơm.',
                        'interlocks_triggered':['MISSING_WEATHER_DATA'],'safety_note':'Fail-closed; không dùng dự báo thiếu như 0 mm.'}
            if forecast_rain_mm is not None:
                if isinstance(forecast_rain_mm,bool) or not isinstance(forecast_rain_mm, (int, float)) or math.isnan(forecast_rain_mm) or math.isinf(forecast_rain_mm) or forecast_rain_mm < 0:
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
                            f"KHÓA AN TOÀN THỜI TIẾT: Tổng dự báo ({forecast_rain_mm:.1f} mm trong hôm nay và ngày mai, giờ Việt Nam). "
                            f"Hệ thống tự động kích hoạt chính sách hoãn tưới để tiết kiệm nước và tránh ngập úng. Lệnh bị chặn."
                        ),
                        "interlocks_triggered": interlocks,
                        "safety_note": "Tiết kiệm năng lượng và nguồn nước.",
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
