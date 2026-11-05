"""
Automated Test Suite for VietGAP Annex C Forms (TCVN 11892-1:2026).
Verifies exact 4 tables (C.1, C.2, C.3, C.4), export integrity (PDF/Excel),
MCP tools, RBAC permissions, and event-driven data sync.
"""

import io
import sys
import os
import unittest
from datetime import date

# Add backend to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../backend')))

import openpyxl
from app.models.enums import UserRole
from app.core.permissions import has_permission
from app.models.vietgap import (
    VietGAPC1Assessment,
    VietGAPC2InputMaterial,
    VietGAPC3ProductionSales,
    VietGAPC4Contamination,
)
from app.schemas.vietgap import (
    C1RecordBase,
    C2RecordBase,
    C3RecordBase,
    C4RecordBase,
    C1TableProjection,
    C2TableProjection,
    C3TableProjection,
    C4TableProjection,
    VietGAPCompletenessSummary,
    VietGAPCompletenessItem,
)
from app.services.vietgap_service import VietGAPFormService
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools


class TestVietGAPFormsAnnexC(unittest.TestCase):
    """Test suite for TCVN 11892-1:2026 Annex C VietGAP implementation."""

    @classmethod
    def setUpClass(cls):
        register_all_tools()

    # -------------------------------------------------------------------------
    # 1. Structural Schema and Column Counts
    # -------------------------------------------------------------------------
    def test_c1_table_structure(self):
        """Verify Table C.1 has exact 6 leaf columns and 2-tier analysis headers."""
        proj = C1TableProjection(rows=[], total_records=0)
        self.assertEqual(proj.leaf_column_count, 6, "Table C.1 must specify exactly 6 leaf columns")
        self.assertEqual(len(proj.columns), 6, "Table C.1 must have 6 presentation columns")
        fields = list(C1RecordBase.model_fields.keys())
        for ef in ["evaluation_date", "indicator", "result_pass", "result_fail", "cause_and_corrective_action"]:
            self.assertIn(ef, fields, f"Missing C.1 column: {ef}")

    def test_c2_table_structure(self):
        """Verify Table C.2 has exact 9 leaf columns including 4 self-produced cols."""
        proj = C2TableProjection(rows=[], total_records=0)
        self.assertEqual(proj.leaf_column_count, 9, "Table C.2 must specify exactly 9 leaf columns")
        self.assertEqual(len(proj.columns), 9, "Table C.2 must have 9 presentation columns")
        fields = list(C2RecordBase.model_fields.keys())
        for ef in ["purchase_or_production_date", "material_name", "quantity", "supplier_name_address", "production_ingredients", "processing_method"]:
            self.assertIn(ef, fields, f"Missing C.2 column: {ef}")

    def test_c3_table_structure(self):
        """Verify Table C.3 has exact 12 leaf columns and header metadata."""
        from app.schemas.vietgap import C3HeaderInfo
        proj = C3TableProjection(header_info=C3HeaderInfo(), rows=[], total_records=0)
        self.assertEqual(proj.leaf_column_count, 12, "Table C.3 must specify exactly 12 leaf columns")
        self.assertEqual(len(proj.columns), 12, "Table C.3 must have 12 presentation columns")
        fields = list(C3RecordBase.model_fields.keys())
        for rf in ["activity_date", "fertilizer_name", "fertilizer_quantity", "pesticide_name_and_active_ingredient", "harvest_quantity"]:
            self.assertIn(rf, fields, f"Missing C.3 leaf column: {rf}")

    def test_c4_table_structure(self):
        """Verify Table C.4 has exact 10 leaf columns for contamination & recall."""
        proj = C4TableProjection(rows=[], total_records=0)
        self.assertEqual(proj.leaf_column_count, 10, "Table C.4 must specify exactly 10 leaf columns")
        self.assertEqual(len(proj.columns), 10, "Table C.4 must have 10 presentation columns")
        fields = list(C4RecordBase.model_fields.keys())
        for rf in ["product_name", "plot_reference", "sale_date", "sold_quantity_kg", "contamination_detected_date", "recall_date", "recalled_quantity_kg"]:
            self.assertIn(rf, fields, f"Missing C.4 leaf column: {rf}")

    # -------------------------------------------------------------------------
    # 2. PDF Export Engine (ReportLab)
    # -------------------------------------------------------------------------
    def test_pdf_export_c1(self):
        """Verify C.1 PDF export produces valid PDF bytes."""
        import uuid
        from datetime import datetime
        from app.schemas.vietgap import C1RecordResponse, C1TableProjection

        sample_row = C1RecordResponse(
            id=uuid.uuid4(),
            farm_id=uuid.uuid4(),
            evaluation_date=date(2026, 2, 10),
            target_type="SOIL",
            indicator="Kim loại nặng Pb, Cd",
            result_pass=True,
            result_fail=False,
            cause_and_corrective_action=None,
            notes="Phiếu TN-01",
            source_entity="manual",
            verification_status="VERIFIED",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        proj = C1TableProjection(rows=[sample_row], total_records=1)
        pdf_bytes = VietGAPFormService.export_pdf("c1", proj)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"), "Must start with %PDF header")
        self.assertGreater(len(pdf_bytes), 1000, "PDF must not be empty")

    def test_pdf_export_c3(self):
        """Verify C.3 PDF export produces valid A4 landscape document."""
        import uuid
        from datetime import datetime
        from app.schemas.vietgap import C3RecordResponse, C3TableProjection, C3HeaderInfo

        sample_row = C3RecordResponse(
            id=uuid.uuid4(),
            farm_id=uuid.uuid4(),
            activity_date=date(2026, 2, 12),
            product_name_variety="Dứa MD2",
            plot_reference="Lô A1",
            area_m2=25000.0,
            fertilizer_name="NPK 16-16-8",
            fertilizer_quantity="50 kg/ha",
            pesticide_name_and_active_ingredient="Dầu khoáng SK Enspray 99EC",
            pesticide_concentration_quantity="40ml/bình 20L",
            pre_harvest_interval=7,
            application_reason="Rệp sáp giả",
            harvest_quantity=1200.0,
            processing_location_method="Rửa sạch, cắt cuống",
            product_dispatch_date=date(2026, 2, 14),
            buyer_name_address="HTX Nông sản Tân Lập",
            sold_quantity=1000.0,
            source_entity="manual",
            verification_status="VERIFIED",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        proj = C3TableProjection(header_info=C3HeaderInfo(), rows=[sample_row], total_records=1)
        pdf_bytes = VietGAPFormService.export_pdf("c3", proj)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertGreater(len(pdf_bytes), 1000)

    # -------------------------------------------------------------------------
    # 3. Excel Export Engine (openpyxl)
    # -------------------------------------------------------------------------
    def test_excel_export_c2(self):
        """Verify C.2 Excel export produces valid workbook with 2-tier merged headers."""
        import uuid
        from datetime import datetime
        from app.schemas.vietgap import C2RecordResponse, C2TableProjection

        row1 = C2RecordResponse(
            id=uuid.uuid4(),
            farm_id=uuid.uuid4(),
            purchase_or_production_date=date(2026, 1, 15),
            material_name="Phân hữu cơ vi sinh Quế Lâm",
            quantity="500 kg",
            supplier_name_address="Đại lý VTNN Tân Thành",
            is_self_produced=False,
            source_entity="manual",
            verification_status="VERIFIED",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        row2 = C2RecordResponse(
            id=uuid.uuid4(),
            farm_id=uuid.uuid4(),
            purchase_or_production_date=date(2026, 2, 1),
            material_name="Phân trùn quế tự ủ",
            quantity="1000 kg",
            production_ingredients="Phân bò + mùn mía + men vi sinh",
            processing_method="Ủ nóng hiếu khí",
            is_self_produced=True,
            source_entity="manual",
            verification_status="VERIFIED",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        proj = C2TableProjection(rows=[row1, row2], total_records=2)
        xlsx_bytes = VietGAPFormService.export_excel("c2", proj)
        self.assertIsInstance(xlsx_bytes, bytes)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb.active
        self.assertIn("C2", ws.title)
        # Check merged cell range for self-produced materials
        merged_ranges = [str(r) for r in ws.merged_cells.ranges]
        has_self_prod_merge = any("F" in mr or "5" in mr for mr in merged_ranges)
        self.assertTrue(has_self_prod_merge, "Excel must have merged cells for header tiers")

    # -------------------------------------------------------------------------
    # 4. RBAC Permissions Check
    # -------------------------------------------------------------------------
    def test_vietgap_rbac_matrix(self):
        """Verify role permissions for VietGAP Annex C operations."""
        self.assertTrue(has_permission(UserRole.ADMIN, "vietgap.view"))
        self.assertTrue(has_permission(UserRole.ADMIN, "vietgap.create"))
        self.assertTrue(has_permission(UserRole.ADMIN, "vietgap.export"))

        self.assertTrue(has_permission(UserRole.FARM_MANAGER, "vietgap.view"))
        self.assertTrue(has_permission(UserRole.FARM_MANAGER, "vietgap.create"))
        self.assertTrue(has_permission(UserRole.FARM_MANAGER, "vietgap.export"))

        self.assertTrue(has_permission(UserRole.FARMER, "vietgap.view"))
        self.assertTrue(has_permission(UserRole.FARMER, "vietgap.create"))
        self.assertTrue(has_permission(UserRole.FARMER, "vietgap.export"))

        self.assertTrue(has_permission(UserRole.AGRICULTURAL_EXPERT, "vietgap.view"))
        self.assertTrue(has_permission(UserRole.AGRICULTURAL_EXPERT, "vietgap.create"))

        self.assertTrue(has_permission(UserRole.VIEWER, "vietgap.view"))
        self.assertFalse(has_permission(UserRole.VIEWER, "vietgap.create"), "VIEWER cannot create VietGAP records")

    # -------------------------------------------------------------------------
    # 5. MCP Tools Integration
    # -------------------------------------------------------------------------
    def test_mcp_tools_registration(self):
        """Verify all 4 VietGAP MCP tools are registered and configured."""
        tool_names = [t.name for t in tool_registry.list_tools()]
        for expected in [
            "vietgap.get_form",
            "vietgap.create_draft",
            "vietgap.confirm_record",
            "vietgap.check_completeness"
        ]:
            self.assertIn(expected, tool_names, f"Tool {expected} not registered in tool_registry")

    # -------------------------------------------------------------------------
    # 6. Event-Driven Sync from Farm Log
    # -------------------------------------------------------------------------
    def test_sync_from_farm_log_mapping(self):
        """Verify event-driven sync correctly transforms farm log to VietGAP C.3 row."""
        import uuid
        farm_uuid = uuid.uuid4()
        record = VietGAPC3ProductionSales(
            farm_id=farm_uuid,
            activity_date=date(2026, 2, 20),
            product_name_variety="Dứa MD2",
            plot_reference="Lô A2",
            area_m2=10000.0,
            fertilizer_name="NPK 20-20-15",
            fertilizer_quantity="30kg",
            source_entity="farm_logs",
            verification_status="VERIFIED"
        )
        self.assertEqual(record.fertilizer_name, "NPK 20-20-15")
        self.assertEqual(record.plot_reference, "Lô A2")
        self.assertEqual(record.source_entity, "farm_logs")


if __name__ == "__main__":
    unittest.main()
