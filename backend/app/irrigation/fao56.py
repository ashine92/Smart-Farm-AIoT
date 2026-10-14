"""
FAO-56 Penman–Monteith Reference Evapotranspiration & Irrigation Decision Support.

Reference: Allen, R.G., Pereira, L.S., Raes, D. and Smith, M., 1998.
           Crop evapotranspiration — Guidelines for computing crop water requirements.
           FAO Irrigation and Drainage Paper No. 56. Rome, Italy.

STATUS: PROOF-OF-CONCEPT — NOT for operational irrigation control.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List


# ==================================================================
# Data Models
# ==================================================================

class ConfidenceLevel(str, Enum):
    """Confidence classification for outputs."""
    VALIDATED = "VALIDATED"        # Verified against reference values
    ESTIMATED = "ESTIMATED"        # Calculated with assumptions
    ASSUMPTION = "ASSUMPTION"      # Key parameter assumed, not calibrated
    DATA_GAP = "DATA_GAP"          # Insufficient data to compute


class SoilWaterStatus(str, Enum):
    """Root-zone soil water classification."""
    ADEQUATE = "ADEQUATE"                # Dr < RAW — no stress
    APPROACHING_STRESS = "APPROACHING_STRESS"  # RAW <= Dr < TAW
    STRESS = "STRESS"                    # Dr >= TAW (theoretical max depletion)
    WATERLOGGED = "WATERLOGGED"          # Soil moisture > field capacity


@dataclass
class ET0Result:
    """FAO-56 Penman–Monteith ET0 calculation output."""
    et0_mm_day: float
    # Intermediate values for traceability
    delta: float          # Slope of saturation vapour pressure curve (kPa/°C)
    gamma: float          # Psychrometric constant (kPa/°C)
    es: float             # Saturation vapour pressure (kPa)
    ea: float             # Actual vapour pressure (kPa)
    Rn: float             # Net radiation (MJ/m²/day)
    G: float              # Soil heat flux (MJ/m²/day)
    u2: float             # Wind speed at 2m (m/s)
    T_mean: float         # Mean temperature (°C)
    confidence: ConfidenceLevel = ConfidenceLevel.ESTIMATED
    warnings: List[str] = field(default_factory=list)


@dataclass
class ETcResult:
    """Crop evapotranspiration output."""
    etc_mm_day: float
    et0_mm_day: float
    kc: float
    growth_stage: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.ASSUMPTION
    note: str = ""


@dataclass
class SoilWaterBalance:
    """Root-zone water balance state."""
    Dr: float             # Root zone depletion (mm)
    TAW: float            # Total available water (mm)
    RAW: float            # Readily available water (mm)
    status: SoilWaterStatus = SoilWaterStatus.ADEQUATE
    irrigation_recommended: bool = False
    recommended_amount_mm: float = 0.0
    confidence: ConfidenceLevel = ConfidenceLevel.ASSUMPTION
    warnings: List[str] = field(default_factory=list)


# ==================================================================
# FAO-56 Constants & Auxiliary Functions
# ==================================================================

# Stefan-Boltzmann constant (MJ m⁻² day⁻¹ K⁻⁴)
SIGMA = 4.903e-9

# Solar constant (MJ m⁻² min⁻¹)
GSC = 0.0820


def saturation_vapour_pressure(T: float) -> float:
    """
    Eq. 11 FAO-56: Saturation vapour pressure (kPa) at temperature T (°C).
    e°(T) = 0.6108 * exp(17.27 * T / (T + 237.3))
    """
    return 0.6108 * math.exp(17.27 * T / (T + 237.3))


def slope_saturation_vapour_pressure(T: float) -> float:
    """
    Eq. 13 FAO-56: Slope of the saturation vapour pressure curve (kPa/°C).
    Δ = 4098 * e°(T) / (T + 237.3)²
    """
    es = saturation_vapour_pressure(T)
    return 4098.0 * es / ((T + 237.3) ** 2)


def psychrometric_constant(P: float) -> float:
    """
    Eq. 8 FAO-56: Psychrometric constant (kPa/°C).
    γ = 0.665 × 10⁻³ × P
    P: atmospheric pressure (kPa)
    """
    return 0.665e-3 * P


def atmospheric_pressure(z: float) -> float:
    """
    Eq. 7 FAO-56: Atmospheric pressure (kPa) from elevation z (m).
    P = 101.3 × ((293 - 0.0065z) / 293)^5.26
    """
    return 101.3 * ((293.0 - 0.0065 * z) / 293.0) ** 5.26


def actual_vapour_pressure_from_rh(
    T_min: float, T_max: float, RH_min: float, RH_max: float
) -> float:
    """
    Eq. 17 FAO-56: Actual vapour pressure from relative humidity data (kPa).
    ea = [e°(Tmin) × RHmax/100 + e°(Tmax) × RHmin/100] / 2
    """
    es_tmin = saturation_vapour_pressure(T_min)
    es_tmax = saturation_vapour_pressure(T_max)
    return (es_tmin * RH_max / 100.0 + es_tmax * RH_min / 100.0) / 2.0


def actual_vapour_pressure_from_rh_mean(
    T_min: float, T_max: float, RH_mean: float
) -> float:
    """
    Eq. 19 FAO-56 (simplified): Actual vapour pressure when only mean RH is available.
    ea = RH_mean/100 × (e°(Tmin) + e°(Tmax)) / 2

    NOTE: This is less accurate than using RHmin/RHmax (Eq. 17).
    """
    es_mean = (saturation_vapour_pressure(T_min) + saturation_vapour_pressure(T_max)) / 2.0
    return RH_mean / 100.0 * es_mean


def inverse_relative_distance_earth_sun(J: int) -> float:
    """
    Eq. 23 FAO-56: Inverse relative distance Earth–Sun.
    dr = 1 + 0.033 × cos(2π J / 365)
    J: day of year
    """
    return 1.0 + 0.033 * math.cos(2.0 * math.pi * J / 365.0)


def solar_declination(J: int) -> float:
    """
    Eq. 24 FAO-56: Solar declination (radians).
    δ = 0.409 × sin(2π J / 365 - 1.39)
    """
    return 0.409 * math.sin(2.0 * math.pi * J / 365.0 - 1.39)


def sunset_hour_angle(latitude_rad: float, declination: float) -> float:
    """
    Eq. 25 FAO-56: Sunset hour angle (radians).
    ωs = arccos(-tan(φ) × tan(δ))
    """
    arg = -math.tan(latitude_rad) * math.tan(declination)
    # Clamp to [-1, 1] for polar regions
    arg = max(-1.0, min(1.0, arg))
    return math.acos(arg)


def extraterrestrial_radiation(latitude_deg: float, J: int) -> float:
    """
    Eq. 21 FAO-56: Extraterrestrial radiation Ra (MJ/m²/day).
    """
    lat_rad = math.radians(latitude_deg)
    dr = inverse_relative_distance_earth_sun(J)
    delta = solar_declination(J)
    omega_s = sunset_hour_angle(lat_rad, delta)

    Ra = (24.0 * 60.0 / math.pi) * GSC * dr * (
        omega_s * math.sin(lat_rad) * math.sin(delta) +
        math.cos(lat_rad) * math.cos(delta) * math.sin(omega_s)
    )
    return max(0.0, Ra)


def daylight_hours(latitude_deg: float, J: int) -> float:
    """
    Eq. 34 FAO-56: Daylight hours N.
    N = 24/π × ωs
    """
    lat_rad = math.radians(latitude_deg)
    delta = solar_declination(J)
    omega_s = sunset_hour_angle(lat_rad, delta)
    return 24.0 / math.pi * omega_s


def estimate_solar_radiation_angstrom(
    Ra: float, n: float, N: float,
    a_s: float = 0.25, b_s: float = 0.50
) -> float:
    """
    Eq. 35 FAO-56: Solar radiation estimated using Angström equation.
    Rs = (as + bs × n/N) × Ra

    When actual sunshine duration is not available, use n/N ≈ 0.25 for
    very cloudy or 0.75 for clear days.
    """
    if N <= 0:
        return 0.0
    return (a_s + b_s * n / N) * Ra


def estimate_solar_radiation_from_temperature(
    Ra: float, T_min: float, T_max: float,
    kRs: float = 0.16
) -> float:
    """
    Eq. 50 FAO-56 (Hargreaves): Solar radiation estimated from temperature range.
    Rs = kRs × √(Tmax - Tmin) × Ra

    kRs: adjustment coefficient
        - 0.16 for interior locations
        - 0.19 for coastal locations
    """
    dT = max(0.0, T_max - T_min)
    return kRs * math.sqrt(dT) * Ra


def clear_sky_radiation(Ra: float, z: float) -> float:
    """
    Eq. 37 FAO-56: Clear-sky solar radiation.
    Rso = (0.75 + 2×10⁻⁵ × z) × Ra
    """
    return (0.75 + 2e-5 * z) * Ra


def net_shortwave_radiation(Rs: float, albedo: float = 0.23) -> float:
    """
    Eq. 38 FAO-56: Net shortwave radiation.
    Rns = (1 - α) × Rs
    Default albedo α = 0.23 for hypothetical grass reference.
    """
    return (1.0 - albedo) * Rs


def net_longwave_radiation(
    T_min: float, T_max: float, ea: float,
    Rs: float, Rso: float
) -> float:
    """
    Eq. 39 FAO-56: Net outgoing longwave radiation (MJ/m²/day).
    Rnl = σ × [(Tmax,K⁴ + Tmin,K⁴)/2] × (0.34 - 0.14√ea) × (1.35 Rs/Rso - 0.35)
    """
    T_min_K = T_min + 273.16
    T_max_K = T_max + 273.16
    avg_T4 = (T_max_K ** 4 + T_min_K ** 4) / 2.0
    humidity_factor = 0.34 - 0.14 * math.sqrt(max(0, ea))

    if Rso > 0:
        cloudiness = 1.35 * min(Rs / Rso, 1.0) - 0.35
    else:
        cloudiness = 0.5  # Assume moderate cloudiness if Rso unavailable

    return SIGMA * avg_T4 * humidity_factor * cloudiness


def wind_speed_at_2m(uz: float, z_m: float) -> float:
    """
    Eq. 47 FAO-56: Adjust wind speed to 2 m height.
    u2 = uz × 4.87 / ln(67.8z - 5.42)
    """
    if z_m <= 0:
        return uz
    return uz * 4.87 / math.log(67.8 * z_m - 5.42)


# ==================================================================
# Main ET0 Calculator
# ==================================================================

def calculate_et0(
    T_min: float,
    T_max: float,
    RH_min: Optional[float] = None,
    RH_max: Optional[float] = None,
    RH_mean: Optional[float] = None,
    wind_speed: float = 2.0,
    wind_height: float = 2.0,
    Rs: Optional[float] = None,           # Solar radiation (MJ/m²/day)
    sunshine_hours: Optional[float] = None,  # Actual sunshine hours
    latitude: float = 10.0,               # Decimal degrees
    elevation: float = 0.0,               # Metres above sea level
    day_of_year: int = 1,
    P_atm: Optional[float] = None,        # Atmospheric pressure (kPa), computed if None
) -> ET0Result:
    """
    Calculate FAO-56 Penman–Monteith reference evapotranspiration (ET0).

    Implements Eq. 6 of FAO-56:
    ET0 = [0.408Δ(Rn−G) + γ(900/(T+273))u2(es−ea)] / [Δ + γ(1+0.34u2)]

    Missing data handling follows FAO-56 Chapter 4 procedures:
    - Rs estimated from Tmin/Tmax range (Hargreaves) if neither Rs nor sunshine_hours given
    - ea estimated from RH_mean if RHmin/RHmax unavailable
    - Atmospheric pressure from elevation if not provided
    - Wind adjusted to 2m height
    """
    warnings: List[str] = []

    # --- Input validation ---
    if T_min > T_max:
        warnings.append("T_min > T_max: values swapped")
        T_min, T_max = T_max, T_min

    T_mean = (T_min + T_max) / 2.0

    # --- Atmospheric pressure ---
    if P_atm is None:
        P_atm = atmospheric_pressure(elevation)
        warnings.append(f"P_atm estimated from elevation ({elevation}m): {P_atm:.2f} kPa")

    # --- Psychrometric constant (Eq. 8) ---
    gamma = psychrometric_constant(P_atm)

    # --- Slope of saturation vapour pressure curve (Eq. 13) ---
    delta = slope_saturation_vapour_pressure(T_mean)

    # --- Saturation vapour pressure (Eq. 12) ---
    es = (saturation_vapour_pressure(T_max) + saturation_vapour_pressure(T_min)) / 2.0

    # --- Actual vapour pressure ---
    if RH_min is not None and RH_max is not None:
        ea = actual_vapour_pressure_from_rh(T_min, T_max, RH_min, RH_max)
    elif RH_mean is not None:
        ea = actual_vapour_pressure_from_rh_mean(T_min, T_max, RH_mean)
        warnings.append("ea estimated from RH_mean (less accurate than RHmin/RHmax)")
    else:
        # FAO-56 Eq. 48: assume ea ≈ e°(Tmin) — arid/semi-arid approximation
        ea = saturation_vapour_pressure(T_min)
        warnings.append("No RH data: ea approximated as e°(Tmin) — FAO-56 Eq. 48")

    # --- Wind speed at 2m ---
    u2 = wind_speed if wind_height == 2.0 else wind_speed_at_2m(wind_speed, wind_height)

    # --- Extraterrestrial radiation ---
    Ra = extraterrestrial_radiation(latitude, day_of_year)
    N = daylight_hours(latitude, day_of_year)

    # --- Solar radiation ---
    rs_provided = Rs is not None
    if rs_provided:
        pass  # Use provided value
    elif sunshine_hours is not None:
        Rs = estimate_solar_radiation_angstrom(Ra, sunshine_hours, N)
        warnings.append("Rs estimated from sunshine hours (Angström)")
    else:
        Rs = estimate_solar_radiation_from_temperature(Ra, T_min, T_max)
        warnings.append("Rs estimated from temperature range (Hargreaves) — low accuracy")

    # --- Net radiation ---
    Rso = clear_sky_radiation(Ra, elevation)
    Rns = net_shortwave_radiation(Rs)
    Rnl = net_longwave_radiation(T_min, T_max, ea, Rs, Rso)
    Rn = Rns - Rnl

    # --- Soil heat flux (daily calculation ≈ 0, FAO-56 p.68) ---
    G = 0.0

    # --- FAO-56 Penman–Monteith Equation (Eq. 6) ---
    numerator = 0.408 * delta * (Rn - G) + gamma * (900.0 / (T_mean + 273.0)) * u2 * (es - ea)
    denominator = delta + gamma * (1.0 + 0.34 * u2)

    et0 = numerator / denominator

    # Sanity check
    if et0 < 0:
        warnings.append(f"ET0 calculated as negative ({et0:.3f}), clamped to 0")
        et0 = 0.0

    if et0 > 15.0:
        warnings.append(f"ET0 unusually high ({et0:.2f} mm/day), verify inputs")

    confidence = ConfidenceLevel.ESTIMATED
    if not rs_provided or (RH_min is None and RH_max is None and RH_mean is None):
        confidence = ConfidenceLevel.ASSUMPTION

    return ET0Result(
        et0_mm_day=round(et0, 2),
        delta=round(delta, 6),
        gamma=round(gamma, 6),
        es=round(es, 4),
        ea=round(ea, 4),
        Rn=round(Rn, 4),
        G=G,
        u2=round(u2, 2),
        T_mean=round(T_mean, 1),
        confidence=confidence,
        warnings=warnings,
    )


# ==================================================================
# Crop Coefficient & ETc
# ==================================================================

# Pineapple Kc values from FAO-56 Table 12 and literature search.
# These are GENERAL PINEAPPLE values; MD2-specific field-calibrated Kc: DATA GAP.
PINEAPPLE_KC = {
    "initial": {
        "kc": 0.50,
        "duration_months": 3,
        "note": "FAO-56 Table 12; bare soil exposure, frequent irrigation",
        "source": "FAO-56 + literature consensus",
        "confidence": ConfidenceLevel.ESTIMATED,
    },
    "development": {
        "kc": 0.40,
        "duration_months": 6,
        "note": "Canopy closing, reduced soil evaporation; mulch assumed 50%",
        "source": "FAO-56 Table 12 (inverted Kc pattern for CAM crops)",
        "confidence": ConfidenceLevel.ESTIMATED,
    },
    "mid_season": {
        "kc": 0.30,
        "duration_months": 6,
        "note": "Full cover, CAM physiology — low transpiration; Kc_mid < Kc_ini",
        "source": "FAO-56 Table 12",
        "confidence": ConfidenceLevel.ESTIMATED,
    },
    "late_season": {
        "kc": 0.30,
        "duration_months": 3,
        "note": "Fruit development to harvest",
        "source": "FAO-56 Table 12",
        "confidence": ConfidenceLevel.ESTIMATED,
    },
}

# MD2-specific parameters — these are from literature search, NOT field-calibrated.
# LABELLED AS ASSUMPTION.
MD2_PARAMETERS = {
    "Zr": {
        "value": 0.5,
        "unit": "m",
        "note": "Effective rooting depth for pineapple; shallow fibrous root system",
        "source": "FAO-56 Table 22; general pineapple",
        "confidence": ConfidenceLevel.ASSUMPTION,
    },
    "p": {
        "value": 0.40,
        "unit": "-",
        "note": "Depletion fraction before stress; pineapple is moderately drought-tolerant (CAM)",
        "source": "Literature consensus / FAO-56 Table 22",
        "confidence": ConfidenceLevel.ASSUMPTION,
    },
    "total_water_annual_mm": {
        "value_range": [700, 1000],
        "unit": "mm/year",
        "note": "Total annual water needs (rainfall + irrigation) for commercial MD2",
        "source": "Literature consensus",
        "confidence": ConfidenceLevel.ESTIMATED,
    },
}


def get_kc(growth_stage: str) -> float:
    """
    Get crop coefficient Kc for pineapple at the given growth stage.

    Valid stages: 'initial', 'development', 'mid_season', 'late_season'

    WARNING: These are general pineapple Kc from FAO-56.
    MD2-specific Kc under Vietnamese conditions: DATA GAP — needs field calibration.
    """
    stage_info = PINEAPPLE_KC.get(growth_stage.lower())
    if stage_info is None:
        raise ValueError(
            f"Unknown growth stage '{growth_stage}'. "
            f"Valid: {list(PINEAPPLE_KC.keys())}"
        )
    return stage_info["kc"]


def calculate_etc(et0: float, kc: float, growth_stage: str = "") -> ETcResult:
    """
    Calculate crop evapotranspiration: ETc = Kc × ET0.

    This uses the single crop coefficient approach (FAO-56 Chapter 6).
    """
    etc = kc * et0
    return ETcResult(
        etc_mm_day=round(etc, 2),
        et0_mm_day=round(et0, 2),
        kc=kc,
        growth_stage=growth_stage or None,
        confidence=ConfidenceLevel.ASSUMPTION,
        note="Single Kc approach; general pineapple values (not MD2-calibrated)",
    )


# ==================================================================
# Soil Water Balance
# ==================================================================

def calculate_taw(theta_fc: float, theta_wp: float, Zr: float) -> float:
    """
    FAO-56 Eq. 82: Total Available Water in the root zone (mm).
    TAW = 1000 × (θFC − θWP) × Zr

    theta_fc: field capacity (m³/m³)
    theta_wp: wilting point (m³/m³)
    Zr: effective rooting depth (m)
    """
    return 1000.0 * (theta_fc - theta_wp) * Zr


def calculate_raw(TAW: float, p: float) -> float:
    """
    FAO-56 Eq. 83: Readily Available Water (mm).
    RAW = p × TAW
    """
    return p * TAW


def update_water_balance(
    Dr_prev: float,
    ETc: float,
    precipitation: float = 0.0,
    irrigation: float = 0.0,
    runoff: float = 0.0,
    deep_percolation: float = 0.0,
    TAW: Optional[float] = None,
) -> float:
    """
    FAO-56 Eq. 85: Daily root zone depletion update.
    Dr,i = Dr,i-1 − (P − RO)i − Ii − CRi + ETc,i + DPi

    Simplified (no capillary rise CR):
    Dr = Dr_prev - (precipitation - runoff) - irrigation + ETc + deep_percolation

    Returns updated depletion Dr (mm).
    Clamped to [0, TAW] if TAW is provided.
    """
    Dr = Dr_prev - (precipitation - runoff) - irrigation + ETc + deep_percolation

    if TAW is not None:
        # Deep percolation occurs when soil is wetter than FC
        if Dr < 0:
            # Excess water beyond FC → deep percolation
            Dr = 0.0
        elif Dr > TAW:
            # Cannot deplete more than TAW
            Dr = TAW

    return round(Dr, 2)


def evaluate_irrigation_need(
    Dr: float,
    TAW: float,
    RAW: float,
    ETc_next_day: float = 0.0,
    forecast_rain_mm: float = 0.0,
) -> SoilWaterBalance:
    """
    Evaluate whether irrigation is recommended based on root-zone depletion.

    Decision logic:
    - If Dr >= RAW: recommend irrigation (approaching stress threshold)
    - If Dr + ETc_next_day - forecast_rain > RAW: proactive recommendation
    - If Dr < RAW: no irrigation needed
    - If Dr <= 0: soil at or above field capacity (possible waterlogging)
    """
    warnings: List[str] = []

    if Dr <= 0:
        status = SoilWaterStatus.WATERLOGGED
        warnings.append("Soil moisture at or above field capacity — possible waterlogging risk")
        return SoilWaterBalance(
            Dr=Dr, TAW=TAW, RAW=RAW,
            status=status,
            irrigation_recommended=False,
            recommended_amount_mm=0.0,
            confidence=ConfidenceLevel.ASSUMPTION,
            warnings=warnings,
        )

    # Proactive check: tomorrow's depletion after ETc minus expected rain
    Dr_projected = Dr + ETc_next_day - forecast_rain_mm

    if Dr >= RAW:
        status = SoilWaterStatus.APPROACHING_STRESS
        recommended = Dr  # Refill to field capacity
        irrigate = True
    elif Dr_projected >= RAW:
        status = SoilWaterStatus.ADEQUATE
        recommended = Dr_projected  # Proactive
        irrigate = True
        warnings.append(
            f"Currently adequate but projected depletion ({Dr_projected:.1f}mm) "
            f"will exceed RAW ({RAW:.1f}mm) tomorrow"
        )
    else:
        status = SoilWaterStatus.ADEQUATE
        recommended = 0.0
        irrigate = False

    if Dr >= TAW:
        status = SoilWaterStatus.STRESS
        warnings.append("Root zone fully depleted — crop under water stress!")
        recommended = TAW  # Full refill

    return SoilWaterBalance(
        Dr=round(Dr, 2),
        TAW=round(TAW, 2),
        RAW=round(RAW, 2),
        status=status,
        irrigation_recommended=irrigate,
        recommended_amount_mm=round(max(0, recommended), 2),
        confidence=ConfidenceLevel.ASSUMPTION,
        warnings=warnings,
    )
