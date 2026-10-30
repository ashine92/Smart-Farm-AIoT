"""
Unit & Regression Tests for Layout-Aware Paragraph Reconstruction,
Text Line Classification, and Extended Markdown Structure.
"""

from decimal import Decimal
import pytest
from app.rag.document_intelligence.models import (
    BoundingBox,
    TextBlock,
    BlockType,
    CanonicalDocument,
)
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator


def test_paragraph_reconstruction_two_lines_same_paragraph():
    """Verify that physical lines belonging to the same semantic paragraph are merged with a space."""
    segmenter = TextTableSegmenter()
    doc_id = "doc_p_merge"
    page_number = 1

    lines = [
        {
            "text": "Tài liệu này áp dụng cho giống dứa MD 2 được trồng",
            "bbox": BoundingBox(x0=92.2, top=174.8, x1=545.7, bottom=188.8, page_number=page_number),
            "font_size": 14.0,
            "is_bold": False,
        },
        {
            "text": "để sử dụng cho ăn tươi",
            "bbox": BoundingBox(x0=63.9, top=190.9, x1=545.6, bottom=204.9, page_number=page_number),
            "font_size": 14.0,
            "is_bold": False,
        },
        {
            "text": "hoặc cung cấp nguyên liệu cho chế biến.",
            "bbox": BoundingBox(x0=63.9, top=206.9, x1=400.0, bottom=220.9, page_number=page_number),
            "font_size": 14.0,
            "is_bold": False,
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, page_number)
    assert len(blocks) == 1, f"Expected 1 merged paragraph block, got {len(blocks)}"
    
    blk = blocks[0]
    expected_text = "Tài liệu này áp dụng cho giống dứa MD 2 được trồng để sử dụng cho ăn tươi hoặc cung cấp nguyên liệu cho chế biến."
    assert blk.text == expected_text
    assert blk.block_type == BlockType.PARAGRAPH
    # Verify source spans provenance
    assert len(blk.source_spans) == 3
    assert blk.source_spans[0]["text"] == lines[0]["text"]
    assert blk.source_spans[1]["text"] == lines[1]["text"]
    assert blk.source_spans[2]["text"] == lines[2]["text"]
    # Verify bounding box enclosure
    assert blk.bbox.top == 174.8
    assert blk.bbox.bottom == 220.9


def test_paragraph_reconstruction_independent_paragraphs():
    """Verify that independent paragraphs separated by paragraph gap are NOT merged."""
    segmenter = TextTableSegmenter()
    doc_id = "doc_p_sep"
    page_number = 1

    lines = [
        {
            "text": "Đoạn văn thứ nhất kết thúc bằng dấu chấm hoàn chỉnh.",
            "bbox": BoundingBox(x0=63.9, top=100.0, x1=500.0, bottom=114.0, page_number=page_number),
            "font_size": 14.0,
            "is_bold": False,
        },
        # Significant vertical gap (140 - 114 = 26.0 pt >> 14 pt line pitch)
        {
            "text": "Đoạn văn thứ hai bắt đầu độc lập với chữ hoa.",
            "bbox": BoundingBox(x0=92.2, top=140.0, x1=500.0, bottom=154.0, page_number=page_number),
            "font_size": 14.0,
            "is_bold": False,
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, page_number)
    assert len(blocks) == 2, f"Expected 2 separate paragraph blocks, got {len(blocks)}"
    assert blocks[0].text == "Đoạn văn thứ nhất kết thúc bằng dấu chấm hoàn chỉnh."
    assert blocks[1].text == "Đoạn văn thứ hai bắt đầu độc lập với chữ hoa."


def test_heading_vs_ordered_list_classification():
    """Verify that short titles like '1. Phạm vi áp dụng' become HEADING_3, not list items."""
    segmenter = TextTableSegmenter()
    doc_id = "doc_heading_test"
    page_number = 1

    lines = [
        # Roman numeral heading
        {
            "text": "I. Giới thiệu tổng quan",
            "bbox": BoundingBox(x0=92.2, top=130.5, x1=228.7, bottom=144.5, page_number=page_number),
            "font_size": 14.0,
            "is_bold": True,
        },
        # Numbered section heading
        {
            "text": "1. Phạm vi áp dụng",
            "bbox": BoundingBox(x0=92.2, top=152.7, x1=207.7, bottom=166.7, page_number=page_number),
            "font_size": 14.0,
            "is_bold": True,
        },
        # True ordered list item (long sentence with period)
        {
            "text": "1. Chuẩn bị đầy đủ phân bón lót và cày bừa đất kỹ ở độ sâu 25-30 cm.",
            "bbox": BoundingBox(x0=63.9, top=200.0, x1=500.0, bottom=214.0, page_number=page_number),
            "font_size": 12.0,
            "is_bold": False,
        },
        # Bullet list item
        {
            "text": "- Nhiệt độ: từ 20 đến 27 độ C.",
            "bbox": BoundingBox(x0=88.2, top=230.0, x1=300.0, bottom=244.0, page_number=page_number),
            "font_size": 12.0,
            "is_bold": False,
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, page_number)
    types = [b.block_type for b in blocks]

    assert types[0] == BlockType.HEADING_2, f"Expected HEADING_2 for 'I.', got {types[0]}"
    assert types[1] == BlockType.HEADING_3, f"Expected HEADING_3 for '1. Phạm vi...', got {types[1]}"
    assert types[2] == BlockType.ORDERED_LIST_ITEM, f"Expected ORDERED_LIST_ITEM for list, got {types[2]}"
    assert types[3] == BlockType.LIST_ITEM, f"Expected LIST_ITEM for bullet, got {types[3]}"


def test_soft_hyphen_joining_and_range_preservation():
    """Verify de-hyphenation of line-split words while strictly preserving numeric ranges."""
    segmenter = TextTableSegmenter()

    # 1. Split word across lines
    joined_word = segmenter._join_lines_text("phát-", "triển của cây trồng")
    assert joined_word == "phát triển của cây trồng"

    # 2. Numeric range across lines
    joined_range = segmenter._join_lines_text("khoảng 20 -", "27 độ C")
    assert joined_range == "khoảng 20 - 27 độ C"

    # 3. Standard text line join
    joined_std = segmenter._join_lines_text("Cây dứa MD 2", "sinh trưởng khỏe mạnh.")
    assert joined_std == "Cây dứa MD 2 sinh trưởng khỏe mạnh."


def test_cross_page_paragraph_continuation():
    """Verify that an unfinished sentence at the bottom of Page N continues into Page N+1."""
    reconstructor = DocumentReconstructor()
    doc_id = "doc_cross_page"

    p1_block = TextBlock(
        block_id="blk_p1_end",
        document_id=doc_id,
        page_number=5,
        bbox=BoundingBox(x0=63.9, top=700.0, x1=545.0, bottom=714.0, page_number=5),
        text="giống MD 2, đồng nhất về các đặc trưng hình thái như hình dạng,",
        reading_order=10,
        block_type=BlockType.PARAGRAPH,
        source_spans=[{"page": 5, "bbox": [63.9, 700.0, 545.0, 714.0], "text": "giống MD 2, đồng nhất..."}]
    )

    p2_block = TextBlock(
        block_id="blk_p2_start",
        document_id=doc_id,
        page_number=6,
        bbox=BoundingBox(x0=63.9, top=50.0, x1=545.0, bottom=64.0, page_number=6),
        text="màu sắc chồi, màu sắc, dạng lá và không bị nhiễm các sâu bệnh.",
        reading_order=1,
        block_type=BlockType.PARAGRAPH,
        source_spans=[{"page": 6, "bbox": [63.9, 50.0, 545.0, 64.0], "text": "màu sắc chồi..."}]
    )

    merged = reconstructor._merge_cross_page_paragraphs([p1_block, p2_block])
    assert len(merged) == 1, "Cross-page continuation sentence must be merged into single block"
    assert merged[0].text == "giống MD 2, đồng nhất về các đặc trưng hình thái như hình dạng, màu sắc chồi, màu sắc, dạng lá và không bị nhiễm các sâu bệnh."
    # Preserves provenance from both pages
    assert len(merged[0].source_spans) == 2
    assert merged[0].source_spans[0]["page"] == 5
    assert merged[0].source_spans[1]["page"] == 6


def test_dual_output_markdown_serialization():
    """Verify Markdown rendering matches expected heading levels and paragraph blocks."""
    gen = DualOutputGenerator()
    doc_id = "doc_md_test"

    blocks = [
        TextBlock(
            block_id="b1", document_id=doc_id, page_number=1,
            bbox=BoundingBox(0, 0, 100, 20, 1),
            text="I. Giới thiệu tổng quan",
            block_type=BlockType.HEADING_2, heading_level=2
        ),
        TextBlock(
            block_id="b2", document_id=doc_id, page_number=1,
            bbox=BoundingBox(0, 25, 100, 45, 1),
            text="1. Phạm vi áp dụng",
            block_type=BlockType.HEADING_3, heading_level=3
        ),
        TextBlock(
            block_id="b3", document_id=doc_id, page_number=1,
            bbox=BoundingBox(0, 50, 100, 90, 1),
            text="Tài liệu này áp dụng cho giống dứa MD 2 được trồng để sử dụng cho ăn tươi hoặc cung cấp nguyên liệu cho chế biến ở thành phố Hồ Chí Minh và các địa phương có điều kiện tự nhiên tương tự.",
            block_type=BlockType.PARAGRAPH
        ),
        TextBlock(
            block_id="b4", document_id=doc_id, page_number=1,
            bbox=BoundingBox(0, 95, 100, 110, 1),
            text="1. Chuẩn bị cây giống sạch bệnh.",
            block_type=BlockType.ORDERED_LIST_ITEM
        ),
        TextBlock(
            block_id="b5", document_id=doc_id, page_number=1,
            bbox=BoundingBox(0, 115, 100, 130, 1),
            text="- Nhiệt độ từ 20 đến 27 độ C.",
            block_type=BlockType.LIST_ITEM
        ),
    ]

    canonical_doc = CanonicalDocument(
        document_id=doc_id,
        source_file="test.pdf",
        title="TÀI LIỆU KỸ THUẬT DỨA MD2",
        page_count=1,
        parser_version="test-v1",
        blocks=blocks,
        sections=[],
        tables=[],
        metadata={}
    )

    md = gen.generate_extended_markdown(canonical_doc)

    # 1. Heading structure
    assert "## I. Giới thiệu tổng quan" in md
    assert "### 1. Phạm vi áp dụng" in md
    assert "- 1. Phạm vi áp dụng" not in md

    # 2. Continuous paragraph
    assert "Tài liệu này áp dụng cho giống dứa MD 2 được trồng để sử dụng cho ăn tươi hoặc cung cấp nguyên liệu cho chế biến ở thành phố Hồ Chí Minh và các địa phương có điều kiện tự nhiên tương tự." in md

    # 3. Ordered list preservation
    assert "1. Chuẩn bị cây giống sạch bệnh." in md
    assert "- 1. Chuẩn bị cây giống sạch bệnh." not in md

    # 4. Unordered list item
    assert "- Nhiệt độ từ 20 đến 27 độ C." in md
