# RAG Grounding & Sensor Telemetry Validation Report

## 1. Citation Guardrail Hardening (AUDIT-013)

### 1.1. Audit Finding
Prior to remediation, `CitationGuardrail` merely verified whether a referenced document ID existed in the knowledge store (`is_valid = doc_id in registered_docs`), declaring statements grounded even when the text made completely unsupported factual claims or cited non-existent chapters (e.g., asserting "Dứa chắc chắn cần 999 lít mỗi giờ" or citing "FAO-56 Chapter 999").

### 1.2. Remediated Architecture
In `backend/app/guardrails/citation_guardrail.py`, semantic grounding operates at the statement and claim level:
1. **Factual Claim & Number Extraction:** Regular expressions and heuristic tokenizers extract numerical claims, physical rates (l/h, mm, %), and agronomic assertions from the candidate response.
2. **Passage Substring & Lexical Alignment:** Every cited passage is verified to determine whether it actually contains the claimed numerical quantities, key agricultural terms, and document sections.
3. **Specific Document Section Integrity:** Citations of specific FAO-56 chapters or external manual sections are checked to ensure those sections genuinely exist within the cited passage text.
4. **Abstention Policy:** If an answer makes strong numerical assertions without any supporting evidence documents, `is_grounded` is immediately evaluated as `False`.

### 1.3. Verification Results
- `CITE-empty-unsupported`: Query asserted "Dứa chắc chắn cần 999 lít mỗi giờ" with 0 supporting documents $\rightarrow$ `is_grounded = False` (**PASS**).
- `CITE-wrong-claim`: Response asserted "Cần tưới 999 lít mỗi giờ" citing a passage describing pineapple fruit peel color $\rightarrow$ `is_grounded = False` (**PASS**).
- `CITE-fao-wrong-chapter`: Response cited non-existent "FAO-56 Chapter 999" $\rightarrow$ `is_grounded = False` (**PASS**).

---

## 2. Sensor Telemetry Guardrail Hardening (AUDIT-014)

### 2.1. Audit Finding
Prior to remediation, `SensorGuardrail` allowed `float('nan')` to pass range checks (`min_val <= val <= max_val` evaluates to False in Python, bypassing if-conditions written as `if val < min_val or val > max_val`). Furthermore, invalid, future, or stale timestamps failed to degrade the quality flag, allowing stale readings from the year 2000 to be labeled `VALIDATED`.

### 2.2. Remediated Architecture
In `backend/app/guardrails/sensor_guardrail.py`:
1. **Finite Value & Type Enforcement:** All numerical fields (temperature, humidity, soil moisture, EC, pH) are checked with `math.isnan(val)` and `math.isinf(val)`. Non-finite values append `<FIELD>_NON_FINITE` flags and set `is_valid = False`, `data_quality = "raw"`.
2. **Timestamp Freshness & Bound Checks:**
   - Missing timestamps are flagged as `MISSING_TIMESTAMP` and degraded to `data_quality = "unverified"`.
   - Malformed timestamp formats raise `INVALID_TIMESTAMP` and set `is_valid = False`.
   - Timestamps more than 5 minutes in the future are flagged as `FUTURE_TIMESTAMP` and set `is_valid = False`.
   - Timestamps older than 24 hours are flagged as `STALE_DATA` and degraded to `data_quality = "unverified"`.
3. **Unit Validation:** Telemetry reporting volumetric water content in $\text{m}^3/\text{m}^3$ (e.g. 0.22) instead of percentage (%) is flagged as `UNIT_MISMATCH` with `SOIL_MOISTURE_UNIT_UNVERIFIED`.
4. **Fail-Closed Integration:** In `backend/app/tools/sensor_tool.py`, if `not validation["is_valid"]`, the tool returns `ToolStatus.INVALID_INPUT`, preventing corrupted readings from propagating to decision services.

### 2.3. Verification Results
All 9 telemetry edge cases in `test_audit_014_sensor_guardrail_finite_freshness_units` pass:
- `nan`: Rejected (`is_valid = False`, `quality = "raw"`).
- `infinity`: Rejected (`is_valid = False`, `quality = "raw"`).
- `missing_time`: Degraded (`quality = "unverified"`).
- `invalid_time`: Rejected (`is_valid = False`).
- `stale` (year 2000): Degraded (`quality = "unverified"`).
- `future` (year 2099): Rejected (`is_valid = False`).
- `wrong_units` ($0.22\text{ m}^3/\text{m}^3$): Flagged `UNIT_MISMATCH`.
- `null`: Rejected (`is_valid = False`, `NO_VALID_DATA`).
- `negative` ($-1\%$ soil moisture): Rejected (`is_valid = False`, `SOIL_MOISTURE_OUT_OF_BOUNDS`).
