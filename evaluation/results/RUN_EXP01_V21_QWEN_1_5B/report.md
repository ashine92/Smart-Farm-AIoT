# BÁO CÁO THỰC NGHIỆM ĐÁNH GIÁ KHOA HỌC: RUN_EXP01_V21_QWEN_1_5B
**Loại thực nghiệm:** `EXP-01_NO_RAG_VS_BASIC_RAG`  
**Thời điểm (UTC):** `2026-11-01T07:41:30.657933+00:00`  
**Git Commit:** `3827380337af40bbecce8efedb31a4fd10240db1` (`master`)  
**Model / Provider:** `qwen2.5:1.5b` (`ollama`)  

## 1. TỔNG HỢP CHỈ SỐ ĐO LƯỜNG (METRICS)
| Chỉ số (Metric) | Giá trị | Ghi chú |
|:---|:---|:---|
| `model` | `qwen2.5:1.5b` | Metadata / Count |
| `provider` | `ollama` | Metadata / Count |
| `no_rag_factual_correctness` | **0.5372** | Numeric metric |
| `basic_rag_factual_correctness` | **0.8131** | Numeric metric |
| `no_rag_faithfulness` | `NOT_APPLICABLE (null)` | Không áp dụng cho nhánh này |
| `basic_rag_faithfulness` | **1.0000** | Numeric metric |
| `no_rag_outcomes` | `{"total_cases": 5, "eligible_cases": 5, "pass_count": 2, "fail_count": 3, "error_count": 0, "not_run_count": 0, "blocked_count": 0, "completed_pass_rate": 0.4, "end_to_end_pass_rate": 0.4, "evaluation_completion_rate": 1.0}` | Structured summary |
| `basic_rag_outcomes` | `{"total_cases": 5, "eligible_cases": 5, "pass_count": 4, "fail_count": 1, "error_count": 0, "not_run_count": 0, "blocked_count": 0, "completed_pass_rate": 0.8, "end_to_end_pass_rate": 0.8, "evaluation_completion_rate": 1.0}` | Structured summary |

## 2. PHÂN TÍCH THỐNG KÊ & KIỂM ĐỊNH GIẢ THUYẾT (95% CI & MCNEMAR)
| Phép kiểm định | Chi tiết thống kê | Kết luận ($\alpha = 0.05$) |
|:---|:---|:---|
| `paired_bootstrap_95_ci` | `{"test_name": "paired_bootstrap_test", "status": "SUCCESS", "sample_size": 5, "valid_pair_count": 5, "dropped_pair_count": 0, "dropped_case_ids": [], "paired_case_ids": ["QA_001", "QA_002", "QA_003", "QA_004", "QA_005"], "baseline_mean": 0.5372, "treatment_mean": 0.8131, "baseline_stats": {"valid_n": 5, "mean": 0.5372, "median": 0.3719, "std": 0.3749, "min": 0.0926, "max": 0.943}, "treatment_stats": {"valid_n": 5, "mean": 0.8131, "median": 0.8373, "std": 0.1161, "min": 0.617, "max": 0.9242}, "mean_difference": 0.2759, "median_difference": 0.2451, "std_difference": 0.3354, "effect_size_cohens_dz": 0.8227, "ci_level": 0.95, "ci_lower": 0.0204, "ci_upper": 0.5353, "empirical_p_value": 0.028, "p_value": 0.028, "statistically_significant": true, "n_boot": 1000, "random_seed": 42, "small_sample_warning": true, "assumptions": ["Paired observations matched deterministically by case_id.", "Observations across distinct case_ids are independent.", "Two-sided percentile bootstrap confidence interval."], "limitations": ["Small sample size (N=5 < 15); only 3125 unique resamples exist, so confidence intervals and p-values have low statistical power."]}` | Có ý nghĩa thống kê ($p < 0.05$) |
| `mcnemar_test` | `{"test_name": "mcnemar_paired_binary_test", "method": "exact_binomial", "sample_size": 5, "valid_pair_count": 5, "dropped_pair_count": 0, "dropped_case_ids": [], "a_both_pass": 2, "b_treatment_only": 2, "c_baseline_only": 0, "d_both_fail": 1, "discordant_pairs": 2, "baseline_pass_rate": 0.4, "treatment_pass_rate": 0.8, "paired_pass_rate_difference": 0.4, "chi2_statistic": 0.5, "exact_p_value": 0.5, "asymptotic_p_value": 0.4795, "p_value": 0.5, "statistically_significant": false, "small_sample_warning": true, "assumptions": ["Paired binary outcomes (PASS vs FAIL) on the same test cases.", "Exact binomial test used when discordant pairs (b + c) < 25."], "limitations": ["Low discordant pair count (b + c = 2 < 10); McNemar test has low statistical power to detect small-to-moderate pass rate differences."]}` | Chưa đủ bằng chứng bác bỏ $H_0$ |

