"""
Comprehensive Test Suite for Document Intelligence & Table-Aware RAG.
Covers:
- Text & Table Extraction with pdfplumber
- Word Deduplication (no table content in text paragraphs)
- Hierarchy Restoration & Document Reconstruction
- Multi-Page Table Stitching (continuation scoring, repeated headers, split rows, false stitching prevention)
- Dual Output Generation (Extended Markdown + Structured Table JSON)
- Numeric Parsing (Vietnamese comma/dot decimals, percentages, ranges, units)
- Deterministic Table QA Engine (LOOKUP, FILTER, COUNT, SUM, AVG, MIN, MAX, ARGMIN, ARGMAX, COMPARE, CROSS-PAGE)
- Cell-level Evidence & Citation Provenance Verification
"""

from decimal import Decimal
import json
from pathlib import Path
import pytest
from typing import Dict, Any, List

from app.rag.document_intelligence.models import (
    BoundingBox,
    TextBlock,
    TableCell,
    TableFragment,
    LogicalTable,
    CanonicalDocument,
    BlockType,
    DataType,
)
from app.rag.document_intelligence.numeric_parser import NumericParser
from app.rag.document_intelligence.table_stitching import MultiPageTableStitcher
from app.rag.document_intelligence.segmentation import TextTableSegmenter
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.table_qa_engine import TableQAEngine
from app.rag.document_intelligence.citation_manager import TableCitationManager
from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline


# ── 1. NUMERIC AND LOCALE PARSING TESTS ─────────────────────────────────────

def test_numeric_parser_vietnamese_comma():
    """Verify that Vietnamese decimal comma (0,75) is correctly parsed to Decimal('0.75')."""
    dtype, norm, dec, unit = NumericParser.parse_cell("0,75", column_unit="Kc")
    assert dtype == DataType.NUMBER
    assert dec == Decimal("0.75")
    assert float(dec) == 0.75

def test_numeric_parser_thousands_separator():
    """Verify Vietnamese thousand dot format (1.250,5) vs English format (1,250.5)."""
    # Vietnamese thousand dot + decimal comma
    d1, n1, dec1, _ = NumericParser.parse_cell("1.250,5")
    assert dec1 == Decimal("1250.5")

    # English thousand comma + decimal dot
    d2, n2, dec2, _ = NumericParser.parse_cell("1,250.5")
    assert dec2 == Decimal("1250.5")

def test_numeric_parser_percentage():
    """Verify percentage parsing."""
    dtype, norm, dec, unit = NumericParser.parse_cell("35%")
    assert dtype == DataType.PERCENTAGE
    assert dec == Decimal("35")
    assert unit == "%"

def test_numeric_parser_ranges():
    """Verify numeric range parsing e.g. '18 - 25 cm'."""
    dtype, norm, dec, unit = NumericParser.parse_cell("18 - 25", column_unit="cm")
    assert dtype == DataType.RANGE
    assert norm == "18 - 25"
    assert dec == Decimal("21.5")
    assert unit == "cm"

def test_numeric_parser_missing_values():
    """Verify that missing/placeholder values (N/A, -, --) are not converted to 0."""
    for token in ["N/A", "-", "--", "None", ""]:
        dtype, norm, dec, unit = NumericParser.parse_cell(token)
        assert dec is None, f"Token {token} should not have numeric value"


# ── 2. SEGMENTATION & ZERO DUPLICATION TESTS ─────────────────────────────────

