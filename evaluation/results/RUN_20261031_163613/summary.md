# BÁO CÁO THỰC NGHIỆM ĐÁNH GIÁ KHOA HỌC: RUN_20261031_163613
**Loại thực nghiệm:** `EXP-01_GPT-5_NO_RAG_VS_BASIC_RAG`  
**Thời điểm (UTC):** `2026-10-31T16:36:13.791102+00:00`  
**Git Commit:** `3827380337af40bbecce8efedb31a4fd10240db1` (`master`)  

## 1. TỔNG HỢP CHỈ SỐ ĐO LƯỜNG (METRICS)
| Chỉ số (Metric) | Giá trị | Đơn vị / Ghi chú |
|:---|:---|:---|
| `model` | gpt-5 | - |
| `provider` | azure | - |
| `no_rag_mean_entity_coverage` | **0.3333** | - |
| `basic_rag_mean_entity_coverage` | **0.6000** | - |
| `no_rag_mean_faithfulness` | **0.6000** | - |
| `basic_rag_mean_faithfulness` | **0.7333** | - |
| `no_rag_pass_rate_pct` | **40.0000** | - |
| `basic_rag_pass_rate_pct` | **60.0000** | - |
| `absolute_gain_entity_coverage` | **0.2667** | - |

## 2. Ý NGHĨA THỐNG KÊ & KHOẢNG TIN CẬY (95% CI)
| Phép thử / Chỉ số | Giá trị | Ngưỡng bác bỏ H0 ($p < 0.05$) |
|:---|:---|:---|
| `paired_bootstrap_95_ci` | `{"sample_size": 5, "mean_difference": 0.2667, "ci_lower": 0.0, "ci_upper": 0.6667, "confidence_level": 0.95, "statistically_significant": false, "empirical_p_value": 0.144}` | - |
| `mcnemar_test` | `{"b_treatment_better": 1, "c_baseline_better": 0, "chi2_stat": 0.0, "p_value": 1.0, "significant_005": false}` | - |

## 3. CHI TIẾT TỪNG TRƯỜNG HỢP ĐỐI SOÁT (SAMPLE PREDICTIONS)
| Case ID | Trạng thái (Status) | Expected | Actual / Triggered | Chi tiết sai số / Ghi chú |
|:---|:---:|:---|:---|:---|
| `QA_001` | ✅ PASS | `-` | `-` | `-` |
| `QA_002` | ❌ FAIL | `-` | `-` | `-` |
| `QA_003` | ❌ FAIL | `-` | `-` | `-` |
| `QA_004` | ❌ FAIL | `-` | `-` | `-` |
| `QA_005` | ✅ PASS | `-` | `-` | `-` |
| `QA_001` | ✅ PASS | `-` | `-` | `-` |
| `QA_002` | ❌ FAIL | `-` | `-` | `-` |
| `QA_003` | ✅ PASS | `-` | `-` | `-` |
| `QA_004` | ❌ FAIL | `-` | `-` | `-` |
| `QA_005` | ✅ PASS | `-` | `-` | `-` |

---
*Báo cáo được sinh tự động bởi Evaluation Framework của đề tài Farm AIoT.*