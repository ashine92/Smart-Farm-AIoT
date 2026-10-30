"""
Regression and Quality Tests for PDF Page Artifact & Number Filtering.
Validates:
- Detection of printed page numbers (e.g. '12', '- 12 -', 'Trang 12', 'Page 12 of 50', 'iv') in header/footer zones.
- Running header/footer detection across consecutive pages.
- Protection of legitimate numbers: headings ('12. Quy trình chăm sóc'), inline mentions ('xem trang 12'), body numbers.
- Unbroken cross-page paragraph continuation across page number artifacts.
- Complete exclusion of page number artifacts from Extended Markdown without losing citation metadata.
"""

import pytest
from app.rag.document_intelligence.models import (
    BlockType,
    BoundingBox,
    CanonicalDocument,
    SectionNode,
    TextBlock,
)
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator


class TestPageNumberAndArtifactDetection:
    """Tests detection of page numbers, running headers/footers, and protection of real content."""

    def setup_method(self):
        self.segmenter = TextTableSegmenter()

    def test_detect_standalone_page_number_in_header_zone(self):
        """Standalone number '12' at top of page (y=30.8) must be classified as PAGE_NUMBER."""
        line = {
            "text": "12",
            "bbox": BoundingBox(x0=309.6, top=30.8, x1=322.6, bottom=43.8, page_number=12),
            "font_size": 10.0,
            "is_bold": False,
        }
        b_type, h_level = self.segmenter._classify_line(line, page_height=841.8, page_number=12)
        assert b_type == BlockType.PAGE_NUMBER
        assert h_level is None

    def test_detect_decorated_page_numbers_in_footer_zone(self):
        """Variants like '- 12 -', 'Trang 12', 'Page 12 of 50', '[12]' in footer zone (y=805)."""
        variants = ["- 12 -", "— 12 —", "Trang 12", "Page 12", "Trang 12/50", "Page 12 of 50", "12/50", "[ 12 ]"]
        for text in variants:
            line = {
                "text": text,
                "bbox": BoundingBox(x0=280.0, top=800.0, x1=320.0, bottom=815.0, page_number=12),
                "font_size": 9.0,
                "is_bold": False,
            }
            b_type, _ = self.segmenter._classify_line(line, page_height=841.8, page_number=12)
            assert b_type == BlockType.PAGE_NUMBER, f"Failed for variant: '{text}'"

    def test_detect_roman_page_numbers(self):
        """Roman page numbers 'i', 'ii', 'iii', '- iv -' in header/footer zones."""
        for text in ["i", "ii", "iii", "iv", "- iv -", "Trang iv"]:
            line = {
                "text": text,
                "bbox": BoundingBox(x0=290.0, top=35.0, x1=310.0, bottom=48.0, page_number=4),
                "font_size": 9.0,
                "is_bold": False,
            }
            b_type, _ = self.segmenter._classify_line(line, page_height=841.8, page_number=4)
            assert b_type == BlockType.PAGE_NUMBER, f"Failed for Roman numeral: '{text}'"

    def test_protect_numbered_headings(self):
        """Heading starting with number like '12. Quy trình chăm sóc' MUST NOT be classified as PAGE_NUMBER."""
        line = {
            "text": "12. Quy trình chăm sóc cây dứa",
            "bbox": BoundingBox(x0=85.0, top=40.0, x1=350.0, bottom=55.0, page_number=12),
            "font_size": 13.0,
            "is_bold": True,
        }
        b_type, h_level = self.segmenter._classify_line(line, page_height=841.8, page_number=12)
        assert b_type in (BlockType.HEADING_2, BlockType.HEADING_3, BlockType.HEADING_4)
        assert b_type != BlockType.PAGE_NUMBER

    def test_protect_body_numbers_in_middle_of_page(self):
        """Standalone number '12' in the middle of page (y=300) MUST NOT be classified as PAGE_NUMBER."""
        line = {
            "text": "12",
            "bbox": BoundingBox(x0=200.0, top=300.0, x1=215.0, bottom=313.0, page_number=5),
            "font_size": 10.0,
            "is_bold": False,
        }
        b_type, _ = self.segmenter._classify_line(line, page_height=841.8, page_number=5)
        assert b_type == BlockType.PARAGRAPH
        assert b_type != BlockType.PAGE_NUMBER

    def test_protect_inline_page_mentions(self):
        """Sentences mentioning page numbers e.g. 'Xem chi tiết ở trang 12.' MUST stay as PARAGRAPH."""
        line = {
            "text": "Xem chi tiết ở trang 12 và tài liệu đính kèm.",
            "bbox": BoundingBox(x0=85.0, top=300.0, x1=400.0, bottom=314.0, page_number=5),
            "font_size": 10.0,
            "is_bold": False,
        }
        b_type, _ = self.segmenter._classify_line(line, page_height=841.8, page_number=5)
        assert b_type == BlockType.PARAGRAPH

    def test_running_headers_footers_multi_page_detection(self):
        """Header line repeating at top of multiple pages is classified as HEADER_FOOTER."""
        page_data_list = [
            {
                "page_number": 2,
                "height": 841.8,
                "words": [{"text": "QUY TRÌNH KỸ THUẬT TRỒNG DỨA", "x0": 150.0, "top": 30.0, "x1": 350.0, "bottom": 42.0}],
            },
            {
                "page_number": 3,
                "height": 841.8,
                "words": [{"text": "QUY TRÌNH KỸ THUẬT TRỒNG DỨA", "x0": 150.0, "top": 30.0, "x1": 350.0, "bottom": 42.0}],
            },
        ]
        self.segmenter.pre_scan_document_headers_footers(page_data_list)
        assert "quy trình kỹ thuật trồng dứa" in self.segmenter.running_headers_footers

        line = {
            "text": "QUY TRÌNH KỸ THUẬT TRỒNG DỨA",
            "bbox": BoundingBox(x0=150.0, top=30.0, x1=350.0, bottom=42.0, page_number=2),
            "font_size": 9.0,
            "is_bold": False,
        }
        b_type, _ = self.segmenter._classify_line(line, page_height=841.8, page_number=2)
        assert b_type == BlockType.HEADER_FOOTER


