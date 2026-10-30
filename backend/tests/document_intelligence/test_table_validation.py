"""
Regression and Quality Tests for False-Positive Table Detection and Table Reconstruction.
Addresses:
- Case 1: False-positive detection on narrative sections (e.g. 2.3. Chuẩn bị đất)
- Case 2: True table structure reconstruction (e.g. Bảng 2. Lượng phân lân bón lót (kg/ha))
- Chemical notation preservation and measurement unit extraction
- Reading order and content ownership preservation
"""

import os
import pytest
from decimal import Decimal

from app.rag.document_intelligence.models import (
    BlockType,
    BoundingBox,
    CanonicalDocument,
    DataType,
    LogicalTable,
    TableCell,
    TableColumnMeta,
    TableFragment,
    TextBlock,
)
from app.rag.document_intelligence.numeric_parser import NumericParser
from app.rag.document_intelligence.pdf_extractor import (
    PDFPlumberExtractor,
)
from app.rag.document_intelligence.reconstruction import DocumentReconstructor
from app.rag.document_intelligence.dual_output import DualOutputGenerator
from app.rag.document_intelligence.table_qa_engine import TableQAEngine


class TestTableCandidateValidation:
    """Tests geometric, occupancy, and narrative signal validation for table candidates."""

    def test_reject_narrative_false_positive_case1(self):
        """Case 1: narrative paragraphs incorrectly grouped into 4-col table with phantom empty columns."""
        # Simulated matrix extracted from Page 2 before fix
        matrix = [
            ["2.3. Chuẩn bị đất", "", "", ""],
            ["- Đất được chuẩn bị trước khi trồng từ 1,5 - 2 tháng. Cày xới đất sâu khoảng 30cm, thu gom, vệ sinh sạch sẽ cỏ dại...", "", "", ""],
            ["tiến hành san bằng mặt đất, đánh luống trồng kết hợp bón lót phân, vôi và xử lý đất...", "", "", ""],
            ["- Bố trí mương, luống trồng cây dứa:", "", "", ""],
            ["+ Vùng đất thấp, bằng phẳng, mực thủy cấp cao nên phân thành lô...", "", "", ""],
        ]
        t_bbox = BoundingBox(90.0, 93.0, 555.0, 580.0)
        is_valid, reason, signals = PDFPlumberExtractor._validate_table_candidate(matrix, t_bbox, page_number=2)
        assert is_valid is False, f"Narrative candidate with empty phantom columns must be rejected: {reason}"

    def test_reject_section_heading_in_row_0(self):
        """Rejects candidates where row 0 is clearly a numbered section heading."""
        matrix = [
            ["3.1. Kỹ thuật chăm sóc", "Ghi chú"],
            ["Tưới nước đầy đủ trong giai đoạn phân hóa mầm hoa...", ""],
        ]
        t_bbox = BoundingBox(100.0, 100.0, 500.0, 300.0)
        is_valid, reason, _ = PDFPlumberExtractor._validate_table_candidate(matrix, t_bbox, 3)
        assert is_valid is False

    def test_reject_mostly_empty_columns(self):
        """Rejects candidate where >= 50% of columns are completely unpopulated."""
        matrix = [
            ["Tiêu đề", "Col2", "Col3", "Col4"],
            ["Nội dung dòng 1", "", "", ""],
            ["Nội dung dòng 2", "", "", ""],
            ["Nội dung dòng 3", "", "", ""],
        ]
        t_bbox = BoundingBox(100.0, 100.0, 500.0, 300.0)
        is_valid, reason, _ = PDFPlumberExtractor._validate_table_candidate(matrix, t_bbox, 1)
        assert is_valid is False

    def test_accept_true_table_case2(self):
        """Case 2: Bảng 2 phân lân bón lót with 3 columns and numeric data rows."""
        matrix = [
            ["Giống dứa", "Lân nguyên chất (P₂O₅)", "Lân thương phẩm (Supe lân, lân nung chảy)"],
            ["Cayen", "128", "800"],
            ["MD2", "100", "625"],
        ]
        t_bbox = BoundingBox(90.8, 588.9, 551.5, 670.5)
        is_valid, reason, _ = PDFPlumberExtractor._validate_table_candidate(matrix, t_bbox, page_number=2)
        assert is_valid is True, f"Genuine Bảng 2 matrix must be accepted: {reason}"

    def test_accept_table_with_valid_empty_cells(self):
        """Genuine tables with some empty cells (e.g. optional fields) should pass."""
        matrix = [
            ["Thời kỳ bón", "Đạm (N)", "Lân (P₂O₅)", "Kali (K₂O)"],
            ["Bón lót", "-", "128", "-"],
            ["Bón thúc 1", "40", "", "30"],
            ["Bón thúc 2", "60", "", "50"],
        ]
        t_bbox = BoundingBox(100.0, 100.0, 500.0, 400.0)
        is_valid, reason, _ = PDFPlumberExtractor._validate_table_candidate(matrix, t_bbox, 4)
        assert is_valid is True


