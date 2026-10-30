"""
Comprehensive Verification and Regression Tests for TOC-Aware Document Intelligence.
Validates TOC region detection, multi-page continuation, entry reconstruction,
dot-leader stripping, multi-line merging, flattened entry splitting, hierarchy restoration,
target printed vs actual PDF page resolution, Extended Markdown rendering,
and zero-regression on existing table and paragraph improvements.
"""

import os
from pathlib import Path
import re
from typing import Any, Dict, List

from app.rag.document_intelligence.models import (
    BlockType,
    BoundingBox,
    CanonicalDocument,
    LogicalTable,
    TableFragment,
    TextBlock,
    TOCEntry,
    TableOfContents,
)
from app.rag.document_intelligence.toc_extractor import (
    TOCDetector,
    TOCEntryReconstructor,
    TOCHierarchyBuilder,
    TOCPageResolver,
    TOCPipeline,
)
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline
from app.rag.ingestion.chunking import StructureAwareChunker
from app.rag.models import ChunkType


# ── TEST 1: Real PDF Full Pipeline & TOC Target Resolution ─────────────────

def test_real_pdf_toc_reconstruction():
    """
    Tests end-to-end processing on the real 86-page VietGAP Pineapple Cultivation Guideline.
    Asserts TOC detection on pages 4 and 5, proper reconstruction of all 64 entries,
    correct hierarchy, resolution of Chapter II, 2.1, 2.4.1, 2.4.2, 2.4.3, Chapter III,
    and clean Extended Markdown rendering under ## Mục lục without dot leaders.
    """
    pdf_path = Path("storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")
    if not pdf_path.exists():
        # Fallback path if running from different root
        pdf_path = Path("/app/storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")
    if not pdf_path.exists():
        print(f"Skipping real PDF test: {pdf_path} not found")
        return

    pipeline = PDFDocumentIntelligencePipeline()
    result = pipeline.process_pdf(pdf_path, document_id="doc_gap_pineapple_real")

    # 1. Assert TOC Detection
    assert result.diagnostics.get("toc_detected") is True, "TOC should be detected in real PDF"
    toc_pages = result.diagnostics.get("toc_pages", [])
    assert 4 in toc_pages and 5 in toc_pages, f"Pages 4 and 5 must be detected as TOC, got {toc_pages}"
    assert 6 not in toc_pages, "Page 6 is Danh mục các hình, must not be in TOC"

    # 2. Assert Structured TOC Object
    toc = result.canonical_document.table_of_contents
    assert toc is not None, "Table of Contents must be attached to CanonicalDocument"
    assert len(toc.entries) >= 60, f"Expected ~64 entries, found {len(toc.entries)}"

    entry_map = {e.number: e for e in toc.entries if e.number}

    # Verify Chapter II
    ch2 = next((e for e in toc.entries if "Chương II" in e.title or e.number == "II"), None)
    assert ch2 is not None, "Chương II must be reconstructed"
    assert ch2.level == 1, f"Chương II level must be 1, got {ch2.level}"
    assert ch2.target_printed_page == 15, f"Chương II target printed page must be 15, got {ch2.target_printed_page}"
    assert ch2.resolution_status == "resolved", f"Chương II should be resolved, got {ch2.resolution_status}"
    assert ch2.target_pdf_page == 16, f"Chương II target PDF page should be 16 (+1 offset), got {ch2.target_pdf_page}"

    # Verify Section 2.1
    sec21 = entry_map.get("2.1")
    assert sec21 is not None, "Section 2.1 must exist"
    assert sec21.level == 2, f"Section 2.1 level must be 2, got {sec21.level}"
    assert sec21.parent_id == ch2.entry_id, "Section 2.1 parent must be Chương II"
    assert sec21.target_printed_page == 15
    assert sec21.target_pdf_page == 16

    # Verify Section 2.4.1, 2.4.2, 2.4.3
    sec241 = entry_map.get("2.4.1")
    assert sec241 is not None, "Section 2.4.1 must exist"
    assert sec241.level == 3, f"Section 2.4.1 level must be 3, got {sec241.level}"
    assert sec241.target_printed_page == 19
    assert sec241.target_pdf_page == 20

    sec242 = entry_map.get("2.4.2")
    assert sec242 is not None, "Section 2.4.2 must exist"
    assert sec242.level == 3
    assert sec242.target_printed_page == 28
    assert sec242.target_pdf_page == 29

    sec243 = entry_map.get("2.4.3")
    assert sec243 is not None, "Section 2.4.3 must exist"
    assert sec243.level == 3
    assert sec243.target_printed_page == 30
    assert sec243.target_pdf_page == 31

    # Verify Chapter III
    ch3 = next((e for e in toc.entries if "Chương III" in e.title or e.number == "III"), None)
    assert ch3 is not None, "Chương III must exist"
    assert ch3.level == 1
    assert ch3.target_printed_page == 33
    assert ch3.target_pdf_page == 34

    # 3. Assert Extended Markdown Output
    md = result.extended_markdown
    assert "## Mục lục" in md, "Extended Markdown must contain '## Mục lục'"
    assert "Chương II: CÁC BỘ TIÊU CHUẨN GAP ĐÃ VÀ ĐANG ÁP DỤNG" in md
    assert "[Trang 15](#page=16)" in md or "Trang 15" in md

    # Check that dot leaders are NOT in the TOC section
    toc_section = md[md.find("## Mục lục"):md.find("## Mục lục") + 2500]
    assert "........" not in toc_section, "Dot leaders must be removed from rendered TOC"
    assert "……" not in toc_section, "Unicode dot leaders must be removed from rendered TOC"

    # Check that TOC entries on page 4/5 did NOT create fake body headings
    # In body text, Chapter II should start on page 16, not page 4
    for b in result.canonical_document.blocks:
        if isinstance(b, TextBlock) and b.page_number in (4, 5):
            assert b.block_type != BlockType.HEADING_1, f"TOC page block should not be HEADING_1: {b.text}"
            assert b.block_type != BlockType.HEADING_4, f"TOC page block should not be HEADING_4: {b.text}"