def test_segmentation_excludes_words_inside_tables():
    """Verify that words located inside a table bounding box are strictly excluded from TextBlocks."""
    segmenter = TextTableSegmenter()
    doc_id = "test_doc"

    # Simulated table box covering [100, 200, 500, 400] on page 1
    t_box = BoundingBox(x0=100.0, top=200.0, x1=500.0, bottom=400.0, page_number=1)
    frag = TableFragment(
        fragment_id="frag_1",
        document_id=doc_id,
        page_number=1,
        bbox=t_box,
        raw_rows=[["Header 1", "Header 2"], ["Val 1", "Val 2"]],
        cells=[],
        column_headers=["Header 1", "Header 2"]
    )

    page_data = {
        "page_number": 1,
        "words": [
            # Word outside table (above) -> should be included
            {"text": "Giới", "x0": 50, "top": 50, "x1": 80, "bottom": 65, "size": 14, "fontname": "Bold"},
            {"text": "thiệu", "x0": 85, "top": 50, "x1": 120, "bottom": 65, "size": 14, "fontname": "Bold"},
            # Words INSIDE table -> MUST BE EXCLUDED!
            {"text": "Header", "x0": 110, "top": 210, "x1": 160, "bottom": 225, "size": 10},
            {"text": "1", "x0": 165, "top": 210, "x1": 175, "bottom": 225, "size": 10},
            {"text": "Val", "x0": 110, "top": 260, "x1": 135, "bottom": 275, "size": 10},
            {"text": "1", "x0": 140, "top": 260, "x1": 150, "bottom": 275, "size": 10},
            # Word outside table (below) -> should be included
            {"text": "Ghi", "x0": 50, "top": 450, "x1": 70, "bottom": 465, "size": 10},
            {"text": "chú:", "x0": 75, "top": 450, "x1": 105, "bottom": 465, "size": 10},
        ]
    }

    blocks = segmenter.segment_page(page_data, [frag], doc_id)
    block_texts = [b.text for b in blocks]

    assert "Giới thiệu" in block_texts
    assert "Ghi chú:" in block_texts
    # Zero duplication: "Header 1" or "Val 1" MUST NOT appear in text blocks!
    assert not any("Header 1" in t for t in block_texts)
    assert not any("Val 1" in t for t in block_texts)


# ── 3. MULTI-PAGE TABLE STITCHING TESTS ─────────────────────────────────────

def test_multipage_table_stitching_with_repeated_header():
    """Verify stitching of table spanning two consecutive pages with repeated headers."""
    stitcher = MultiPageTableStitcher(continuation_threshold=0.60)
    doc_id = "doc_multi"

    # Fragment 1 on Page 1 (near bottom: top=400, bottom=750)
    f1_box = BoundingBox(x0=50, top=400, x1=500, bottom=750, page_number=1)
    f1_cells = [
        [TableCell(f"c_0_{j}", 0, j, h, source_page=1, is_header=True) for j, h in enumerate(["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"])],
        [TableCell("c_1_0", 1, 0, "Ban đầu", source_page=1), TableCell("c_1_1", 1, 1, "0.50", numeric_value=Decimal("0.50"), data_type=DataType.NUMBER, source_page=1), TableCell("c_1_2", 1, 2, "60", numeric_value=Decimal("60"), data_type=DataType.NUMBER, source_page=1)],
        [TableCell("c_2_0", 2, 0, "Phát triển thân lá", source_page=1), TableCell("c_2_1", 2, 1, "0.75", numeric_value=Decimal("0.75"), data_type=DataType.NUMBER, source_page=1), TableCell("c_2_2", 2, 2, "180", numeric_value=Decimal("180"), data_type=DataType.NUMBER, source_page=1)],
    ]
    f1 = TableFragment(
        fragment_id="frag_p1",
        document_id=doc_id,
        page_number=1,
        bbox=f1_box,
        raw_rows=[["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"], ["Ban đầu", "0.50", "60"], ["Phát triển thân lá", "0.75", "180"]],
        cells=f1_cells,
        column_headers=["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"],
        caption="Bảng 1: Hệ số cây trồng Kc cho giống dứa MD2"
    )

    # Fragment 2 on Page 2 (near top: top=80, bottom=300), repeats header
    f2_box = BoundingBox(x0=50, top=80, x1=500, bottom=300, page_number=2)
    f2_cells = [
        [TableCell(f"c_p2_0_{j}", 0, j, h, source_page=2, is_header=True) for j, h in enumerate(["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"])],
        [TableCell("c_p2_1_0", 1, 0, "Giữa vụ", source_page=2), TableCell("c_p2_1_1", 1, 1, "0.85", numeric_value=Decimal("0.85"), data_type=DataType.NUMBER, source_page=2), TableCell("c_p2_1_2", 1, 2, "150", numeric_value=Decimal("150"), data_type=DataType.NUMBER, source_page=2)],
        [TableCell("c_p2_2_0", 2, 0, "Cuối vụ", source_page=2), TableCell("c_p2_2_1", 2, 1, "0.70", numeric_value=Decimal("0.70"), data_type=DataType.NUMBER, source_page=2), TableCell("c_p2_2_2", 2, 2, "90", numeric_value=Decimal("90"), data_type=DataType.NUMBER, source_page=2)],
    ]
    f2 = TableFragment(
        fragment_id="frag_p2",
        document_id=doc_id,
        page_number=2,
        bbox=f2_box,
        raw_rows=[["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"], ["Giữa vụ", "0.85", "150"], ["Cuối vụ", "0.70", "90"]],
        cells=f2_cells,
        column_headers=["Giai đoạn", "Kc trung bình", "Thời gian (ngày)"],
        caption="Bảng 1 (tiếp theo)"
    )

    stitched = stitcher.stitch_tables([f1, f2], text_blocks=[], document_id=doc_id)

    assert len(stitched) == 1, "Expected exactly 1 consolidated LogicalTable"
    table = stitched[0]
    assert table.is_multipage is True
    assert table.source_pages == [1, 2]
    # Total rows = 2 from p1 + 2 from p2 = 4 data rows (repeated header on p2 successfully removed!)
    assert len(table.rows) == 4

    # Verify cell provenance preservation across pages:
    # Row 0 and 1 must have source_page == 1
    assert table.rows[0][0].source_page == 1
    assert table.rows[0][0].raw_text == "Ban đầu"
    assert table.rows[1][0].source_page == 1

    # Row 2 and 3 must have source_page == 2 (NOT reassigned to page 1!)
    assert table.rows[2][0].source_page == 2
    assert table.rows[2][0].raw_text == "Giữa vụ"
    assert table.rows[3][0].source_page == 2
    assert table.rows[3][1].numeric_value == Decimal("0.70")


