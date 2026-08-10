# Smart Farm AIoT RAG Evaluation Benchmark

Hệ thống đánh giá hiệu năng và độ chính xác của cơ chế RAG Hybrid (BGE-M3 + Qdrant).

## Tiêu chí đánh giá (Evaluation Metrics)

1. **Keyword / Technical Entity Recall@K**: Tỷ lệ các thông số kỹ thuật cốt lõi (liều lượng phân bón, khoảng pH, tên hoạt chất, mầm bệnh) xuất hiện trong Top-K kết quả truy xuất.
2. **Variety Specificity Accuracy**: Tỷ lệ kết quả truy xuất ưu tiên đúng độ đặc hiệu giống (MD2_SPECIFIC > GENERAL_PINEAPPLE > GENERAL_CROP).
3. **End-to-End Retrieval Latency**: Thời gian xử lý từ lúc nhận truy vấn đến khi tổng hợp bằng chứng (Query Decomposition + Embedding + Vector Search + Rerank + Parent Expansion + Aggregation).
4. **Fallback Resilience**: Khả năng tự động chuyển đổi sang Local BM25/File Search khi Qdrant không khả dụng mà không làm gián đoạn hệ thống.

## Chạy Benchmark

```bash
cd backend
python -m tests.rag_eval.eval_runner
```
