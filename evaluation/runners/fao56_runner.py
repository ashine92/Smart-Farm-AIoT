"""
FAO-56 Benchmark Runner.
Executes precision tests on FAO-56 equations (Allen et al. 1998)
against textbook reference standards and outputs numerical verification metrics.
"""

from __future__ import annotations

import json
import logging
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure project root & backend are in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_PATH = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(BACKEND_PATH))

from app.services.irrigation.fao56_service import (
    compute_extraterrestrial_radiation_ra,
    estimate_solar_radiation_hargreaves,
    saturation_vapor_pressure,
    estimate_actual_vapor_pressure_ea,
)
from evaluation.metrics.numerical_metrics import (
    absolute_error,
    relative_error,
    mean_absolute_error,
    root_mean_squared_error,
    percentage_within_tolerance,
)

logger = logging.getLogger("evaluation.runners.fao56")


def penman_monteith_et0_standard(
    tmax: float,
    tmin: float,
    rhmean: float,
    wind_speed_2m: float,
    solar_radiation_mj: float,
    elevation_m: float,
    latitude_deg: float,
    doy: int,
) -> float:
    """
    Standard FAO-56 Penman-Monteith daily ET0 calculation (Eq. 6).
    Implemented deterministically per Allen et al. (1998).
    """
    tmean = (tmax + tmin) / 2.0
    
    # Atmospheric pressure P (kPa) - Eq. 7
    p = 101.3 * math.pow((293.0 - 0.0065 * elevation_m) / 293.0, 5.26)
    
    # Psychrometric constant gamma (kPa/°C) - Eq. 8
    gamma = 0.000665 * p
    
    # Saturation vapor pressure es (kPa) - Eq. 11, 12
    e_tmax = saturation_vapor_pressure(tmax)
    e_tmin = saturation_vapor_pressure(tmin)
    es = (e_tmax + e_tmin) / 2.0
    
    # Actual vapor pressure ea (kPa) - Eq. 19
    ea = (rhmean / 100.0) * es
    
    # Slope of saturation vapor pressure curve delta (kPa/°C) - Eq. 13
    delta = (4098.0 * (0.6108 * math.exp(17.27 * tmean / (tmean + 237.3)))) / math.pow(tmean + 237.3, 2)
    
    # Extraterrestrial radiation Ra - Eq. 21
    ra = compute_extraterrestrial_radiation_ra(latitude_deg, doy)
    
    # Clear-sky solar radiation Rso (MJ/m2/d) - Eq. 37
    rso = (0.75 + 2e-5 * elevation_m) * ra
    
    # Net solar radiation Rns (MJ/m2/d) - Eq. 38 (albedo = 0.23 for reference grass)
    rs = solar_radiation_mj
    rns = (1.0 - 0.23) * rs
    
    # Net longwave radiation Rnl (MJ/m2/d) - Eq. 39
    sigma = 4.903e-9  # Stefan-Boltzmann constant MJ K^-4 m^-2 d^-1
    tmax_k4 = math.pow(tmax + 273.16, 4)
    tmin_k4 = math.pow(tmin + 273.16, 4)
    rs_rso_ratio = min(1.0, max(0.3, rs / rso)) if rso > 0 else 0.8
    rnl = sigma * ((tmax_k4 + tmin_k4) / 2.0) * (0.34 - 0.14 * math.sqrt(max(0.0, ea))) * (1.35 * rs_rso_ratio - 0.35)
    
    # Net radiation Rn (MJ/m2/d) - Eq. 40
    rn = rns - rnl
    
    # Soil heat flux G (MJ/m2/d) ~ 0 for daily calculation - Eq. 42
    g = 0.0
    
    # Penman-Monteith Eq. 6
    num = 0.408 * delta * (rn - g) + gamma * (900.0 / (tmean + 273.0)) * wind_speed_2m * (es - ea)
    den = delta + gamma * (1.0 + 0.34 * wind_speed_2m)
    
    et0 = num / den
    return max(0.0, et0)


