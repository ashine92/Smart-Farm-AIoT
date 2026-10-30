"""
Tests for Figure-Aware PDF Extraction, Image Preservation, Caption Reconstruction,
Canonical Figure Blocks, and Multimodal-Ready RAG (Phase 5).
"""

from pathlib import Path
import tempfile
from typing import Any, Dict, List
import uuid

import pdfplumber

from app.rag.document_intelligence.models import (
    BoundingBox,
    TextBlock,
    LogicalFigure,
    CanonicalDocument,
    BlockType,
)
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.figure_extractor import FigureExtractor


def test_figure_caption_classification():
    """Verifies that figure/diagram caption lines are accurately identified without false positives."""
    segmenter = TextTableSegmenter()

    valid_captions = [
        "Hình 1. Các yếu tố ảnh hưởng trong GAP",
        "Hình 2.3: Sơ đồ chuỗi giá trị nông nghiệp",
        "Hình 12 – Bản đồ phân bố vùng trồng",
        "Figure 1. Architecture of multi-agent farm",
        "Fig. 4: Sensor placement topology",
        "Sơ đồ 1. Quy trình ủ phân hữu cơ vi sinh",
        "Biểu đồ 3. Diễn biến độ ẩm đất theo tuần",
    ]
    for text in valid_captions:
        line = {
            "text": text,
            "font_size": 11.0,
            "is_bold": True,
            "bbox": BoundingBox(x0=100.0, top=450.0, x1=400.0, bottom=462.0, page_number=1),
        }
        b_type, h_level = segmenter._classify_line(line)
        assert b_type == BlockType.FIGURE_CAPTION, f"Expected FIGURE_CAPTION for: '{text}', got {b_type}"
        assert h_level is None

    # TOC entries containing dot leaders must NOT be classified as FIGURE_CAPTION
    toc_lines = [
        "Hình 1. Các yếu tố ảnh hưởng trong GAP ...................... 16",
        "Hình 2. Quy trình canh tác theo VietGAP . . . . . . . . . . . 22",
    ]
    for text in toc_lines:
        line = {
            "text": text,
            "font_size": 10.0,
            "is_bold": False,
            "bbox": BoundingBox(x0=50.0, top=200.0, x1=500.0, bottom=212.0, page_number=1),
        }
        b_type, _ = segmenter._classify_line(line)
        assert b_type != BlockType.FIGURE_CAPTION, f"TOC entry with dot leader should not be FIGURE_CAPTION: '{text}'"


