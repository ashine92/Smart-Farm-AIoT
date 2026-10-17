# Phase 9 – Limitations & Operational Constraints

**Date:** 2026-10-16  
**Status:** COMPLETED  
**Category:** Risk Management, Agronomic Boundary Conditions, Scientific Transparency  

---

## 1. Executive Summary

This document transparently defines the agronomic, meteorological, and technological boundaries of the FAO-56 Irrigation Decision Support Tool for MD2 Pineapple.

---

## 2. Agronomic & Biological Limitations

### 2.1 Pineapple CAM Physiology vs FAO-56 Assumption
- **Standard FAO-56 Model Assumption:** Assumes $C_3$ or $C_4$ plants where stomata open during daylight in response to solar radiation and vapor pressure deficit ($VPD$).
- **Pineapple Reality (CAM - Crassulacean Acid Metabolism):** Stomata open predominantly at night when temperatures are cool ($18 - 25^\circ C$) and humidity is high. During the day, stomata close tightly to conserve moisture.
- **Impact on Model:** Pineapple has an exceptionally low basal crop coefficient ($K_{cb} \approx 0.15 - 0.25$, $K_{cm} \approx 0.30 - 0.50$). Applying standard agricultural intuition (e.g. assuming $K_c \approx 1.0$) causes a 200–300% overestimation of water requirements.
- **Mitigation:** The system uses FAO-56 Table 12/17 pineapple parameters and refuses to accept generic default crop values.

### 2.2 Lack of MD2 Cultivar-Specific Field Calibration
- **Constraint:** Published FAO-56 crop coefficients represent generic pineapple (*Ananas comosus*), primarily Smooth Cayenne. MD2 is an *Ananas comosus var. comosus* hybrid with slightly higher vegetative biomass and sweetness.
- **Status:** Marked explicitly as `LITERATURE_REFERENCE` (uncalibrated for local soil/climate).
- **Required Action:** On-farm neutron probe, TDR, or capacitance probe profiling across a complete 14-month cropping cycle to calibrate stage lengths and $K_c$ curve.

### 2.3 Artificial Flower Induction (Forcing)
- **Constraint:** Commercial MD2 cultivation involves chemical floral induction (ethephon or calcium carbide) around month 8–10 to synchronize flowering.
- **Model Impact:** FAO-56 assumes smooth trapezoidal transitions ($L_{ini} \rightarrow L_{dev} \rightarrow L_{mid} \rightarrow L_{end}$). Artificial induction causes sudden physiological transitions that do not strictly adhere to degree-day curves.

---

## 3. Meteorological & Data Limitations

### 3.1 Solar Radiation ($S_{rad}$) Gap
- **Constraint:** Local IoT weather stations and OpenWeatherMap free-tier APIs do not supply measured shortwave solar radiation ($MJ/m^2/d$).
- **Method Used:** Estimated using FAO-56 Eq. 50 (Hargreaves formula: $R_s = k_{Rs} \sqrt{T_{max} - T_{min}} R_a$) with $k_{Rs} = 0.16$.
- **Uncertainty:** Under heavy tropical cloud cover or prolonged monsoon drizzle, temperature range may underestimate cloud transmittance, introducing up to $\pm 15\%$ error in $ET_0$.
- **Status:** Flagged as `PARTIAL_ESTIMATED` with quality penalty.

### 3.2 In-Situ Rainfall Absence
- **Constraint:** Without a calibrated tipping-bucket rain gauge on the farm plot, rainfall is retrieved from gridded numerical weather models (OpenWeatherMap).
- **Risk:** Tropical convective rain showers can be extremely localized. A storm cell 3 km away may register in the API but miss the farm entirely, or vice versa.
- **Status:** Provenance marked as `API` or `FORECAST`.

---

## 4. IoT Soil Moisture Sensor Limitations

### 4.1 Unit Ambiguity & Lack of Site-Specific Soil Calibration
- **Constraint:** Current IoT telemetry stores `soil_moisture` as a numeric percentage without specifying sensor brand, measurement depth, or calibration curve (capacitive vs frequency domain).
- **Risk:** Converting raw sensor readings directly into volumetric water content ($\theta$) without laboratory soil-core calibration (gravimetric oven-drying) introduces significant bias.
- **System Guardrail:** Sensor readings are flagged as `UNIT_UNVERIFIED`. The decision service uses soil moisture solely as an independent sanity check (`SensorObservationInput`), not as a direct state variable override.

---

## 5. System Safety Guardrails

| Constraint | Enforcement Mechanism |
|---|---|
| **No Automated Pump Actuation** | The backend exposes advisory recommendations only. No actuator commands or MQTT relays are triggered by the model. |
| **Missing Data Safety** | If weather records are missing, the calculation service raises `InsufficientWeatherDataError` rather than guessing. |
| **Duration Calculation Guard** | Pump running duration is ONLY computed if both `irrigated_area_m2` and `flow_rate_m3_h` are configured. Never guessed. |
| **Rain Imminent Safety** | If forecast rain $\ge 8$ mm with $\ge 60\%$ probability within 48h, irrigation is withheld to prevent root asphyxiation and fertilizer leaching. |
