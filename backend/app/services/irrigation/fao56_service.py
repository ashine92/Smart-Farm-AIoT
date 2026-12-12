"""
FAO-56 Irrigation Calculation Service.

Independent calculation service wrapping pyfao56 for root-zone water balance,
reference evapotranspiration (ET0), crop evapotranspiration (ETc), and actual
evapotranspiration (ETa) for MD2 pineapple and other crops.

This service DOES NOT depend on LLMs or AI agents.
It strictly adheres to FAO-56 equations (Allen et al., 1998) and ASCE Standardized ET.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import pyfao56
from importlib.metadata import version as package_version

from app.services.irrigation.crop_parameters import (
    CalibrationStatus,
    CropParameters,
    DataSourceType,
    IrrigationSystemParameters,
    SoilParameters,
    get_default_md2_parameters,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
class IrrigationServiceError(Exception):
    """Base error for irrigation service."""


class InsufficientWeatherDataError(IrrigationServiceError):
    """Raised when weather inputs do not meet minimal calculation requirements."""


class InsufficientSoilDataError(IrrigationServiceError):
    """Raised when soil parameters cannot be resolved."""


class ModelSimulationError(IrrigationServiceError):
    """Raised when pyfao56 model run fails or produces non-physical output."""


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------
@dataclass
class DailyWeatherRecord:
    """Standardized daily meteorological record."""
    date: date
    tmax_c: float
    tmin_c: float
    rhmax_pct: Optional[float] = None
    rhmin_pct: Optional[float] = None
    rhmean_pct: Optional[float] = None
    wind_speed_m_s: Optional[float] = 2.0  # default 2.0 m/s per FAO-56 Table 16 if missing
    solar_radiation_mj_m2: Optional[float] = None  # Srad
    rain_mm: float = 0.0
    irrigation_mm: float = 0.0
    irrigation_source: DataSourceType = DataSourceType.ASSUMED
    # Gross depth; pyfao56 applies this fraction once via Irrigation.ieff (%).
    irrigation_efficiency: float = 1.0
    rain_source: DataSourceType = DataSourceType.ASSUMED
    srad_source: DataSourceType = DataSourceType.API
    source_notes: str = ""


@dataclass
class WeatherInputDataset:
    """Collection of daily weather records for a location."""
    latitude: float
    elevation_m: float = 10.0
    wind_height_m: float = 2.0
    reference_crop: str = "S"  # 'S' = Short (grass, FAO-56 standard)
    records: List[DailyWeatherRecord] = field(default_factory=list)
    provenance: Dict[str, Any] = field(default_factory=dict)
    irrigation_history: Optional[Dict[str, Any]] = None


@dataclass
class ValueWithProvenance:
    """A numerical result tagged with provenance and physical unit."""
    value: float
    unit: str
    source_type: DataSourceType
    description: str = ""
    uncertainty_note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": round(self.value, 4) if isinstance(self.value, float) else self.value,
            "unit": self.unit,
            "source_type": self.source_type.value if hasattr(self.source_type, "value") else str(self.source_type),
            "description": self.description,
            "uncertainty_note": self.uncertainty_note,
        }


@dataclass
class FAO56DailyResult:
    """Simulation results for a single day."""
    date: date
    year: int
    doy: int
    et0_mm_day: ValueWithProvenance
    etc_mm_day: ValueWithProvenance
    eta_mm_day: ValueWithProvenance
    taw_mm: ValueWithProvenance
    raw_mm: ValueWithProvenance
    dr_mm: ValueWithProvenance
    depletion_fraction: ValueWithProvenance  # Dr / TAW
    ks: ValueWithProvenance
    rain_mm: ValueWithProvenance
    irrigation_mm: ValueWithProvenance
    deep_percolation_mm: ValueWithProvenance
    root_depth_m: ValueWithProvenance
    irrigation_net_mm: Optional[ValueWithProvenance] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date": str(self.date),
            "year": self.year,
            "doy": self.doy,
            "et0_mm_day": self.et0_mm_day.to_dict(),
            "etc_mm_day": self.etc_mm_day.to_dict(),
            "eta_mm_day": self.eta_mm_day.to_dict(),
            "taw_mm": self.taw_mm.to_dict(),
            "raw_mm": self.raw_mm.to_dict(),
            "dr_mm": self.dr_mm.to_dict(),
            "depletion_fraction": self.depletion_fraction.to_dict(),
            "ks": self.ks.to_dict(),
            "rain_mm": self.rain_mm.to_dict(),
            "irrigation_mm": self.irrigation_mm.to_dict(),
            "deep_percolation_mm": self.deep_percolation_mm.to_dict(),
            "root_depth_m": self.root_depth_m.to_dict(),
            "irrigation_net_mm": self.irrigation_net_mm.to_dict() if self.irrigation_net_mm else None,
        }


@dataclass
class FAO56CalculationOutput:
    """Complete output of FAO-56 calculation run."""
    status: str  # "SUCCESS", "PARTIAL_ESTIMATED", "ERROR"
    crop_name: str
    cultivar: str
    parameter_calibration_status: str
    model_version: str = field(default_factory=lambda:'pyfao56-'+package_version('pyfao56'))
    calculation_timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    daily_results: List[FAO56DailyResult] = field(default_factory=list)
    latest_result: Optional[FAO56DailyResult] = None
    assumptions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    data_quality_score: float = 1.0  # 0.0 - 1.0 scale
    irrigation_history_complete: Optional[bool] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "crop_name": self.crop_name,
            "cultivar": self.cultivar,
            "parameter_calibration_status": self.parameter_calibration_status,
            "model_version": self.model_version,
            "calculation_timestamp": self.calculation_timestamp,
            "latest_result": self.latest_result.to_dict() if self.latest_result else None,
            "daily_results": [r.to_dict() for r in self.daily_results],
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "data_quality_score": round(self.data_quality_score, 2),
            "irrigation_history_complete": self.irrigation_history_complete,
        }


# ---------------------------------------------------------------------------
# Scientific Helper Functions (FAO-56 Equations)
# ---------------------------------------------------------------------------
def compute_extraterrestrial_radiation_ra(latitude_deg: float, doy: int) -> float:
    """Compute extraterrestrial solar radiation Ra (MJ m^-2 d^-1) per FAO-56 Eq. 21.

    Parameters
    ----------
    latitude_deg : float
        Latitude in decimal degrees (-90 to +90).
    doy : int
        Day of the year (1 to 366).

    Returns
    -------
    float
        Extraterrestrial radiation Ra in MJ m^-2 d^-1.
    """
    phi = math.radians(latitude_deg)
    # Inverse relative distance Earth-Sun (Eq. 23)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * doy / 365.0)
    # Solar declination (Eq. 24)
    delta = 0.409 * math.sin(2.0 * math.pi * doy / 365.0 - 1.39)
    # Sunset hour angle (Eq. 25, 26)
    x = -math.tan(phi) * math.tan(delta)
    # Clamping for polar extremes
    if x <= -1.0:
        ws = math.pi
    elif x >= 1.0:
        ws = 0.0
    else:
        ws = math.acos(x)

    # Solar constant Gsc = 0.0820 MJ m^-2 min^-1 (Eq. 28)
    gsc = 0.0820
    # Ra in MJ m^-2 d^-1 (Eq. 21)
    ra = (24.0 * 60.0 / math.pi) * gsc * dr * (
        ws * math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.sin(ws)
    )
    return max(0.0, ra)


def estimate_solar_radiation_hargreaves(
    latitude_deg: float,
    doy: int,
    tmax_c: float,
    tmin_c: float,
    krs: float = 0.16,
) -> float:
    """Estimate solar radiation Rs from temperature range per FAO-56 Eq. 50.

    Rs = kRs * sqrt(Tmax - Tmin) * Ra

    Parameters
    ----------
    latitude_deg : float
        Latitude in decimal degrees.
    doy : int
        Day of the year (1-366).
    tmax_c : float
        Daily maximum air temperature (°C).
    tmin_c : float
        Daily minimum air temperature (°C).
    krs : float
        Adjustment coefficient (0.16 for interior, 0.19 for coastal). Default 0.16.

    Returns
    -------
    float
        Estimated daily incoming solar radiation in MJ m^-2 d^-1.
    """
    delta_t = max(0.0, tmax_c - tmin_c)
    ra = compute_extraterrestrial_radiation_ra(latitude_deg, doy)
    return max(0.0, krs * math.sqrt(delta_t) * ra)


def saturation_vapor_pressure(temp_c: float) -> float:
    """Saturation vapor pressure e°(T) in kPa per FAO-56 Eq. 11."""
    return 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def estimate_actual_vapor_pressure_ea(
    tmax_c: float,
    tmin_c: float,
    rhmax_pct: Optional[float] = None,
    rhmin_pct: Optional[float] = None,
    rhmean_pct: Optional[float] = None,
) -> float:
    """Compute actual vapor pressure ea (kPa) using FAO-56 Eqs. 17, 19, or 39.

    Priority:
    1. RHmax and RHmin available -> FAO-56 Eq. 17
    2. RHmean available -> FAO-56 Eq. 19
    3. No humidity available -> Assume Tdew ~ Tmin per FAO-56 Eq. 39
    """
    e_tmax = saturation_vapor_pressure(tmax_c)
    e_tmin = saturation_vapor_pressure(tmin_c)

    if rhmax_pct is not None and rhmin_pct is not None and not (math.isnan(rhmax_pct) or math.isnan(rhmin_pct)):
        # Eq. 17: ea = (e°(Tmin)*RHmax/100 + e°(Tmax)*RHmin/100) / 2
        return (e_tmin * (rhmax_pct / 100.0) + e_tmax * (rhmin_pct / 100.0)) / 2.0
    elif rhmean_pct is not None and not math.isnan(rhmean_pct):
        # Eq. 19: ea = (RHmean/100) * ((e°(Tmax) + e°(Tmin)) / 2)
        return (rhmean_pct / 100.0) * ((e_tmax + e_tmin) / 2.0)
    else:
        # Eq. 39: Near dewpoint temperature, ea ~ e°(Tmin)
        return e_tmin


# ---------------------------------------------------------------------------
# FAO56IrrigationService Class
# ---------------------------------------------------------------------------
class FAO56IrrigationService:
    """Scientific calculation service wrapping pyfao56.

    Provides deterministic, reproducible, auditable root-zone water balance calculations.
    """

    def __init__(self, default_coastal: bool = False):
        self.default_coastal = default_coastal
        self.krs = 0.19 if default_coastal else 0.16

    def calculate(
        self,
        weather_dataset: WeatherInputDataset,
        crop_params: Optional[CropParameters] = None,
        soil_params: Optional[SoilParameters] = None,
        system_params: Optional[IrrigationSystemParameters] = None,
        allow_srad_estimation: bool = True,
    ) -> FAO56CalculationOutput:
        """Execute FAO-56 soil water balance simulation.

        Parameters
        ----------
        weather_dataset : WeatherInputDataset
            Meteorological records for the simulation period.
        crop_params : CropParameters, optional
            Crop parameters. If None, default literature MD2 parameters are used.
        soil_params : SoilParameters, optional
            Soil parameters. If None, default loam parameters are used.
        system_params : IrrigationSystemParameters, optional
            System configuration (efficiency, wetting fraction).
        allow_srad_estimation : bool
            Whether to use Hargreaves formula if solar radiation is missing.

        Returns
        -------
        FAO56CalculationOutput
            Complete structured calculation results with provenance.
        """
        # 1. Resolve parameters
        if crop_params is None:
            crop_params, default_soil = get_default_md2_parameters()
            if soil_params is None:
                soil_params = default_soil
        elif soil_params is None:
            _, soil_params = get_default_md2_parameters()

        if system_params is None:
            system_params = IrrigationSystemParameters()

        assumptions: List[str] = []
        warnings: List[str] = []
        quality_penalties: float = 0.0

        # Check calibration status
        crop_calib = crop_params.get_overall_calibration_status()
        soil_calib = soil_params.get_overall_calibration_status()
        if crop_calib in [CalibrationStatus.ASSUMED.value, CalibrationStatus.LITERATURE_REFERENCE.value]:
            warnings.append(
                f"Crop parameters have calibration status '{crop_calib}'. "
                "MD2 field validation is not available; treat recommendations as guidelines."
            )
            quality_penalties += 0.15

        if soil_calib == CalibrationStatus.ASSUMED.value:
            assumptions.append("Soil parameters (FC, WP, Ze, REW) are assumed generic loam; site soil test recommended.")
            quality_penalties += 0.10

        # 2. Validate weather input
        if not weather_dataset.records:
            raise InsufficientWeatherDataError("Weather dataset contains zero daily records.")

        # Sort records by date
        sorted_records = sorted(weather_dataset.records, key=lambda r: r.date)
        if len({r.date for r in sorted_records})!=len(sorted_records):raise InsufficientWeatherDataError('Duplicate daily weather records')
        for rec in sorted_records:
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in (rec.rain_mm,rec.irrigation_mm)):
                raise InsufficientWeatherDataError('Invalid rain/irrigation units or values')
            if isinstance(rec.irrigation_efficiency, bool) or not math.isfinite(rec.irrigation_efficiency) or not 0 < rec.irrigation_efficiency <= 1:
                raise InsufficientWeatherDataError('Invalid irrigation application efficiency')
        history = weather_dataset.irrigation_history
        if history is not None and not history.get('complete'):
            assumptions.append('KNOWN_PORTION_ONLY_SCENARIO: Only supported irrigation portions are simulated; omitted unknown irrigation is not observed zero.')
            warnings.append('IRRIGATION_HISTORY_INCOMPLETE: Chưa đủ lịch sử lượng tưới; Dr/RAW/Ks thuộc kịch bản, chưa đủ căn cứ kết luận cần hoặc không cần tưới.')
            quality_penalties += .25
        elif history is None and any(r.irrigation_source == DataSourceType.ASSUMED for r in sorted_records):
            assumptions.append('Legacy irrigation inputs are assumed (including default zero), not verified irrigation history.')
        start_date = sorted_records[0].date
        end_date = sorted_records[-1].date

        # Check date continuity
        expected_days = (end_date - start_date).days + 1
        if len(sorted_records) != expected_days:
            warnings.append(
                f"Weather dataset has gaps: received {len(sorted_records)} records for {expected_days} elapsed days."
            )
            quality_penalties += 0.10

        # 3. Build pyfao56 Parameters object
        par = pyfao56.Parameters()
        par.Kcmini = crop_params.Kcm_ini.value
        par.Kcmmid = crop_params.Kcm_mid.value
        par.Kcmend = crop_params.Kcm_end.value
        par.Kcbini = crop_params.Kcb_ini.value
        par.Kcbmid = crop_params.Kcb_mid.value
        par.Kcbend = crop_params.Kcb_end.value
        par.Lini = int(crop_params.Lini.value)
        par.Ldev = int(crop_params.Ldev.value)
        par.Lmid = int(crop_params.Lmid.value)
        par.Lend = int(crop_params.Lend.value)
        par.hini = crop_params.hini.value
        par.hmax = crop_params.hmax.value
        par.Zrini = crop_params.Zrini.value
        par.Zrmax = crop_params.Zrmax.value
        par.pbase = crop_params.pbase.value

        # Soil parameters
        par.thetaFC = soil_params.thetaFC.value
        par.thetaWP = soil_params.thetaWP.value
        par.theta0 = soil_params.theta0.value
        par.Ze = soil_params.Ze.value
        par.REW = soil_params.REW.value

        # Validate physical consistency of soil
        if par.thetaFC <= par.thetaWP:
            raise InsufficientSoilDataError(
                f"Field capacity ({par.thetaFC}) must be strictly greater than wilting point ({par.thetaWP})."
            )

        # 4. Prepare pyfao56 Weather object
        wth = pyfao56.Weather()
        wth.lat = weather_dataset.latitude
        wth.z = weather_dataset.elevation_m
        wth.wndht = weather_dataset.wind_height_m
        wth.rfcrp = weather_dataset.reference_crop

        wdata_rows: List[Dict[str, Any]] = []
        index_keys: List[str] = []
        record_provenances: Dict[str, Dict[str, DataSourceType]] = {}

        for rec in sorted_records:
            doy = int(rec.date.strftime("%j"))
            idx_key = rec.date.strftime("%Y-%j")
            index_keys.append(idx_key)

            # Validate temperature
            if rec.tmax_c is None or rec.tmin_c is None or math.isnan(rec.tmax_c) or math.isnan(rec.tmin_c):
                raise InsufficientWeatherDataError(f"Missing Tmax/Tmin on date {rec.date}.")

            if rec.tmax_c < rec.tmin_c:
                # Invert if swapped
                tmax = rec.tmin_c
                tmin = rec.tmax_c
                warnings.append(f"Tmax < Tmin on {rec.date}; values inverted.")
            else:
                tmax = rec.tmax_c
                tmin = rec.tmin_c

            # Process solar radiation
            srad = rec.solar_radiation_mj_m2
            srad_src = rec.srad_source
            if srad is None or math.isnan(srad) or srad <= 0.0:
                if not allow_srad_estimation:
                    raise InsufficientWeatherDataError(
                        f"Missing solar radiation Srad on {rec.date} and estimation is disabled."
                    )
                srad = estimate_solar_radiation_hargreaves(
                    weather_dataset.latitude, doy, tmax, tmin, krs=self.krs
                )
                srad_src = DataSourceType.ESTIMATED
                assumptions.append(
                    f"Solar radiation on {rec.date} estimated at {srad:.2f} MJ/m²/d via Hargreaves formula."
                )
                quality_penalties += 0.05

            # Process humidity and vapor pressure
            rhmax = rec.rhmax_pct
            rhmin = rec.rhmin_pct
            vapr = float("nan")

            if (rhmax is None or math.isnan(rhmax)) and (rhmin is None or math.isnan(rhmin)):
                if rec.rhmean_pct is not None and not math.isnan(rec.rhmean_pct):
                    # Estimate rhmax/rhmin from rhmean or compute vapr
                    vapr = estimate_actual_vapor_pressure_ea(tmax, tmin, rhmean_pct=rec.rhmean_pct)
                    assumptions.append(f"Vapor pressure on {rec.date} estimated from mean relative humidity.")
                else:
                    # Estimate vapr using dewpoint ~ Tmin
                    vapr = saturation_vapor_pressure(tmin)
                    assumptions.append(f"Humidity missing on {rec.date}; assumed dew point ~ Tmin (FAO-56 Eq. 39).")
                    quality_penalties += 0.05

            wind = rec.wind_speed_m_s if (rec.wind_speed_m_s is not None and not math.isnan(rec.wind_speed_m_s)) else 2.0
            rain = max(0.0, rec.rain_mm if rec.rain_mm is not None else 0.0)
            irrig = max(0.0, rec.irrigation_mm if rec.irrigation_mm is not None else 0.0)

            wdata_rows.append({
                "Srad": srad,
                "Tmax": tmax,
                "Tmin": tmin,
                "Vapr": vapr,
                "Tdew": float("nan"),
                "RHmax": rhmax if rhmax is not None else float("nan"),
                "RHmin": rhmin if rhmin is not None else float("nan"),
                "Wndsp": wind,
                "Rain": rain,
                "ETref": float("nan"),
                "MorP": "M",
            })

            record_provenances[idx_key] = {
                "srad": srad_src,
                "rain": rec.rain_source,
            }

        wth.wdata = pd.DataFrame(wdata_rows, index=index_keys)

        # Compute ETref for each day via pyfao56 refet
        has_etref_fallback = False
        etref_fallback_days=set()
        for idx in index_keys:
            try:
                et_val = wth.compute_etref(idx)
                if not math.isfinite(et_val) or et_val < 0.0:
                    # Fallback ETref calculation
                    row = wth.wdata.loc[idx]
                    doy = int(idx[-3:])
                    et_val = self._fallback_et0(
                        weather_dataset.latitude, doy,
                        row["Tmax"], row["Tmin"], row["Srad"], row["Wndsp"],
                        elevation_m=weather_dataset.elevation_m,
                        rhmean=row.get("RHmean") if "RHmean" in row else None,
                        rhmax=row.get("RHmax") if "RHmax" in row else None,
                        rhmin=row.get("RHmin") if "RHmin" in row else None,
                    )
                    assumptions.append(f"Used simplified Penman-Monteith ET0 fallback on {idx}.")
                    has_etref_fallback = True
                    etref_fallback_days.add(idx)
                wth.wdata.loc[idx, "ETref"] = et_val
            except Exception as e:
                logger.warning("pyfao56 compute_etref failed on %s: %s; using fallback", idx, e)
                row = wth.wdata.loc[idx]
                doy = int(idx[-3:])
                et_val = self._fallback_et0(
                    weather_dataset.latitude, doy,
                    row["Tmax"], row["Tmin"], row["Srad"], row["Wndsp"],
                    elevation_m=weather_dataset.elevation_m,
                    rhmean=row.get("RHmean") if "RHmean" in row else None,
                    rhmax=row.get("RHmax") if "RHmax" in row else None,
                    rhmin=row.get("RHmin") if "RHmin" in row else None,
                )
                assumptions.append(f"pyfao56 compute_etref failed on {idx}; used estimated fallback reference ET0.")
                has_etref_fallback = True
                etref_fallback_days.add(idx)
                wth.wdata.loc[idx, "ETref"] = et_val

        # AUDIT-007: Supply daily irrigation input to pyfao56 Model
        irr_obj = None
        has_irr = any(rec.irrigation_mm is not None and rec.irrigation_mm > 0 for rec in sorted_records)
        if has_irr:
            irr_obj = pyfao56.Irrigation()
            for i, rec in enumerate(sorted_records):
                if rec.irrigation_mm is not None and rec.irrigation_mm > 0:
                    idx_key = index_keys[i]
                    irr_obj.idata.loc[idx_key] = [float(rec.irrigation_mm), system_params.fw.value, rec.irrigation_efficiency * 100.0]

        # 5. Build and run pyfao56 Model
        start_idx = index_keys[0]
        end_idx = index_keys[-1]

        try:
            model = pyfao56.Model(start_idx, end_idx, par, wth, irr=irr_obj)
            model.run()
        except Exception as e:
            logger.error("pyfao56 Model.run() encountered exception: %s", e, exc_info=True)
            raise ModelSimulationError(f"pyfao56 simulation failed: {str(e)}") from e

        # 6. Extract daily results
        if model.odata.empty:
            raise ModelSimulationError("Simulation produced empty output dataframe.")

        daily_results: List[FAO56DailyResult] = []

        # Iterate over output rows
        for i, (_, row) in enumerate(model.odata.iterrows()):
            rec = sorted_records[i]
            idx_key = index_keys[i]
            doy = int(idx_key[-3:])
            year = int(idx_key[:4])
            rec_prov = record_provenances.get(idx_key, {})

            et0 = float(row.get("ETref", 0.0))
            etc = float(row.get("ETc", 0.0))
            eta = float(row.get("ETa", 0.0))
            taw = float(row.get("TAW", 0.0))
            raw = float(row.get("RAW", 0.0))
            dr = float(row.get("Dr", 0.0))
            ks = float(row.get("Ks", 1.0))
            dp = float(row.get("DP", 0.0))
            zr = float(row.get("Zr", par.Zrini))
            rain_val = float(row.get("Rain", rec.rain_mm))
            irrig_val = float(row.get("Irrig", rec.irrigation_mm))

            depletion_ratio = (dr / taw) if taw > 0.0 else 0.0

            srad_source = rec_prov.get("srad", DataSourceType.API)
            calc_source = DataSourceType.ESTIMATED if srad_source == DataSourceType.ESTIMATED else DataSourceType.COMPUTED

            daily_res = FAO56DailyResult(
                date=rec.date,
                year=year,
                doy=doy,
                et0_mm_day=ValueWithProvenance(
                    value=et0, unit="mm/day", source_type=DataSourceType.ESTIMATED if idx_key in etref_fallback_days else calc_source,
                    description="Estimated Penman-Monteith fallback" if idx_key in etref_fallback_days else 'pyfao56 Weather.compute_etref / ASCE short grass'
                ),
                etc_mm_day=ValueWithProvenance(
                    value=etc, unit="mm/day", source_type=calc_source,
                    description="Crop evapotranspiration under standard conditions (ETc = Kc * ET0)"
                ),
                eta_mm_day=ValueWithProvenance(
                    value=eta, unit="mm/day", source_type=calc_source,
                    description="Actual crop evapotranspiration adjusted for water stress (ETa = Ks * Kcb + Ke) * ET0"
                ),
                taw_mm=ValueWithProvenance(
                    value=taw, unit="mm", source_type=DataSourceType.COMPUTED,
                    description="Total available water in root zone (1000 * (thetaFC - thetaWP) * Zr)"
                ),
                raw_mm=ValueWithProvenance(
                    value=raw, unit="mm", source_type=DataSourceType.COMPUTED,
                    description="Readily available water in root zone (p * TAW)"
                ),
                dr_mm=ValueWithProvenance(
                    value=dr, unit="mm", source_type=DataSourceType.COMPUTED,
                    description="Root zone soil water depletion at end of day"
                ),
                depletion_fraction=ValueWithProvenance(
                    value=depletion_ratio, unit="-", source_type=DataSourceType.COMPUTED,
                    description="Relative depletion fraction Dr / TAW"
                ),
                ks=ValueWithProvenance(
                    value=ks, unit="-", source_type=DataSourceType.COMPUTED,
                    description="Water stress coefficient (Ks = (TAW - Dr) / ((1 - p) * TAW) when Dr > RAW)"
                ),
                rain_mm=ValueWithProvenance(
                    value=rain_val, unit="mm", source_type=rec_prov.get("rain", DataSourceType.MEASURED),
                    description="Daily rainfall depth"
                ),
                irrigation_mm=ValueWithProvenance(
                    value=irrig_val, unit="mm", source_type=rec.irrigation_source,
                    description="Gross daily applied irrigation depth; pyfao56 applies record-specific efficiency once"
                ),
                irrigation_net_mm=ValueWithProvenance(
                    value=irrig_val - float(row.get('IrrLoss', irrig_val * (1 - rec.irrigation_efficiency))),
                    unit='mm', source_type=DataSourceType.COMPUTED,
                    description='Effective irrigation consumed by pyfao56 (Irrig - IrrLoss)'
                ),
                deep_percolation_mm=ValueWithProvenance(
                    value=dp, unit="mm", source_type=DataSourceType.COMPUTED,
                    description="Deep drainage loss below root zone"
                ),
                root_depth_m=ValueWithProvenance(
                    value=zr, unit="m", source_type=DataSourceType.COMPUTED,
                    description="Simulated dynamic rooting depth"
                ),
            )
            daily_results.append(daily_res)

        # 7. Quality score
        final_quality = max(0.2, min(1.0, 1.0 - quality_penalties))
        status = "SUCCESS"
        if (history is not None and not history.get('complete')) or has_etref_fallback or any("estimated" in a.lower() or "fallback" in a.lower() for a in assumptions):
            status = "PARTIAL_ESTIMATED"

        latest = daily_results[-1] if daily_results else None

        return FAO56CalculationOutput(
            status=status,
            crop_name=crop_params.crop_name,
            cultivar=crop_params.cultivar,
            parameter_calibration_status=crop_params.get_overall_calibration_status(),
            irrigation_history_complete=history.get('complete') if history is not None else None,
            daily_results=daily_results,
            latest_result=latest,
            assumptions=assumptions,
            warnings=warnings,
            data_quality_score=final_quality,
        )

    def _fallback_et0(
        self,
        lat_deg: float,
        doy: int,
        tmax: float,
        tmin: float,
        srad: float,
        wind: float,
        elevation_m: float = 10.0,
        rhmean: Optional[float] = None,
        rhmax: Optional[float] = None,
        rhmin: Optional[float] = None,
    ) -> float:
        """Robust fallback reference ET0 using complete FAO-56 Penman-Monteith equation (Allen et al. 1998, Eq. 6)."""
        tmean = (tmax + tmin) / 2.0
        # Slope of vapor pressure curve Delta (kPa/°C) (FAO-56 Eq. 13)
        delta = 4098.0 * (0.6108 * math.exp((17.27 * tmean) / (tmean + 237.3))) / ((tmean + 237.3) ** 2)
        # Atmospheric pressure P (kPa) per FAO-56 Eq. 7
        p_kpa = 101.3 * (((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26)
        # Psychrometric constant gamma (kPa/°C) per FAO-56 Eq. 8
        gamma = 0.000665 * p_kpa
        # Net solar radiation Rns = (1 - albedo) * srad (FAO-56 Eq. 38, albedo=0.23 for reference grass)
        rns = (1.0 - 0.23) * srad
        # Extraterrestrial radiation Ra (FAO-56 Eq. 21)
        ra = compute_extraterrestrial_radiation_ra(lat_deg, doy)
        # Clear-sky solar radiation Rso (FAO-56 Eq. 37)
        rso = (0.75 + 2e-5 * elevation_m) * ra
        # Relative shortwave radiation ratio
        f_cd = max(0.3, min(1.0, srad / rso if rso > 0 else 0.8))
        # Actual vapor pressure ea (FAO-56 Eq. 17, 19, or 39)
        ea = estimate_actual_vapor_pressure_ea(tmax, tmin, rhmax_pct=rhmax, rhmin_pct=rhmin, rhmean_pct=rhmean)
        # Net longwave radiation Rnl (MJ m^-2 d^-1) (FAO-56 Eq. 39)
        sigma = 4.903e-9
        tmax_k = tmax + 273.16
        tmin_k = tmin + 273.16
        rnl = sigma * ((tmax_k**4 + tmin_k**4) / 2.0) * (0.34 - 0.14 * math.sqrt(max(0.01, ea))) * (1.35 * f_cd - 0.35)
        # Net radiation Rn (FAO-56 Eq. 40)
        rn = max(0.0, rns - rnl)

        # Saturation vapor pressure es (FAO-56 Eq. 12)
        es = (saturation_vapor_pressure(tmax) + saturation_vapor_pressure(tmin)) / 2.0
        # Wind speed at 2m (u2)
        u2 = max(0.5, wind)

        # FAO-56 Penman-Monteith (Eq. 6)
        num = 0.408 * delta * rn + gamma * (900.0 / (tmean + 273.0)) * u2 * (es - ea)
        den = delta + gamma * (1.0 + 0.34 * u2)
        return max(0.5, num / den)