def test_figure_caption_not_merged_into_body_paragraph():
    """
    BUG-02 Regression Test:
    Verifies that 'Hình 1. Các yếu tố ảnh hưởng trong GAP' is NEVER merged
    into the subsequent body paragraph 'Đối với các nước tham gia trong Tổ chức thương mại thế giới (WTO)...'.
    """
    segmenter = TextTableSegmenter()
    doc_id = "test_doc_p16"

    lines = [
        # Line 1: Figure caption
        {
            "text": "Hình 1. Các yếu tố ảnh hưởng trong GAP",
            "bbox": BoundingBox(x0=160.0, top=574.5, x1=355.0, bottom=586.5, page_number=16),
            "font_size": 11.0,
            "is_bold": True,
            "words": [{"text": "Hình", "x0": 160.0, "top": 574.5, "x1": 185.0, "bottom": 586.5}],
        },
        # Line 2: Following body paragraph line 1
        {
            "text": "Đối với các nước tham gia trong Tổ chức thương mại thế giới (WTO), bộ tiêu chuẩn GAP của một nước",
            "bbox": BoundingBox(x0=60.0, top=606.5, x1=520.0, bottom=618.5, page_number=16),
            "font_size": 11.0,
            "is_bold": False,
            "words": [{"text": "Đối", "x0": 60.0, "top": 606.5, "x1": 80.0, "bottom": 618.5}],
        },
        # Line 3: Following body paragraph line 2
        {
            "text": "được xây dựng trên cơ sở hài hòa với các tiêu chuẩn quốc tế và điều kiện thực tế.",
            "bbox": BoundingBox(x0=60.0, top=623.5, x1=480.0, bottom=635.5, page_number=16),
            "font_size": 11.0,
            "is_bold": False,
            "words": [{"text": "được", "x0": 60.0, "top": 623.5, "x1": 85.0, "bottom": 635.5}],
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, 16)
    assert len(blocks) == 2, f"Expected exactly 2 blocks (Caption + Paragraph), got {len(blocks)}: {[b.text for b in blocks]}"

    caption_block = blocks[0]
    para_block = blocks[1]

    assert caption_block.block_type == BlockType.FIGURE_CAPTION
    assert caption_block.text == "Hình 1. Các yếu tố ảnh hưởng trong GAP"

    assert para_block.block_type == BlockType.PARAGRAPH
    assert para_block.text.startswith("Đối với các nước tham gia trong Tổ chức thương mại thế giới")
    assert "Hình 1" not in para_block.text


def test_multi_line_figure_caption():
    """Verifies that long captions wrapping across 2 lines are cleanly grouped without absorbing following paragraphs."""
    segmenter = TextTableSegmenter()
    doc_id = "test_multiline_cap"

    lines = [
        # Line 1: Caption line 1
        {
            "text": "Hình 2. Sơ đồ quy trình tưới tự động",
            "bbox": BoundingBox(x0=120.0, top=400.0, x1=350.0, bottom=412.0, page_number=5),
            "font_size": 11.0,
            "is_bold": True,
            "words": [{"text": "Hình", "x0": 120.0, "top": 400.0, "x1": 145.0, "bottom": 412.0}],
        },
        # Line 2: Caption line 2 (hanging indent)
        {
            "text": "dựa trên dữ liệu cảm biến độ ẩm đất và dự báo thời tiết FAO-56",
            "bbox": BoundingBox(x0=140.0, top=416.0, x1=480.0, bottom=428.0, page_number=5),
            "font_size": 11.0,
            "is_bold": True,
            "words": [{"text": "dựa", "x0": 140.0, "top": 416.0, "x1": 165.0, "bottom": 428.0}],
        },
        # Line 3: Next paragraph
        {
            "text": "Hệ thống tưới sử dụng van điện từ điều khiển bởi vi điều khiển ESP32.",
            "bbox": BoundingBox(x0=60.0, top=445.0, x1=450.0, bottom=457.0, page_number=5),
            "font_size": 11.0,
            "is_bold": False,
            "words": [{"text": "Hệ", "x0": 60.0, "top": 445.0, "x1": 80.0, "bottom": 457.0}],
        },
    ]

    blocks = segmenter._group_lines_into_blocks(lines, doc_id, 5)
    assert len(blocks) == 2, f"Expected 2 blocks (multiline caption + paragraph), got {len(blocks)}"

    cap_block = blocks[0]
    assert cap_block.block_type == BlockType.FIGURE_CAPTION
    assert "Hình 2. Sơ đồ quy trình tưới tự động" in cap_block.text
    assert "dựa trên dữ liệu cảm biến" in cap_block.text

    body_block = blocks[1]
    assert body_block.block_type == BlockType.PARAGRAPH
    assert body_block.text.startswith("Hệ thống tưới sử dụng")


def test_figure_words_excluded_from_body_text():
    """Verifies that words inside figure bounding boxes are strictly filtered out of free_words in segment_page."""
    segmenter = TextTableSegmenter()
    doc_id = "test_exclusion"

    fig_box = BoundingBox(x0=100.0, top=200.0, x1=400.0, bottom=350.0, page_number=3)

    page_dict = {
        "page_number": 3,
        "width": 595.0,
        "height": 842.0,
        "words": [
            # Word 1: inside figure diagram ("GAP", "Mối nguy hóa học")
            {"text": "GAP", "x0": 150.0, "top": 220.0, "x1": 180.0, "bottom": 235.0, "upright": True, "size": 12.0},
            {"text": "Mối", "x0": 200.0, "top": 250.0, "x1": 220.0, "bottom": 265.0, "upright": True, "size": 10.0},
            {"text": "nguy", "x0": 225.0, "top": 250.0, "x1": 245.0, "bottom": 265.0, "upright": True, "size": 10.0},
            # Word 2: caption outside figure bbox
            {"text": "Hình", "x0": 150.0, "top": 360.0, "x1": 175.0, "bottom": 372.0, "upright": True, "size": 11.0},
            {"text": "1.", "x0": 180.0, "top": 360.0, "x1": 195.0, "bottom": 372.0, "upright": True, "size": 11.0},
            {"text": "Sơ", "x0": 200.0, "top": 360.0, "x1": 220.0, "bottom": 372.0, "upright": True, "size": 11.0},
            {"text": "đồ", "x0": 225.0, "top": 360.0, "x1": 245.0, "bottom": 372.0, "upright": True, "size": 11.0},
            # Word 3: body paragraph below
            {"text": "Nội", "x0": 60.0, "top": 400.0, "x1": 80.0, "bottom": 412.0, "upright": True, "size": 11.0},
            {"text": "dung", "x0": 85.0, "top": 400.0, "x1": 110.0, "bottom": 412.0, "upright": True, "size": 11.0},
            {"text": "chính", "x0": 115.0, "top": 400.0, "x1": 145.0, "bottom": 412.0, "upright": True, "size": 11.0},
        ]
    }

    blocks = segmenter.segment_page(
        page_dict=page_dict,
        page_tables=[],
        document_id=doc_id,
        figure_bboxes=[fig_box]
    )

    all_texts = " ".join(b.text for b in blocks)
    # Diagram words must be excluded
    assert "Mối nguy" not in all_texts, f"Figure internal text leaked into body: {all_texts}"
    # Caption and body text must be present
    assert "Hình 1. Sơ đồ" in all_texts
    assert "Nội dung chính" in all_texts


def test_canonical_figure_block_and_markdown():
    """Verifies LogicalFigure dataclass schema, serialization, and markdown formatting."""
    f_bbox = BoundingBox(x0=95.1, top=325.3, x1=416.7, bottom=566.4, page_number=16)
    c_bbox = BoundingBox(x0=160.0, top=574.5, x1=355.0, bottom=586.5, page_number=16)

    fig = LogicalFigure(
        figure_id="fig_test_p16_1",
        document_id="doc_123",
        page_number=16,
        bbox=f_bbox,
        caption="Hình 1. Các yếu tố ảnh hưởng trong GAP",
        caption_block_id="blk_test_cap_16",
        caption_bbox=c_bbox,
        image_path="assets/fig_test_p16_1.png",
        asset_id="asset_fig_test_p16_1",
        format="png",
        extraction_method="embedded_image",
        figure_text=["GAP", "Mối nguy sinh học", "Mối nguy hóa học"],
        figure_type="diagram",
        width_pt=321.6,
        height_pt=241.1,
    )

    d = fig.to_canonical_dict()
    assert d["figure_id"] == "fig_test_p16_1"
    assert d["page_number"] == 16
    assert d["caption"]["text"] == "Hình 1. Các yếu tố ảnh hưởng trong GAP"
    assert d["image"]["relative_path"] == "assets/fig_test_p16_1.png"
    assert d["image"]["format"] == "png"
    assert d["figure_text"] == ["GAP", "Mối nguy sinh học", "Mối nguy hóa học"]

    md = fig.to_markdown()
    assert "![Hình 1. Các yếu tố ảnh hưởng trong GAP](assets/fig_test_p16_1.png)" in md
    assert "*Hình 1. Các yếu tố ảnh hưởng trong GAP*" in md


def test_reading_order_interleaving_figures():
    """Verifies that figures are interleaved in natural reading order between paragraphs."""
    reconstructor = DocumentReconstructor()
    doc_id = "test_order"

    p_before = TextBlock(
        block_id="blk_1",
        document_id=doc_id,
        page_number=16,
        bbox=BoundingBox(x0=60.0, top=250.0, x1=500.0, bottom=300.0, page_number=16),
        text="Đoạn văn trước hình giới thiệu về tiêu chuẩn GAP.",
        reading_order=0,
        block_type=BlockType.PARAGRAPH,
    )

    fig = LogicalFigure(
        figure_id="fig_1",
        document_id=doc_id,
        page_number=16,
        bbox=BoundingBox(x0=95.0, top=325.0, x1=416.0, bottom=566.0, page_number=16),
        caption="Hình 1. Các yếu tố ảnh hưởng trong GAP",
        image_path="assets/fig_1.png",
        asset_id="asset_fig_1",
        caption_bbox=BoundingBox(x0=160.0, top=574.0, x1=355.0, bottom=586.0, page_number=16),
    )

    p_after = TextBlock(
        block_id="blk_2",
        document_id=doc_id,
        page_number=16,
        bbox=BoundingBox(x0=60.0, top=606.0, x1=500.0, bottom=650.0, page_number=16),
        text="Đối với các nước tham gia trong WTO, bộ tiêu chuẩn GAP được áp dụng.",
        reading_order=1,
        block_type=BlockType.PARAGRAPH,
    )

    canonical_doc = reconstructor.reconstruct(
        text_blocks=[p_before, p_after],
        logical_tables=[],
        figures=[fig],
        document_id=doc_id,
        source_file="test.pdf",
        page_count=20,
    )

    elements = canonical_doc.blocks
    assert len(elements) == 3, f"Expected 3 interleaved elements, got {len(elements)}"
    assert elements[0] == p_before
    assert elements[1] == fig
    assert elements[2] == p_after

    # Verify Extended Markdown rendering order
    gen = DualOutputGenerator()
    md_output = gen.generate_extended_markdown(canonical_doc)

    pos_before = md_output.find("Đoạn văn trước hình")
    pos_fig = md_output.find("assets/fig_1.png")
    pos_after = md_output.find("Đối với các nước tham gia")

    assert pos_before != -1 and pos_fig != -1 and pos_after != -1
    assert pos_before < pos_fig < pos_after, "Figure is not placed between preceding and following paragraphs!"


def test_dual_output_figures_json_and_chunks():
    """Verifies that DualOutputGenerator generates figures JSON and RAG figure chunks."""
    gen = DualOutputGenerator()
    doc_id = "test_chunks"

    fig = LogicalFigure(
        figure_id="fig_chunk_1",
        document_id=doc_id,
        page_number=16,
        bbox=BoundingBox(x0=95.0, top=325.0, x1=416.0, bottom=566.0, page_number=16),
        caption="Hình 1. Các yếu tố ảnh hưởng trong GAP",
        image_path="assets/fig_chunk_1.png",
        asset_id="asset_fig_chunk_1",
        figure_text=["Mối nguy vật lý", "Mối nguy sinh học"],
    )

    doc = CanonicalDocument(
        document_id=doc_id,
        source_file="manual.pdf",
        title="Hướng dẫn VietGAP",
        page_count=30,
        blocks=[fig],
        figures=[fig],
    )

    fig_json = gen.generate_figures_json(doc)
    assert fig_json["figure_count"] == 1
    assert fig_json["figures"][0]["figure_id"] == "fig_chunk_1"

    chunks = gen.generate_figure_chunks(fig)
    assert len(chunks) == 1
    c = chunks[0]
    assert c["chunk_type"] == "figure"
    assert "Mối nguy vật lý" in c["text"]
    assert c["metadata"]["figure_id"] == "fig_chunk_1"
    assert c["metadata"]["image_path"] == "assets/fig_chunk_1.png"


def test_real_pdf_figure_1_regression():
    """
    Main Regression Case:
    Validates on the real 'Sổ tay Hướng dẫn kỹ thuật canh tác cây dứa theo VietGAP.pdf'
    at page 16 ('2.1. CÁC THÔNG TIN CHUNG VỀ TIÊU CHUẨN GAP'):
    - Figure 1 is detected.
    - Image asset is rendered and non-empty.
    - Caption 'Hình 1. Các yếu tố ảnh hưởng trong GAP' is detected and bound to figure.
    - Caption is NOT merged into the WTO paragraph.
    - Extended Markdown contains the image link and italic caption before the WTO paragraph.
    """
    pdf_path = Path("/app/storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")
    if not pdf_path.exists():
        # Fallback to local workspace path if running outside docker
        pdf_path = Path("backend/storage/knowledge/review/5e680ee3-2037-4927-8797-9ab39cfc92ef/original.pdf")
    if not pdf_path.exists():
        print("Skipping real PDF test: original.pdf not found at expected path")
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        assets_dir = Path(tmp_dir) / "assets"
        doc_id = "5e680ee3-2037-4927-8797-9ab39cfc92ef"

        fe = FigureExtractor(render_dpi=150)
        with pdfplumber.open(pdf_path) as pdf:
            p16 = pdf.pages[15]
            figs, bboxes = fe.extract_figures_from_page(
                page=p16,
                page_number=16,
                document_id=doc_id,
                assets_dir=assets_dir
            )

        assert len(figs) >= 1, "Failed to detect Figure 1 on page 16 of real PDF!"
        fig1 = figs[0]
        assert fig1.caption == "Hình 1. Các yếu tố ảnh hưởng trong GAP"
        assert fig1.bbox is not None
        assert 90.0 <= fig1.bbox.x0 <= 100.0
        assert 320.0 <= fig1.bbox.top <= 335.0

        # Check rendered image asset file exists and is substantial (> 10KB)
        asset_file = assets_dir / Path(fig1.image_path).name
        assert asset_file.exists(), f"Rendered asset file {asset_file} does not exist!"
        assert asset_file.stat().st_size > 10000, f"Rendered asset is too small: {asset_file.stat().st_size} bytes"

        # Now test segmentation of page 16 with figure exclusion
        segmenter = TextTableSegmenter()
        with pdfplumber.open(pdf_path) as pdf:
            p16 = pdf.pages[15]
            words = p16.extract_words(x_tolerance=3, y_tolerance=3, extra_attrs=["fontname", "size", "upright"])
            page_dict = {
                "page_number": 16,
                "width": float(p16.width),
                "height": float(p16.height),
                "words": words,
            }

        text_blocks = segmenter.segment_page(
            page_dict=page_dict,
            page_tables=[],
            document_id=doc_id,
            figure_bboxes=bboxes
        )

        caption_blocks = [b for b in text_blocks if b.block_type == BlockType.FIGURE_CAPTION]
        assert len(caption_blocks) >= 1, "Failed to classify caption block on page 16!"
        assert caption_blocks[0].text == "Hình 1. Các yếu tố ảnh hưởng trong GAP"

        wto_blocks = [b for b in text_blocks if "Tổ chức thương mại thế giới" in b.text]
        assert len(wto_blocks) >= 1, "WTO paragraph not found!"
        assert not wto_blocks[0].text.startswith("Hình 1"), "BUG-02 REGRESSION: Caption is still merged into WTO paragraph!"

        # Now test end-to-end reconstruction of page 16
        reconstructor = DocumentReconstructor()
        canonical_doc = reconstructor.reconstruct(
            text_blocks=text_blocks,
            logical_tables=[],
            figures=figs,
            document_id=doc_id,
            source_file="original.pdf",
            page_count=86,
        )

        gen = DualOutputGenerator()
        md = gen.generate_extended_markdown(canonical_doc)

        # Verify Markdown structure
        assert "![Hình 1. Các yếu tố ảnh hưởng trong GAP]" in md
        assert "*Hình 1. Các yếu tố ảnh hưởng trong GAP*" in md
        assert "Đối với các nước tham gia trong Tổ chức thương mại thế giới" in md

        pos_fig_img = md.find("![Hình 1. Các yếu tố ảnh hưởng trong GAP]")
        pos_fig_cap = md.find("*Hình 1. Các yếu tố ảnh hưởng trong GAP*")
        pos_wto = md.find("Đối với các nước tham gia trong Tổ chức thương mại thế giới")

        assert pos_fig_img < pos_fig_cap < pos_wto, (
            f"Incorrect reading order: image pos={pos_fig_img}, caption pos={pos_fig_cap}, wto pos={pos_wto}"
        )
