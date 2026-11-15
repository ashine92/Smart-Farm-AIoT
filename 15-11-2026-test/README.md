# Bộ Kiểm Thử và Bằng Chứng Thực Nghiệm Hệ Thống Smart Farm AIoT (15/11/2026)

Thư mục này lưu trữ toàn bộ kịch bản, ma trận kiểm thử, ảnh chụp môi trường, mã kịch bản thực thi (`scripts/`), dữ liệu kết quả thô chưa qua chỉnh sửa (`raw-results/`) và bằng chứng đối chiếu (`evidence/`) phục vụ **Chương 4 — Thực nghiệm và Đánh giá Hệ thống** của Đồ án Tốt nghiệp.

---

## 1. Cấu trúc Thư mục

```text
15-11-2026-test/
├── README.md                  # Tài liệu hướng dẫn và mô tả cấu trúc bộ kiểm thử
├── test-matrix.md             # Ma trận kiểm thử toàn diện ánh xạ từng mục 4.1 -> 4.6
├── environment-snapshot.md    # Ảnh chụp cấu hình, Docker, CSDL, Qdrant, Ollama, ThingsBoard tại thời điểm test
├── test-cases/                # Hồ sơ chi tiết từng Test Case theo chuẩn định dạng YAML bắt buộc
├── raw-results/               # Kết quả JSON/Log gốc xuất trực tiếp từ runtime (tuyệt đối không chỉnh sửa)
├── evidence/                  # Trace truy xuất RAG, log công cụ MCP, kiểm toán an toàn và đối chiếu DB
├── scripts/                   # Các script Python tái lập thực nghiệm độc lập
└── execution-summary.md       # Tổng hợp thống kê thực thi, độ bao phủ và trạng thái từng hạng mục
```

---

## 2. Nguyên tắc Thực nghiệm & Tuân thủ Kiểm toán

1. **Hoàn toàn mới (15/11/2026):** Toàn bộ phép đo được thực hiện mới từ ngày `15/11/2026` trên commit `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef` sau khi đã gỡ bỏ toàn bộ cờ `EVALUATION_MODE` / `BENCHMARK_SANDBOX_MODE` và dữ liệu mock.
2. **Phân loại minh bạch:**
   - `AUTO_TEST`: Đã thực thi trực tiếp trên hệ thống runtime đang chạy (Docker containers, PostgreSQL, Qdrant, Ollama, Edge Impulse, ThingsBoard Cloud REST API).
   - `HYBRID`: Đã kiểm thử tự động phần mềm/pipeline và cần con người xác nhận bổ sung trên thiết bị/giao diện.
   - `HUMAN_REQUIRED`: Cần con người thao tác vật lý với thiết bị chuẩn tại hiện trường (bút đo pH/EC, cân sấy ẩm, cấp nguồn STM32).
   - `BLOCKED`: Chưa thể đo vật lý tại thời điểm `15/11/2026` do 3 mạch phần cứng STM32 + SIM7670C đang ngắt nguồn (`active: false` trên ThingsBoard từ `12/11/2026`).
3. **An toàn Tuyệt đối (Zero Physical Actuation):** Không tự ý phát lệnh RPC bật/tắt relay máy bơm vật lý xuống mạch STM32 khi chưa có xác nhận an toàn tại hiện trường. Cơ chế điều khiển được kiểm chứng qua cổng xác nhận 2 bước (`pending_confirmation`), hủy lệnh (`DECLINED`) và bộ khóa liên động nông học (`IoTSafetyInterlock`).

---

## 3. Hướng dẫn Tái lập Thực nghiệm (Reproducibility)

Để chạy lại toàn bộ quá trình thu thập ảnh chụp môi trường và bộ kiểm thử từ đầu:

```powershell
# 1. Thu thập ảnh chụp môi trường (PostgreSQL, Qdrant, Ollama, Edge Impulse, ThingsBoard)
docker cp "15-11-2026-test/scripts/collect_env_snapshot.py" smartfarm-backend:/tmp/collect_env_snapshot.py
docker exec -e PYTHONPATH=/app smartfarm-backend python /tmp/collect_env_snapshot.py
docker cp smartfarm-backend:/tmp/env_snapshot.json "15-11-2026-test/raw-results/env_snapshot.json"

# 2. Thực thi bộ kiểm thử tổng hợp Chương 4 (IoT, RAG, AI Agent, MCP, Safety, API & Chat SSE)
docker cp "15-11-2026-test/scripts/run_fresh_evaluation_suite.py" smartfarm-backend:/tmp/run_fresh_evaluation_suite.py
docker exec -e PYTHONPATH=/app smartfarm-backend python /tmp/run_fresh_evaluation_suite.py
docker cp smartfarm-backend:/tmp/eval_15_11_2026/master_eval_results.json "15-11-2026-test/raw-results/master_eval_results.json"
```
