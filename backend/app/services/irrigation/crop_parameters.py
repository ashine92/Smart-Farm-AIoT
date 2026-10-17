"""
MD2 Pineapple Crop Parameters for FAO-56 Calculations.

All parameter values include source reference and calibration status.
Values are from FAO-56 documentation (Allen et al., 1998) unless noted.

CALIBRATION STATUS KEY:
  LITERATURE_REFERENCE - From published scientific literature
  ASSUMED             - Estimated, no direct measurement
  FIELD_MEASURED      - From site-specific measurement
  CALIBRATED          - Adjusted through calibration process
  VALIDATED           - Verified against independent field data
"""

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


class CalibrationStatus(str, Enum):
    """Calibration/provenance status for parameter values."""
    LITERATURE_REFERENCE = "LITERATURE_REFERENCE"
    ASSUMED = "ASSUMED"
    FIELD_MEASURED = "FIELD_MEASURED"
    CALIBRATED = "CALIBRATED"
    VALIDATED = "VALIDATED"


class DataSourceType(str, Enum):
    """Source type for data values in results."""
    MEASURED = "MEASURED"
    API = "API"
    COMPUTED = "COMPUTED"
    FORECAST = "FORECAST"
    ASSUMED = "ASSUMED"
    ESTIMATED = "ESTIMATED"
    SIMULATED = "SIMULATED"


@dataclass
class ParameterValue:
    """A single parameter with full provenance metadata."""
    name: str
    value: float
    unit: str
    source_reference: str
    calibration_status: CalibrationStatus
    description: str = ""
    valid_range: tuple[float, float] | None = None
    last_updated: str = "2026-10-16"
    notes: str = ""


