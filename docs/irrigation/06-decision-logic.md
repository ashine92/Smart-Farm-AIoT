# Phase 6 – Agronomic Irrigation Decision Logic

**Date:** 2026-10-16  
**Status:** COMPLETED  
**Service:** `IrrigationDecisionService` (`backend/app/services/irrigation/decision_service.py`)

---

## 1. Decision Logic Architecture

The `IrrigationDecisionService` decouples mathematical hydrology from farm management policy.

```
                      +-----------------------------+
                      |   FAO-56 Daily Balance      |
                      |   Dr, RAW, TAW, Ks, Rain    |
                      +-----------------------------+
                                     |
                                     v
                       +---------------------------+
                       |    Is Dr <= 0.0 mm ?      |
                       +---------------------------+
                                /          \
                            YES             NO
                            /                 \
        +-------------------------+     +-----------------------------+
        |  POSSIBLE_EXCESS_WATER  |     |   Ks < 0.95 AND Dr > RAW ?  |
        |  Urgency: NONE          |     +-----------------------------+
        +-------------------------+              /             \
                                              YES               NO
                                              /                   \
                        +----------------------------+      +------------------+
                        | Rain forecast covers Dr ?  |      |   Dr >= RAW ?    |
                        +----------------------------+      +------------------+
                                 /          \                      /        \
                             YES             NO                YES           NO
                             /                 \               /               \
              +----------------------+   +-----------------------+    +--------------------+
              | NO_IRRIGATION_NEEDED |   | POSSIBLE_WATER_STRESS |    | Rain forecast >=   |
              | (Rain postponed)     |   | Urgency: HIGH / MEDIUM|    | threshold ?        |
              +----------------------+   +-----------------------+    +--------------------+
                                                                           /         \
                                                                        YES           NO
                                                                        /               \
                                                           +------------------+  +-------------------------+
                                                           | NO_IRRIGATION_   |  |  IRRIGATION_RECOMMENDED |
                                                           | NEEDED (Postpone)|  |  Urgency: MEDIUM        |
                                                           +------------------+  +-------------------------+
```

---

## 2. Decision Rules & Criteria

### 2.1 Water Balance Evaluation
1. **Field Capacity or Oversaturation ($Dr \le 0$):**
   - **Decision:** `POSSIBLE_EXCESS_WATER`
   - **Urgency:** `NONE`
   - **Action:** Turn off irrigation; monitor drainage ditches to prevent root rot (*Phytophthora nicotianae*).
2. **Crop Water Stress ($Dr > RAW$ and $K_s < 0.95$):**
   - When root-zone water depletion exceeds readily available water, the stress coefficient $K_s$ drops below 1.0:
     $$K_s = \frac{TAW - Dr}{(1 - p) TAW}$$
   - **Decision:** `POSSIBLE_WATER_STRESS`
   - **Urgency:** `HIGH` if $K_s < 0.80$, else `MEDIUM`
   - **Exception:** If incoming rain forecast $\ge Dr$ with $\ge 60\%$ probability within 48h, the decision transitions to `NO_IRRIGATION_NEEDED` with `LOW` urgency (Rain postponed).
3. **Management Deficit Trigger ($Dr \ge RAW$ and $K_s \ge 0.95$):**
   - **Decision:** `IRRIGATION_RECOMMENDED`
   - **Urgency:** `MEDIUM`
   - **Exception:** If incoming rain forecast $\ge 8$ mm with $\ge 60\%$ probability within 48h, irrigation is postponed.
4. **Adequate Soil Moisture ($0 < Dr < RAW$):**
   - **Decision:** `NO_IRRIGATION_NEEDED`
   - **Urgency:** `NONE`
   - **Action:** Maintain routine sensor and weather monitoring.

---

## 3. Quantitative Irrigation Calculations

When irrigation is recommended (`IRRIGATION_RECOMMENDED` or `POSSIBLE_WATER_STRESS`), the exact requirement is quantified:

### 3.1 Net Irrigation Depth ($I_{net}$)
$$I_{net} = \max(0, Dr) \quad [\text{mm}]$$
Brings root-zone soil water deficit back to field capacity.

### 3.2 Gross Irrigation Depth ($I_{gross}$)
$$I_{gross} = \frac{I_{net}}{E_a} \quad [\text{mm}]$$
Where $E_a$ is application efficiency (default: 0.85 for drip irrigation).

### 3.3 Required Irrigation Volume ($V$)
$$V = \frac{I_{gross}}{1000} \times A \quad [\text{m}^3]$$
$$V_{liters} = V \times 1000 \quad [\text{lít}]$$
Where $A$ is the irrigated plot area in $\text{m}^2$.

### 3.4 Pump Running Duration ($t$)
$$t_{hours} = \frac{V}{Q} \quad [\text{giờ}]$$
$$t_{minutes} = t_{hours} \times 60 \quad [\text{phút}]$$
Where $Q$ is the pump/system flow rate in $\text{m}^3/\text{giờ}$.

> **Safety Rule:** If plot area $A$ or pump flow rate $Q$ is not configured, the system **DOES NOT invent or assume pump duration**. It returns `net_depth_mm` and `gross_depth_mm` with an explicit notice that duration requires flow rate and area configuration.

---

## 4. In-Situ Sensor Telemetry & Conflict Detection

To detect sensor fouling, air gaps, or localized irrigation leaks:
1. **Model Equivalent VWC:**
   $$\theta_{model} = \theta_{FC} - \frac{Dr}{1000 \times Z_r}$$
2. **Discrepancy Check:**
   $$\Delta_{VWC} = |\theta_{sensor} - \theta_{model}| \times 100\%$$
3. If $\Delta_{VWC} > 12\%$:
   - Set `sensor_conflict_detected = True`
   - Append warning: *"Phát hiện mâu thuẫn giữa cảm biến (%VWC) và mô hình nước vùng rễ. Cần kiểm tra thực địa trước khi can thiệp."*
   - Sensor marked with `UNIT_UNVERIFIED` until field calibration curve is deployed.
