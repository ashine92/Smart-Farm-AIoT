"""
Unit and Integration Tests for FAO-56 Irrigation Decision Support.

Covers:
1. Scientific formulas (Ra, Rs Hargreaves, ea, es)
2. Parameter validation (CropParameters, SoilParameters)
3. FAO56IrrigationService calculations & error handling
4. IrrigationDecisionService logic & edge cases
5. MCP Tool calling (irrigation.analyze_need)
6. Agent IntentRouter and Handlers integration
"""

import math
from datetime import date, timedelta
import pytest

from app.agents.handlers import handle_irrigation_analysis
from app.agents.intent_router import Intent, IntentRouter, Lane
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.mcp.tools.irrigation_tool import analyze_irrigation_need
from app.services.irrigation import (
    CalibrationStatus,
    CropParameters,
    DailyWeatherRecord,
    DataSourceType,
    DecisionStatus,
    FAO56DailyResult,
    FAO56IrrigationService,
    ForecastRainfallInput,
    InsufficientSoilDataError,
    InsufficientWeatherDataError,
    IrrigationDecisionService,
    IrrigationQuantity,
    IrrigationRecommendation,
    IrrigationSystemParameters,
    SensorObservationInput,
    SoilParameters,
    UrgencyLevel,
    WeatherInputDataset,
    compute_extraterrestrial_radiation_ra,
    estimate_actual_vapor_pressure_ea,
    estimate_solar_radiation_hargreaves,
    get_default_md2_parameters,
    saturation_vapor_pressure,
)


# ===========================================================================
# 1. Scientific Formulas Tests
# ===========================================================================
class TestScientificFormulas:
    def test_compute_extraterrestrial_radiation_ra_equator(self):
        """At 10°N (Vietnam), Ra should be positive and typically between 25-40 MJ/m²/day."""
        ra = compute_extraterrestrial_radiation_ra(latitude_deg=10.82, doy=100)
        assert ra > 20.0
        assert ra < 45.0

    def test_saturation_vapor_pressure(self):
        """Test FAO-56 Eq. 11 for standard temperatures."""
        # At 0°C -> 0.6108 kPa
        es_0 = saturation_vapor_pressure(0.0)
        assert pytest.approx(es_0, rel=1e-3) == 0.6108

        # At 20°C -> approx 2.338 kPa
        es_20 = saturation_vapor_pressure(20.0)
        assert pytest.approx(es_20, rel=1e-2) == 2.338

        # At 30°C -> approx 4.246 kPa
        es_30 = saturation_vapor_pressure(30.0)
        assert pytest.approx(es_30, rel=1e-2) == 4.246

    def test_estimate_solar_radiation_hargreaves(self):
        """Test FAO-56 Eq. 50 Rs estimation from temperature difference."""
        rs = estimate_solar_radiation_hargreaves(
            latitude_deg=10.82, doy=100, tmax_c=32.0, tmin_c=24.0, krs=0.16
        )
        assert rs > 5.0
        assert rs < 35.0

    def test_estimate_actual_vapor_pressure_ea(self):
        """Test FAO-56 vapor pressure from RH or Tmin."""
        # Using RHmax & RHmin
        ea1 = estimate_actual_vapor_pressure_ea(
            tmax_c=30.0, tmin_c=20.0, rhmax_pct=90.0, rhmin_pct=60.0
        )
        assert ea1 > 1.0
        assert ea1 < 4.0

        # Using mean RH
        ea2 = estimate_actual_vapor_pressure_ea(
            tmax_c=30.0, tmin_c=20.0, rhmean_pct=75.0
        )
        assert ea2 > 1.0

        # Fallback to Tmin (100% dewpoint approximation)
        ea3 = estimate_actual_vapor_pressure_ea(tmax_c=30.0, tmin_c=20.0)
        assert pytest.approx(ea3, rel=1e-2) == saturation_vapor_pressure(20.0)


