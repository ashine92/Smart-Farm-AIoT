"""
Unit tests for FAO-56 Penman-Monteith Reference Evapotranspiration & Irrigation PoC.
Tests mathematical correctness against FAO-56 standards and verified reference points.
"""

import math
import pytest

try:
    from backend.app.irrigation.fao56 import (
        ConfidenceLevel,
        SoilWaterStatus,
        ET0Result,
        ETcResult,
        SoilWaterBalance,
        saturation_vapour_pressure,
        slope_saturation_vapour_pressure,
        atmospheric_pressure,
        psychrometric_constant,
        actual_vapour_pressure_from_rh,
        actual_vapour_pressure_from_rh_mean,
        inverse_relative_distance_earth_sun,
        solar_declination,
        sunset_hour_angle,
        extraterrestrial_radiation,
        daylight_hours,
        estimate_solar_radiation_angstrom,
        estimate_solar_radiation_from_temperature,
        clear_sky_radiation,
        net_shortwave_radiation,
        net_longwave_radiation,
        wind_speed_at_2m,
        calculate_et0,
        get_kc,
        calculate_etc,
        calculate_taw,
        calculate_raw,
        update_water_balance,
        evaluate_irrigation_need,
        PINEAPPLE_KC,
        MD2_PARAMETERS,
    )
except ImportError:
    from app.irrigation.fao56 import (
        ConfidenceLevel,
        SoilWaterStatus,
        ET0Result,
        ETcResult,
        SoilWaterBalance,
        saturation_vapour_pressure,
        slope_saturation_vapour_pressure,
        atmospheric_pressure,
        psychrometric_constant,
        actual_vapour_pressure_from_rh,
        actual_vapour_pressure_from_rh_mean,
        inverse_relative_distance_earth_sun,
        solar_declination,
        sunset_hour_angle,
        extraterrestrial_radiation,
        daylight_hours,
        estimate_solar_radiation_angstrom,
        estimate_solar_radiation_from_temperature,
        clear_sky_radiation,
        net_shortwave_radiation,
        net_longwave_radiation,
        wind_speed_at_2m,
        calculate_et0,
        get_kc,
        calculate_etc,
        calculate_taw,
        calculate_raw,
        update_water_balance,
        evaluate_irrigation_need,
        PINEAPPLE_KC,
        MD2_PARAMETERS,
    )


class TestFAO56AuxiliaryEquations:
    """Test standard FAO-56 auxiliary equations against known physical values."""

    def test_saturation_vapour_pressure(self):
        # FAO-56 Table 2.1: At 0°C -> 0.611 kPa, at 20°C -> 2.338 kPa, at 30°C -> 4.246 kPa
        assert saturation_vapour_pressure(0.0) == pytest.approx(0.6108, rel=1e-3)
        assert saturation_vapour_pressure(20.0) == pytest.approx(2.338, rel=1e-2)
        assert saturation_vapour_pressure(30.0) == pytest.approx(4.246, rel=1e-2)

    def test_slope_saturation_vapour_pressure(self):
        # Slope Δ at 20°C is ~0.145 kPa/°C
        delta_20 = slope_saturation_vapour_pressure(20.0)
        assert 0.14 <= delta_20 <= 0.15

    def test_atmospheric_pressure_and_psychrometric(self):
        # Sea level: ~101.3 kPa, gamma ~0.067 kPa/°C
        p_0 = atmospheric_pressure(0.0)
        assert p_0 == pytest.approx(101.3, rel=1e-3)
        gamma_0 = psychrometric_constant(p_0)
        assert gamma_0 == pytest.approx(0.0673, rel=1e-2)

        # 1800m elevation: ~81.8 kPa
        p_1800 = atmospheric_pressure(1800.0)
        assert p_1800 == pytest.approx(81.8, rel=2e-2)

    def test_actual_vapour_pressure(self):
        # Tmin=15, Tmax=25, RHmin=40%, RHmax=80%
        ea = actual_vapour_pressure_from_rh(15.0, 25.0, 40.0, 80.0)
        # e°(15) ≈ 1.705, e°(25) ≈ 3.168
        # ea = (1.705*0.8 + 3.168*0.4) / 2 = (1.364 + 1.267) / 2 = 1.315 kPa
        assert ea == pytest.approx(1.315, rel=1e-2)

        # Using mean RH
        ea_mean = actual_vapour_pressure_from_rh_mean(15.0, 25.0, 60.0)
        assert ea_mean > 0

    def test_solar_geometry(self):
        # Day 15 (Jan 15) at 10°N latitude (typical Southern Vietnam latitude)
        dr = inverse_relative_distance_earth_sun(15)
        assert 1.0 < dr < 1.04

        decl = solar_declination(15)
        assert decl < 0  # Northern hemisphere winter

        Ra = extraterrestrial_radiation(10.0, 15)
        # In tropics in Jan, Ra is ~32-35 MJ/m²/day
        assert 30.0 < Ra < 36.0

        N = daylight_hours(10.0, 15)
        assert 11.0 < N < 12.0

    def test_wind_adjustment(self):
        # Wind at 10m is 3.0 m/s -> at 2m should be less (~2.25 m/s)
        u2 = wind_speed_at_2m(3.0, 10.0)
        assert 2.0 < u2 < 2.5
        # Wind at 2m is unchanged
        assert wind_speed_at_2m(3.0, 2.0) == pytest.approx(3.0, rel=1e-2)


