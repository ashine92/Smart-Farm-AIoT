"""
Tests for Cover Page Detection, Character Spacing Normalization,
Rotated/Decorative Text Handling, and Document Ordering.
"""

from pathlib import Path
import pytest
import re

from app.rag.document_intelligence.models import (
    BlockType,
    BoundingBox,
    CanonicalDocument,
    TextBlock,
)
from app.rag.document_intelligence.layout_analyzer import CoverPageDetector, PageType
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline


REAL_PDF_PATH = Path("/app/storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")


# ── TEST 1: Cover Page Detection Multi-Signal Heuristics ─────────────────────

def test_cover_page_detector_signals():
    detector = CoverPageDetector()

    # Case A: Valid cover page (sparse words, large font, early page)
    cover_page_dict = {
        "page_number": 1,
        "words": [
            {"text": "SỔ", "size": 44.0, "upright": True},
            {"text": "TAY", "size": 44.0, "upright": True},
            {"text": "HƯỚNG", "size": 20.4, "upright": True},
            {"text": "DẪN", "size": 20.4, "upright": True},
            {"text": "KỸ", "size": 20.4, "upright": True},
            {"text": "THUẬT", "size": 20.4, "upright": True},
        ]
    }
    assert detector.is_cover_page(cover_page_dict, page_count=50, is_toc=False) is True
    assert detector.classify_page(cover_page_dict, page_count=50, is_toc=False) == PageType.COVER

    # Case B: Dense body page on page 1 (not a cover)
    dense_page_dict = {
        "page_number": 1,
        "words": [{"text": f"word_{i}", "size": 12.0, "upright": True} for i in range(150)]
    }
    assert detector.is_cover_page(dense_page_dict, page_count=50, is_toc=False) is False

    # Case C: Body page with chapter heading on page 29 (large font but page > 2 and dense)
    chapter_page_dict = {
        "page_number": 29,
        "words": [{"text": "CHƯƠNG", "size": 24.0, "upright": True}] + [
            {"text": f"body_{i}", "size": 11.5, "upright": True} for i in range(200)
        ]
    }
    assert detector.is_cover_page(chapter_page_dict, page_count=50, is_toc=False) is False

    # Case D: TOC page (excluded by is_toc flag)
    assert detector.is_cover_page(cover_page_dict, page_count=50, is_toc=True) is False


# ── TEST 2: Font-Relative Character Spacing Normalization ───────────────────

def test_font_relative_character_spacing():
    segmenter = TextTableSegmenter()

    # Glyph fragments with narrow font-relative gap should merge into single word
    # E.g. 'T' at x0=119.2, x1=146.1 and 'AY' at x0=142.8, x1=199.9 (overlap / negative gap)
    # followed by large font size 44.0pt
    words_title = [
        {"text": "SỔ", "x0": 43.4, "top": 484.2, "x1": 107.0, "bottom": 528.2, "size": 44.0, "upright": True},
        {"text": "T", "x0": 119.2, "top": 484.2, "x1": 146.1, "bottom": 528.2, "size": 44.0, "upright": True},
        {"text": "AY", "x0": 142.8, "top": 484.2, "x1": 199.9, "bottom": 528.2, "size": 44.0, "upright": True},
    ]
    line_rec = segmenter._build_line_record(words_title, page_number=1)
    assert line_rec["text"] == "SỔ TAY", f"Expected 'SỔ TAY', got {repr(line_rec['text'])}"

    # Legitimate space between distinct words must NOT be stripped
    words_sentence = [
        {"text": "CANH", "x0": 43.4, "top": 558.7, "x1": 102.4, "bottom": 579.1, "size": 20.4, "upright": True},
        {"text": "TÁC", "x0": 108.0, "top": 558.7, "x1": 150.0, "bottom": 579.1, "size": 20.4, "upright": True},
        {"text": "CÂ", "x0": 155.7, "top": 558.7, "x1": 185.2, "bottom": 579.1, "size": 20.4, "upright": True},
        {"text": "Y", "x0": 185.2, "top": 558.7, "x1": 198.8, "bottom": 579.1, "size": 20.4, "upright": True},
        {"text": "VIETGAP", "x0": 318.7, "top": 558.7, "x1": 408.3, "bottom": 579.1, "size": 20.4, "upright": True},
    ]
    line_rec2 = segmenter._build_line_record(words_sentence, page_number=1)
    assert line_rec2["text"] == "CANH TÁC CÂY VIETGAP", f"Expected 'CANH TÁC CÂY VIETGAP', got {repr(line_rec2['text'])}"


