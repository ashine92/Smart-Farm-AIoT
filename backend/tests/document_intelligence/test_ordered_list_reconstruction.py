"""
Test suite for Ordered List Reconstruction, Multi-line List Item Joining (Hanging Indentation),
and Disambiguation with Numbered Section Headings.
"""

from pathlib import Path
import pytest
from markdown_it import MarkdownIt

from app.rag.document_intelligence.models import (
    BlockType,
    BoundingBox,
    TextBlock,
    CanonicalDocument,
)
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.pdf_extractor import PDFPlumberExtractor


def test_single_and_multiline_ordered_list_reconstruction():
    """
    Verify that multi-line list items with hanging indentation are joined into
    a single logical TextBlock with source spans preserved.
    """
    segmenter = TextTableSegmenter()
    doc_id = "test_doc_list"
    page_num = 1

    lines = [
        # Item 1: single line
        {
            "text": "1. Luật số 55/2010/QH12: Luật An toàn thực phẩm ngày 17/6/2010.",
            "bbox": BoundingBox(x0=50.0, top=100.0, x1=400.0, bottom=114.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
        # Item 2: multi-line with hanging indent (+25pt)
        {
            "text": "2. QCVN 03-MT:2015/BTNMT Quy chuẩn kỹ thuật quốc gia về giới hạn cho phép",
            "bbox": BoundingBox(x0=50.0, top=120.0, x1=450.0, bottom=134.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
        {
            "text": "của một số kim loại nặng trong đất.",
            "bbox": BoundingBox(x0=75.0, top=138.0, x1=280.0, bottom=152.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
        # Item 3: single line
        {
            "text": "3. QCVN 08-5:2015/BTNMT Quy chuẩn kỹ thuật quốc gia về chất lượng nước mặt.",
            "bbox": BoundingBox(x0=50.0, top=160.0, x1=420.0, bottom=174.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, page_num)

    assert len(blocks) == 3, f"Expected exactly 3 list items, got {len(blocks)}"
    assert all(b.block_type == BlockType.ORDERED_LIST_ITEM for b in blocks)

    # Check item 2 joined text and spans
    item2 = blocks[1]
    assert "giới hạn cho phép của một số kim loại nặng trong đất." in item2.text
    assert len(item2.source_spans) == 2
    assert item2.source_spans[0]["text"] == lines[1]["text"]
    assert item2.source_spans[1]["text"] == lines[2]["text"]


def test_heading_vs_ordered_list_disambiguation():
    """
    Verify robust disambiguation:
    - '1. Phạm vi áp dụng' (bold, 14pt, short) -> HEADING_3
    - '2.3. Chuẩn bị đất' (depth 2, short) -> HEADING_3
    - '1. Luật số...' (depth 1, body font 12pt) -> ORDERED_LIST_ITEM
    - '4. QCVN...' (depth 1, body font 12pt, unpunctuated line 1) -> ORDERED_LIST_ITEM
    """
    segmenter = TextTableSegmenter()
    doc_id = "test_doc_disambig"
    page_num = 1

    lines = [
        # 1. Section heading (bold, 14pt)
        {
            "text": "1. Phạm vi áp dụng",
            "bbox": BoundingBox(x0=50.0, top=50.0, x1=200.0, bottom=64.0, page_number=page_num),
            "font_size": 14.0,
            "is_bold": True,
        },
        # 2. Subsection heading (depth 2)
        {
            "text": "2.3. Chuẩn bị đất",
            "bbox": BoundingBox(x0=50.0, top=80.0, x1=180.0, bottom=94.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": True,
        },
        # 3. Ordered list item (body font 12pt, non-bold)
        {
            "text": "1. Luật số 55/2010/QH12: Luật An toàn thực phẩm.",
            "bbox": BoundingBox(x0=50.0, top=120.0, x1=350.0, bottom=134.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
        # 4. Ordered list item (body font 12pt, non-bold, no terminal period on line)
        {
            "text": "4. QCVN 03-MT:2015/BTNMT Quy chuẩn kỹ thuật quốc gia về giới hạn cho phép",
            "bbox": BoundingBox(x0=50.0, top=150.0, x1=450.0, bottom=164.0, page_number=page_num),
            "font_size": 12.0,
            "is_bold": False,
        },
    ]

    # Classify each line directly
    types = [
        segmenter._classify_line(l, 842.0, 595.0, page_num)[0]
        for l in lines
    ]

    assert types[0] == BlockType.HEADING_3, f"Expected HEADING_3 for '1. Phạm vi áp dụng', got {types[0]}"
    assert types[1] == BlockType.HEADING_3, f"Expected HEADING_3 for '2.3. Chuẩn bị đất', got {types[1]}"
    assert types[2] == BlockType.ORDERED_LIST_ITEM, f"Expected ORDERED_LIST_ITEM for '1. Luật số...', got {types[2]}"
    assert types[3] == BlockType.ORDERED_LIST_ITEM, f"Expected ORDERED_LIST_ITEM for '4. QCVN...', got {types[3]}"


def test_markdown_ast_for_sequential_ordered_list():
    """
    Verify that Extended Markdown renders consecutive ordered list items
    into an unbroken CommonMark AST without orphan paragraphs or fake blockquotes.
    """
    dual = DualOutputGenerator()
    doc_id = "ast_test"

    blocks = [
        TextBlock(
            block_id="h1",
            document_id=doc_id,
            page_number=1,
            bbox=BoundingBox(50, 50, 200, 70, 1),
            text="CĂN CỨ XÂY DỰNG TÀI LIỆU",
            block_type=BlockType.HEADING_1,
        ),
        TextBlock(
            block_id="li1",
            document_id=doc_id,
            page_number=1,
            bbox=BoundingBox(50, 80, 400, 94, 1),
            text="1. Luật số 55/2010/QH12: Luật An toàn thực phẩm.",
            block_type=BlockType.ORDERED_LIST_ITEM,
        ),
        TextBlock(
            block_id="li2",
            document_id=doc_id,
            page_number=1,
            bbox=BoundingBox(50, 100, 400, 114, 1),
            text="2. Luật Trồng trọt.",
            block_type=BlockType.ORDERED_LIST_ITEM,
        ),
        TextBlock(
            block_id="li3",
            document_id=doc_id,
            page_number=1,
            bbox=BoundingBox(50, 120, 400, 134, 1),
            text="3. QCVN 03-MT:2015/BTNMT Quy chuẩn kỹ thuật quốc gia về giới hạn cho phép của kim loại nặng.",
            block_type=BlockType.ORDERED_LIST_ITEM,
        ),
        TextBlock(
            block_id="p1",
            document_id=doc_id,
            page_number=1,
            bbox=BoundingBox(50, 160, 400, 174, 1),
            text="Đây là đoạn văn sau danh sách.",
            block_type=BlockType.PARAGRAPH,
        ),
    ]

    canonical_doc = CanonicalDocument(
        document_id=doc_id,
        source_file="test.pdf",
        title="Test Document",
        page_count=1,
        blocks=blocks,
    )

    md = dual.generate_extended_markdown(canonical_doc)

    # Parse AST
    md_parser = MarkdownIt()
    tokens = md_parser.parse(md)

    # Check for ordered_list_open and exactly 3 list items
    has_ol = any(t.type == "ordered_list_open" for t in tokens)
    list_items = [t for t in tokens if t.type == "list_item_open"]
    headings = [t.tag for t in tokens if t.type == "heading_open"]
    blockquotes = [t for t in tokens if t.type == "blockquote_open"]

    assert has_ol, "AST must contain an ordered_list_open"
    assert len(list_items) == 3, f"Expected 3 list items, got {len(list_items)}"
    assert "h3" not in headings, "No h3 headings should appear"
    assert len(blockquotes) == 0, "No blockquotes should appear"


def test_real_pdf_page_9_ordered_list():
    """
    Regression test on real PDF:
    Verifies that all 17 items under 'CĂN CỨ XÂY DỰNG TÀI LIỆU' on Page 9
    are correctly reconstructed as an unbroken ordered list with no misclassifications.
    """
    pdf_path = Path("/app/storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")
    if not pdf_path.exists():
        pytest.skip(f"Test PDF not found at {pdf_path}")

    extractor = PDFPlumberExtractor()
    pages_data, _, _ = extractor.extract_document(pdf_path)
    p9 = next(p for p in pages_data if p["page_number"] == 9)

    segmenter = TextTableSegmenter()
    segmenter.pre_scan_document_headers_footers(pages_data)
    lines9 = segmenter._group_words_into_lines(p9["words"], 9)
    blocks9 = segmenter._group_lines_into_blocks(lines9, "p9_real", 9, p9["height"], p9["width"])

    # Filter out header/footer
    content_blocks = [b for b in blocks9 if b.block_type not in (BlockType.HEADER_FOOTER, BlockType.PAGE_NUMBER)]

    assert len(content_blocks) == 18, f"Expected 1 heading + 17 list items, got {len(content_blocks)}"
    assert content_blocks[0].block_type == BlockType.HEADING_1
    assert content_blocks[0].text == "CĂN CỨ XÂY DỰNG TÀI LIỆU"

    for i in range(1, 18):
        b = content_blocks[i]
        assert b.block_type == BlockType.ORDERED_LIST_ITEM, f"Block {i} '{b.text[:30]}' must be ORDERED_LIST_ITEM, got {b.block_type}"
        assert b.text.startswith(f"{i}."), f"Item {i} should start with '{i}.', got '{b.text[:10]}'"

    # Multi-line checks
    item4 = content_blocks[4]
    assert "của một số kim loại nặng trong đất." in item4.text
    assert len(item4.source_spans) == 2

    item6 = content_blocks[6]
    assert "loại nặng trong thực phẩm." in item6.text
    assert len(item6.source_spans) == 2

    # Verify Markdown generation & AST
    reconstructor = DocumentReconstructor()
    canonical_doc = reconstructor.reconstruct(
        text_blocks=blocks9,
        logical_tables=[],
        document_id="p9_doc",
        source_file="original.pdf",
        page_count=len(pages_data),
        title="Sổ tay Hướng dẫn kỹ thuật canh tác cây dứa theo VietGAP",
    )

    dual = DualOutputGenerator()
    md = dual.generate_extended_markdown(canonical_doc)

    md_parser = MarkdownIt()
    tokens = md_parser.parse(md)

    list_items = [t for t in tokens if t.type == "list_item_open"]
    assert len(list_items) == 17, f"Markdown AST must contain 17 list items, got {len(list_items)}"
    headings = [t.tag for t in tokens if t.type == "heading_open"]
    assert "h3" not in headings, "AST must not contain any h3 heading"