class TestET0PenmanMonteith:
    """Test full Penman-Monteith ET0 calculation with various input combinations."""

    def test_standard_tropical_conditions(self):
        # Typical tropical day (e.g., Hau Giang / Tien Giang pineapple farm)
        # Tmin=24, Tmax=33, RHmin=60, RHmax=90, wind=2.0 m/s, Rs=20 MJ/m2/day
        res = calculate_et0(
            T_min=24.0,
            T_max=33.0,
            RH_min=60.0,
            RH_max=90.0,
            wind_speed=2.0,
            wind_height=2.0,
            Rs=20.0,
            latitude=10.0,
            elevation=5.0,
            day_of_year=120,
        )
        assert isinstance(res, ET0Result)
        # Tropical ET0 under these conditions is typically 3.5 to 5.5 mm/day
        assert 3.5 <= res.et0_mm_day <= 6.0
        assert res.delta > 0
        assert res.gamma > 0
        assert res.Rn > 0
        assert res.confidence == ConfidenceLevel.ESTIMATED

    def test_fallback_when_solar_radiation_missing(self):
        # Missing Rs should fallback to Hargreaves temperature-based radiation estimation
        res = calculate_et0(
            T_min=22.0,
            T_max=32.0,
            RH_mean=75.0,
            wind_speed=1.8,
            latitude=10.0,
            elevation=10.0,
            day_of_year=180,
        )
        assert res.et0_mm_day > 0
        assert res.confidence == ConfidenceLevel.ASSUMPTION
        assert any("Hargreaves" in w for w in res.warnings)

    def test_input_validation_swapped_temp(self):
        # T_min > T_max should swap and log warning
        res = calculate_et0(
            T_min=32.0,
            T_max=22.0,
            RH_mean=70.0,
            Rs=18.0,
            latitude=10.0,
            day_of_year=100,
        )
        assert res.T_mean == pytest.approx(27.0, rel=1e-2)
        assert any("swapped" in w for w in res.warnings)


class TestPineappleCropETc:
    """Test MD2 / Pineapple crop coefficients and ETc calculation."""

    def test_pineapple_stages_kc(self):
        assert get_kc("initial") == 0.50
        assert get_kc("development") == 0.40
        assert get_kc("mid_season") == 0.30
        assert get_kc("late_season") == 0.30

    def test_invalid_stage_raises_value_error(self):
        with pytest.raises(ValueError):
            get_kc("flowering_nonexistent")

    def test_etc_calculation(self):
        # ET0 = 5.0 mm/day, Kc = 0.30 (mid-season CAM crop)
        # ETc = 1.50 mm/day
        etc_res = calculate_etc(et0=5.0, kc=0.30, growth_stage="mid_season")
        assert isinstance(etc_res, ETcResult)
        assert etc_res.etc_mm_day == 1.50
        assert etc_res.confidence == ConfidenceLevel.ASSUMPTION


