"""Versioned irrigation mapping in the existing, RBAC-protected Device.metadata.

No hardware defaults: a rated maximum or a command is never a calibration.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def finite(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('finite number required')
    if value < 0 or (positive and value == 0):
        raise ValueError('positive number required')
    return float(value)


def flow_l_min(value, unit):
    return finite(finite(value, positive=True) * {'L/min': 1, 'm3/h': 1000 / 60}[unit], positive=True)


def area_m2(value, unit):
    return finite(finite(value, positive=True) * {'m2': 1, 'ha': 10000}[unit], positive=True)


class Record(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

    @field_validator('*', mode='before')
    @classmethod
    def no_boolean_numbers(cls, value):
        if isinstance(value, bool): raise ValueError('boolean is not a numeric measurement')
        return value

    @field_validator('*', mode='after')
    @classmethod
    def aware_dates(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError('timestamp must include timezone')
        if isinstance(value, str) and not value.strip():
            raise ValueError('empty string')
        return value


class Area(Record):
    value: float = Field(gt=0)
    unit: Literal['m2', 'ha']
    source_reference: str


class Efficiency(Record):
    value: float = Field(gt=0, le=1)
    source_reference: str


class Calibration(Record):
    id: str
    version: str
    status: Literal['CALIBRATED']
    value: float = Field(gt=0)
    unit: Literal['L/min', 'm3/h']
    method: str
    measured_at: datetime
    valid_from: datetime
    valid_to: datetime | None = None
    operating_configuration: str
    source_reference: str
    uncertainty_l_min: float | None = Field(default=None, ge=0)

    @model_validator(mode='after')
    def validity(self):
        flow_l_min(self.value, self.unit)
        if self.measured_at > self.valid_from or (self.valid_to and self.valid_to <= self.valid_from):
            raise ValueError('invalid calibration validity')
        if self.method.lower() in {'nominal', 'rated', 'maximum', 'datasheet'}:
            raise ValueError('nominal specification is not a calibration')
        return self


class Meter(Record):
    kind: Literal['counter', 'rate']
    key: str = Field(pattern=r'^[\w.:-]{1,80}$')
    unit: Literal['L', 'm3', 'L/min', 'm3/h']
    source_reference: str
    max_flow_l_min: float = Field(gt=0)
    rollover_modulus: float | None = Field(default=None, gt=0)

    @model_validator(mode='after')
    def units(self):
        if self.unit not in ({'L', 'm3'} if self.kind == 'counter' else {'L/min', 'm3/h'}):
            raise ValueError('meter unit mismatch')
        if self.kind == 'rate' and self.rollover_modulus is not None:
            raise ValueError('rollover only applies to counters')
        return self


class ZoneMapping(Record):
    zone_id: str = Field(pattern=r'^[\w.:-]{1,80}$')
    version: str
    valid_from: datetime
    valid_to: datetime | None = None
    timezone: str
    channel_id: str = Field(pattern=r'^[\w.:-]{1,80}$')
    state_keys: list[str] = Field(min_length=1, max_length=16)
    area: Area
    source_reference: str
    operating_configuration: str
    delivery_mode: Literal['dedicated', 'valve']
    valve_key: str | None = Field(default=None, pattern=r'^[\w.:-]{1,80}$')
    # Sampled relay state is NOT an exact switching event. Bounded left-hold
    # interpolation must be explicitly authorized in this historical mapping.
    state_semantics: Literal['periodic_samples', 'transition_events'] = 'periodic_samples'
    interpolation: Literal['bounded_hold', 'none'] = 'none'
    max_gap_seconds: float = Field(gt=0, le=86400)
    efficiency: Efficiency | None = None
    calibrations: list[Calibration] = Field(default_factory=list, max_length=100)
    meter: Meter | None = None

    @model_validator(mode='after')
    def validity(self):
        ZoneInfo(self.timezone)
        area_m2(self.area.value, self.area.unit)
        import re
        if any(not re.fullmatch(r'[\w.:-]{1,80}', key) for key in self.state_keys):
            raise ValueError('invalid historical state telemetry key')
        if self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError('invalid mapping validity')
        if self.delivery_mode == 'valve' and not self.valve_key:
            raise ValueError('valve telemetry required')
        for cal in self.calibrations:
            if cal.operating_configuration != self.operating_configuration:
                raise ValueError('calibration operating configuration mismatch')
        ordered = sorted(self.calibrations, key=lambda c: c.valid_from)
        if len({(c.id, c.version) for c in ordered}) != len(ordered):
            raise ValueError('duplicate calibration version')
        for first, second in zip(ordered, ordered[1:]):
            if first.valid_to is None or first.valid_to > second.valid_from:
                raise ValueError('overlapping calibrations')
        return self


def mappings(metadata):
    raw = metadata.get('irrigation_zones', [])
    if not isinstance(raw, list) or len(raw) > 100:
        raise ValueError('irrigation_zones must be a bounded array')
    rows = [ZoneMapping.model_validate(row) for row in raw]
    for i, row in enumerate(rows):
        for other in rows[i + 1:]:
            overlap = ((row.valid_to is None or other.valid_from < row.valid_to)
                       and (other.valid_to is None or row.valid_from < other.valid_to))
            if row.zone_id == other.zone_id and overlap:
                raise ValueError('overlapping zone mapping versions')
            if row.channel_id == other.channel_id and overlap and row.zone_id != other.zone_id:
                if row.delivery_mode != 'valve' or other.delivery_mode != 'valve' or row.valve_key == other.valve_key:
                    raise ValueError('shared pump requires distinct verified valve telemetry')
    return rows


def validate_update(previous, updated):
    """Keep old versions immutable; use a new bounded version for changes."""
    mappings(updated)
    old = previous.get('irrigation_zones', [])
    new = updated.get('irrigation_zones', [])
    # Closing the validity of an open version is allowed; its other fields stay immutable.
    for row in old:
        match = next((r for r in new if (r.get('zone_id'), r.get('version')) == (row.get('zone_id'), row.get('version'))), None)
        if match is None or {k: v for k, v in row.items() if k != 'valid_to'} != {k: v for k, v in match.items() if k != 'valid_to'}:
            raise ValueError('historical irrigation mapping is immutable')
        if row.get('valid_to') is not None and match.get('valid_to') != row.get('valid_to'):
            raise ValueError('historical validity is immutable')
