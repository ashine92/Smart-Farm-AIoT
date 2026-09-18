"""
Regression test for Deterministic Intent Router.
Tests all predefined queries for correct routing.

Run: python -m pytest backend/tests/test_intent_router.py -v
"""

import pytest
from app.agents.intent_router import IntentRouter, Intent, Lane


# ====================================================================
# REGRESSION TEST SET (100% target)
# ====================================================================

class TestWeatherRouting:
    """Weather queries must route to CURRENT_WEATHER or WEATHER_FORECAST."""

    def test_thoi_tiet_hom_nay(self):
        r = IntentRouter.route("thời tiết hôm nay")
        assert r.intent == Intent.CURRENT_WEATHER
        assert r.lane == Lane.SIMPLE

    def test_dang_mua_hay_nang(self):
        r = IntentRouter.route("đang mưa hay nắng?")
        assert r.intent == Intent.CURRENT_WEATHER
        assert r.lane == Lane.SIMPLE

    def test_du_bao_3_ngay(self):
        r = IntentRouter.route("dự báo thời tiết 3 ngày tới có mưa không?")
        assert r.intent == Intent.WEATHER_FORECAST
        assert r.lane == Lane.SIMPLE

    def test_co_mua_khong(self):
        r = IntentRouter.route("hôm nay có mưa không?")
        assert r.intent == Intent.CURRENT_WEATHER

    def test_weather_english(self):
        r = IntentRouter.route("weather today")
        assert r.intent == Intent.CURRENT_WEATHER


class TestTelemetryRouting:
    """Telemetry queries must route to LATEST_TELEMETRY."""

    def test_nhiet_do_dat(self):
        r = IntentRouter.route("nhiệt độ đất hiện tại")
        assert r.intent == Intent.LATEST_TELEMETRY
        assert r.lane == Lane.SIMPLE

    def test_do_am_dat(self):
        r = IntentRouter.route("độ ẩm đất hiện tại")
        assert r.intent == Intent.LATEST_TELEMETRY

    def test_nhiet_do_va_do_am_dat(self):
        r = IntentRouter.route("nhiệt độ và độ ẩm đất hiện tại ở nông trại là bao nhiêu?")
        assert r.intent == Intent.LATEST_TELEMETRY

    def test_cam_bien_dat(self):
        r = IntentRouter.route("cảm biến đất hiện tại")
        assert r.intent == Intent.LATEST_TELEMETRY

    def test_sensor_data(self):
        r = IntentRouter.route("sensor data")
        assert r.intent == Intent.LATEST_TELEMETRY


class TestDeviceRouting:
    """Device queries must route to DEVICE_LIST or DEVICE_STATE."""

    def test_liet_ke_thiet_bi(self):
        r = IntentRouter.route("liệt kê các thiết bị")
        assert r.intent == Intent.DEVICE_LIST
        assert r.lane == Lane.SIMPLE

    def test_liet_ke_bom_quat(self):
        r = IntentRouter.route("liệt kê thiết bị bơm và quạt trong nhà màng")
        assert r.intent == Intent.DEVICE_LIST

    def test_trang_thai_den_so_1(self):
        r = IntentRouter.route("trạng thái đèn chiếu sáng số 1")
        assert r.intent == Intent.DEVICE_STATE
        assert r.entities.get("device_type") == "light"
        assert r.entities.get("device_identifier") == "1"

    def test_den_so_1_bat_khong(self):
        r = IntentRouter.route("đèn số 1 bật không?")
        assert r.intent == Intent.DEVICE_STATE
        assert r.entities.get("device_type") == "light"
        assert r.entities.get("device_identifier") == "1"

    def test_den_1_hien_trang_thai(self):
        r = IntentRouter.route("đèn 1 hiện trạng thái gì?")
        assert r.intent == Intent.DEVICE_STATE
        assert r.entities.get("device_type") == "light"

    def test_bom_so_1(self):
        r = IntentRouter.route("trạng thái Bơm số 1")
        assert r.intent == Intent.DEVICE_STATE
        assert r.entities.get("device_type") == "pump"
        assert r.entities.get("device_identifier") == "1"


class TestAlarmRouting:
    """Alarm queries must route to ALARM_RECENT."""

    def test_canh_bao_sau_benh(self):
        r = IntentRouter.route("có cảnh báo sâu bệnh gần đây không?")
        assert r.intent == Intent.ALARM_RECENT
        assert r.lane == Lane.SIMPLE

    def test_kiem_tra_canh_bao(self):
        r = IntentRouter.route("kiểm tra cảnh báo hôm qua")
        assert r.intent == Intent.ALARM_RECENT