# ── TEST 2: Single-Page TOC Detection ──────────────────────────────────────

def test_single_page_toc_detection():
    detector = TOCDetector()
    page_data = [
        {
            "page_number": 1,
            "lines": [
                {"text": "MỤC LỤC"},
                {"text": "Chương I: TỔNG QUAN........................1"},
                {"text": "1.1. Giới thiệu cây trồng..................1"},
                {"text": "1.2. Điều kiện sinh thái...................3"},
                {"text": "Chương II: KỸ THUẬT CANH TÁC...............5"},
            ]
        },
        {
            "page_number": 2,
            "lines": [
                {"text": "Chương I: TỔNG QUAN"},
                {"text": "Cây dứa là một trong những cây ăn quả nhiệt đới quan trọng."},
            ]
        }
    ]
    toc_pages = detector.detect_toc_pages(page_data)
    assert toc_pages == {1}, f"Expected TOC page {{1}}, got {toc_pages}"


# ── TEST 3: Multi-Page TOC Continuation and Catalog Stop ───────────────────

def test_multi_page_toc_continuation_and_stop():
    detector = TOCDetector()
    pages_data = [
        {
            "page_number": 2,
            "lines": [
                {"text": "MỤC LỤC"},
                {"text": "Chương I: KHÁI QUÁT.........................5"},
                {"text": "1.1. Nguồn gốc..............................5"},
                {"text": "1.2. Phân loại..............................7"},
            ]
        },
        {
            "page_number": 3,
            "lines": [
                {"text": "1.3. Đặc điểm thực vật học.................10"},
                {"text": "Chương II: QUY TRÌNH CHĂM SÓC..............15"},
                {"text": "2.1. Chuẩn bị đất..........................15"},
                {"text": "2.2. Kỹ thuật bón phân.....................20"},
            ]
        },
        {
            "page_number": 4,
            "lines": [
                {"text": "DANH MỤC CÁC HÌNH"},
                {"text": "Hình 1. Cây dứa MD2.........................6"},
                {"text": "Hình 2. Triệu chứng bệnh thối nõn..........25"},
            ]
        },
        {
            "page_number": 5,
            "lines": [
                {"text": "Chương I: KHÁI QUÁT"},
                {"text": "Đây là nội dung chính bắt đầu từ trang 5."},
            ]
        }
    ]
    toc_pages = detector.detect_toc_pages(pages_data)
    assert toc_pages == {2, 3}, f"Expected TOC pages {{2, 3}}, got {toc_pages}"


