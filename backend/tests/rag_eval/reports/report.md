# Farm AI Agent RAG Evaluation Report
**Generated:** `2026-09-19T10:38:01.829451`

## 1. Executive Summary
- **Status:** `GOOD`
- **Primary Bottleneck:** None
- **Total Queries:** 5 (4 in-domain, 1 negative)

### Diagnostics Evidence

### Recommendations

## 2. Retrieval Metrics (In-domain)
| k | Recall | Precision | nDCG |
|---|---|---|---|
| 1 | 0.6250 | 1.0000 | 0.8571 |
| 3 | 0.8750 | 0.5000 | 0.9585 |
| 5 | 0.8750 | 0.3000 | 0.9585 |
| 10 | 0.8750 | 0.1500 | 0.9585 |

**Mean Reciprocal Rank (MRR):** 1.0000

## 3. Hybrid Retrieval Ablation
| Method | Recall@5 | MRR | nDCG@5 |
|---|---|---|---|
| Dense | 0.1250 | 0.2500 | 0.2500 |
| Sparse | 0.1250 | 0.2500 | 0.2500 |
| Hybrid | 0.8750 | 1.0000 | 0.9585 |

**Δ (Hybrid - Dense):** Recall@5 = +0.7500, MRR = +0.7500

## 4. Context & Error Distribution

**Context Sufficiency:**
- SUFFICIENT: 3
- PARTIALLY_SUFFICIENT: 1

**Error Taxonomy:**
- NO_ERROR: 4
- GENERATION_ERROR: 0
- RETRIEVAL_ERROR: 0

## 5. Chunk Anomalies
- `[WARNING]` **DOC-001-c0002**: Chunk ends abruptly without terminal punctuation. Possible semantic split issue.
- `[INFO]` **DOC-001-c0032**: Chunk is unusually short (30 chars). May lack sufficient context.
- `[WARNING]` **DOC-001-c0002**: Chunk ends abruptly without terminal punctuation. Possible semantic split issue.
- `[INFO]` **DOC-999**: Chunk is unusually short (19 chars). May lack sufficient context.