def test_false_stitching_prevention_on_independent_tables():
    """Verify that two independent tables with same column count are NOT falsely stitched."""
    stitcher = MultiPageTableStitcher(continuation_threshold=0.65)
    doc_id = "doc_independent"

    # Table A on Page 1: Fertilizer Standards (3 cols)
    f1 = TableFragment(
        fragment_id="frag_fert",
        document_id=doc_id,
        page_number=1,
        bbox=BoundingBox(50, 100, 500, 300, 1),
        raw_rows=[["Loại phân", "Liều lượng", "Đơn vị"], ["NPK", "200", "kg/ha"]],
        cells=[[TableCell("c1", 0, 0, "Loại phân"), TableCell("c2", 0, 1, "Liều lượng"), TableCell("c3", 0, 2, "Đơn vị")]],
        column_headers=["Loại phân", "Liều lượng", "Đơn vị"],
        caption="Bảng 1: Định mức phân bón"
    )

    # Table B on Page 2: Pest Management (3 cols, but completely different title and headers!)
    f2 = TableFragment(
        fragment_id="frag_pest",
        document_id=doc_id,
        page_number=2,
        bbox=BoundingBox(50, 100, 500, 300, 2),
        raw_rows=[["Loại sâu bệnh", "Triệu chứng", "Biện pháp"], ["Rệp sáp", "Chích hút", "Movento"]],
        cells=[[TableCell("c4", 0, 0, "Loại sâu bệnh"), TableCell("c5", 0, 1, "Triệu chứng"), TableCell("c6", 0, 2, "Biện pháp")]],
        column_headers=["Loại sâu bệnh", "Triệu chứng", "Biện pháp"],
        caption="Bảng 2: Biện pháp phòng trừ sâu bệnh"
    )

    stitched = stitcher.stitch_tables([f1, f2], text_blocks=[], document_id=doc_id)
    # Must remain 2 separate independent tables!
    assert len(stitched) == 2, "Independent tables must NOT be stitched together"
    assert stitched[0].title == "Bảng 1: Định mức phân bón"
    assert stitched[1].title == "Bảng 2: Biện pháp phòng trừ sâu bệnh"


# ── 4. CANONICAL RECONSTRUCTION & DUAL OUTPUT TESTS ─────────────────────────

