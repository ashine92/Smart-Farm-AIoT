"""
Unit tests for structure-aware and parent-child chunking.
"""

import pytest
from app.rag.ingestion.chunking import (
    StructureAwareChunker,
    ParentChildChunker,
    NaturalChunker,
    get_chunker,
)
from app.rag.models import ChunkType

SAMPLE_MARKDOWN = """# Quy trình kỹ thuật bón phân cho dứa MD2

## 1. Yêu cầu đất và pH
Đất trồng dứa MD2 cần tơi xốp, thoát nước tốt.
Độ pH đất thích hợp nhất là từ 4.5 - 5.5.

## 2. Bảng định mức phân bón
| Giai đoạn | Loại phân | Liều lượng (kg/ha) |
|---|---|---|
| Bón lót | Phân chuồng | 20000 |
| 3 tháng | NPK 20-20-15 | 300 |
| 6 tháng | Kali Clorua | 250 |

## 3. Lưu ý kỹ thuật
- **Thời điểm:** Bón vào buổi sáng mát mẻ.
- **Cách bón:** Rải đều quanh gốc, cách gốc 10-15cm, sau đó tưới đẫm nước.
"""


def test_structure_aware_chunker_headings_and_tables():
    chunker = StructureAwareChunker(max_chunk_size=500)
    chunks = chunker.chunk(SAMPLE_MARKDOWN, doc_metadata={"crop": "pineapple", "cultivar": "MD2"})

    assert len(chunks) >= 2
    # Verify headings and paths
    headings = [c.heading for c in chunks]
    assert any("Yêu cầu đất và pH" in (h or "") for h in headings)
    assert any("Bảng định mức phân bón" in (h or "") for h in headings)

    # Verify table integrity (table markdown preserved without broken rows)
    table_chunk = next((c for c in chunks if "| Giai đoạn |" in c.text), None)
    assert table_chunk is not None
    assert "| Bón lót |" in table_chunk.text
    assert "| 6 tháng |" in table_chunk.text


def test_parent_child_chunker():
    chunker = ParentChildChunker(parent_size=600, child_size=150)
    chunks = chunker.chunk(SAMPLE_MARKDOWN, doc_metadata={"crop": "pineapple", "cultivar": "MD2"})

    parents = [c for c in chunks if c.chunk_type == ChunkType.PARENT.value]
    children = [c for c in chunks if c.chunk_type == ChunkType.CHILD.value]

    assert len(parents) >= 1
    assert len(children) >= 1

    # Every child must reference an existing parent_id
    parent_ids = {p.chunk_id for p in parents}
    for child in children:
        assert child.parent_id in parent_ids


def test_chunker_factory():
    c1 = get_chunker("structure_aware")
    assert isinstance(c1, StructureAwareChunker)

    c2 = get_chunker("parent_child")
    assert isinstance(c2, ParentChildChunker)

    c3 = get_chunker("natural")
    assert isinstance(c3, NaturalChunker)
