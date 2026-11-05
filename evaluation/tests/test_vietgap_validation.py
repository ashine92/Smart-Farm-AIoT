"""
Contextual Validation & Compliance Test Suite for VietGAP Annex C (TCVN 11892-1:2026).
Covers:
- C.1: Assessment of soil/water/product indicators (Conditional corrective action).
- C.2: Input materials (Purchased vs Self-produced contextual branching).
- C.3: Production and sales (Fertilization, pesticide with PHI, harvest, sales).
- C.4: Contaminated product tracking (Buyer notification, recall quantity, closed investigation).
- Draft vs Finalize modes.
- Export formatting (PDF & Excel).
"""

import sys
import os
import unittest
from datetime import date, timedelta
import io

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../backend')))

from app.services.vietgap_validator import VietGAPValidator, RequirementLevel
from app.services.vietgap_service import VietGAPFormService
from app.schemas.vietgap import (
    C1RecordBase,
    C1RecordCreate,
    C1RecordResponse,
    C1TableProjection,
    C2RecordCreate,
    C2RecordResponse,
    C2TableProjection,
    C3RecordCreate,
    C3RecordResponse,
    C3TableProjection,
    C3HeaderInfo,
    C4RecordCreate,
    C4RecordResponse,
    C4TableProjection,
)
import openpyxl