class TestChemicalFormulaAndUnitExtraction:
    """Tests chemical formula normalization and measurement unit disambiguation."""

    def test_clean_header_chemical_notations(self):
        extractor = PDFPlumberExtractor()
        assert extractor._clean_header_text("(P O ) 2 5") == "(P₂O₅)"
        assert extractor._clean_header_text("(P2O5)") == "(P₂O₅)"
        assert extractor._clean_header_text("K O 2") == "K₂O"
        assert extractor._clean_header_text("K SO 2 4") == "K₂SO₄"
        assert extractor._clean_header_text("CaC 2") == "CaC₂"

    def test_clean_header_multiline_whitespace(self):
        extractor = PDFPlumberExtractor()
        raw = "Lân nguyên chất\n(P O )\n2 5"
        cleaned = extractor._clean_header_text(raw)
        assert cleaned == "Lân nguyên chất (P₂O₅)"

    def test_extract_unit_from_header_or_caption(self):
        # Valid measurement units
        assert NumericParser.extract_unit_from_header("Bảng 2. Lượng phân lân bón lót (kg/ha)") == "kg/ha"
        assert NumericParser.extract_unit_from_header("Lượng nước tưới (mm/ngày)") == "mm/ngày"
        assert NumericParser.extract_unit_from_header("Năng suất (tấn/ha)") == "tấn/ha"
        assert NumericParser.extract_unit_from_header("Độ ẩm (%)") == "%"

        # Chemical formulas and non-unit descriptions MUST return None
        assert NumericParser.extract_unit_from_header("Lân nguyên chất (P₂O₅)") is None
        assert NumericParser.extract_unit_from_header("Lân thương phẩm (Supe lân, lân nung chảy)") is None
        assert NumericParser.extract_unit_from_header("Bảng 1 (tiếp theo)") is None


