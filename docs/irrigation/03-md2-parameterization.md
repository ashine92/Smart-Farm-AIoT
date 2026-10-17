# Phase 3 – MD2 Pineapple Parameterization

**Date:** 2026-10-16  
**Status:** DONE (Literature-based; FIELD_VALIDATION_NOT_AVAILABLE)

---

## 1. Crop Coefficient Values

### 1.1 FAO-56 Reference (Pineapple, General)

From FAO-56 Table 12 (Allen et al., 1998, p.110):

| Parameter | Value | Source | Status |
|---|---|---|---|
| Kcm_ini | 0.50 | FAO-56 Table 12, "Pineapple" | LITERATURE_REFERENCE |
| Kcm_mid | 0.30 | FAO-56 Table 12, "Pineapple" | LITERATURE_REFERENCE |
| Kcm_end | 0.30 | FAO-56 Table 12, "Pineapple" | LITERATURE_REFERENCE |

> **⚠️ IMPORTANT NOTE:** FAO-56 lists pineapple Kc values that are unusually low (Kcm_mid = 0.30) compared to most crops. This is because pineapple is a CAM (Crassulacean Acid Metabolism) plant with extremely low transpiration rates. Stomata open primarily at night. These values reflect the unique physiology of pineapple and should NOT be replaced with values from other crops.

From FAO-56 Table 17 (Kcb values):

| Parameter | Value | Source | Status |
|---|---|---|---|
| Kcb_ini | 0.15 | FAO-56 Table 17, "Pineapple" | LITERATURE_REFERENCE |
| Kcb_mid | 0.25 | FAO-56 Table 17, "Pineapple" | LITERATURE_REFERENCE |
| Kcb_end | 0.25 | FAO-56 Table 17, "Pineapple" | LITERATURE_REFERENCE |

### 1.2 MD2-Specific Adjustments
- **No MD2-specific Kc/Kcb calibration data found in published literature**
- MD2 (also known as "Extra Sweet" or "Golden Pineapple") is an Ananas comosus hybrid
- Physiological characteristics (CAM metabolism) are shared with general pineapple
- **Status:** Using FAO-56 general pineapple values. Calibration status = `LITERATURE_REFERENCE`
- **Recommendation:** Field calibration needed for MD2 under local conditions

## 2. Growth Stage Mapping

### 2.1 Pineapple Growth Cycle
Typical MD2 pineapple cycle: 14-18 months from planting to harvest.

FAO-56 Table 11 does not include explicit pineapple stage lengths. The following mapping is based on tropical pineapple cultivation literature:

| FAO-56 Stage | MD2 Phase | Duration (days) | Source | Status |
|---|---|---|---|---|
| Initial (Lini) | Establishment after planting | 60 | Estimated from cultivation guides | ASSUMED |
| Development (Ldev) | Vegetative growth | 120 | Estimated from cultivation guides | ASSUMED |
| Mid-season (Lmid) | Active growth + flower induction + fruit development | 180 | Estimated from cultivation guides | ASSUMED |
| Late-season (Lend) | Fruit maturation + harvest | 60 | Estimated from cultivation guides | ASSUMED |
| **Total** | | **420 days (~14 months)** | | |

> **⚠️ CRITICAL LIMITATION:**
> - These stage lengths are ESTIMATES based on general tropical pineapple cultivation.
> - Actual durations vary significantly with:
>   - Planting material (sucker vs. crown vs. slip)
>   - Chemical induction timing (ethephon/calcium carbide)
>   - Climate and latitude
>   - Management practices
> - The FAO-56 four-stage model may not perfectly represent pineapple's continuous vegetative growth pattern.
> - Chemical flower induction creates an artificial transition point not typical of other crops.
> - **Calibration status: ASSUMED — requires field validation**

### 2.2 Plant Height

| Parameter | Value | Unit | Source | Status |
|---|---|---|---|---|
| hini | 0.20 | m | Cultivation literature | ASSUMED |
| hmax | 1.20 | m | FAO-56 Table 12 (pineapple) | LITERATURE_REFERENCE |

## 3. Root Zone Parameters

### 3.1 Rooting Depth

| Parameter | Value | Unit | Source | Status |
|---|---|---|---|---|
| Zrini | 0.15 | m | Estimated (shallow at planting) | ASSUMED |
| Zrmax | 0.30-0.60 | m | FAO-56 Table 22; pineapple literature | LITERATURE_REFERENCE |