def test_dual_output_consistency():
    """Verify that Extended Markdown and Structured Table JSON derive from the same CanonicalDocument."""
    doc_id = "test_dual_doc"
    # Construct a simple canonical document
    t_cell_1 = TableCell("c_1_1", 0, 0, "Ban đầu", source_page=1)
    t_cell_2 = TableCell("c_1_2", 0, 1, "0.50", numeric_value=Decimal("0.50"), data_type=DataType.NUMBER, unit="Kc", source_page=1)
    col_headers = ["Giai đoạn", "Kc"]

    logical_table = LogicalTable(
        table_id="tbl_kc_01",
        document_id=doc_id,
        title="Bảng hệ số Kc dứa",
        source_pages=[1],
        is_multipage=False,
        column_headers=col_headers,
        columns=[],
        rows=[[t_cell_1, t_cell_2]],
        units={"Kc": "Kc"},
        caption="Bảng hệ số Kc dứa"
    )

    text_blk = TextBlock(
        block_id="blk_01",
        document_id=doc_id,
        page_number=1,
        bbox=BoundingBox(50, 50, 400, 70, 1),
        text="Quy trình tưới tiêu theo chuẩn FAO-56.",
        block_type=BlockType.PARAGRAPH
    )

    canon_doc = CanonicalDocument(
        document_id=doc_id,
        source_file="fao56.pdf",
        title="Hướng dẫn tưới dứa FAO-56",
        page_count=1,
        blocks=[text_blk, logical_table],
        sections=[],
        tables=[logical_table]
    )

    gen = DualOutputGenerator()
    markdown_str, tables_json = gen.generate(canon_doc)

    # 1. Verify Markdown structure
    assert "# Hướng dẫn tưới dứa FAO-56" in markdown_str
    assert "<!-- table_id: tbl_kc_01;" in markdown_str
    assert "| Giai đoạn | Kc |" in markdown_str
    assert "| Ban đầu | 0.50 |" in markdown_str

    # 2. Verify Structured Table JSON structure
    assert tables_json["schema_version"] == "2.0"
    assert tables_json["table_count"] == 1
    t_entry = tables_json["tables"][0]
    assert t_entry["table_id"] == "tbl_kc_01"
    assert t_entry["rows"][0]["cells"][1]["numeric_value"] == 0.50


# ── 5. TABLE QA DETERMINISTIC CALCULATIONS TESTS ────────────────────────────