class TestCrossPageParagraphAndMarkdownExclusion:
    """Tests cross-page paragraph continuation over page number artifacts and Markdown output cleanliness."""

    def test_cross_page_paragraph_continuation_skipping_page_number(self):
        """Paragraph ending without terminal punctuation on Page 10 smoothly merges with Page 11 over '11' artifact."""
        p10 = TextBlock(
            block_id="b_p10_1",
            document_id="doc_test",
            page_number=10,
            bbox=BoundingBox(85.0, 769.9, 547.5, 783.4, 10),
            text="sử dụng các loại thuốc trừ tuyến trùng nhưng phải",
            block_type=BlockType.PARAGRAPH,
            source_spans=[{"page": 10, "text": "nhưng phải"}],
        )

        page_num_artifact = TextBlock(
            block_id="b_p11_0",
            document_id="doc_test",
            page_number=11,
            bbox=BoundingBox(309.6, 30.8, 322.6, 43.8, 11),
            text="11",
            block_type=BlockType.PAGE_NUMBER,
            source_spans=[{"page": 11, "text": "11"}],
        )

        p11 = TextBlock(
            block_id="b_p11_1",
            document_id="doc_test",
            page_number=11,
            bbox=BoundingBox(85.0, 58.7, 547.5, 72.2, 11),
            text="nằm trong danh mục thuốc BVTV được phép sử dụng.",
            block_type=BlockType.PARAGRAPH,
            source_spans=[{"page": 11, "text": "nằm trong danh mục"}],
        )

        reconstructor = DocumentReconstructor()
        merged = reconstructor._merge_cross_page_paragraphs([p10, page_num_artifact, p11])

        # Verify page number is still present in the merged element list for provenance tracking
        assert any(b.block_type == BlockType.PAGE_NUMBER for b in merged if isinstance(b, TextBlock))

        # Verify paragraphs merged across the page number
        merged_para = next(b for b in merged if isinstance(b, TextBlock) and b.block_type == BlockType.PARAGRAPH)
        assert merged_para.text == "sử dụng các loại thuốc trừ tuyến trùng nhưng phải nằm trong danh mục thuốc BVTV được phép sử dụng."
        assert len(merged_para.source_spans) == 2, "Source spans from both pages must be preserved"

    def test_extended_markdown_excludes_page_numbers(self):
        """Extended Markdown completely excludes PAGE_NUMBER and HEADER_FOOTER artifacts."""
        p_fresh = TextBlock(
            block_id="b1",
            document_id="doc_test",
            page_number=11,
            bbox=BoundingBox(85.0, 500.0, 500.0, 550.0, 11),
            text="- Bảo quản quả sử dụng cho ăn tươi: chọn quả đẹp, không bị dập.",
            block_type=BlockType.PARAGRAPH,
        )

        pn_12 = TextBlock(
            block_id="b2",
            document_id="doc_test",
            page_number=12,
            bbox=BoundingBox(309.6, 30.8, 322.6, 43.8, 12),
            text="12",
            block_type=BlockType.PAGE_NUMBER,
        )

        p_industry = TextBlock(
            block_id="b3",
            document_id="doc_test",
            page_number=12,
            bbox=BoundingBox(85.0, 58.7, 500.0, 100.0, 12),
            text="- Bảo quản quả để chế biến công nghiệp: Phân loại quả, chọn quả lành.",
            block_type=BlockType.PARAGRAPH,
        )

        doc = CanonicalDocument(
            document_id="doc_test",
            source_file="guide.pdf",
            title="Quy trình bảo quản dứa",
            page_count=12,
            parser_version="v2",
            blocks=[p_fresh, pn_12, p_industry],
            sections=[],
            tables=[],
        )

        generator = DualOutputGenerator()
        md = generator.generate_extended_markdown(doc)

        # Page number '12' must NOT appear on its own line in Markdown
        lines = [line.strip() for line in md.splitlines()]
        assert "12" not in lines, "Page number artifact '12' must be excluded from Extended Markdown"
        assert "- Bảo quản quả sử dụng cho ăn tươi: chọn quả đẹp, không bị dập." in md
        assert "- Bảo quản quả để chế biến công nghiệp: Phân loại quả, chọn quả lành." in md