# ── TEST 3: Rotated / Decorative Text Segregation & Orphan P Prevention ──────

def test_rotated_decorative_text_segregation():
    segmenter = TextTableSegmenter()

    # Simulate Page 1 with:
    # 1. Rotated vertical spine letters in margin x0=5.3, x1=11.9 with upright=False
    # 2. Including letter 'P' at top=482.4
    # 3. Horizontal title 'SỔ' and 'TAY' at top=484.2 with upright=True
    page_dict = {
        "page_number": 1,
        "width": 595.0,
        "height": 842.0,
        "words": [
            # Rotated spine text
            {"text": "S", "x0": 5.3, "top": 267.3, "x1": 11.9, "bottom": 271.7, "size": 4.4, "upright": False},
            {"text": "Ổ", "x0": 5.3, "top": 271.6, "x1": 11.9, "bottom": 276.7, "size": 5.1, "upright": False},
            {"text": "P", "x0": 5.3, "top": 482.4, "x1": 11.9, "bottom": 486.8, "size": 4.4, "upright": False},
            # Main title
            {"text": "SỔ", "x0": 43.4, "top": 484.2, "x1": 107.0, "bottom": 528.2, "size": 44.0, "upright": True},
            {"text": "T", "x0": 119.2, "top": 484.2, "x1": 146.1, "bottom": 528.2, "size": 44.0, "upright": True},
            {"text": "AY", "x0": 142.8, "top": 484.2, "x1": 199.9, "bottom": 528.2, "size": 44.0, "upright": True},
            # Subtitle
            {"text": "Dự", "x0": 43.4, "top": 598.4, "x1": 58.3, "bottom": 610.7, "size": 12.3, "upright": True},
            {"text": "án", "x0": 61.0, "top": 598.4, "x1": 73.7, "bottom": 610.7, "size": 12.3, "upright": True},
            {"text": "ASEAN", "x0": 76.4, "top": 598.4, "x1": 120.0, "bottom": 610.7, "size": 12.3, "upright": True},
        ]
    }

    blocks = segmenter.segment_page(page_dict, page_tables=[], document_id="doc_test", is_cover_page=True)
    block_types = [b.block_type for b in blocks]

    assert BlockType.DOCUMENT_TITLE in block_types
    assert BlockType.COVER_SUBTITLE in block_types
    assert BlockType.DECORATIVE_TEXT in block_types

    title_block = next(b for b in blocks if b.block_type == BlockType.DOCUMENT_TITLE)
    assert title_block.text == "SỔ TAY"
    assert "P" not in title_block.text, "Orphan 'P' must not be attached to title"

    dec_block = next(b for b in blocks if b.block_type == BlockType.DECORATIVE_TEXT)
    assert "P" in dec_block.text, "Decorative letters must be preserved in DECORATIVE_TEXT block"


# ── TEST 4: Document Ordering in Extended Markdown ──────────────────────────

def test_extended_markdown_document_ordering():
    from app.rag.document_intelligence.models import TableOfContents, TOCEntry

    doc = CanonicalDocument(
        document_id="doc_order_test",
        source_file="test.pdf",
        title="SỔ TAY HƯỚNG DẪN KỸ THUẬT CANH TÁC CÂY DỨA THEO VIETGAP",
        page_count=20,
        blocks=[
            # Page 1 Cover Subtitle
            TextBlock(
                block_id="blk_sub",
                document_id="doc_order_test",
                page_number=1,
                bbox=BoundingBox(x0=40, top=500, x1=300, bottom=520, page_number=1),
                text="Dự án Vùng Thúc đẩy chuỗi giá trị nông sản bền vững trong ASEAN",
                reading_order=1,
                block_type=BlockType.COVER_SUBTITLE,
                font_size=12.3,
                is_bold=False,
            ),
            # Page 2 Front matter (Credits)
            TextBlock(
                block_id="blk_p2",
                document_id="doc_order_test",
                page_number=2,
                bbox=BoundingBox(x0=40, top=100, x1=500, bottom=200, page_number=2),
                text="Cục Trồng trọt - Bộ Nông nghiệp và Phát triển nông thôn",
                reading_order=2,
                block_type=BlockType.PARAGRAPH,
                font_size=12.0,
                is_bold=False,
            ),
            # Page 4 Body after TOC
            TextBlock(
                block_id="blk_body",
                document_id="doc_order_test",
                page_number=5,
                bbox=BoundingBox(x0=40, top=100, x1=500, bottom=120, page_number=5),
                text="Chương I: THÔNG TIN CHUNG",
                reading_order=3,
                block_type=BlockType.HEADING_1,
                font_size=18.0,
                is_bold=True,
            ),
        ],
        table_of_contents=TableOfContents(
            toc_id="toc_order_test",
            document_id="doc_order_test",
            source_pages=[3, 4],
            entries=[
                TOCEntry(
                    entry_id="e1",
                    title="Chương I: THÔNG TIN CHUNG",
                    level=1,
                    order=1,
                    source_pdf_page=3,
                    target_printed_page=11,
                    target_pdf_page=12,
                    resolution_status="resolved",
                )
            ]
        )
    )

    gen = DualOutputGenerator()
    md = gen.generate_extended_markdown(doc)

    lines = [line.strip() for line in md.splitlines() if line.strip()]

    # Find positions
    title_pos = next(i for i, l in enumerate(lines) if "SỔ TAY HƯỚNG DẪN KỸ THUẬT" in l)
    sub_pos = next(i for i, l in enumerate(lines) if "Dự án Vùng Thúc đẩy" in l)
    credit_pos = next(i for i, l in enumerate(lines) if "Cục Trồng trọt" in l)
    toc_pos = next(i for i, l in enumerate(lines) if l == "## Mục lục")
    body_pos = next(i for i, l in enumerate(lines) if l == "# Chương I: THÔNG TIN CHUNG")

    # Order must strictly follow physical flow: Title -> Subtitle -> Credits -> TOC -> Body
    assert title_pos < sub_pos < credit_pos < toc_pos < body_pos, (
        f"Incorrect document order: title={title_pos}, sub={sub_pos}, credit={credit_pos}, toc={toc_pos}, body={body_pos}"
    )


