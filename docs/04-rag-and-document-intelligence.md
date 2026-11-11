# 04. Kiến Trúc RAG Đa Phương Thức & Document Intelligence

## 1. Kiến trúc Tổng thể Pipeline Tri thức (`backend/app/rag/`)

```mermaid
flowchart TD
    IN["Tài liệu đầu vào (PDF / DOCX / MD / TXT)"] --> DI["Document Intelligence<br/>PyMuPDF + pdfplumber"]
    DI --> NORM["Vietnamese Normalizer & Markdown Pipeline<br/>normalization/*"]
    NORM --> VAL["Validation Layer<br/>data_loss, integrity, structure, text"]
    VAL --> REV{"Hàng đợi Duyệt Chuyên gia<br/>AGRICULTURAL_EXPERT (kb.approve)"}
    REV -->|Approved| CHUNK["Structure-Aware & Parent-Child Chunking<br/>+ Figure Chunks + Claim Extraction"]
    CHUNK --> EMB["BAAI/bge-m3<br/>Dense (1024-dim) + Sparse Lexical"]
    EMB --> QD[("Qdrant Collection<br/>smart_farm_knowledge")]
    Q["Truy vấn Người dùng"] --> QP["Query Processor"]
    QP --> RET["Hybrid Retriever + Reranker + Aggregator"]
    QD --> RET
    RET --> CG["Citation Guardrail & Evidence Output"]
```

## 2. Document Intelligence (`backend/app/rag/document_intelligence/`)

Pipeline xử lý tài liệu PDF kỹ thuật nông nghiệp được thiết kế để bảo toàn cấu trúc bảng biểu, hình ảnh và chỉ mục trang:
- **Layout Analysis & Reconstruction** (`layout_analyzer.py`, `layout_contract.py`, `reconstruction.py`, `segmentation.py`): Phân tách rõ Cover Page, Mục lục (`toc_extractor.py`), Heading, Paragraph, Ordered List, Table và Figure.
- **Table Stitching & Deterministic Table QA** (`table_stitching.py`, `table_qa_engine.py`, `numeric_parser.py`):
  - Ghép nối các bảng biểu bị ngắt qua nhiều trang PDF và giữ nguyên header.
  - Truy vấn số liệu trong bảng bằng công cụ xác định (`table_tool.py`) thay vì để LLM tự suy đoán con số.
- **Figure Extraction & Citation Bounding Box** (`figure_extractor.py`, `citation_manager.py`, `dual_output.py`):
  - Hỗ trợ trích xuất ảnh nhúng và sơ đồ vector/đồ họa từ PDF kèm chú thích (`caption`), tọa độ `bbox` và `page_number`.
  - Tạo chunk loại `ChunkType.FIGURE` trong `RAGPipeline.ingest_document` (`backend/app/rag/pipeline.py`) để truy xuất đa phương thức kèm đường dẫn ảnh đã trích xuất.

## 3. Quy trình Phê duyệt & Quản lý Vòng đời Tri thức

- **Kho tri thức & Hàng đợi duyệt** (`services/knowledge_service.py`, `knowledge_pipeline.py`, `knowledge_storage.py`, `rag/knowledge_base/*`):
  - Khi hệ thống khởi động (`main.py`), `KnowledgeBaseRegistry.sync_documents(auto_index=True)` tự động đồng bộ các tài liệu gốc trong `knowledge_base/`.
  - Với tài liệu do người dùng tải lên qua `/api/v1/knowledge`, tài liệu được lưu trữ nguyên bản, chuyển hóa sang Markdown chuẩn hóa và đưa vào trạng thái chờ duyệt (`ApprovalStatus`).
  - Chỉ **Chuyên gia Nông học (`AGRICULTURAL_EXPERT`)** mới có quyền xem so sánh bản gốc/chuẩn hóa (`kb.review_content`) và phê duyệt (`kb.approve`) trước khi kích hoạt lập chỉ mục vector vào Qdrant.

## 4. Hybrid Vector Search & Guardrails (`backend/app/rag/stores/qdrant_store.py`, `retrieval/`, `guardrails/`)

- **Cấu hình Qdrant Collection (`smart_farm_knowledge`)**:
  - `dense`: Vector 1024 chiều với khoảng cách `COSINE` (từ `BAAI/bge-m3`).
  - `sparse`: `SparseVectorParams` cho tìm kiếm từ khóa/thuật ngữ chính xác (BM25 / lexical weights).
  - Payload indexes hỗ trợ lọc theo `doc_id`, `chunk_type`, `parent_id`, `topic`, `crop`, `cultivar`, `growth_stage`, `language`, `source_type`, `evidence_level`, `claim_type`, `source_organization`.
- **Truy xuất & Kiểm soát trích dẫn**:
  - `KnowledgeRetriever` (`retrieval/retriever.py`) kết hợp kết quả Dense + Sparse (`DENSE_WEIGHT=0.5`, `SPARSE_WEIGHT=0.5`), có hỗ trợ `Parent-Child` expansion, `reranker.py`, `aggregator.py` và `fallback.py`.
  - `CitationGuardrail` (`backend/app/guardrails/citation_guardrail.py`) và `GuardrailsEngine` (`guardrails_engine.py`) kiểm tra tính xác thực của trích dẫn trước khi trả lời người dùng.