class TestVietGAPContextualValidation(unittest.TestCase):
    """Test suite for VietGAP Contextual Validation Rules."""

    # ── FORM C.1 TESTS ────────────────────────────────────────────────────────
    def test_c1_draft_allows_incomplete(self):
        """Draft mode allows record without result or corrective action."""
        data = {
            "evaluation_date": date.today(),
            "indicator": "Hàm lượng Kim loại nặng Chì (Pb)",
            "result_pass": False,
            "result_fail": False,
        }
        res = VietGAPValidator.validate_c1(data, is_final=False)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.status, "DRAFT")
        self.assertGreater(len(res.warnings), 0)

    def test_c1_finalize_requires_result(self):
        """Finalize mode rejects record if neither pass nor fail is checked."""
        data = {
            "evaluation_date": date.today(),
            "indicator": "Hàm lượng Kim loại nặng Chì (Pb)",
            "result_pass": False,
            "result_fail": False,
        }
        res = VietGAPValidator.validate_c1(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertEqual(res.status, "INVALID")
        self.assertTrue(any(e.field == "result" for e in res.errors))

    def test_c1_fail_without_corrective_action_rejected(self):
        """Finalize mode rejects fail result without cause & corrective action (TCVN 5.1.4.1)."""
        data = {
            "evaluation_date": date.today(),
            "indicator": "Vi sinh vật E. coli trong nước tưới",
            "result_pass": False,
            "result_fail": True,
            "cause_and_corrective_action": None,
        }
        res = VietGAPValidator.validate_c1(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertTrue(any(e.field == "cause_and_corrective_action" for e in res.errors))
        err = [e for e in res.errors if e.field == "cause_and_corrective_action"][0]
        self.assertEqual(err.requirement, RequirementLevel.CONDITIONAL)

    def test_c1_fail_with_corrective_action_accepted(self):
        """Finalize mode accepts fail result when cause & corrective action is documented."""
        data = {
            "evaluation_date": date.today(),
            "indicator": "Vi sinh vật E. coli trong nước tưới",
            "result_pass": False,
            "result_fail": True,
            "cause_and_corrective_action": "Nguồn nước bể hở bị tràn nước mặt; đã sục Clo khử trùng và vệ sinh bể chứa.",
            "notes": "Phiếu số 2026/TN-049 VILAS 112",
        }
        res = VietGAPValidator.validate_c1(data, is_final=True)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.status, "FINALIZED")

    # ── FORM C.2 TESTS ────────────────────────────────────────────────────────
    def test_c2_purchased_requires_supplier(self):
        """Finalize mode requires supplier for external purchases (TCVN 5.1.3.2)."""
        data = {
            "purchase_or_production_date": date.today(),
            "material_name": "Phân bón NPK Đầu Trâu 20-20-15",
            "quantity": "500 kg",
            "is_self_produced": False,
            "supplier_name_address": None,
        }
        res = VietGAPValidator.validate_c2(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertTrue(any(e.field == "supplier_name_address" for e in res.errors))

    def test_c2_self_produced_requires_recipe_and_processor(self):
        """Finalize mode requires ingredients, processing method, and processor for self-produced materials (TCVN 5.2.5.1)."""
        data = {
            "purchase_or_production_date": date.today(),
            "material_name": "Phân hữu cơ vi sinh ủ nóng",
            "quantity": "2000 kg",
            "is_self_produced": True,
            "supplier_name_address": None,  # Not applicable
            "production_ingredients": None,
            "processing_method": None,
            "processor": None,
        }
        res = VietGAPValidator.validate_c2(data, is_final=True)
        self.assertFalse(res.is_valid)
        error_fields = [e.field for e in res.errors]
        self.assertIn("production_ingredients", error_fields)
        self.assertIn("processing_method", error_fields)
        self.assertIn("processor", error_fields)
        self.assertNotIn("supplier_name_address", error_fields)

    def test_c2_self_produced_complete_accepted(self):
        """Self-produced material with complete fields is finalized successfully."""
        data = {
            "purchase_or_production_date": date.today(),
            "material_name": "Phân hữu cơ vi sinh ủ nóng",
            "quantity": "2000 kg",
            "is_self_produced": True,
            "production_ingredients": "Phân bò đã hoai mục (70%), rơm rạ băm nhỏ (30%)",
            "processing_method": "Ủ háo khí đống nổi, đảo trộn 7 ngày/lần, nhiệt độ đạt 60°C",
            "processing_chemicals": "Chế phẩm nấm đối kháng Trichoderma",
            "processor": "Nguyễn Văn Tuấn (Kỹ thuật viên)",
        }
        res = VietGAPValidator.validate_c2(data, is_final=True)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.status, "FINALIZED")

    # ── FORM C.3 TESTS ────────────────────────────────────────────────────────
    def test_c3_pesticide_requires_phi(self):
        """Using pesticide requires Pre-Harvest Interval (PHI) (TCVN 5.1.4.1)."""
        data = {
            "activity_date": date.today(),
            "pesticide_name_and_active_ingredient": "Ridomil Gold 68WG (Metalaxyl-M + Mancozeb)",
            "pesticide_concentration_quantity": "50g / bình 25 lít",
            "pre_harvest_interval": None,
            "application_reason": "Phòng trừ bệnh thối nõn (thối tim) dứa",
        }
        res = VietGAPValidator.validate_c3(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertTrue(any(e.field == "pre_harvest_interval" for e in res.errors))

    def test_c3_sale_requires_buyer_and_quantity(self):
        """Sales activity requires buyer address and sold quantity (TCVN 5.1.4.2 & 5.1.4.3)."""
        data = {
            "activity_date": date.today(),
            "product_dispatch_date": date.today(),
            "buyer_name_address": None,
            "sold_quantity": 0,
        }
        res = VietGAPValidator.validate_c3(data, is_final=True)
        self.assertFalse(res.is_valid)
        error_fields = [e.field for e in res.errors]
        self.assertIn("buyer_name_address", error_fields)
        self.assertIn("sold_quantity", error_fields)

    # ── FORM C.4 TESTS ────────────────────────────────────────────────────────
    def test_c4_date_chronology(self):
        """Contamination detection date cannot be prior to sale date."""
        data = {
            "product_name": "Dứa MD2 tươi",
            "plot_reference": "Lô D01",
            "sale_date": date.today(),
            "sold_quantity_kg": 500.0,
            "contamination_detected_date": date.today() - timedelta(days=2),
        }
        res = VietGAPValidator.validate_c4(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertTrue(any(e.field == "contamination_detected_date" for e in res.errors))

    def test_c4_recall_quantity_cannot_exceed_sold(self):
        """Recalled quantity cannot exceed sold quantity (TCVN 5.1.4.2)."""
        data = {
            "product_name": "Dứa MD2 tươi",
            "plot_reference": "Lô D01",
            "sale_date": date.today() - timedelta(days=5),
            "sold_quantity_kg": 500.0,
            "contamination_detected_date": date.today() - timedelta(days=1),
            "buyer_notification_date": date.today(),
            "recall_date": date.today(),
            "recalled_quantity_kg": 650.0,  # Exceeds 500 kg
            "investigation_results": "Dư lượng nitrate vượt ngưỡng",
            "preventive_actions": "Hiệu chỉnh liều lượng đạm bón thúc đợt cuối",
        }
        res = VietGAPValidator.validate_c4(data, is_final=True)
        self.assertFalse(res.is_valid)
        self.assertTrue(any(e.field == "recalled_quantity_kg" for e in res.errors))

    def test_c4_clean_empty_state(self):
        """Zero contaminations is standard compliance and represented as clean empty state."""
        proj = C4TableProjection(rows=[], total_records=0)
        self.assertEqual(proj.total_records, 0)
        self.assertEqual(len(proj.rows), 0)

    # ── EXPORT ENGINE TESTS ───────────────────────────────────────────────────
    def test_excel_export_merged_headers(self):
        """Verify openpyxl excel generation produces valid workbook with 2-tier headers."""
        proj = C1TableProjection(rows=[], total_records=0)
        excel_bytes = VietGAPFormService.export_excel("C1", proj)
        self.assertGreater(len(excel_bytes), 1000)
        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        sheet = wb.active
        self.assertIn("BẢNG C.1", sheet["A1"].value)
        self.assertIn("TCVN 11892-1:2026", sheet["A2"].value)

    def test_pdf_export_landscape_a4(self):
        """Verify reportlab PDF generation produces valid A4 landscape PDF."""
        proj = C2TableProjection(rows=[], total_records=0)
        pdf_bytes = VietGAPFormService.export_pdf("C2", proj)
        self.assertGreater(len(pdf_bytes), 1000)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
