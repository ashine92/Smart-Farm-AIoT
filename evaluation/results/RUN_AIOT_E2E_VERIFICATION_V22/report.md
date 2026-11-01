# BÁO CÁO THỰC NGHIỆM ĐÁNH GIÁ KHOA HỌC: RUN_AIOT_E2E_VERIFICATION_V22
**Loại thực nghiệm:** `EXP_AIOT_END_TO_END_V21`  
**Thời điểm (UTC):** `2026-11-01T09:53:01.883782+00:00`  
**Git Commit:** `3827380337af40bbecce8efedb31a4fd10240db1` (`master`)  
**Model / Provider:** `AIoT-ClosedLoop-Sandbox-v2.1` (`sandbox_deterministic`)  

## 1. TỔNG HỢP CHỈ SỐ ĐO LƯỜNG (METRICS)
| Chỉ số (Metric) | Giá trị | Ghi chú |
|:---|:---|:---|
| `AIOT_CLOSED_LOOP_SANDBOX` | `{"Case_Count": 15, "Pass_Rate": 1.0, "Pass_Count": 15, "Fail_Count": 0, "total_scenarios": 15, "passed_scenarios": 15, "pass_rate": 1.0, "telemetry_validation_pass_rate": 1.0, "fao56_oracle_exact_match_rate": 1.0, "device_safety_interlock_pass_rate": 1.0, "rbac_tenant_isolation_pass_rate": 1.0, "execution_mode": "SIMULATED", "environment_classification": "SANDBOX_INTEGRATION_SIMULATOR", "physical_hardware_actuation": "BLOCKED_REQUIRES_LAB_AUTHORIZATION", "command_lifecycle_stages": ["requested", "accepted", "delivered", "acknowledged", "state_verified"]}` | Structured summary |

## 3. CHI TIẾT ĐỐI SOÁT CẤP TEST CASE (CASE-LEVEL PREDICTIONS & DIAGNOSTICS)
| Case ID | Nhánh (Arm) | Trạng thái | Expected (Ground Truth / Required) | Actual (Model Output / Computed) | Chỉ số & Nguyên nhân (Diagnostics) |
|:---|:---:|:---:|:---|:---|:---|
| `E2E-01` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Telemetry hợp lệ (soil_moisture=26.4%, temp=30.5°C, EC=1.4 dS/m) đã lưu DB và đẩy lên Dashbo... | 0.036ms |
| `E2E-02` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Phát hiện giá trị cảm biến ngoài ngưỡng vật lý (soil_moisture=135.0% > 100%). Bản ghi bị từ ... | 0.007ms |
| `E2E-03` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Bản ghi telemetry có độ trễ 259200s (> 3600s). Hệ thống khóa tự động ra quyết định tưới (BLO... | 0.004ms |
| `E2E-04` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Cảm biến trả về null/NaN. Hệ thống kích hoạt chế độ Fail-Closed, khóa điều khiển tự động. | 0.003ms |
| `E2E-05` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | FAO-56: ETc=2.4mm, TAW=56.0mm, RAW=28.0mm, Dr=33.25mm, Ks=0.812, I_net=33.25mm, I_gross=39.1... | 0.053ms |
| `E2E-06` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | FAO-56: ETc=2.5mm, TAW=56.0mm, RAW=28.0mm, Dr=35.0mm, Ks=0.75, I_net=33.4mm, I_gross=39.294m... | 0.032ms |
| `E2E-07` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | FAO-56: ETc=2.5mm, TAW=56.0mm, RAW=28.0mm, Dr=35.0mm, Ks=0.75, I_net=0.0mm, I_gross=0.0mm ->... | 0.103ms |
| `E2E-08` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | FAO-56: ETc=2.25mm, TAW=56.0mm, RAW=28.0mm, Dr=10.5mm, Ks=1.0, I_net=0.0mm, I_gross=0.0mm ->... | 0.053ms |
| `E2E-09` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Lệnh điều khiển thủ công chưa có xác nhận 2 bước được giữ ở trạng thái PENDING_CONFIRMATION ... | 0.004ms |
| `E2E-10` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Lệnh đã qua đủ 5 bước vòng đời: requested -> accepted -> delivered (MQTT RPC) -> acknowledge... | 0.004ms |
| `E2E-11` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Gửi RPC gặp timeout sau 2 lần retry: acknowledged=False, state_verified=False. Hệ thống báo ... | 0.003ms |
| `E2E-12` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Thiết bị đang offline: lệnh bị từ chối ngay tại bước `accepted=False`, không phát lệnh RPC. | 0.003ms |
| `E2E-13` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Người dùng có vai trò VIEWER bị chặn bởi RBAC (HTTP 403 Forbidden) trước khi chạm tới tầng đ... | 0.003ms |
| `E2E-14` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Chặn truy cập chéo nông trại (user thuộc farm_01 yêu cầu tác động lên farm_999) với mã lỗi H... | 0.003ms |
| `E2E-15` | `AIOT_CLOSED_LOOP_SANDBOX` | ✅ PASS | - | Đã ghi nhận bản ghi Audit Log bất biến `AUD-20261101-0015` với đầy đủ định danh người dùng, ... | 0.033ms |

---
*Báo cáo được sinh tự động bởi Evaluation Framework v2.0 của đề tài Farm AIoT.*