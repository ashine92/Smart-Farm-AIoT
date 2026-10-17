"""
Response Builder for Smart Farm AI Agent.
Constructs rich, structured Markdown answers from tool results and RAG evidence.
Includes citation validation via CitationGuardrail and guarantees final response generation
even when LLM synthesis fails.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from app.agents.execution_state import ExecutionContext
from app.guardrails.citation_guardrail import CitationGuardrail

logger = logging.getLogger(__name__)


class ResponseBuilder:
    """Builds and validates final agent responses."""

    @classmethod
    def build_irrigation_response(
        cls,
        data: Dict[str, Any],
        context: ExecutionContext,
    ) -> str:
        """Render FAO-56 irrigation recommendation."""
        target_date = data.get("target_date", "Hôm nay")
        decision_status = data.get("decision_status", "UNKNOWN")
        urgency = data.get("urgency", "NONE")
        rationale = data.get("rationale_vi", "")
        dr = data.get("root_zone_depletion_mm", 0.0)
        raw = data.get("readily_available_water_mm", 0.0)
        taw = data.get("total_available_water_mm", 0.0)
        ks = data.get("water_stress_coefficient_ks", 1.0)
        et0 = data.get("et0_mm_day", "N/A")
        etc = data.get("etc_mm_day", "N/A")
        rain_postpone = data.get("rain_postpone_applied", False)
        sensor_note = data.get("sensor_notes", "")
        quantity = data.get("quantity")
        action_items = data.get("action_items", [])

        status_badges = {
            "NO_IRRIGATION_NEEDED": "🟢 **CHƯA CẦN TƯỚI (Độ ẩm an toàn)**",
            "IRRIGATION_RECOMMENDED": "🟡 **KHUYẾN NGHỊ TƯỚI (Đạt ngưỡng RAW)**",
            "POSSIBLE_WATER_STRESS": "🔴 **CẢNH BÁO THIẾU NƯỚC (Cây đang stress Ks < 1.0)**",
            "POSSIBLE_EXCESS_WATER": "🔵 **ĐẤT THỪA NƯỚC / BÃ KHÍ (Nguy cơ úng rễ)**",
            "INSUFFICIENT_DATA": "⚠️ **THIẾU DỮ LIỆU ĐẦU VÀO**",
            "MODEL_ERROR": "❌ **LỖI MÔ HÌNH TÍNH TOÁN**",
        }
        status_label = status_badges.get(decision_status, f"ℹ️ **{decision_status}**")

        lines = [
            "### 🍍 Khuyến Nghị Tưới Tiêu FAO-56 – Cây Dứa MD2",
            f"**Khu vực:** `{context.farm_id or 'MD2_ZONE_01'}` | **Ngày đánh giá:** `{target_date}`",
            f"**Trạng thái quyết định:** {status_label}",
            f"**Mức độ khẩn cấp:** `{urgency}`\n",
            f"**Căn cứ nông học:** {rationale}\n",
            "#### 📊 Bảng Cân Bằng Nước Vùng Rễ (Root-Zone Water Balance)",
            "| Chỉ số FAO-56 | Ký hiệu | Giá trị | Đơn vị | Ý nghĩa nông học |",
            "|---|---|---|---|---|",
            f"| Suy giảm nước vùng rễ | **Dr** | `{dr:.1f}` | mm | Mức thâm hụt nước so với sức chứa ẩm đồng ruộng |",
            f"| Ngưỡng nước dễ tiêu | **RAW** | `{raw:.1f}` | mm | Ngưỡng bắt đầu kích hoạt tưới (p = 0.50) |",
            f"| Tổng lượng nước hữu dụng | **TAW** | `{taw:.1f}` | mm | Dung tích nước tối đa cây có thể khai thác |",
            f"| Hệ số stress nước | **Ks** | `{ks:.2f}` | - | 1.0 = Bình thường; < 1.0 = Cây bị stress nước |",
            f"| Bốc thoát hơi tham chiếu | **ET0** | `{et0}` | mm/ngày | Nhu cầu bốc thoát hơi mặt cỏ chuẩn FAO-56 |",
            f"| Nhu cầu nước cây dứa | **ETc** | `{etc}` | mm/ngày | Nhu cầu nước dứa MD2 (sinh lý CAM, Kc ~ 0.30 - 0.50) |",
        ]

        if quantity:
            net_d = quantity.get("net_depth_mm", 0.0)
            gross_d = quantity.get("gross_depth_mm", 0.0)
            vol_m3 = quantity.get("volume_m3")
            dur_min = quantity.get("duration_minutes")

            lines.extend([
                "\n#### 💧 Định Mức Lượng Nước Tưới",
                f"- **Độ sâu tưới tịnh (Net depth):** `{net_d:.1f} mm`",
                f"- **Độ sâu tưới thô (Gross depth):** `{gross_d:.1f} mm` (Hiệu suất tưới nhỏ giọt 85%)",
            ])
            if vol_m3 is not None:
                lines.append(f"- **Thể tích nước tưới:** `{vol_m3:.2f} m³` ({vol_m3 * 1000:.0f} lít)")
            if dur_min is not None:
                lines.append(f"- **Thời gian bật bơm ước tính:** `{dur_min:.0f} phút` ({dur_min / 60.0:.1f} giờ)")

        if rain_postpone:
            lines.append("\n⚡ **Chính sách tiết kiệm nước:** Đã tự động kích hoạt hoãn tưới nhờ có mưa dự báo.")

        if sensor_note:
            lines.append(f"\n📡 **Quan trắc cảm biến đất:** {sensor_note}")

        if action_items:
            lines.append("\n**📋 Hành động đề xuất:**")
            for it in action_items:
                lines.append(f"- {it}")

        lines.extend([
            "\n---",
            "> ⚠️ **NGUYÊN TẮC AN TOÀN:** Hệ thống là công cụ hỗ trợ ra quyết định. "
            "Tuyệt đối không tự động kích hoạt máy bơm. Người vận hành cần kiểm tra thực địa trước khi bật thiết bị."
        ])

        return "\n".join(lines)

    @classmethod
    def build_sensor_response(
        cls,
        data: Dict[str, Any],
        context: ExecutionContext,
    ) -> str:
        """Render sensor telemetry snapshot."""
        cleaned = data.get("cleaned_values", {})
        latest = data.get("latest_reading", {})
        flags = data.get("validation_flags", [])
        warnings = data.get("warnings", [])

        rec_at = latest.get("recorded_at") or latest.get("timestamp") or "N/A"
        labels = {
            "temperature": ("🌡️ Nhiệt độ không khí", "°C"),
            "air_temp": ("🌡️ Nhiệt độ không khí", "°C"),
            "humidity": ("💧 Độ ẩm không khí", "% RH"),
            "air_humidity": ("💧 Độ ẩm không khí", "% RH"),
            "soil_moisture": ("🌱 Độ ẩm đất", "%"),
            "soil_temp": ("🌡️ Nhiệt độ đất", "°C"),
            "ph": ("⚗️ pH đất", "pH"),
            "ec": ("⚡ Độ dẫn điện EC", "mS/cm"),
            "light": ("☀️ Cường độ ánh sáng", "lux"),
        }

        rows = []
        seen = set()
        for k, (lbl, unit) in labels.items():
            if k in cleaned and lbl not in seen:
                rows.append(f"| {lbl} | **{cleaned[k]}** {unit} |")
                seen.add(lbl)

        table = "\n".join(rows) if rows else "| Không có dữ liệu cảm biến | - |"

        warn_block = ""
        if warnings:
            warn_lines = "\n".join([f"> ⚠️ *{w}*" for w in warnings])
            warn_block = f"\n\n{warn_lines}"

        return (
            f"### 📊 Dữ Liệu Cảm Biến Nông Trại Đã Kiểm Định\n\n"
            f"⏰ **Thời điểm đo:** `{rec_at}`\n\n"
            f"| Cảm biến | Giá trị |\n"
            f"|---|---|\n"
            f"{table}"
            f"{warn_block}"
        )

    @classmethod
    def build_weather_response(
        cls,
        current_data: Optional[Dict[str, Any]],
        forecast_data: Optional[Dict[str, Any]],
        context: ExecutionContext,
    ) -> str:
        """Render weather analysis with measured vs forecast breakdown."""
        lines = ["### 🌤️ Phân Tích Khí Tượng Nông Trại"]

        if current_data:
            temp = current_data.get("temperature_c", "N/A")
            hum = current_data.get("humidity_pct", "N/A")
            rain = current_data.get("rainfall_mm", 0.0)
            wind = current_data.get("wind_speed_kmh", "N/A")
            cond = current_data.get("condition", "N/A")
            mode = current_data.get("data_mode", "MEASURED")

            lines.extend([
                f"\n#### 📍 Thời tiết hiện tại (Chế độ: `{mode}`)",
                f"| Chỉ số | Giá trị |",
                f"|---|---|",
                f"| Trạng thái | {cond} |",
                f"| 🌡️ Nhiệt độ không khí | **{temp}** °C |",
                f"| 💧 Độ ẩm không khí | **{hum}** % |",
                f"| 🌧️ Lượng mưa tức thời | **{rain}** mm |",
                f"| 💨 Tốc độ gió | **{wind}** km/h |",
            ])

        if forecast_data:
            days = forecast_data.get("forecast_days", [])
            rain_48h = forecast_data.get("forecast_rain_48h_mm", 0.0)
            lines.extend([
                f"\n#### 📅 Dự Báo Khí Tượng 5 Ngày Tới (Mưa 48h: ~{rain_48h:.1f} mm)",
                "| Ngày / Giờ | Nhiệt độ | Độ ẩm | Mưa | Trạng thái |",
                "|---|---|---|---|---|",
            ])
            for d in days[:5]:
                dt = d.get("datetime") or d.get("day") or "?"
                t_min = d.get("temp_min", "?")
                t_max = d.get("temp_max", "?")
                h = d.get("humidity", "?")
                rp = d.get("rain_prob", d.get("rain_probability", "0"))
                c = d.get("condition", "-")
                lines.append(f"| {dt} | {t_min}-{t_max}°C | {h}% | {rp}% | {c} |")

        return "\n".join(lines)

    @classmethod
    def build_rag_response(
        cls,
        evidence_chunks: List[Dict[str, Any]],
        llm_answer: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> str:
        """Synthesize response from RAG evidence with citation verification."""
        if not evidence_chunks:
            return (
                "⚠️ **Cơ sở tri thức hiện tại chưa có tài liệu kiểm chứng** cho câu hỏi này.\n"
                "Hệ thống tuân thủ nguyên tắc không bịa đặt nguồn khoa học. "
                "Vui lòng bổ sung thêm thông tin hoặc tham khảo chuyên gia nông nghiệp."
            )

        if llm_answer and llm_answer.strip():
            # Run CitationGuardrail
            verification = CitationGuardrail.verify_citations(llm_answer, evidence_chunks)
            if not verification["is_grounded"]:
                logger.warning(
                    f"Hallucinated citations detected and sanitized: {verification['hallucinated_citations']}"
                )
            return verification["sanitized_response"]

        # Deterministic Fallback if LLM output is empty
        citations = []
        body_parts = []
        for c in evidence_chunks[:3]:
            title = c.get("title", "Tài liệu")
            sec = f" (Mục: {c.get('section')})" if c.get("section") else ""
            content = c.get("content", "")
            citations.append(f"- **{title}**{sec}")
            body_parts.append(f"> {content}")

        return (
            f"### 📚 Thông Tin Khoa Học Trích Xuất Từ Cơ Sở Tri Thức\n\n"
            + "\n\n".join(body_parts)
            + "\n\n**Nguồn trích dẫn kiểm chứng:**\n"
            + "\n".join(citations)
        )

    @classmethod
    def build_iot_response(
        cls,
        data: Dict[str, Any],
        context: ExecutionContext,
    ) -> str:
        """Render actuation or confirmation response."""
        status = data.get("status")
        if status == "pending_confirmation":
            prompt = data.get("confirmation_prompt", "Cần xác nhận hành động.")
            tag = data.get("action_required_tag", "")
            return f"### ⚠️ Yêu Cầu Xác Nhận Điều Khiển\n\n{prompt}\n\n{tag}"
        elif status == "executed":
            msg = data.get("message", "Đã thực hiện thành công.")
            return f"### ✅ Điều Khiển Phần Cứng Thành Công\n\n{msg}\n\n*Thiết bị đã ghi nhận phản hồi (ACK).*"
        else:
            msg = data.get("message", "Thao tác đã được ghi nhận.")
            return f"ℹ️ {msg}"