class TestSoilWaterBalanceAndIrrigation:
    """Test root-zone soil water balance and irrigation trigger logic."""

    def test_taw_and_raw(self):
        # Sandy loam: theta_fc = 0.22, theta_wp = 0.10, Zr = 0.5m
        # TAW = 1000 * (0.22 - 0.10) * 0.5 = 60.0 mm
        taw = calculate_taw(theta_fc=0.22, theta_wp=0.10, Zr=0.5)
        assert taw == pytest.approx(60.0, rel=1e-2)

        # Depletion fraction p = 0.40 for pineapple
        # RAW = 0.40 * 60.0 = 24.0 mm
        raw = calculate_raw(TAW=taw, p=0.40)
        assert raw == pytest.approx(24.0, rel=1e-2)

    def test_water_balance_depletion_update(self):
        # Day 1: start at field capacity Dr=0. ETc=2.0 mm, no rain. Dr becomes 2.0 mm
        dr_1 = update_water_balance(Dr_prev=0.0, ETc=2.0, precipitation=0.0, irrigation=0.0, TAW=60.0)
        assert dr_1 == 2.0

        # Day 2: ETc=2.0 mm, irrigation=5.0 mm. Dr becomes 0.0 (excess causes deep percolation)
        dr_2 = update_water_balance(Dr_prev=dr_1, ETc=2.0, precipitation=0.0, irrigation=5.0, TAW=60.0)
        assert dr_2 == 0.0

    def test_evaluate_irrigation_need_status(self):
        taw = 60.0
        raw = 24.0

        # Scenario 1: Dr = 10 mm (Dr < RAW) -> ADEQUATE, no irrigation
        bal_ok = evaluate_irrigation_need(Dr=10.0, TAW=taw, RAW=raw)
        assert bal_ok.status == SoilWaterStatus.ADEQUATE
        assert not bal_ok.irrigation_recommended

        # Scenario 2: Dr = 25 mm (Dr >= RAW) -> APPROACHING_STRESS, recommend irrigation
        bal_stress = evaluate_irrigation_need(Dr=25.0, TAW=taw, RAW=raw)
        assert bal_stress.status == SoilWaterStatus.APPROACHING_STRESS
        assert bal_stress.irrigation_recommended
        assert bal_stress.recommended_amount_mm == 25.0

        # Scenario 3: Dr = 23 mm (Dr < RAW), but tomorrow ETc=3.0 mm and no rain
        # Projected Dr = 26 mm > RAW -> Proactive recommendation
        bal_proactive = evaluate_irrigation_need(Dr=23.0, TAW=taw, RAW=raw, ETc_next_day=3.0, forecast_rain_mm=0.0)
        assert bal_proactive.irrigation_recommended
        assert bal_proactive.recommended_amount_mm == 26.0

        # Scenario 4: Dr <= 0 -> WATERLOGGED
        bal_wet = evaluate_irrigation_need(Dr=0.0, TAW=taw, RAW=raw)
        assert bal_wet.status == SoilWaterStatus.WATERLOGGED
        assert not bal_wet.irrigation_recommended


if __name__ == "__main__":
    import sys
    print("Running FAO-56 standalone tests...")
    suite1 = TestFAO56AuxiliaryEquations()
    suite1.test_saturation_vapour_pressure()
    suite1.test_slope_saturation_vapour_pressure()
    suite1.test_atmospheric_pressure_and_psychrometric()
    suite1.test_actual_vapour_pressure()
    suite1.test_solar_geometry()
    suite1.test_wind_adjustment()
    print("  ✓ TestFAO56AuxiliaryEquations passed (6 tests)")

    suite2 = TestET0PenmanMonteith()
    suite2.test_standard_tropical_conditions()
    suite2.test_fallback_when_solar_radiation_missing()
    suite2.test_input_validation_swapped_temp()
    print("  ✓ TestET0PenmanMonteith passed (3 tests)")

    suite3 = TestPineappleCropETc()
    suite3.test_pineapple_stages_kc()
    suite3.test_invalid_stage_raises_value_error()
    suite3.test_etc_calculation()
    print("  ✓ TestPineappleCropETc passed (3 tests)")

    suite4 = TestSoilWaterBalanceAndIrrigation()
    suite4.test_taw_and_raw()
    suite4.test_water_balance_depletion_update()
    suite4.test_evaluate_irrigation_need_status()
    print("  ✓ TestSoilWaterBalanceAndIrrigation passed (3 tests)")

    print("\nALL 15 FAO-56 UNIT TESTS PASSED SUCCESSFULLY!")