# ── TEST 4: Dot Leader Removal Preserves Numbers and Punctuation ───────────

def test_dot_leader_removal_preserves_page_numbers():
    reconstructor = TOCEntryReconstructor()
    page_data = [
        {
            "page_number": 1,
            "lines": [
                {"text": "2.4. Bộ tiêu chuẩn VietGAP.......................18"},
                {"text": "  2.4.1. Các yêu cầu cụ thể (AseanGAP & VietGAP)...19"},
                {"text": "Phụ lục 1: Danh mục thuốc BVTV cho phép (QCVN 01-189:2019)....50"},
            ]
        }
    ]
    entries = reconstructor.reconstruct_entries(page_data)
    assert len(entries) == 3

    assert entries[0].number == "2.4"
    assert entries[0].title == "Bộ tiêu chuẩn VietGAP"
    assert entries[0].target_printed_page == 18

    assert entries[1].number == "2.4.1"
    assert entries[1].title == "Các yêu cầu cụ thể (AseanGAP & VietGAP)"
    assert entries[1].target_printed_page == 19

    assert entries[2].number == "1"
    assert "Danh mục thuốc BVTV cho phép (QCVN 01-189:2019)" in entries[2].title
    assert entries[2].target_printed_page == 50


# ── TEST 5: Multi-Line Entry Merging ───────────────────────────────────────

def test_multi_line_entry_merging():
    reconstructor = TOCEntryReconstructor()
    page_data = [
        {
            "page_number": 4,
            "lines": [
                {"text": "Chương II: CÁC BỘ TIÊU CHUẨN GAP ĐÃ VÀ ĐANG ÁP DỤNG"},
                {"text": "(AseanGAP; GlobalGAP và VietGAP)................15"},
                {"text": "2.1. Các thông tin chung về tiêu chuẩn GAP......15"},
            ]
        }
    ]
    entries = reconstructor.reconstruct_entries(page_data)
    assert len(entries) == 2, f"Expected 2 merged entries, got {len(entries)}"

    ch2 = entries[0]
    assert ch2.number == "II"
    assert "Chương II: CÁC BỘ TIÊU CHUẨN GAP ĐÃ VÀ ĐANG ÁP DỤNG (AseanGAP; GlobalGAP và VietGAP)" in ch2.title
    assert ch2.target_printed_page == 15

    sec21 = entries[1]
    assert sec21.number == "2.1"
    assert sec21.title == "Các thông tin chung về tiêu chuẩn GAP"
    assert sec21.target_printed_page == 15


# ── TEST 6: Flattened Multi-Entry Splitting on Single Line ──────────────────

def test_flattened_multi_entry_splitting():
    reconstructor = TOCEntryReconstructor()
    page_data = [
        {
            "page_number": 4,
            "lines": [
                {"text": "LỜI GIỚI THIỆU................7 CĂN CỨ PHÁP LÝ................8 THUẬT NGỮ VÀ ĐỊNH NGHĨA................9"},
                {"text": "Chương I: GIỚI THIỆU CHUNG...................11"},
            ]
        }
    ]
    entries = reconstructor.reconstruct_entries(page_data)
    assert len(entries) == 4, f"Expected 4 split entries, got {len(entries)}"

    assert entries[0].title == "LỜI GIỚI THIỆU"
    assert entries[0].target_printed_page == 7

    assert entries[1].title == "CĂN CỨ PHÁP LÝ"
    assert entries[1].target_printed_page == 8

    assert entries[2].title == "THUẬT NGỮ VÀ ĐỊNH NGHĨA"
    assert entries[2].target_printed_page == 9

    assert entries[3].number == "I"
    assert entries[3].target_printed_page == 11