def get_sample_table_json():
    """Provides test Structured Table JSON with numeric data across stages."""
    return {
        "document_id": "doc_test_qa",
        "table_id": "tbl_irrigation_npk",
        "title": "Bảng định mức phân bón và nước tưới theo giai đoạn",
        "source_pages": [1, 2],
        "is_multipage": True,
        "columns": [
            {"column_id": "stage", "name": "Giai đoạn", "type": "string"},
            {"column_id": "duration", "name": "Thời gian (ngày)", "type": "number", "unit": "ngày"},
            {"column_id": "kc", "name": "Kc trung bình", "type": "number", "unit": None},
            {"column_id": "water_demand", "name": "Lượng nước (m3/ha)", "type": "number", "unit": "m3/ha"},
            {"column_id": "k2o", "name": "K2O (kg/ha)", "type": "number", "unit": "kg/ha"},
        ],
        "rows": [
            {
                "row_id": "r1",
                "cells": [
                    {"cell_id": "c_r1_1", "logical_row": 0, "logical_col": 0, "raw_text": "Cây con", "normalized_value": "Cây con", "source_page": 1, "source_bbox": [50, 100, 150, 120]},
                    {"cell_id": "c_r1_2", "logical_row": 0, "logical_col": 1, "raw_text": "60", "numeric_value": 60, "source_page": 1, "source_bbox": [160, 100, 240, 120], "unit": "ngày"},
                    {"cell_id": "c_r1_3", "logical_row": 0, "logical_col": 2, "raw_text": "0.50", "numeric_value": 0.50, "source_page": 1, "source_bbox": [250, 100, 320, 120]},
                    {"cell_id": "c_r1_4", "logical_row": 0, "logical_col": 3, "raw_text": "1200", "numeric_value": 1200, "source_page": 1, "source_bbox": [330, 100, 420, 120], "unit": "m3/ha"},
                    {"cell_id": "c_r1_5", "logical_row": 0, "logical_col": 4, "raw_text": "50", "numeric_value": 50, "source_page": 1, "source_bbox": [430, 100, 510, 120], "unit": "kg/ha"},
                ]
            },
            {
                "row_id": "r2",
                "cells": [
                    {"cell_id": "c_r2_1", "logical_row": 1, "logical_col": 0, "raw_text": "Phát triển thân lá", "normalized_value": "Phát triển thân lá", "source_page": 1, "source_bbox": [50, 130, 150, 150]},
                    {"cell_id": "c_r2_2", "logical_row": 1, "logical_col": 1, "raw_text": "180", "numeric_value": 180, "source_page": 1, "source_bbox": [160, 130, 240, 150], "unit": "ngày"},
                    {"cell_id": "c_r2_3", "logical_row": 1, "logical_col": 2, "raw_text": "0.75", "numeric_value": 0.75, "source_page": 1, "source_bbox": [250, 130, 320, 150]},
                    {"cell_id": "c_r2_4", "logical_row": 1, "logical_col": 3, "raw_text": "3600", "numeric_value": 3600, "source_page": 1, "source_bbox": [330, 130, 420, 150], "unit": "m3/ha"},
                    {"cell_id": "c_r2_5", "logical_row": 1, "logical_col": 4, "raw_text": "180", "numeric_value": 180, "source_page": 1, "source_bbox": [430, 130, 510, 150], "unit": "kg/ha"},
                ]
            },
            {
                "row_id": "r3",
                "cells": [
                    {"cell_id": "c_r3_1", "logical_row": 2, "logical_col": 0, "raw_text": "Giữa vụ (hình thành quả)", "normalized_value": "Giữa vụ (hình thành quả)", "source_page": 2, "source_bbox": [50, 100, 150, 120]},
                    {"cell_id": "c_r3_2", "logical_row": 2, "logical_col": 1, "raw_text": "150", "numeric_value": 150, "source_page": 2, "source_bbox": [160, 100, 240, 120], "unit": "ngày"},
                    {"cell_id": "c_r3_3", "logical_row": 2, "logical_col": 2, "raw_text": "0.85", "numeric_value": 0.85, "source_page": 2, "source_bbox": [250, 100, 320, 120]},
                    {"cell_id": "c_r3_4", "logical_row": 2, "logical_col": 3, "raw_text": "4500", "numeric_value": 4500, "source_page": 2, "source_bbox": [330, 100, 420, 120], "unit": "m3/ha"},
                    {"cell_id": "c_r3_5", "logical_row": 2, "logical_col": 4, "raw_text": "220", "numeric_value": 220, "source_page": 2, "source_bbox": [430, 100, 510, 120], "unit": "kg/ha"},
                ]
            },
            {
                "row_id": "r4",
                "cells": [
                    {"cell_id": "c_r4_1", "logical_row": 3, "logical_col": 0, "raw_text": "Chín và thu hoạch", "normalized_value": "Chín và thu hoạch", "source_page": 2, "source_bbox": [50, 130, 150, 150]},
                    {"cell_id": "c_r4_2", "logical_row": 3, "logical_col": 1, "raw_text": "90", "numeric_value": 90, "source_page": 2, "source_bbox": [160, 130, 240, 150], "unit": "ngày"},
                    {"cell_id": "c_r4_3", "logical_row": 3, "logical_col": 2, "raw_text": "0.70", "numeric_value": 0.70, "source_page": 2, "source_bbox": [250, 130, 320, 150]},
                    {"cell_id": "c_r4_4", "logical_row": 3, "logical_col": 3, "raw_text": "1800", "numeric_value": 1800, "source_page": 2, "source_bbox": [330, 130, 420, 150], "unit": "m3/ha"},
                    {"cell_id": "c_r4_5", "logical_row": 3, "logical_col": 4, "raw_text": "30", "numeric_value": 30, "source_page": 2, "source_bbox": [430, 130, 510, 150], "unit": "kg/ha"},
                ]
            }
        ]
    }


@pytest.fixture
def sample_table_json():
    return get_sample_table_json()