@dataclass
class CropParameters:
    """Complete crop parameter set for pineapple MD2.

    All values sourced from FAO-56 (Allen et al., 1998) for pineapple
    unless otherwise noted. MD2-specific calibration has NOT been performed.
    """

    crop_name: str = "Pineapple"
    cultivar: str = "MD2"
    planting_date: Optional[date] = None
    growth_stage: str = "unknown"

    # --- Single (mean) crop coefficients (FAO-56 Table 12) ---
    Kcm_ini: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcm_ini", value=0.50, unit="-",
        source_reference="FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Single (mean) crop coefficient, initial stage",
        valid_range=(0.1, 1.0),
    ))
    Kcm_mid: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcm_mid", value=0.30, unit="-",
        source_reference="FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Single (mean) crop coefficient, mid-season",
        valid_range=(0.1, 1.0),
        notes="Pineapple Kc is unusually low due to CAM metabolism",
    ))
    Kcm_end: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcm_end", value=0.30, unit="-",
        source_reference="FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Single (mean) crop coefficient, late season",
        valid_range=(0.1, 1.0),
    ))

    # --- Basal crop coefficients (FAO-56 Table 17) ---
    Kcb_ini: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcb_ini", value=0.15, unit="-",
        source_reference="FAO-56 Table 17 (Allen et al., 1998) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Basal crop coefficient, initial stage",
        valid_range=(0.05, 0.5),
    ))
    Kcb_mid: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcb_mid", value=0.25, unit="-",
        source_reference="FAO-56 Table 17 (Allen et al., 1998) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Basal crop coefficient, mid-season",
        valid_range=(0.1, 0.5),
        notes="Pineapple Kcb is low due to CAM (stomata open at night)",
    ))
    Kcb_end: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Kcb_end", value=0.25, unit="-",
        source_reference="FAO-56 Table 17 (Allen et al., 1998) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Basal crop coefficient, late season",
        valid_range=(0.1, 0.5),
    ))

    # --- Growth stage lengths (days) ---
    Lini: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Lini", value=60, unit="days",
        source_reference="Estimated from tropical pineapple cultivation guides",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Initial stage length",
        valid_range=(30, 90),
        notes="Varies with planting material type (sucker/crown/slip)",
    ))
    Ldev: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Ldev", value=120, unit="days",
        source_reference="Estimated from tropical pineapple cultivation guides",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Development stage length",
        valid_range=(60, 180),
    ))
    Lmid: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Lmid", value=180, unit="days",
        source_reference="Estimated from tropical pineapple cultivation guides",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Mid-season stage length (includes flowering + fruit dev)",
        valid_range=(120, 240),
        notes="Chemical flower induction timing affects this duration",
    ))
    Lend: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Lend", value=60, unit="days",
        source_reference="Estimated from tropical pineapple cultivation guides",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Late season stage length (maturation + harvest)",
        valid_range=(30, 90),
    ))

    # --- Plant height ---
    hini: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="hini", value=0.20, unit="m",
        source_reference="Estimated from pineapple cultivation literature",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Initial plant height",
        valid_range=(0.10, 0.40),
    ))
    hmax: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="hmax", value=1.20, unit="m",
        source_reference="FAO-56 Table 12 (Allen et al., 1998) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Maximum plant height",
        valid_range=(0.80, 1.50),
    ))

    # --- Root depth ---
    Zrini: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Zrini", value=0.15, unit="m",
        source_reference="Estimated (shallow root system at planting)",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Initial rooting depth",
        valid_range=(0.05, 0.30),
    ))
    Zrmax: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Zrmax", value=0.30, unit="m",
        source_reference="FAO-56 Table 22 (Allen et al., 1998) - Pineapple (0.30-0.60 m)",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Maximum rooting depth (conservative estimate)",
        valid_range=(0.20, 0.60),
        notes="FAO-56 range is 0.30-0.60 m; using lower bound (conservative)",
    ))

    # --- Depletion fraction ---
    pbase: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="pbase", value=0.50, unit="-",
        source_reference="FAO-56 Table 22 (Allen et al., 1998) - Pineapple",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Depletion fraction (p) for no water stress",
        valid_range=(0.30, 0.70),
        notes="Pineapple tolerates higher depletion due to CAM metabolism",
    ))

    def get_overall_calibration_status(self) -> str:
        """Return the least-calibrated status across all parameters."""
        priority = [
            CalibrationStatus.ASSUMED,
            CalibrationStatus.LITERATURE_REFERENCE,
            CalibrationStatus.FIELD_MEASURED,
            CalibrationStatus.CALIBRATED,
            CalibrationStatus.VALIDATED,
        ]
        worst = CalibrationStatus.VALIDATED
        for f in self._parameter_fields():
            pv: ParameterValue = getattr(self, f)
            if priority.index(pv.calibration_status) < priority.index(worst):
                worst = pv.calibration_status
        return worst.value

    def _parameter_fields(self) -> list[str]:
        """List field names that hold ParameterValue instances."""
        return [
            "Kcm_ini", "Kcm_mid", "Kcm_end",
            "Kcb_ini", "Kcb_mid", "Kcb_end",
            "Lini", "Ldev", "Lmid", "Lend",
            "hini", "hmax", "Zrini", "Zrmax", "pbase",
        ]

    def to_summary_dict(self) -> dict:
        """Return a summary dictionary of all parameters with provenance."""
        result = {
            "crop_name": self.crop_name,
            "cultivar": self.cultivar,
            "planting_date": str(self.planting_date) if self.planting_date else None,
            "overall_calibration_status": self.get_overall_calibration_status(),
            "parameters": {},
        }
        for f in self._parameter_fields():
            pv: ParameterValue = getattr(self, f)
            result["parameters"][f] = {
                "value": pv.value,
                "unit": pv.unit,
                "source": pv.source_reference,
                "status": pv.calibration_status.value,
                "notes": pv.notes,
            }
        return result


