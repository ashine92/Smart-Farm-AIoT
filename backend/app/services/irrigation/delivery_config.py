"""Irrigation zone delivery configuration schema, unit conversions, and version immutability."""
from __future__ import annotations

from datetime import datetime
import math
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _ensure_positive_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    f = float(value)
    if not math.isfinite(f) or f <= 0:
        raise ValueError(f"{label} must be positive and finite")
    return f


def flow_l_min(value: Any, unit: str) -> float:
    """Convert flow rate to L/min."""
    v = _ensure_positive_finite(value, "flow")
    u = (unit or "").strip()
    if u == "L/min":
        return v
    if u in {"m3/h", "m³/h"}:
        return v * (1000.0 / 60.0)
    if u == "L/s":
        return v * 60.0
    if u == "L/h":
        return v / 60.0
    raise ValueError(f"Unsupported flow unit: {unit}")


def area_m2(value: Any, unit: str) -> float:
    """Convert zone area to m2."""
    v = _ensure_positive_finite(value, "area")
    u = (unit or "").strip()
    if u in {"m2", "m²"}:
        return v
    if u == "ha":
        return v * 10000.0
    raise ValueError(f"Unsupported area unit: {unit}")


class AreaSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float
    unit: str = "m2"
    source_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate(self) -> "AreaSpec":
        area_m2(self.value, self.unit)
        return self


class EfficiencySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float
    source_reference: str = Field(min_length=1)

    @field_validator("value", mode="before")
    @classmethod
    def _check_eff(cls, v: Any) -> float:
        f = _ensure_positive_finite(v, "efficiency")
        if f > 1.0:
            raise ValueError("efficiency must be in (0, 1]")
        return f


class CalibrationRecord(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    status: Literal["CALIBRATED"] = "CALIBRATED"
    value: float
    unit: str = "L/min"
    method: str = Field(min_length=1)
    measured_at: str
    valid_from: str
    valid_to: Optional[str] = None
    operating_configuration: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate(self) -> "CalibrationRecord":
        flow_l_min(self.value, self.unit)
        forbidden = {"datasheet", "nominal", "nameplate", "spec", "catalog"}
        if self.method.strip().casefold() in forbidden:
            raise ValueError("Nominal datasheet flow cannot substitute for physical calibration")
        datetime.fromisoformat(self.valid_from.replace("Z", "+00:00"))
        if self.valid_to:
            datetime.fromisoformat(self.valid_to.replace("Z", "+00:00"))
        return self


class MeterSpec(BaseModel):
    model_config = ConfigDict(extra="allow")
    kind: Literal["counter", "rate"]
    key: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    max_flow_l_min: float
    rollover_modulus: Optional[float] = None
    source_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate(self) -> "MeterSpec":
        _ensure_positive_finite(self.max_flow_l_min, "max_flow_l_min")
        if self.rollover_modulus is not None:
            _ensure_positive_finite(self.rollover_modulus, "rollover_modulus")
        return self


class ZoneMapping(BaseModel):
    model_config = ConfigDict(extra="allow")
    zone_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    valid_from: str
    valid_to: Optional[str] = None
    timezone: str = "Asia/Ho_Chi_Minh"
    channel_id: str = Field(min_length=1)
    state_keys: List[str] = Field(min_length=1)
    area: AreaSpec
    source_reference: str = Field(min_length=1)
    operating_configuration: str = Field(min_length=1)
    delivery_mode: Literal["dedicated", "valve"] = "dedicated"
    valve_key: Optional[str] = None
    state_semantics: str = "periodic_samples"
    max_gap_seconds: int = 120
    interpolation: str = "bounded_hold"
    efficiency: Optional[EfficiencySpec] = None
    calibrations: List[CalibrationRecord] = Field(default_factory=list)
    meter: Optional[MeterSpec] = None

    @model_validator(mode="after")
    def _validate(self) -> "ZoneMapping":
        vf = datetime.fromisoformat(self.valid_from.replace("Z", "+00:00"))
        if vf.tzinfo is None:
            raise ValueError("valid_from requires timezone")
        if self.valid_to:
            vt = datetime.fromisoformat(self.valid_to.replace("Z", "+00:00"))
            if vt.tzinfo is None or vt <= vf:
                raise ValueError("valid_to must be timezone-aware and after valid_from")
        if self.delivery_mode == "valve" and not self.valve_key:
            raise ValueError("valve delivery_mode requires valve_key")
        return self


def mappings(metadata: Optional[Dict[str, Any]]) -> List[ZoneMapping]:
    """Parse and validate irrigation_zones from device metadata."""
    meta = metadata or {}
    raw_zones = meta.get("irrigation_zones")
    if raw_zones is None:
        return []
    if not isinstance(raw_zones, list):
        raise ValueError("irrigation_zones must be a list")
    parsed = [ZoneMapping.model_validate(item) for item in raw_zones]

    # Disallow two dedicated zones sharing the same channel at overlapping times without valve discrimination
    dedicated_by_channel: Dict[str, List[ZoneMapping]] = {}
    for z in parsed:
        if z.delivery_mode == "dedicated":
            dedicated_by_channel.setdefault(z.channel_id, []).append(z)
    for ch, items in dedicated_by_channel.items():
        zone_ids = {z.zone_id for z in items}
        if len(zone_ids) > 1:
            raise ValueError(f"Channel '{ch}' cannot map multiple dedicated zones without valves")
    return parsed


def validate_update(old_metadata: Optional[Dict[str, Any]], new_metadata: Optional[Dict[str, Any]]) -> None:
    """Ensure historical zone mapping versions are immutable (only closing open valid_to is allowed)."""
    old_zones = {(z.zone_id, z.version): z for z in mappings(old_metadata)}
    new_zones = {(z.zone_id, z.version): z for z in mappings(new_metadata)}

    for key, old_z in old_zones.items():
        if key not in new_zones:
            raise ValueError(f"Historical irrigation mapping {key} is immutable and cannot be deleted")
        new_z = new_zones[key]
        old_dump = old_z.model_dump()
        new_dump = new_z.model_dump()
        if old_z.valid_to is None and new_z.valid_to is not None:
            old_dump["valid_to"] = new_z.valid_to
        if old_dump != new_dump:
            raise ValueError(f"Historical irrigation mapping {key} is immutable; create a new version instead")