# ===========================================================================
# 2. Parameters & Provenance Tests
# ===========================================================================
class TestCropParameters:
    def test_default_md2_parameters(self):
        crop, soil = get_default_md2_parameters()

        # Provenance checks
        assert crop.crop_name == "Pineapple"
        assert crop.cultivar == "MD2"
        assert crop.Kcm_mid.value == 0.30
        assert crop.Kcb_mid.value == 0.25
        assert crop.pbase.value == 0.50
        assert crop.Zrini.value == 0.15
        assert crop.Zrmax.value == 0.30

        # Soil parameters
        assert soil.thetaFC.value == 0.30
        assert soil.thetaWP.value == 0.15
        assert soil.thetaFC.value > soil.thetaWP.value

        # Calibration status check
        assert crop.get_overall_calibration_status() in [
            CalibrationStatus.ASSUMED.value,
            CalibrationStatus.LITERATURE_REFERENCE.value,
        ]

    def test_summary_dictionary_provenance(self):
        crop, soil = get_default_md2_parameters()
        crop_summary = crop.to_summary_dict()

        assert "parameters" in crop_summary
        assert "Kcm_mid" in crop_summary["parameters"]
        assert crop_summary["parameters"]["Kcm_mid"]["status"] == "LITERATURE_REFERENCE"
        assert "FAO-56" in crop_summary["parameters"]["Kcm_mid"]["source"]

    def test_invalid_soil_raises(self):
        soil = SoilParameters()
        soil.thetaFC.value = 0.10
        soil.thetaWP.value = 0.20  # FC <= WP invalid!

        svc = FAO56IrrigationService()
        records = [
            DailyWeatherRecord(date=date(2026, 10, 1), tmax_c=30.0, tmin_c=20.0)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)

        with pytest.raises(InsufficientSoilDataError):
            svc.calculate(ds, soil_params=soil)


# ===========================================================================
# 3. Calculation Service Tests
# ===========================================================================
class TestFAO56IrrigationService:
    def test_empty_weather_dataset_raises(self):
        svc = FAO56IrrigationService()
        ds = WeatherInputDataset(latitude=10.82, records=[])
        with pytest.raises(InsufficientWeatherDataError):
            svc.calculate(ds)

    def test_calculation_with_srad_estimation(self):
        svc = FAO56IrrigationService()
        start = date(2026, 10, 1)
        records = [
            DailyWeatherRecord(
                date=start + timedelta(days=i),
                tmax_c=33.0,
                tmin_c=25.0,
                rhmean_pct=75.0,
                wind_speed_m_s=2.0,
                rain_mm=0.0,
            )
            for i in range(5)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)
        out = svc.calculate(ds, allow_srad_estimation=True)

        assert out.status == "PARTIAL_ESTIMATED"
        assert len(out.daily_results) == 5
        latest = out.latest_result
        assert latest is not None
        assert latest.et0_mm_day.value > 0.0
        assert latest.etc_mm_day.value > 0.0
        assert latest.taw_mm.value > 0.0
        assert latest.raw_mm.value > 0.0
        assert latest.dr_mm.value >= 0.0
        assert latest.ks.value <= 1.0