# ── TEST 5: End-to-End Real PDF Cover & TOC Regression ──────────────────────

def test_real_pdf_cover_page_and_toc_regression():
    if not REAL_PDF_PATH.exists():
        pytest.skip(f"Test PDF not found at {REAL_PDF_PATH}")

    pipeline = PDFDocumentIntelligencePipeline()
    result = pipeline.process_pdf(REAL_PDF_PATH)

    # 1. Cover Page Detection
    assert result.diagnostics.get("cover_detected") is True
    assert result.diagnostics.get("cover_pages") == [1]

    # 2. Canonical Title Reconstructed
    assert result.canonical_document.title == "SỔ TAY HƯỚNG DẪN KỸ THUẬT CANH TÁC CÂY DỨA THEO VIETGAP"
    assert result.canonical_document.metadata.get("cover", {}).get("detected") is True

    # 3. Extended Markdown Verification
    md = result.extended_markdown

    # Assert no broken spacing
    assert "S Ổ T A Y" not in md, "Must not contain broken letter spacing"
    assert "C A N H T Á C" not in md, "Must not contain broken word spacing"
    assert "V I E T G A" not in md, "Must not contain broken acronym spacing"

    # Assert no orphan character P before SỔ TAY
    assert "# P SỔ TAY" not in md
    assert "P SỔ TAY" not in md

    # Assert title is NOT split into 3 independent H1 chapters
    assert not re.search(r"^#\s+SỔ\s+TAY\s*$", md, re.MULTILINE), "Title segment 'SỔ TAY' must not be independent H1"
    assert not re.search(r"^#\s+HƯỚNG\s+DẪN\s+KỸ\s+THUẬT\s*$", md, re.MULTILINE), "Title segment must not be independent H1"
    assert not re.search(r"^#\s+CANH\s+TÁC\s+CÂY\s+DỨA\s+THEO\s+VIETGAP\s*$", md, re.MULTILINE), "Title segment must not be independent H1"

    # Assert primary document heading is single complete line
    assert md.startswith("# SỔ TAY HƯỚNG DẪN KỸ THUẬT CANH TÁC CÂY DỨA THEO VIETGAP")

    # Assert document order: Subtitle precedes TOC
    sub_pos = md.find("Dự án Vùng Thúc đẩy chuỗi giá trị nông sản bền vững trong ASEAN")
    toc_pos = md.find("## Mục lục")
    assert 0 < sub_pos < toc_pos, "Cover subtitle must appear before Table of Contents"

    # Assert TOC did not capture the running book title as an entry under TÀI LIỆU THAM KHẢO
    toc = result.canonical_document.table_of_contents
    assert toc is not None
    assert len(toc.entries) == 64
    last_entry = toc.entries[-1]
    assert last_entry.title == "TÀI LIỆU THAM KHẢO"
    assert last_entry.target_printed_page == 85
    assert not any("CANH TÁC CÂY DỨA THEO VIETGAP" in e.title for e in toc.entries)
