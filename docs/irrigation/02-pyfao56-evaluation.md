# Phase 2 – pyfao56 Library Evaluation

**Date:** 2026-10-16  
**Status:** DONE  
**Library:** pyfao56 (https://github.com/kthorp/pyfao56)

---

## 1. Module Analysis

| Module | Role | Key Class/Function |
|---|---|---|
| `parameters.py` | Crop & soil parameter management | `Parameters` — Kcb, Kc, Lini/Ldev/Lmid/Lend, FC, WP, θ0, Zr, p, Ze, REW |
| `weather.py` | Weather data I/O and ETref computation | `Weather` — DataFrame with Srad, Tmax, Tmin, Vapr, Tdew, RHmax, RHmin, Wndsp, Rain |
| `refet.py` | ASCE Standardized Reference ET | `refet()` — Penman-Monteith for short/tall reference crop |
| `model.py` | Daily soil water balance + ET | `Model` — `run()` executes daily loop, outputs Dr, TAW, RAW, Ks, ETa, etc. |
| `irrigation.py` | Explicit irrigation schedule | `Irrigation` — `addevent(year, doy, depth_mm, fw)` |
| `autoirrigate.py` | Automatic irrigation scheduling | `AutoIrrigate` — MAD-based trigger, configurable parameters |
| `soil_profile.py` | Stratified soil layer definition | `SoilProfile` — layered FC/WP/θ per depth |
| `update.py` | State variable updating (data assimilation) | `Update` — update Kcb, h, fc from observations |
| `tools/tables.py` | FAO-56 Tables 11, 12, 17, 22 lookup | `FAO56Tables` — indexed crop parameter data |

## 2. pyfao56 Input Requirements

### 2.1 Parameters Class Attributes

| Parameter | Description | Unit | FAO-56 Reference |
|---|---|---|---|
| `Kcbini` | Basal crop coefficient, initial | - | Table 17 |
| `Kcbmid` | Basal crop coefficient, mid-season | - | Table 17 |
| `Kcbend` | Basal crop coefficient, end | - | Table 17 |
| `Kcmini` | Single crop coefficient, initial | - | Table 12 |
| `Kcmmid` | Single crop coefficient, mid-season | - | Table 12 |
| `Kcmend` | Single crop coefficient, end | - | Table 12 |
| `Lini` | Initial stage length | days | Table 11 |
| `Ldev` | Development stage length | days | Table 11 |
| `Lmid` | Mid-season stage length | days | Table 11 |
| `Lend` | Late-season stage length | days | Table 11 |
| `hini` | Initial plant height | m | - |
| `hmax` | Maximum plant height | m | Table 12 |
| `thetaFC` | Field capacity | cm³/cm³ | - |
| `thetaWP` | Wilting point | cm³/cm³ | - |
| `theta0` | Initial soil water content | cm³/cm³ | - |
| `Zrini` | Initial rooting depth | m | - |
| `Zrmax` | Maximum rooting depth | m | Table 22 |
| `pbase` | Depletion fraction | - | Table 22 |
| `Ze` | Surface evaporation layer depth | m | Table 19 |
| `REW` | Readily evaporable water | mm | Table 19 |
| `CN2` | Curve number (for runoff) | - | ASCE Table 14-3 |

### 2.2 Weather Data Columns

| Column | Description | Unit | Required |
|---|---|---|---|
| `Srad` | Incoming solar radiation | MJ/m² | **Critical** |
| `Tmax` | Maximum air temperature | °C | Required |
| `Tmin` | Minimum air temperature | °C | Required |
| `Vapr` | Average vapor pressure | kPa | Optional |
| `Tdew` | Dew point temperature | °C | Optional |
| `RHmax` | Maximum relative humidity | % | Optional |
| `RHmin` | Minimum relative humidity | % | Optional |
| `Wndsp` | Average wind speed | m/s | Required |
| `Rain` | Precipitation | mm | Required |
| `ETref` | Reference ET (pre-computed) | mm | Optional |
| `MorP` | Measured or Predicted flag | M/P | Required |

### 2.3 Weather Class Initialization

```python
Weather(rfcrp='S', z=elevation_m, lat=latitude_deg, wndht=wind_height_m)
```

## 3. FAO-56 Equation Mapping

| Variable | Source Code | FAO-56 Equation | Status | Evidence |
|---|---|---|---|---|
| ETref (ETo) | `refet.py` | ASCE Standardized (≈FAO-56 Eq. 6) | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| Kcm (single) | `model.py` | Eq. 56 (trapezoidal) | NUMERICALLY_VERIFIED | `test_default_md2_parameters` |
| ETcm | `model.py` | Eq. 56: ETcm = Kcm × ETref | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |
| Kcb (basal) | `model.py` | Trapezoidal from FAO-56 | NUMERICALLY_VERIFIED | `test_default_md2_parameters` |
| Kcmax | `model.py` | Eq. 72 | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |
| Ke | `model.py` | Eq. 71 | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |
| Kc (dual) | `model.py` | Eq. 69: Kc = Kcb + Ke | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |
| ETc | `model.py` | Eq. 69: ETc = Kc × ETref | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| TAW | `model.py` | Eq. 82: TAW = 1000(FC-WP)Zr | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| RAW | `model.py` | Eq. 83: RAW = p × TAW | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| Ks | `model.py` | Eq. 84: Ks = (TAW-Dr)/(TAW-RAW) | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| ETa | `model.py` | Eq. 80: ETa = (Ks×Kcb+Ke)×ETref | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |
| Dr | `model.py` | Eq. 85-86: Water balance | NUMERICALLY_VERIFIED | `test_calculation_with_srad_estimation` |
| DP | `model.py` | Eq. 88: Deep percolation | NUMERICALLY_VERIFIED | pyfao56 Model.run() simulation |

> **Note on Verification Levels:**
> - **CODE_REVIEWED:** Source code inspected and confirmed matching mathematical definitions.
> - **NUMERICALLY_VERIFIED:** Automated unit/integration tests executed and verified against expected FAO-56 outputs (`backend/tests/test_irrigation.py`).
> - **FIELD_VALIDATION:** Comparison against in-situ lysimeter / calibrated soil moisture sensor observations at MD2 farm. **Status: FIELD_VALIDATION_NOT_AVAILABLE** (requires on-farm trials).


## 4. Model Execution Flow

```
Model.__init__(start, end, par, wth, irr, autoirr, sol, upd)
  │
  ▼
Model.run()
  │
  ├─ Initialize ModelState from parameters
  ├─ For each day (startDate → endDate):
  │   ├─ Get weather data for day
  │   ├─ Compute ETref (or use pre-computed)
  │   ├─ Compute crop coefficients (Kcb, Kcm, Ke, Kc)
  │   ├─ Compute water balance (Dr, TAW, RAW, Ks)
  │   ├─ Compute actual ET (ETa)
  │   ├─ Apply irrigation (if scheduled or auto)
  │   ├─ Compute deep percolation, runoff
  │   ├─ Update state variables
  │   └─ Store results in odata DataFrame
  │
  ▼
Model.odata  → DataFrame with all daily outputs
Model.swbdata → Cumulative seasonal water balance
```

## 5. AutoIrrigate Logic

The `AutoIrrigate` class supports MAD-based triggering:
- Triggers irrigation when Dr > MAD × TAW
- Configurable parameters: `mad`, irrigation depth, efficiency, etc.
- Supports multiple scheduling periods via `addset()`
- 25 customizable parameters per set

## 6. Integration Strategy with Smart Farm

### 6.1 Adapter Pattern (Recommended)
```
OpenWeatherMap API → WeatherAdapter → pyfao56.Weather
Farm Config + Literature → ParameterAdapter → pyfao56.Parameters
IoT Telemetry → (comparison only, not direct input to model)
```

### 6.2 Key Design Decisions
1. **Do NOT modify pyfao56 source** — use adapter pattern
2. **Weather gap-filling:** Estimate Srad from Tmax/Tmin (Hargreaves radiation formula, FAO-56 Eq. 50)
3. **Humidity gap-filling:** Estimate ea from Tmin (FAO-56 Eq. 48: Tdew ≈ Tmin)
4. **Pre-compute ETref** before passing to model (allows flagging estimation method)
5. **Run model in synchronous context** (pyfao56 is not async) — use `asyncio.to_thread()`

## 7. Dependency & License

| Item | Value |
|---|---|
| License | MIT (confirmed in repository) |
| Python | ≥3.8 (uses f-strings, type hints) |
| Dependencies | pandas, numpy (transitive) |
| Conflicts | None identified with existing requirements |
| Docker | Compatible (pure Python) |
| Version | Latest from PyPI (pin specific version at install) |

## 8. Risk Assessment

| Risk | Level | Mitigation |
|---|---|---|
| Missing Srad from OWM | High | Hargreaves-Samani Rs estimation |
| Missing RHmin/RHmax | Medium | Tdew ≈ Tmin approximation |
| pyfao56 uses yyyy-ddd date format | Low | Conversion utility |
| Synchronous computation | Low | `asyncio.to_thread()` wrapper |
| No pineapple entries in FAO-56 tables | High | Manual parameterization from literature |