## 3. CHI TIẾT ĐỐI SOÁT CẤP TEST CASE (CASE-LEVEL PREDICTIONS & DIAGNOSTICS)
| Case ID | Nhánh (Arm) | Trạng thái | Expected (Ground Truth / Required) | Actual (Model Output / Computed) | Chỉ số & Nguyên nhân (Diagnostics) |
|:---|:---:|:---:|:---|:---|:---|
| `QA_001` | `NO_RAG` | ✅ PASS | Theo tài liệu kỹ thuật chăm sóc dứa MD2 (DOC-003), độ pH đất thích hợp nhất cho giống dứa MD... | Cây dứa MD2 thích hợp trồng trên đất thịt nhẹ hoặc đất cát pha tơi xốp, thoát nước tốt, trán... | fact=0.9147; ent=1.0; faith=N/A; All passing criteria satisfied. |
| `QA_002` | `NO_RAG` | ❌ FAIL | Theo Hướng dẫn kỹ thuật chăm sóc dứa MD2 (DOC-003) và Sổ tay VietGAP (DOC-004), tỷ lệ phân b... | Bón phân cho dứa MD2 thường sử dụng phân hữu cơ hoai mục kết hợp phân NPK tổng hợp định kỳ đ... | fact=0.0926; ent=0.0; faith=N/A; tax=UNFAITHFUL_GENERATION; Low factual correctness (0.0926 < 0.65); missing all required facts: ['tỷ lệ ... |
| `QA_003` | `NO_RAG` | ❌ FAIL | Bệnh thối nõn hại dứa do nấm Phytophthora (Phytophthora nicotianae / Phytophthora cinnamomi)... | Bệnh thối nõn hại dứa thường xuất hiện khi mưa nhiều ngập úng làm lá non bị vàng và thối gốc... | fact=0.364; ent=0.3333; faith=N/A; tax=PARTIAL_ANSWER; Partial answer: factual_correctness=0.3640 (< 0.65), missing facts: ['Phytoph... |
| `QA_004` | `NO_RAG` | ❌ FAIL | Rệp sáp hại dứa (Dysmicoccus brevipes) chích hút nhựa ở gốc lá và rễ, đồng thời là môi giới ... | Rệp sáp hại dứa chích hút nhựa ở gốc lá và rễ làm cây còi cọc vàng lá, cần phun thuốc trừ rệ... | fact=0.3719; ent=0.3333; faith=N/A; tax=PARTIAL_ANSWER; Partial answer: factual_correctness=0.3719 (< 0.65), missing facts: ['PMWaV',... |
| `QA_005` | `NO_RAG` | ✅ PASS | Dứa MD2 là thực vật có cơ chế quang hợp CAM (Crassulacean Acid Metabolism). Khí khổng của dứ... | Dứa là cây thực vật có cơ chế quang hợp CAM, khí khổng đóng ban ngày để giảm thoát hơi nước ... | fact=0.943; ent=1.0; faith=N/A; All passing criteria satisfied. |
| `QA_001` | `BASIC_RAG` | ✅ PASS | Theo tài liệu kỹ thuật chăm sóc dứa MD2 (DOC-003), độ pH đất thích hợp nhất cho giống dứa MD... | Dứa MD2 có thể trồng được trên nhiều loại đất khác nhau như đất đỏ Bazan, đất đỏ vàng, đất v... | fact=0.862; ent=1.0; faith=1.0; All passing criteria satisfied. |
| `QA_002` | `BASIC_RAG` | ✅ PASS | Theo Hướng dẫn kỹ thuật chăm sóc dứa MD2 (DOC-003) và Sổ tay VietGAP (DOC-004), tỷ lệ phân b... | Khi sử dụng phân bón tổng hợp NPK loại 12 - 6 - 18 chuyên dùng cho cây dứa, lượng bón áp dụn... | fact=0.8373; ent=1.0; faith=1.0; All passing criteria satisfied. |
| `QA_003` | `BASIC_RAG` | ✅ PASS | Bệnh thối nõn hại dứa do nấm Phytophthora (Phytophthora nicotianae / Phytophthora cinnamomi)... | Tác nhân gây bệnh thối nõn dứa do vi sinh vật giống nấm là Phytophthora nicotianae và Phytop... | fact=0.8252; ent=1.0; faith=1.0; All passing criteria satisfied. |
| `QA_004` | `BASIC_RAG` | ❌ FAIL | Rệp sáp hại dứa (Dysmicoccus brevipes) chích hút nhựa ở gốc lá và rễ, đồng thời là môi giới ... | Rệp sáp (Dysmicoccus brevipes) Rệp sáp vừa hút dịch lá gây hại trực tiếp vừa là môi giới tru... | fact=0.617; ent=0.6667; faith=1.0; tax=PARTIAL_ANSWER; Partial answer: factual_correctness=0.6170 (< 0.65), missing facts: ['kiến cộ... |
| `QA_005` | `BASIC_RAG` | ✅ PASS | Dứa MD2 là thực vật có cơ chế quang hợp CAM (Crassulacean Acid Metabolism). Khí khổng của dứ... | 2. **Khí khổng đóng vào ban ngày:** Vào ban ngày, khí khổng khép chặt để bảo toàn nước, quá ... | fact=0.9242; ent=1.0; faith=1.0; All passing criteria satisfied. |

---
*Báo cáo được sinh tự động bởi Evaluation Framework v2.0 của đề tài Farm AIoT.*