class TestKnowledgeRouting:
    """Knowledge queries must route to KNOWLEDGE_SEARCH."""

    def test_trieu_chung_wilt(self):
        r = IntentRouter.route("triệu chứng bệnh Wilt trên dứa")
        assert r.intent == Intent.KNOWLEDGE_SEARCH
        assert r.lane == Lane.KNOWLEDGE

    def test_cach_phong_fusarium(self):
        r = IntentRouter.route("cách phòng bệnh Fusarium")
        assert r.intent == Intent.KNOWLEDGE_SEARCH

    def test_dieu_kien_sinh_truong(self):
        r = IntentRouter.route("điều kiện sinh trưởng dứa MD2")
        assert r.intent == Intent.KNOWLEDGE_SEARCH

    def test_khoang_cach_trong(self):
        r = IntentRouter.route("khoảng cách trồng dứa theo VietGAP")
        assert r.intent == Intent.KNOWLEDGE_SEARCH

    def test_huong_dan_ky_thuat(self):
        r = IntentRouter.route("hướng dẫn kỹ thuật canh tác dứa")
        assert r.intent == Intent.KNOWLEDGE_SEARCH


class TestActionRouting:
    """Action queries must route to GENERATE_QR or GENERATE_REPORT."""

    def test_tao_ma_qr_bom(self):
        r = IntentRouter.route("tạo mã QR cho Bơm số 1")
        assert r.intent == Intent.GENERATE_QR
        assert r.lane == Lane.SIMPLE
        assert r.entities.get("device_type") == "pump"
        assert r.entities.get("device_identifier") == "1"

    def test_tao_bao_cao(self):
        r = IntentRouter.route("tạo và lưu một báo cáo tổng kết tình hình sâu bệnh tuần qua")
        assert r.intent == Intent.GENERATE_REPORT

    def test_generate_qr(self):
        r = IntentRouter.route("sinh mã QR cho thiết bị đèn số 2")
        assert r.intent == Intent.GENERATE_QR


class TestUnsupportedRouting:
    """Unsupported queries must route correctly."""

    def test_du_bao_san_luong(self):
        r = IntentRouter.route("dự báo sản lượng dứa vụ tới")
        assert r.intent == Intent.YIELD_FORECAST
        assert r.lane == Lane.SIMPLE  # handler will check capability


class TestSemanticDisambiguation:
    """Queries with overlapping keywords must be routed correctly."""

    def test_nhiet_do_ngoai_troi(self):
        """'nhiệt độ ngoài trời' → CURRENT_WEATHER, not TELEMETRY."""
        r = IntentRouter.route("nhiệt độ ngoài trời hiện tại")
        assert r.intent == Intent.CURRENT_WEATHER

    def test_nhiet_do_dat_sensor(self):
        """'nhiệt độ đất' → LATEST_TELEMETRY, not WEATHER."""
        r = IntentRouter.route("nhiệt độ đất hiện tại")
        assert r.intent == Intent.LATEST_TELEMETRY

    def test_benh_not_rag_when_qr(self):
        """QR query should not trigger RAG even with overlapping words."""
        r = IntentRouter.route("tạo mã QR cho thiết bị")
        assert r.intent == Intent.GENERATE_QR

    def test_bao_cao_not_rag(self):
        """Report generation should not route to RAG."""
        r = IntentRouter.route("tạo báo cáo sâu bệnh")
        assert r.intent == Intent.GENERATE_REPORT


class TestCrossContaminationSequence:
    """Simulate sequential queries in the same session.
    Verify that routing is stateless (no cross-turn contamination)."""

    def test_sequential_7_queries(self):
        """The 7-query regression sequence from the spec."""
        queries_expected = [
            ("thời tiết hôm nay", Intent.CURRENT_WEATHER),
            ("triệu chứng bệnh Wilt", Intent.KNOWLEDGE_SEARCH),
            ("tạo mã QR cho Bơm số 1", Intent.GENERATE_QR),
            ("trạng thái đèn số 1", Intent.DEVICE_STATE),
            ("khoảng cách trồng dứa theo VietGAP", Intent.KNOWLEDGE_SEARCH),
            ("nhiệt độ và độ ẩm đất hiện tại", Intent.LATEST_TELEMETRY),
            ("cảnh báo sâu bệnh gần đây", Intent.ALARM_RECENT),
        ]

        for query, expected_intent in queries_expected:
            r = IntentRouter.route(query)
            assert r.intent == expected_intent, (
                f"Query '{query}' expected {expected_intent.value} "
                f"but got {r.intent.value}"
            )


class TestGeneralChat:
    """Unrecognized queries should fall back to GENERAL_CHAT."""

    def test_xin_chao(self):
        r = IntentRouter.route("xin chào")
        assert r.intent == Intent.GENERAL_CHAT
        assert r.lane == Lane.CHAT

    def test_empty_query(self):
        r = IntentRouter.route("")
        assert r.intent == Intent.GENERAL_CHAT

    def test_random_text(self):
        r = IntentRouter.route("abc xyz 123")
        assert r.intent == Intent.GENERAL_CHAT