@dataclass
class SoilParameters:
    """Soil parameters for FAO-56 water balance calculations.

    Default values are for generic tropical loam soil.
    MUST be configured with site-specific data for production use.
    """

    thetaFC: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="thetaFC", value=0.30, unit="cm³/cm³",
        source_reference="Default value for loam soil (FAO-56 Table 19)",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Volumetric soil water content at field capacity",
        valid_range=(0.07, 0.45),
        notes="MUST be replaced with site-specific measurement",
    ))
    thetaWP: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="thetaWP", value=0.15, unit="cm³/cm³",
        source_reference="Default value for loam soil (FAO-56 Table 19)",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Volumetric soil water content at wilting point",
        valid_range=(0.02, 0.30),
        notes="MUST be replaced with site-specific measurement",
    ))
    theta0: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="theta0", value=0.25, unit="cm³/cm³",
        source_reference="Default initial condition (between FC and WP)",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Initial volumetric soil water content",
        valid_range=(0.05, 0.45),
        notes="Initial condition affects early simulation accuracy",
    ))
    Ze: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="Ze", value=0.10, unit="m",
        source_reference="FAO-56 Table 19 & p.144 (Allen et al., 1998)",
        calibration_status=CalibrationStatus.LITERATURE_REFERENCE,
        description="Depth of surface evaporation layer",
        valid_range=(0.10, 0.15),
    ))
    REW: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="REW", value=8.0, unit="mm",
        source_reference="FAO-56 Table 19 (Allen et al., 1998) - Loam",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Readily evaporable water (total depth, Stage 1 evaporation)",
        valid_range=(2.0, 12.0),
    ))

    def get_overall_calibration_status(self) -> str:
        """Return the least-calibrated status across all soil parameters."""
        priority = [
            CalibrationStatus.ASSUMED,
            CalibrationStatus.LITERATURE_REFERENCE,
            CalibrationStatus.FIELD_MEASURED,
            CalibrationStatus.CALIBRATED,
            CalibrationStatus.VALIDATED,
        ]
        worst = CalibrationStatus.VALIDATED
        for pv in [self.thetaFC, self.thetaWP, self.theta0, self.Ze, self.REW]:
            if priority.index(pv.calibration_status) < priority.index(worst):
                worst = pv.calibration_status
        return worst.value

    def to_summary_dict(self) -> dict:
        """Return a summary dictionary of soil parameters with provenance."""
        result = {
            "overall_calibration_status": self.get_overall_calibration_status(),
            "parameters": {},
        }
        for name in ["thetaFC", "thetaWP", "theta0", "Ze", "REW"]:
            pv: ParameterValue = getattr(self, name)
            result["parameters"][name] = {
                "value": pv.value,
                "unit": pv.unit,
                "source": pv.source_reference,
                "status": pv.calibration_status.value,
                "notes": pv.notes,
            }
        return result


@dataclass
class IrrigationSystemParameters:
    """Irrigation system configuration."""

    fw: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="fw", value=1.0, unit="-",
        source_reference="Default (full surface wetting)",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Fraction of soil surface wetted by irrigation",
        valid_range=(0.1, 1.0),
        notes="Drip: 0.3-0.5; Sprinkler: 1.0; Surface: 1.0",
    ))
    efficiency: ParameterValue = field(default_factory=lambda: ParameterValue(
        name="efficiency", value=0.85, unit="-",
        source_reference="Typical drip irrigation efficiency",
        calibration_status=CalibrationStatus.ASSUMED,
        description="Irrigation application efficiency",
        valid_range=(0.5, 1.0),
    ))
    flow_rate_m3_per_hour: Optional[float] = None
    irrigated_area_m2: Optional[float] = None


def get_default_md2_parameters() -> tuple[CropParameters, SoilParameters]:
    """Return default MD2 pineapple and soil parameters.

    Returns
    -------
    tuple
        (CropParameters, SoilParameters) with literature/assumed values.
        Caller MUST check calibration_status before production use.
    """
    return CropParameters(), SoilParameters()
