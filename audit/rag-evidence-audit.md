# RAG evidence audit

Code path: knowledge.search (`backend/app/mcp/tools/rag_tool.py:87`) → RAGPipeline.search → retriever → BGE-M3 embedding / Qdrant hybrid search → evidence formatting. Ingestion modules có document_processor/chunking/normalization; vector-store failure có local fallback. Production handlers tạo evidence prompt cho Qwen; standalone RAGTool tạo chunks cho deterministic ResponseBuilder. CitationGuardrail chỉ được gọi ở nhánh llm_answer không rỗng của builder; standalone orchestrator không truyền tham số này.

Không chạy live embeddings/Qdrant/KB ingestion; container tắt mạng và không mount DB/weights thật. Vì vậy Recall@K, Precision@K, MRR/nDCG, context relevance, generation faithfulness, citation precision/recall, unsupported claim rate và abstention accuracy là **NOT_TESTED**, không zero hoặc100%. Existing benchmark fake chunk không phải scientific oracle.

Corpus trên disk inventory: 3 Markdown files; evidence/kb-inventory.json ghi hash, topic mentions và table line count. Có guide FAO/MD2 nội bộ và tài liệu Việt; mention không chứng minh tài liệu nguồn authoritative, parse table đúng hay đã index. FAO bản gốc/PDF fidelity và PMWaV coverage đầy đủ: INSUFFICIENT_EVIDENCE; không tạo nguồn giả bù thiếu.

Unit adversarial tests dùng nội dung cố ý không hỗ trợ claim để falsify guardrail, không dùng làm nguồn nông học. CITE-empty-unsupported, CITE-wrong-claim và CITE-fao-wrong-chapter đều fail yêu cầu grounding. doc1 tồn tại ≠ claim đúng. Available source/title mapping, chunk offsets và source file identity cần bảo toàn. Chưa xác thực malicious RAG prompt injection qua LLM thật.

API H không có documents trả controlled fallback/error trong mock pipeline; API J có đoạn trích từ guide repository rồi LLM mock rỗng để kiểm final response, không dùng tính retrieval accuracy.