class FAO56Runner:
    """Runner for FAO-56 benchmark dataset."""

    def __init__(self, dataset_path: Optional[Path] = None):
        self.dataset_path = dataset_path or (PROJECT_ROOT / "evaluation" / "datasets" / "gold" / "fao56_benchmark.jsonl")

    def load_dataset(self) -> List[Dict[str, Any]]:
        records = []
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def execute_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        cid = case["id"]
        eq_type = case["equation_type"]
        inputs = case["inputs"]
        expected = case["expected_oracle"]["value"]
        tol_abs = case["expected_oracle"].get("tolerance_abs", 0.05)
        unit = case["expected_oracle"].get("unit", "")

        computed = None
        calc_status = "SUCCESS"
        error_msg = None

        try:
            if eq_type == "saturation_vapor_pressure":
                computed = saturation_vapor_pressure(inputs["temp_c"])
            elif eq_type == "extraterrestrial_radiation_ra":
                computed = compute_extraterrestrial_radiation_ra(inputs["latitude_deg"], inputs["doy"])
            elif eq_type == "total_available_water_taw":
                # TAW = 1000 * (FC - PWP) * Zr
                computed = 1000.0 * (inputs["fc_vol"] - inputs["pwp_vol"]) * inputs["zr_m"]
            elif eq_type == "readily_available_water_raw":
                # RAW = p * TAW
                computed = inputs["p_depletion"] * inputs["taw_mm"]
            elif eq_type == "crop_evapotranspiration_etc":
                # ETc = Kc * ET0
                computed = inputs["kc"] * inputs["et0_mm"]
            elif eq_type == "root_zone_depletion_dr":
                # Dr_i = Dr_{i-1} - (P - RO) - I - CR + ETc + DP
                # Here simplified daily: Dr_prev + ETc - P_eff - Irrigation
                computed = inputs["dr_prev_mm"] + inputs["etc_mm"] - inputs["p_eff_mm"] - inputs["irrigation_mm"]
            elif eq_type == "hargreaves_solar_radiation":
                computed = estimate_solar_radiation_hargreaves(
                    inputs["latitude_deg"], inputs["doy"], inputs["tmax_c"], inputs["tmin_c"], inputs.get("krs", 0.16)
                )
            elif eq_type == "penman_monteith_et0":
                computed = penman_monteith_et0_standard(
                    inputs["tmax_c"],
                    inputs["tmin_c"],
                    inputs["rhmean_pct"],
                    inputs["wind_speed_2m"],
                    inputs["solar_radiation_mj"],
                    inputs["elevation_m"],
                    inputs["latitude_deg"],
                    inputs["doy"],
                )
            else:
                calc_status = "UNKNOWN_EQUATION"
                error_msg = f"Unknown equation_type: {eq_type}"
        except Exception as e:
            calc_status = "ERROR"
            error_msg = str(e)

        if computed is not None:
            abs_err = absolute_error(computed, expected)
            rel_err = relative_error(computed, expected) or 0.0
            within_tol = abs_err <= tol_abs
        else:
            abs_err = float("inf")
            rel_err = float("inf")
            within_tol = False

        return {
            "id": cid,
            "equation_type": eq_type,
            "reference_standard": case.get("reference_standard", ""),
            "expected_value": expected,
            "computed_value": round(computed, 4) if computed is not None else None,
            "unit": unit,
            "absolute_error": round(abs_err, 5) if computed is not None else None,
            "relative_error_pct": round(rel_err * 100.0, 3) if computed is not None else None,
            "tolerance_abs": tol_abs,
            "passed": within_tol,
            "status": calc_status,
            "error_msg": error_msg,
        }

    def run(self) -> Dict[str, Any]:
        cases = self.load_dataset()
        predictions = [self.execute_case(c) for c in cases]

        passed_count = sum(1 for p in predictions if p["passed"])
        total_count = len(predictions)

        valid_predictions = [p for p in predictions if p["computed_value"] is not None]
        preds_list = [p["computed_value"] for p in valid_predictions]
        targets_list = [p["expected_value"] for p in valid_predictions]
        tols_list = [p["tolerance_abs"] for p in valid_predictions]

        mae = mean_absolute_error(preds_list, targets_list) if preds_list else 0.0
        rmse = root_mean_squared_error(preds_list, targets_list) if preds_list else 0.0
        pct_in_tol = percentage_within_tolerance(preds_list, targets_list, tols_list) if preds_list else 0.0

        return {
            "runner": "FAO56Runner",
            "total_cases": total_count,
            "passed_cases": passed_count,
            "pass_rate_pct": round((passed_count / total_count * 100.0) if total_count > 0 else 0.0, 2),
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "pct_within_tolerance": round(pct_in_tol, 2),
            "predictions": predictions,
        }


if __name__ == "__main__":
    runner = FAO56Runner()
    result = runner.run()
    print(json.dumps(result, indent=2))