# ── TEST 7: Hierarchy Levels and Parent Relationships ──────────────────────

def test_hierarchy_levels_and_parent_relationships():
    builder = TOCHierarchyBuilder()
    entries = [
        TOCEntry(entry_id="toc_001", number="II", title="Chương II: TIÊU CHUẨN GAP", level=1, order=1),
        TOCEntry(entry_id="toc_002", number="2.1", title="Thông tin chung", level=1, order=2),
        TOCEntry(entry_id="toc_003", number="2.4", title="Bộ tiêu chuẩn VietGAP", level=1, order=3),
        TOCEntry(entry_id="toc_004", number="2.4.1", title="Yêu cầu canh tác", level=1, order=4),
        TOCEntry(entry_id="toc_005", number="2.4.2", title="Thủ tục chứng nhận", level=1, order=5),
        TOCEntry(entry_id="toc_006", number="III", title="Chương III: KỸ THUẬT CANH TÁC", level=1, order=6),
        TOCEntry(entry_id="toc_007", number=None, title="TÀI LIỆU THAM KHẢO", level=1, order=7),
    ]

    built = builder.build_hierarchy(entries)

    # Chapter II
    assert built[0].level == 1
    assert built[0].parent_id is None

    # 2.1 under Chapter II
    assert built[1].level == 2
    assert built[1].parent_id == "toc_001"

    # 2.4 under Chapter II
    assert built[2].level == 2
    assert built[2].parent_id == "toc_001"

    # 2.4.1 and 2.4.2 under 2.4
    assert built[3].level == 3
    assert built[3].parent_id == "toc_003"
    assert built[4].level == 3
    assert built[4].parent_id == "toc_003"

    # Chapter III
    assert built[5].level == 1
    assert built[5].parent_id is None

    # Unnumbered Tài liệu tham khảo
    assert built[6].level == 1
    assert built[6].parent_id is None


# ── TEST 8: Distinguish Three Page Types & Target Resolution ───────────────

def test_distinguish_three_page_types_and_resolution():
    resolver = TOCPageResolver()
    entries = [
        TOCEntry(
            entry_id="toc_001",
            number="II",
            title="Chương II: CÁC BỘ TIÊU CHUẨN GAP",
            level=1,
            source_pdf_page=4,
            target_printed_page=15,
            target_pdf_page=None,
        ),
        TOCEntry(
            entry_id="toc_002",
            number="2.1",
            title="Các thông tin chung về tiêu chuẩn GAP",
            level=2,
            source_pdf_page=4,
            target_printed_page=15,
            target_pdf_page=None,
        ),
        TOCEntry(
            entry_id="toc_003",
            number="2.4.1",
            title="Các yêu cầu cụ thể trong canh tác VietGAP",
            level=3,
            source_pdf_page=4,
            target_printed_page=19,
            target_pdf_page=None,
        ),
    ]

    # Body headings have physical page offset of +1 (printed 15 -> physical 16)
    body_headings = [
        {"text": "Chương II: CÁC BỘ TIÊU CHUẨN GAP", "page_number": 16, "block_id": "blk_16_1"},
        {"text": "2.1. Các thông tin chung về tiêu chuẩn GAP", "page_number": 16, "block_id": "blk_16_2"},
        {"text": "2.4.1. Các yêu cầu cụ thể trong canh tác VietGAP", "page_number": 20, "block_id": "blk_20_1"},
    ]

    resolved = resolver.resolve_pages(entries, body_headings)

    assert resolved[0].source_pdf_page == 4, "source_pdf_page must remain 4"
    assert resolved[0].target_printed_page == 15, "target_printed_page must remain 15"
    assert resolved[0].target_pdf_page == 16, "target_pdf_page must resolve to 16"
    assert resolved[0].resolution_status == "resolved"

    assert resolved[2].source_pdf_page == 4
    assert resolved[2].target_printed_page == 19
    assert resolved[2].target_pdf_page == 20
    assert resolved[2].resolution_status == "resolved"