# ===========================================================================
# 4. Decision Logic Service Tests
# ===========================================================================
class TestIrrigationDecisionService:
    @pytest.fixture
    def setup_services(self):
        calc_svc = FAO56IrrigationService()
        dec_svc = IrrigationDecisionService()
        return calc_svc, dec_svc

    def test_no_irrigation_needed_when_wet(self, setup_services):
        calc_svc, dec_svc = setup_services
        start = date(2026, 10, 1)
        # Wet scenario: regular rain keeps Dr low
        records = [
            DailyWeatherRecord(
                date=start + timedelta(days=i),
                tmax_c=30.0,
                tmin_c=24.0,
                rain_mm=10.0 if i % 2 == 0 else 2.0,
            )
            for i in range(5)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)
        fao_out = calc_svc.calculate(ds)
        rec = dec_svc.evaluate(fao_out)

        assert rec.decision_status in [
            DecisionStatus.NO_IRRIGATION_NEEDED,
            DecisionStatus.POSSIBLE_EXCESS_WATER,
        ]
        assert rec.urgency == UrgencyLevel.NONE

    def test_irrigation_recommended_when_depleted(self, setup_services):
        calc_svc, dec_svc = setup_services
        start = date(2026, 10, 1)
        # 14 days dry spell -> depletion should exceed RAW
        records = [
            DailyWeatherRecord(
                date=start + timedelta(days=i),
                tmax_c=34.0,
                tmin_c=25.0,
                wind_speed_m_s=3.0,
                rain_mm=0.0,
            )
            for i in range(14)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)
        fao_out = calc_svc.calculate(ds)
        sys_params = IrrigationSystemParameters(irrigated_area_m2=1000.0, flow_rate_m3_per_hour=5.0)
        rec = dec_svc.evaluate(fao_out, system_params=sys_params)

        assert rec.decision_status in [
            DecisionStatus.IRRIGATION_RECOMMENDED,
            DecisionStatus.POSSIBLE_WATER_STRESS,
        ]
        assert rec.urgency in [UrgencyLevel.MEDIUM, UrgencyLevel.HIGH]
        assert rec.irrigation_quantity is not None
        assert rec.irrigation_quantity.net_depth_mm > 0
        assert rec.irrigation_quantity.volume_m3 is not None
        assert rec.irrigation_quantity.duration_minutes is not None

    def test_rain_postponement_logic(self, setup_services):
        calc_svc, dec_svc = setup_services
        start = date(2026, 10, 1)
        records = [
            DailyWeatherRecord(
                date=start + timedelta(days=i),
                tmax_c=34.0,
                tmin_c=25.0,
                rain_mm=0.0,
            )
            for i in range(10)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)
        fao_out = calc_svc.calculate(ds)

        # Imminent rain forecast (15mm with 80% probability)
        forecast = ForecastRainfallInput(
            forecast_days=2,
            total_rain_forecast_mm=25.0,
            rain_probability_pct=85.0,
        )
        rec = dec_svc.evaluate(fao_out, forecast=forecast)

        assert rec.rain_postpone_applied is True
        assert rec.decision_status == DecisionStatus.NO_IRRIGATION_NEEDED

    def test_sensor_conflict_detection(self, setup_services):
        calc_svc, dec_svc = setup_services
        start = date(2026, 10, 1)
        records = [
            DailyWeatherRecord(
                date=start + timedelta(days=i),
                tmax_c=34.0,
                tmin_c=25.0,
                rain_mm=0.0,
            )
            for i in range(10)
        ]
        ds = WeatherInputDataset(latitude=10.82, records=records)
        fao_out = calc_svc.calculate(ds)

        # Model expects dry soil, but sensor reports 35% VWC (saturation)
        sensor = SensorObservationInput(
            soil_moisture_vwc_pct=35.0,
            sensor_status="ONLINE",
        )
        rec = dec_svc.evaluate(fao_out, sensor=sensor)

        assert rec.sensor_conflict_detected is True
        assert any("mâu thuẫn" in w.lower() for w in rec.warnings)


# ===========================================================================
# 5. MCP Tool Calling & Registration Tests
# ===========================================================================
class TestIrrigationTool:
    @pytest.mark.asyncio
    async def test_tool_registration(self):
        register_all_tools()
        tool = tool_registry.get_tool("irrigation.analyze_need")
        assert tool is not None
        assert "dứa MD2" in tool.description

    @pytest.mark.asyncio
    async def test_analyze_irrigation_need_execution(self, irrigation_tool_environment):
        res = await analyze_irrigation_need(
            plot_id="MD2_ZONE_01",
            include_forecast=True,
            simulated_days=5,
        )
        assert res.isError is False
        assert len(res.content) == 1
        import json
        data = json.loads(res.content[0]["text"])

        assert "recommendation" in data
        assert "latest_daily_water_balance" in data
        assert "scientific_disclaimer" in data
        assert data["plot_id"] == "MD2_ZONE_01"