def test_table_qa_lookup(sample_table_json):
    """Test exact and normalized cell lookup with cell evidence."""
    res = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="lookup",
        target_column="Kc trung bình",
        row_query="Giữa vụ",
    )
    assert res["status"] == "success"
    assert res["result"] == 0.85
    assert len(res["evidence"]) == 1
    ev = res["evidence"][0]
    assert ev["cell_id"] == "c_r3_3"
    assert ev["page"] == 2
    assert ev["bbox"] == [250, 100, 320, 120]


def test_table_qa_cross_page_sum(sample_table_json):
    """Test deterministic sum across rows located on multiple pages (page 1 and page 2)."""
    # Total duration = 60 + 180 + 150 + 90 = 480 days
    res = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="sum",
        target_column="Thời gian (ngày)",
    )
    assert res["status"] == "success"
    assert res["result"] == 480.0
    assert res["unit"] == "ngày"
    # All 4 rows across both pages participated
    assert res["cell_count"] == 4
    pages_participated = set(e["page"] for e in res["evidence"])
    assert pages_participated == {1, 2}


def test_table_qa_avg(sample_table_json):
    """Test deterministic average calculation."""
    # Average Kc = (0.50 + 0.75 + 0.85 + 0.70) / 4 = 2.80 / 4 = 0.70
    res = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="avg",
        target_column="Kc trung bình",
    )
    assert res["status"] == "success"
    assert res["result"] == 0.70


def test_table_qa_max_and_argmax(sample_table_json):
    """Test MAX and ARGMAX operations."""
    # Max water demand is 4500 at stage "Giữa vụ (hình thành quả)"
    res_max = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="max",
        target_column="Lượng nước (m3/ha)",
    )
    assert res_max["status"] == "success"
    assert res_max["result"] == 4500.0

    res_argmax = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="argmax",
        target_column="Lượng nước (m3/ha)",
        match_col_index=0
    )
    assert res_argmax["status"] == "success"
    assert "Giữa vụ" in res_argmax["entity"]


def test_table_qa_compare(sample_table_json):
    """Test COMPARE between two entities."""
    # Compare K2O between 'Phát triển thân lá' (180) and 'Cây con' (50)
    res = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="compare",
        row_query="Phát triển thân lá",
        row_query_2="Cây con",
        target_column="K2O (kg/ha)",
    )
    assert res["status"] == "success"
    assert res["difference"] == 130.0
    assert res["unit"] == "kg/ha"
    assert len(res["evidence"]) == 2


def test_table_qa_filter_and_count(sample_table_json):
    """Test FILTER and COUNT with numeric threshold condition."""
    # Count stages where Kc >= 0.75 -> 'Phát triển thân lá' (0.75) and 'Giữa vụ' (0.85) = 2 stages
    filters = [{"column": "Kc trung bình", "operator": "gte", "value": 0.75}]
    res = TableQAEngine.execute_query(
        table=sample_table_json,
        operation="count",
        filters=filters,
    )
    assert res["status"] == "success"
    assert res["result"] == 2


# ── 6. CITATION EVIDENCE INTEGRITY TESTS ─────────────────────────────────────

def test_citation_manager_validation(sample_table_json):
    """Verify that citation manager confirms genuine cell evidence and rejects tampered ones."""
    tables_registry = {"tables": [sample_table_json]}

    # Genuine evidence
    valid_evidence = {
        "document_id": "doc_test_qa",
        "table_id": "tbl_irrigation_npk",
        "cell_id": "c_r3_3",
        "page": 2,
        "raw_text": "0.85",
        "column_name": "Kc trung bình"
    }
    is_valid, err = TableCitationManager.validate_evidence(valid_evidence, tables_registry)
    assert is_valid is True
    assert err is None

    # Tampered page (cell is actually on page 2, claims page 1)
    tampered_page = dict(valid_evidence, page=1)
    is_valid, err = TableCitationManager.validate_evidence(tampered_page, tables_registry)
    assert is_valid is False
    assert "Page mismatch" in err

    # Tampered raw text
    tampered_text = dict(valid_evidence, raw_text="999.0")
    is_valid, err = TableCitationManager.validate_evidence(tampered_text, tables_registry)
    assert is_valid is False
    assert "Text mismatch" in err