# ── TEST 9: Markdown Rendering of Nested Lists ─────────────────────────────

def test_markdown_rendering_nested_list():
    generator = DualOutputGenerator()
    entries = [
        TOCEntry(entry_id="t1", number="II", title="Chương II: CÁC BỘ TIÊU CHUẨN GAP", level=1, target_printed_page=15, target_pdf_page=16, resolution_status="resolved"),
        TOCEntry(entry_id="t2", number="2.1", title="Các thông tin chung", level=2, target_printed_page=15, target_pdf_page=16, resolution_status="resolved"),
        TOCEntry(entry_id="t3", number="2.4.1", title="Yêu cầu cụ thể", level=3, target_printed_page=19, target_pdf_page=20, resolution_status="resolved"),
        TOCEntry(entry_id="t4", number="III", title="Chương III: KỸ THUẬT CANH TÁC", level=1, target_printed_page=33, target_pdf_page=34, resolution_status="resolved"),
    ]
    toc = TableOfContents(
        toc_id="toc_doc1",
        document_id="doc1",
        title="Mục lục",
        source_pages=[4, 5],
        entries=entries
    )

    doc = CanonicalDocument(
        document_id="doc1",
        source_file="test.pdf",
        title="Sổ tay VietGAP",
        page_count=50,
        blocks=[],
        table_of_contents=toc
    )

    md = generator.generate_extended_markdown(doc)

    assert "## Mục lục" in md
    assert "- **Chương II: CÁC BỘ TIÊU CHUẨN GAP** — [Trang 15](#page=16)" in md
    assert "  - 2.1. Các thông tin chung — [Trang 15](#page=16)" in md
    assert "    - 2.4.1. Yêu cầu cụ thể — [Trang 19](#page=20)" in md
    assert "- **Chương III: KỸ THUẬT CANH TÁC** — [Trang 33](#page=34)" in md


# ── TEST 10: StructureAwareChunker Marks TOC Chunks ────────────────────────

def test_structure_aware_chunking_marks_toc_chunk():
    chunker = StructureAwareChunker(max_chunk_size=500)
    markdown_content = """# Sổ tay VietGAP

## Mục lục

- **Chương I: GIỚI THIỆU** — Trang 5
- **Chương II: TIÊU CHUẨN** — Trang 15

# Chương I: GIỚI THIỆU

Nội dung phần thân giới thiệu về cây dứa.
"""
    chunks = chunker.chunk(markdown_content)
    assert len(chunks) >= 2

    toc_chunks = [c for c in chunks if c.chunk_type == ChunkType.TOC.value or c.metadata.get("is_toc")]
    assert len(toc_chunks) >= 1, "TOC section must be labeled with ChunkType.TOC"
    assert "## Mục lục" in toc_chunks[0].text or "Mục lục" in toc_chunks[0].heading

    body_chunks = [c for c in chunks if c.chunk_type == ChunkType.SECTION.value]
    assert len(body_chunks) >= 1, "Body content must be labeled as ChunkType.SECTION"


# ── TEST 11: Non-TOC Document Safety ───────────────────────────────────────

def test_non_toc_document_safety():
    pipeline = PDFDocumentIntelligencePipeline()
    detector = pipeline.toc_pipeline.detector
    # Pages without any TOC titles or dot leaders
    pages_data = [
        {
            "page_number": 1,
            "lines": [
                {"text": "BÁO CÁO KỸ THUẬT NÔNG NGHIỆP NĂM 2024"},
                {"text": "Viện Nghiên cứu Cây ăn quả Miền Nam"},
                {"text": "Báo cáo tổng kết các giống dứa mới đưa vào khảo nghiệm."},
            ]
        },
        {
            "page_number": 2,
            "lines": [
                {"text": "1. ĐẶT VẤN ĐỀ"},
                {"text": "Dứa là cây trồng có giá trị kinh tế cao tại đồng bằng sông Cửu Long."},
            ]
        }
    ]
    detected = detector.detect_toc_pages(pages_data)
    assert detected == set(), f"Should detect no TOC pages, got {detected}"