> **Note:** Pineapple has a notably shallow root system. FAO-56 Table 22 lists 0.30-0.60 m for pineapple. Using 0.30 m as default (conservative) with note that deeper values possible in well-drained soils.

### 3.2 Depletion Fraction

| Parameter | Value | Source | Status |
|---|---|---|---|
| pbase | 0.50 | FAO-56 Table 22, "Pineapple" | LITERATURE_REFERENCE |

> p represents the fraction of TAW that can be depleted before water stress occurs. For pineapple, p = 0.50 means the crop can tolerate 50% depletion before stress, which aligns with its drought-tolerant CAM physiology.

## 4. Soil Parameters

### 4.1 Default Values (MUST BE CONFIGURED PER SITE)

The following are placeholder values for tropical agricultural soils. **These MUST be replaced with site-specific data when available.**

| Parameter | Default | Unit | Typical Range | Status |
|---|---|---|---|---|
| thetaFC | 0.30 | cm³/cm³ | 0.20-0.45 | ASSUMED (loam) |
| thetaWP | 0.15 | cm³/cm³ | 0.05-0.25 | ASSUMED (loam) |
| theta0 | 0.25 | cm³/cm³ | FC-dependent | ASSUMED |
| Ze | 0.10 | m | 0.10-0.15 | ASSUMED (FAO-56 Table 19) |
| REW | 8.0 | mm | 6-12 | ASSUMED (FAO-56 Table 19, loam) |

> **⚠️ WARNING:** Using default soil values introduces significant uncertainty. The water balance model is highly sensitive to FC and WP values. Site-specific soil analysis (or at minimum, soil texture classification) is strongly recommended.

### 4.2 Soil Texture Reference (FAO-56 Table 19)

| Soil Type | FC (cm³/cm³) | WP (cm³/cm³) | TAW (mm/m) | Ze (m) | REW (mm) |
|---|---|---|---|---|---|
| Sand | 0.07-0.17 | 0.02-0.07 | 54-100 | 0.10 | 2-7 |
| Loamy Sand | 0.11-0.19 | 0.03-0.10 | 60-120 | 0.10 | 4-8 |
| Sandy Loam | 0.18-0.28 | 0.06-0.16 | 100-170 | 0.10 | 6-10 |
| Loam | 0.20-0.30 | 0.07-0.17 | 120-170 | 0.10 | 8-10 |
| Clay Loam | 0.27-0.39 | 0.12-0.23 | 110-170 | 0.10 | 8-12 |
| Clay | 0.32-0.40 | 0.20-0.24 | 100-200 | 0.10 | 8-12 |

## 5. Irrigation System Parameters

| Parameter | Default | Unit | Notes | Status |
|---|---|---|---|---|
| fw (wetted fraction) | 1.00 | - | Full surface irrigation | ASSUMED |
| Irrigation efficiency | 0.85 | - | Drip system typical | ASSUMED |

> If drip irrigation is used, fw should be reduced (0.3-0.5 typical for drip). This significantly affects evaporation calculations.

## 6. Climate/Location Parameters

| Parameter | Value | Unit | Source | Status |
|---|---|---|---|---|
| Latitude | 10.8231 | °N | Config `weather_latitude` | CONFIGURED |
| Longitude | 106.6297 | °E | Config `weather_longitude` | CONFIGURED |
| Elevation | 10 | m | Estimated (HCMC lowland) | ASSUMED |
| Wind measurement height | 10 | m | OWM standard | ASSUMED |
| Reference crop type | Short (S) | - | Grass reference (ETo) | STANDARD |

## 7. Parameter Provenance Summary

| Category | LITERATURE_REFERENCE | ASSUMED | FIELD_MEASURED | CALIBRATED |
|---|---|---|---|---|
| Crop coefficients (Kc, Kcb) | 6 values | 0 | 0 | 0 |
| Growth stages | 0 | 4 values | 0 | 0 |
| Plant height | 1 value | 1 value | 0 | 0 |
| Root depth | 1 value | 1 value | 0 | 0 |
| Depletion fraction | 1 value | 0 | 0 | 0 |
| Soil properties | 0 | 5 values | 0 | 0 |
| Location | 2 values | 1 value | 0 | 0 |

**Total: 9 LITERATURE_REFERENCE, 12 ASSUMED, 0 FIELD_MEASURED, 0 CALIBRATED**

> This parameterization is suitable for development and testing. Production use requires field validation and calibration.
