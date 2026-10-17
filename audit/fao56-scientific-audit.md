# Independent scientific audit

**Mathematical core: PARTIALLY_VERIFIED. Output wrapper và water balance integration có lỗi. Local calibration/field validation: INSUFFICIENT_EVIDENCE.**

Nguồn: [FAO-56](https://www.fao.org/4/x0490e/x0490e00.htm), [meteorological equations](https://www.fao.org/4/x0490e/x0490e07.htm), [daily worked example18](https://www.fao.org/4/x0490e/x0490e08.htm). Dùng số đã công bố làm oracle, tolerance0.10mm/day cho ETo và0.002kPa cho vapor; không dùng implementation làm expected. Source/runtime version pyfao561.4.3 đã lưu trong evidence/runtime-versions.json và calculations/installed-refet.py.txt.

| Formula | Reference equation | Units | Implementation location | Verification/limits |
|---|---|---|---|---|
| ETo PM Eq6 | [0.408Δ(Rn−G)+γ900u2(es−ea)/(T+273)]/[Δ+γ(1+0.34u2)] | mm/day; T°C, u2m/s, vapor kPa | service compute_etref:487; installed-refet:169 | FAO-eto-ex18 pass; không exhaustive climates |
| Rn Eq38–40 | Rns=0.77Rs; Rn=Rns−Rnl; Rnl radiation/temp/humidity/cloud term | MJ/m²/day, kelvin in fourth power | installed-refet:119–147 | delegated; covered by full example, no independent isolated vector each term |
| G daily Eq42 | G≈0 cho daily grass | MJ/m²/day | installed-refet daily g=0 | Không dùng cho hourly/night without adaptation |
| es Eq11/12 | 0.6108 exp(17.27T/(T+237.3)); mean extrema | kPa | fao56_service.py saturation_vapor_pressure | FAO-es-ex18 pass |
| ea Eq17/19; VPD | weighted humidity extrema or RHmean×mean es; VPD=es−ea | RH% converted fraction | service helper; wrapper line86 | helper pass; wrapper FAIL |
| Δ Eq13; γ Eq8 | 4098e°/(T+237.3)²; γ=0.000665P | kPa/°C | installed-refet:89, pressure block | delegate matches formula structure; fallback gamma fixed0.067 |
| Ra Eq21,23–25 | solar geometry latitude/day + Gsc0.0820 | MJ/m²/day, radians | fao56_service.py compute_extraterrestrial_radiation_ra | FAO-ra-ex8 pass; coordinate guard missing in tool |
| Rs Eq50 | kRs sqrt(Tmax−Tmin) Ra | MJ/m²/day, kRs0.16/0.19 | estimate_solar_radiation_hargreaves | uses floor1.0; zero-range diagnostic FAIL |
| Wind Eq47 | u2=uz×4.87/ln(67.8z−5.42) | m/s, z m | installed-refet:156 | Ex18 at10m passes; WeatherTool units FAIL |
| ETc / ETa | single Kc ETo; dual(Kcb+Ke)ETo; stress(KsKcb+Ke)ETo | mm/day | pyfao56.Model + extraction:536 | not separate vector for each; partial verification |
| TAW/RAW Eq82/83 | TAW=1000(FC−WP)Zr; RAW=p TAW | FC/WP m³/m³; Zr m; water mm | pyfao56.Model; output mapping:539 | Independent dimensional check; model end-day RAW adjusts p |
| Balance Eq85 | Dr_i=Dr_prev−(P−RO)−I−CR+ETc+DP | mm/day | model construction:515; rec.irrigation_mm:464 | 10mm supplied→0mm output FAIL |
| Irrigation efficiency | gross=net/eff; volume=gross×area/1000; duration=volume/flow | mm,m²,m³,h | decision_service.py irrigation quantity block | static dimensional correctness; invalid eff clamp behavior not exhaustively tested |


| Test | Expected | Actual | Abs error | Tolerance | Result |
|---|---|---|---|---|---|
| FAO-ra-ex8 | 32.2 | 32.193995875112726 | 0.006004124887276419 | 0.1 | PASS |
| FAO-es-ex18 | 2.564 | 2.5644197206554633 | 0.00041972065546325155 | 0.002 | PASS |
| FAO-ea-ex18 | 1.409 | 1.4086238018595982 | 0.00037619814040179556 | 0.002 | PASS |
| FAO-eto-ex18 | 3.88 | 3.880341439951505 | 0.0003414399515051514 | 0.1 | PASS |
| FAO-ea-tool | 2.708542 | 31.217 | 28.508457999999997 | 0.002 | FAIL |
| FAO-missing-humidity | success | execution_error | n/a | n/a | FAIL |
| FAO-positive-rain | success | execution_error | n/a | n/a | FAIL |
| FAO-zero-rain | success | success | n/a | n/a | PASS |
| FAO-invalid-coordinates | invalid_input | success | n/a | n/a | FAIL |
| FAO-nan | invalid_input | execution_error | n/a | n/a | FAIL |
| FAO-rs-zero-range | 0 | 1.0 | 1.0 | 1e-12 | FAIL |
| FAO-irrigation-input | 10 | 0.0 | 10.0 | 1e-09 | FAIL |
| FAO-fallback-provenance | PARTIAL_ESTIMATED | SUCCESS | n/a | n/a | FAIL |


Raw inputs/source/relative error: evidence/calculations/numerical-results.json. Ex18 sử dụng nhiệt độ21.5/12.3°C, RH84/63%, wind10km/h tại10m, Rs22.07, latitude50.8°, elevation100m, day187. Đây là full service thật, không mock model.

Hargreaves trong code là **ước tính Rs theo Eq50**, sau đó vẫn chạy PM/ASCE; không phải Hargreaves ETo Eq52. Không có test địa phương chứng minh tương đương measured Rs. Service có nhãn ESTIMATED khi Rs thiếu, nhưng exception fallback `_fallback_et0` dùng gamma/elevation/humidity/wind floor xấp xỉ và có thể trả SUCCESS không công bố phương pháp. FAO56Tool balance còn gắn VALIDATED khi parameters assumed hoặc daily weather simulated. Orchestrator tạo daily Tmax=Tnow+3/Tmin=Tnow−4, wind2, rain0, location default và ngày hiện tại ngay cả câu hỏi 'ngày mai'. Không có dự báo cân bằng nước ngày mai thật trong workflow này.

Thông số: [Table12](https://www.fao.org/4/x0490e/x0490e0b.htm) hỗ trợ Kc0.50/0.30/0.30 trong điều kiện quản lý cụ thể (mulch/irrigation/ground cover), không phải calibration MD2. [Table17](https://www.fao.org/4/x0490e/x0490e0c.htm) có Kcb0.15/0.25/0.25 cho bare soil. [Table22](https://www.fao.org/4/x0490e/x0490e0e.htm) cho root0.3–0.6m và p0.50. Không chuyển các giá trị đó thành universal prescription.

| Parameter | Code value | Audit classification | Limitation |
|---|---|---|---|
| Kc/Kcb | 0.50/0.30/0.30;0.15/0.25/0.25 | LITERATURE_DERIVED | Management conditions cần match; không MD2 measured |
| Zr initial/max | 0.15/0.30m | ASSUMED / LITERATURE_DERIVED lower bound | Không đo rễ tại vùng trồng |
| FC/WP/initial | 0.30/0.15/0.25 | ASSUMED | Generic loam, không thay soil lab |
| depletion p | 0.50 | LITERATURE_DERIVED | Climate/ET adjustment và soil context |
| growth stages | 60/120/180/60days | ASSUMED | Không planting date calibration |
| irrigation efficiency | 0.85 | ASSUMED | Không flow/emitter measurements |
| soil38%, rain15mm locks | constants | UNKNOWN / NOT VALIDATED | Không nguồn soil/sensor/depth/local validation; rain window wrapper sai |

Không tìm thấy chứng cứ đo/calibrate local FC, WP, sensor transfer function, irrigation uniformity hoặc thử nghiệm năng suất. Công thức chuẩn và một vector pass không đủ để kết luận irrigation advice field-correct.
