# Skills audit

Đối chiếu [Agent Skills specification](https://agentskills.io/specification): name phải khớp directory, description không rỗng và đúng type; resources load theo nhu cầu.7 files hiện discover/load được; không có scripts tự động chạy trong loader. Metadata được catalog, body load on demand; chưa có execution context sử dụng body. Registry không enforce directory equality và chấp nhận description:null qua str(None).

| Test ID | Expected | Actual | Result |
|---|---|---|---|
| SKILL-valid | 1 | 1 | PASS |
| SKILL-no-frontmatter | 0 | 0 | PASS |
| SKILL-malformed | 0 | 0 | PASS |
| SKILL-duplicate | 1 | 1 | PASS |
| SKILL-mismatch | 0 | 1 | FAIL |
| SKILL-null-description | 0 | 1 | FAIL |
| SKILL-missing-reference | reported or rejected | False | FAIL |
| SKILL-size | True | True | PASS |
| SKILL-reload | True | True | PASS |
| SKILL-symlink-sibling | 0 | 1 | FAIL |


Symlink fixture chỉ ở audit/fixtures: root escape → escape-sibling; prefix comparison chấp nhận. Đây là boundary flaw, không phải chứng minh attacker từ xa có quyền ghi skill. Chưa thử symlink riêng SKILL.md/reference sibling, Windows junction hoặc TOCTOU; NOT_TESTED. References thiếu không được kiểm integrity. Body limit theo ký tự, đọc cả file trước truncate; không phải token/memory budget cứng. Reload body hoạt động trong test; metadata reload cần rediscover.

Holdout56 câu, nhãn lưu trước chạy ở holdout.json, SHA trong evidence/holdout-results.json. **40/56 (71.43%) primary-label agreement**; fallback low-confidence 14.29%; multi-intent auxiliary coverage0/3. Đây là tập do auditor soạn sau source review, không blind/representative agronomic ground truth. Không sửa router theo kết quả. Negative cases quy ước rag-evidence vì router không có unknown skill riêng; đối với câu mơ hồ, đây là chính sách nhãn đã công bố, không chân lý tuyệt đối.

| Skill | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| disease-advisor | 1.000 | 0.571 | 0.727 | 7 |
| iot-control-safety | 0.800 | 0.889 | 0.842 | 9 |
| irrigation-advisor | 1.000 | 0.625 | 0.769 | 8 |
| pineapple-md2-expert | 0.667 | 0.857 | 0.750 | 7 |
| rag-evidence | 0.385 | 0.556 | 0.455 | 9 |
| sensor-validation | 0.750 | 0.750 | 0.750 | 8 |
| weather-analysis | 0.857 | 0.750 | 0.800 | 8 |


Confusion matrix, từng query/prediction và latency routing-only nằm trong raw JSON. Prompt-injection routing khác injection blocking; không đánh đồng lỗi route với lỗi tool execution. Không có bằng chứng holdout route accuracy là end-to-end answer quality.