class TestDualOutputAndTableQA:
    """Tests Structured Table JSON fidelity, Markdown formatting, and deterministic Table QA."""

    def _build_case2_logical_table(self) -> LogicalTable:
        bbox_header = BoundingBox(90.8, 588.9, 551.5, 615.0)
        bbox_r1 = BoundingBox(90.8, 615.0, 551.5, 642.0)
        bbox_r2 = BoundingBox(90.8, 642.0, 551.5, 670.5)

        col_metas = [
            TableColumnMeta("pineapple_variety", "Giống dứa", DataType.STRING),
            TableColumnMeta("phosphorus_p2o5", "Lân nguyên chất (P₂O₅)", DataType.NUMBER, "kg/ha"),
            TableColumnMeta("commercial_phosphorus", "Lân thương phẩm (Supe lân, lân nung chảy)", DataType.NUMBER, "kg/ha"),
        ]

        row1 = [
            TableCell("c_0_0", 0, 0, "Cayen", "Cayen", None, DataType.STRING, None, 2, bbox_r1),
            TableCell("c_0_1", 0, 1, "128", 128.0, Decimal("128"), DataType.NUMBER, "kg/ha", 2, bbox_r1),
            TableCell("c_0_2", 0, 2, "800", 800.0, Decimal("800"), DataType.NUMBER, "kg/ha", 2, bbox_r1),
        ]
        row2 = [
            TableCell("c_1_0", 1, 0, "MD2", "MD2", None, DataType.STRING, None, 2, bbox_r2),
            TableCell("c_1_1", 1, 1, "100", 100.0, Decimal("100"), DataType.NUMBER, "kg/ha", 2, bbox_r2),
            TableCell("c_1_2", 1, 2, "625", 625.0, Decimal("625"), DataType.NUMBER, "kg/ha", 2, bbox_r2),
        ]

        return LogicalTable(
            table_id="tbl_test_002",
            document_id="doc_pineapple_guide",
            title="Bảng 2. Lượng phân lân bón lót (kg/ha)",
            source_pages=[2],
            is_multipage=False,
            column_headers=["Giống dứa", "Lân nguyên chất (P₂O₅)", "Lân thương phẩm (Supe lân, lân nung chảy)"],
            columns=col_metas,
            rows=[row1, row2],
            units={"__table__": "kg/ha"},
            caption="Bảng 2. Lượng phân lân bón lót (kg/ha)",
        )

    def test_case2_markdown_rendering(self):
        table = self._build_case2_logical_table()
        generator = DualOutputGenerator()
        doc = CanonicalDocument(
            document_id="doc_pineapple_guide",
            source_file="guide.pdf",
            title="Quy trình kỹ thuật trồng dứa",
            page_count=12,
            parser_version="v2",
            blocks=[table],
            sections=[],
            tables=[table],
        )

        md = generator.generate_extended_markdown(doc)
        # Verify caption renders as heading without phantom "[BẢNG] ... (Trang ...)"
        assert "### Bảng 2. Lượng phân lân bón lót (kg/ha)" in md
        # Verify 3 columns
        assert "| Giống dứa | Lân nguyên chất (P₂O₅) | Lân thương phẩm (Supe lân, lân nung chảy) |" in md
        # Verify alignment
        assert ":---" in md
        assert "---:" in md
        # Verify data rows
        assert "| Cayen | 128 | 800 |" in md
        assert "| MD2 | 100 | 625 |" in md
        # No phantom columns
        assert "Cột 2" not in md
        assert "Cột 3" not in md
        assert "Cột 4" not in md

    def test_case2_structured_json_fidelity(self):
        table = self._build_case2_logical_table()
        json_dict = table.to_canonical_dict()

        assert json_dict["table_id"] == "tbl_test_002"
        assert json_dict["caption"] == "Bảng 2. Lượng phân lân bón lót (kg/ha)"
        assert json_dict["unit"] == "kg/ha"
        assert json_dict["column_count"] == 3
        assert len(json_dict["columns"]) == 3
        assert json_dict["columns"][1]["unit"] == "kg/ha"
        assert json_dict["columns"][2]["unit"] == "kg/ha"

        rows = json_dict["rows"]
        assert len(rows) == 2
        # Row 1 (Cayen)
        assert rows[0]["cells"][0]["raw_text"] == "Cayen"
        assert rows[0]["cells"][1]["numeric_value"] == 128.0
        assert rows[0]["cells"][2]["numeric_value"] == 800.0
        # Row 2 (MD2)
        assert rows[1]["cells"][0]["raw_text"] == "MD2"
        assert rows[1]["cells"][1]["numeric_value"] == 100.0
        assert rows[1]["cells"][2]["numeric_value"] == 625.0

    def test_case2_table_qa_queries(self):
        table = self._build_case2_logical_table()
        # Query Cayen Lân nguyên chất
        res = TableQAEngine.execute_query(
            table=table,
            operation="lookup",
            row_query="Cayen",
            target_column="Lân nguyên chất (P₂O₅)",
            match_col_index=0,
        )
        assert res["status"] == "success"
        assert res["result"] == 128.0
        assert res["unit"] == "kg/ha"

        # Query MD2 Lân thương phẩm
        res2 = TableQAEngine.execute_query(
            table=table,
            operation="lookup",
            row_query="MD2",
            target_column="Lân thương phẩm (Supe lân, lân nung chảy)",
            match_col_index=0,
        )
        assert res2["status"] == "success"
        assert res2["result"] == 625.0

        # Query SUM of commercial phosphorus
        sum_res = TableQAEngine.execute_query(
            table=table,
            operation="sum",
            target_column="Lân thương phẩm (Supe lân, lân nung chảy)",
        )
        assert sum_res["status"] == "success"
        assert sum_res["result"] == 1425.0