# ===========================================================================
# 6. IntentRouter & Handler Agent Tests
# ===========================================================================
class TestIntentRoutingAndHandler:
    def test_intent_router_vietnamese_queries(self):
        queries = [
            "Hôm nay vườn dứa MD2 khu A có cần tưới không?",
            "Có cần tưới nước cho dứa không?",
            "Tư vấn tưới vườn dứa khu B",
            "Khuyến nghị tưới nước cho dứa",
            "Kiểm tra nhu cầu tưới dứa MD2",
            "Lập lịch tưới cho dứa",
            "Cân bằng nước FAO-56 hôm nay",
            "Cây dứa có bị thiếu nước không?",
        ]
        for q in queries:
            r = IntentRouter.route(q)
            assert r.intent == Intent.IRRIGATION_ANALYSIS, f"Failed on query: '{q}'"
            assert r.lane == Lane.SIMPLE

    def test_intent_router_zone_extraction(self):
        r = IntentRouter.route("Hôm nay vườn dứa khu A có cần tưới không?")
        assert r.intent == Intent.IRRIGATION_ANALYSIS
        assert r.entities.get("plot_id") == "MD2_ZONE_A"

        r2 = IntentRouter.route("Tư vấn tưới lô 2")
        assert r2.intent == Intent.IRRIGATION_ANALYSIS
        assert r2.entities.get("plot_id") == "MD2_ZONE_2"

    @pytest.mark.asyncio
    async def test_handle_irrigation_analysis(self, irrigation_tool_environment):
        register_all_tools()
        r = IntentRouter.route("Hôm nay vườn dứa MD2 khu A có cần tưới không?")
        handler_res = await handle_irrigation_analysis(
            route=r,
            farm_id=irrigation_tool_environment,
        )
        assert handler_res.status == "success"
        assert 'Phân tích tưới ngày' in handler_res.response
        assert 'Gợi ý từ mô hình' in handler_res.response
        assert handler_res.data['recommendation']['decision_status']
        assert handler_res.trace[0]['tool'] == 'irrigation.analyze_need'



@pytest.fixture
def irrigation_tool_environment(monkeypatch):
    """Real FAO calculation with explicit authorized farm and weather fixtures; no offline invention."""
    from uuid import UUID, uuid4
    from unittest.mock import AsyncMock
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    farm_id = UUID('11497658-c7a1-43a8-a1f2-a973af705370')
    token = current_tool_context.set(ToolExecutionContext(user_id=uuid4(),user_role='ADMIN',permissions={'irrigation.view'},active_farm_id=farm_id,allowed_farm_ids={farm_id}))
    profile = {'found':True,'has_coordinates':True,'farm_id':str(farm_id),'name':'Fixture farm','latitude':10.82,'longitude':106.6,'elevation_m':10,'area_m2':1000,'crop_type':'pineapple'}
    records = [DailyWeatherRecord(date=date.today()-timedelta(days=4-i),tmax_c=32,tmin_c=24,rhmean_pct=75,wind_speed_m_s=2,rain_mm=0,source_notes='Explicit test weather fixture') for i in range(5)]
    dataset = WeatherInputDataset(latitude=10.82,elevation_m=10,records=records)
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._get_farm_profile',AsyncMock(return_value=profile))
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._fetch_weather_dataset',AsyncMock(return_value=(dataset,None,'TEST_FIXTURE')))
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._get_recent_sensor_observation',AsyncMock(return_value=None))
    async def execute(name,args,**kwargs):
        assert name in ('irrigation.analyze_need','irrigation.calculate_balance')
        return await analyze_irrigation_need(**args)
    monkeypatch.setattr(tool_registry,'execute',AsyncMock(side_effect=execute))
    yield str(farm_id)
    current_tool_context.reset(token)
