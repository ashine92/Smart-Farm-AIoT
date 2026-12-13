"""
VietGAP Form Service (TCVN 11892-1:2026 Annex C).
Implements data projection, database persistence, event synchronization,
audit provenance tracking, and professional PDF/Excel generation.
"""

from datetime import date, datetime, timezone
import io
import os
from typing import Any, Dict, List, Optional, Tuple
import uuid

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models.batch import FarmBatch
from app.models.farm import Farm
from app.models.farm_log import FarmLog
from app.models.vietgap import (
    VietGAPC1Assessment,
    VietGAPC2InputMaterial,
    VietGAPC3ProductionSales,
    VietGAPC4Contamination,
)
from fastapi import HTTPException
from app.services.vietgap_validator import VietGAPValidator
from app.services.governance import audit

async def audit_record(db,record,user_id,action,provenance=None):
    await db.flush()
    from app.mcp.core.context import current_tool_context
    ctx=current_tool_context.get()
    if action=='CREATE' and ctx and ctx.sandbox_fixture_id:record.source_entity='simulator'
    import json
    payload={'record':record.to_dict(),'provenance':provenance,'provenance_status':'user_confirmed_payload; not an independent diagnosis/certification'}
    audit(db,'vietgap',record.id,action,user_id,json.loads(json.dumps(payload,default=str)),farm_id=record.farm_id)
from app.schemas.vietgap import (
    C1RecordCreate,
    C1RecordResponse,
    C1TableProjection,
    C2RecordCreate,
    C2RecordResponse,
    C2TableProjection,
    C3HeaderInfo,
    C3RecordCreate,
    C3RecordResponse,
    C3TableProjection,
    C4RecordCreate,
    C4RecordResponse,
    C4TableProjection,
    VietGAPCompletenessItem,
    VietGAPCompletenessSummary,
)

# ── Font Registration for Vietnamese PDF ──────────────────────────────────────
_FONT_REGISTERED = False
_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _register_vietnamese_fonts():
    global _FONT_REGISTERED, _FONT_REGULAR, _FONT_BOLD
    if _FONT_REGISTERED:
        return

    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/local/lib/python3.11/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf",
    ]
    bold_candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/tahomabd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/local/lib/python3.11/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans-Bold.ttf",
    ]

    reg_path = next((p for p in candidates if os.path.exists(p)), None)
    bold_path = next((p for p in bold_candidates if os.path.exists(p)), None)

    if reg_path:
        try:
            pdfmetrics.registerFont(TTFont("VietGAPFont", reg_path))
            _FONT_REGULAR = "VietGAPFont"
            if bold_path:
                pdfmetrics.registerFont(TTFont("VietGAPFont-Bold", bold_path))
                _FONT_BOLD = "VietGAPFont-Bold"
            else:
                _FONT_BOLD = "VietGAPFont"
            _FONT_REGISTERED = True
        except Exception:
            pass


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas for page numbering."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_footer(num_pages)
            super().showPage()
        super().save()

    def draw_footer(self, page_count):
        self.saveState()
        self.setFont(_FONT_REGULAR, 8)
        self.setFillColor(colors.HexColor("#64748B"))
        # Left footer: Standard identifier
        self.drawString(36, 20, "TCVN 11892-1:2026 — Quy trình thực hành nông nghiệp tốt (VietGAP) — Phần 1: Trồng trọt")
        # Right footer: Page X of Y
        page_str = f"Trang {self._pageNumber} / {page_count}"
        self.drawRightString(806, 20, page_str)
        self.restoreState()


# ── SERVICE IMPLEMENTATION ───────────────────────────────────────────────────

class VietGAPFormService:
    """Core projection and persistence engine for VietGAP Annex C Forms."""

    @staticmethod
    async def get_c1(
        db: AsyncSession,
        farm_id: uuid.UUID,
        target_type: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> C1TableProjection:
        """Query C.1 assessment records and project into standard table."""
        stmt = select(VietGAPC1Assessment).where(VietGAPC1Assessment.farm_id == farm_id)
        if target_type:
            stmt = stmt.where(VietGAPC1Assessment.target_type == target_type)
        if start_date:
            stmt = stmt.where(VietGAPC1Assessment.evaluation_date >= start_date)
        if end_date:
            stmt = stmt.where(VietGAPC1Assessment.evaluation_date <= end_date)
        stmt = stmt.order_by(VietGAPC1Assessment.evaluation_date.desc(), VietGAPC1Assessment.created_at.desc())

        result = await db.execute(stmt)
        records = result.scalars().all()

        rows = [C1RecordResponse.model_validate(r) for r in records]
        return C1TableProjection(rows=rows, total_records=len(rows))

    @staticmethod
    async def create_c1(
        db: AsyncSession,
        farm_id: uuid.UUID,
        data: C1RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> C1RecordResponse:
        """Create a C.1 assessment record with contextual validation."""
        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c1(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.1 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record = VietGAPC1Assessment(
            farm_id=farm_id,
            evaluation_date=data.evaluation_date,
            target_type=data.target_type or "SOIL",
            indicator=data.indicator,
            result_pass=data.result_pass,
            result_fail=data.result_fail,
            cause_and_corrective_action=data.cause_and_corrective_action,
            notes=data.notes,
            evidence_ref=data.evidence_ref,
            verification_status=status_val,
            created_by_user_id=user_id,
        )
        db.add(record)
        await audit_record(db,record,user_id,'CREATE')
        await db.commit()
        await db.refresh(record)
        return C1RecordResponse.model_validate(record)

    @staticmethod
    async def update_c1(
        db: AsyncSession,
        farm_id: uuid.UUID,
        record_id: uuid.UUID,
        data: C1RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> Optional[C1RecordResponse]:
        """Update a C.1 assessment record with contextual validation."""
        stmt = select(VietGAPC1Assessment).where(
            VietGAPC1Assessment.id == record_id,
            VietGAPC1Assessment.farm_id == farm_id
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c1(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.1 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record.evaluation_date = data.evaluation_date
        record.target_type = data.target_type or "SOIL"
        record.indicator = data.indicator
        record.result_pass = data.result_pass
        record.result_fail = data.result_fail
        record.cause_and_corrective_action = data.cause_and_corrective_action
        record.notes = data.notes
        if data.evidence_ref is not None:
            record.evidence_ref = data.evidence_ref
        record.verification_status = status_val
        record.version += 1
        await audit_record(db,record,user_id,'UPDATE')

        await db.commit()
        await db.refresh(record)
        return C1RecordResponse.model_validate(record)

    @staticmethod
    async def delete_c1(db: AsyncSession, farm_id: uuid.UUID, record_id: uuid.UUID) -> bool:
        """Delete a C.1 assessment record."""
        stmt = select(VietGAPC1Assessment).where(VietGAPC1Assessment.id == record_id, VietGAPC1Assessment.farm_id == farm_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return False
        await db.delete(record)
        await db.commit()
        return True

    @staticmethod
    async def get_c2(
        db: AsyncSession,
        farm_id: uuid.UUID,
        is_self_produced: Optional[bool] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> C2TableProjection:
        """Query C.2 input material records and project into standard table."""
        stmt = select(VietGAPC2InputMaterial).where(VietGAPC2InputMaterial.farm_id == farm_id)
        if is_self_produced is not None:
            stmt = stmt.where(VietGAPC2InputMaterial.is_self_produced == is_self_produced)
        if start_date:
            stmt = stmt.where(VietGAPC2InputMaterial.purchase_or_production_date >= start_date)
        if end_date:
            stmt = stmt.where(VietGAPC2InputMaterial.purchase_or_production_date <= end_date)
        stmt = stmt.order_by(VietGAPC2InputMaterial.purchase_or_production_date.desc(), VietGAPC2InputMaterial.created_at.desc())

        result = await db.execute(stmt)
        records = result.scalars().all()

        rows = [C2RecordResponse.model_validate(r) for r in records]
        return C2TableProjection(rows=rows, total_records=len(rows))

    @staticmethod
    async def create_c2(
        db: AsyncSession,
        farm_id: uuid.UUID,
        data: C2RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> C2RecordResponse:
        """Create a C.2 material record with contextual validation."""
        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c2(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.2 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record = VietGAPC2InputMaterial(
            farm_id=farm_id,
            purchase_or_production_date=data.purchase_or_production_date,
            material_name=data.material_name,
            quantity=data.quantity,
            supplier_name_address=data.supplier_name_address,
            expiry_date=data.expiry_date,
            production_ingredients=data.production_ingredients,
            processing_method=data.processing_method,
            processing_chemicals=data.processing_chemicals,
            processor=data.processor,
            is_self_produced=data.is_self_produced,
            evidence_ref=data.evidence_ref,
            verification_status=status_val,
            created_by_user_id=user_id,
        )
        db.add(record)
        await audit_record(db,record,user_id,'CREATE')
        await db.commit()
        await db.refresh(record)
        return C2RecordResponse.model_validate(record)

    @staticmethod
    async def update_c2(
        db: AsyncSession,
        farm_id: uuid.UUID,
        record_id: uuid.UUID,
        data: C2RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> Optional[C2RecordResponse]:
        """Update a C.2 material record with contextual validation."""
        stmt = select(VietGAPC2InputMaterial).where(
            VietGAPC2InputMaterial.id == record_id,
            VietGAPC2InputMaterial.farm_id == farm_id
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c2(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.2 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record.purchase_or_production_date = data.purchase_or_production_date
        record.material_name = data.material_name
        record.quantity = data.quantity
        record.supplier_name_address = data.supplier_name_address
        record.expiry_date = data.expiry_date
        record.production_ingredients = data.production_ingredients
        record.processing_method = data.processing_method
        record.processing_chemicals = data.processing_chemicals
        record.processor = data.processor
        record.is_self_produced = data.is_self_produced
        if data.evidence_ref is not None:
            record.evidence_ref = data.evidence_ref
        record.verification_status = status_val
        record.version += 1
        await audit_record(db,record,user_id,'UPDATE')

        await db.commit()
        await db.refresh(record)
        return C2RecordResponse.model_validate(record)

    @staticmethod
    async def delete_c2(db: AsyncSession, farm_id: uuid.UUID, record_id: uuid.UUID) -> bool:
        """Delete a C.2 material record."""
        stmt = select(VietGAPC2InputMaterial).where(VietGAPC2InputMaterial.id == record_id, VietGAPC2InputMaterial.farm_id == farm_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return False
        await db.delete(record)
        await db.commit()
        return True

    @staticmethod
    async def get_c3(
        db: AsyncSession,
        farm_id: uuid.UUID,
        batch_id: Optional[uuid.UUID] = None,
        plot_reference: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> C3TableProjection:
        """Query C.3 production & sales records and project with header metadata."""
        stmt = select(VietGAPC3ProductionSales).where(VietGAPC3ProductionSales.farm_id == farm_id)
        if batch_id:
            stmt = stmt.where(VietGAPC3ProductionSales.batch_id == batch_id)
        if plot_reference:
            stmt = stmt.where(VietGAPC3ProductionSales.plot_reference == plot_reference)
        if start_date:
            stmt = stmt.where(VietGAPC3ProductionSales.activity_date >= start_date)
        if end_date:
            stmt = stmt.where(VietGAPC3ProductionSales.activity_date <= end_date)
        stmt = stmt.order_by(VietGAPC3ProductionSales.activity_date.asc(), VietGAPC3ProductionSales.created_at.asc())

        result = await db.execute(stmt)
        records = result.scalars().all()

        # Derive header info
        product_name = None
        plot_ref = plot_reference
        area_m2 = None
        planting_dt = None

        if records:
            first = records[0]
            product_name = first.product_name_variety
            plot_ref = first.plot_reference
            area_m2 = first.area_m2
            planting_dt = first.planting_date
        elif batch_id:
            b_stmt = select(FarmBatch).where(FarmBatch.id == batch_id,FarmBatch.farm_id==farm_id)
            b_res = await db.execute(b_stmt)
            batch = b_res.scalar_one_or_none()
            if batch:
                plot_ref = batch.batch_code or batch.name
                if batch.seed_date:
                    planting_dt = batch.seed_date.date()

        header = C3HeaderInfo(
            product_name_variety=product_name,
            plot_reference=plot_ref,
            area_m2=area_m2,
            area_ha=round(area_m2 / 10000.0, 2) if area_m2 is not None else None,
            planting_date=planting_dt,
        )

        rows = [C3RecordResponse.model_validate(r) for r in records]
        return C3TableProjection(header_info=header, rows=rows, total_records=len(rows))

    @staticmethod
    async def create_c3(
        db: AsyncSession,
        farm_id: uuid.UUID,
        data: C3RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> C3RecordResponse:
        """Create a C.3 activity record with contextual validation."""
        if data.batch_id:
            batch=await db.get(FarmBatch,data.batch_id)
            if not batch or batch.farm_id!=farm_id:raise HTTPException(403,'BATCH_FARM_MISMATCH')
        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c3(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.3 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record = VietGAPC3ProductionSales(
            farm_id=farm_id,
            batch_id=data.batch_id,
            product_name_variety=data.product_name_variety,
            plot_reference=data.plot_reference,
            area_m2=data.area_m2,
            planting_date=data.planting_date,
            activity_date=data.activity_date,
            fertilizer_name=data.fertilizer_name,
            fertilizer_quantity=data.fertilizer_quantity,
            pesticide_name_and_active_ingredient=data.pesticide_name_and_active_ingredient,
            pesticide_concentration_quantity=data.pesticide_concentration_quantity,
            pre_harvest_interval=data.pre_harvest_interval,
            application_reason=data.application_reason,
            harvest_quantity=data.harvest_quantity,
            processing_location_method=data.processing_location_method,
            product_dispatch_date=data.product_dispatch_date,
            buyer_name_address=data.buyer_name_address,
            sold_quantity=data.sold_quantity,
            verification_status=status_val,
            created_by_user_id=user_id,
        )
        db.add(record)
        await audit_record(db,record,user_id,'CREATE',provenance=data.provenance)
        await db.commit()
        await db.refresh(record)
        return C3RecordResponse.model_validate(record)

    @staticmethod
    async def update_c3(
        db: AsyncSession,
        farm_id: uuid.UUID,
        record_id: uuid.UUID,
        data: C3RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> Optional[C3RecordResponse]:
        """Update a C.3 activity record with contextual validation."""
        stmt = select(VietGAPC3ProductionSales).where(
            VietGAPC3ProductionSales.id == record_id,
            VietGAPC3ProductionSales.farm_id == farm_id
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c3(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.3 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        if data.batch_id is not None:
            batch=await db.get(FarmBatch,data.batch_id)
            if not batch or batch.farm_id!=farm_id:raise HTTPException(403,'BATCH_FARM_MISMATCH')
            record.batch_id = data.batch_id
        record.product_name_variety = data.product_name_variety
        record.plot_reference = data.plot_reference
        record.area_m2 = data.area_m2
        record.planting_date = data.planting_date
        record.activity_date = data.activity_date
        record.fertilizer_name = data.fertilizer_name
        record.fertilizer_quantity = data.fertilizer_quantity
        record.pesticide_name_and_active_ingredient = data.pesticide_name_and_active_ingredient
        record.pesticide_concentration_quantity = data.pesticide_concentration_quantity
        record.pre_harvest_interval = data.pre_harvest_interval
        record.application_reason = data.application_reason
        record.harvest_quantity = data.harvest_quantity
        record.processing_location_method = data.processing_location_method
        record.product_dispatch_date = data.product_dispatch_date
        record.buyer_name_address = data.buyer_name_address
        record.sold_quantity = data.sold_quantity
        record.verification_status = status_val
        record.version += 1
        await audit_record(db,record,user_id,'UPDATE',provenance=data.provenance)

        await db.commit()
        await db.refresh(record)
        return C3RecordResponse.model_validate(record)

    @staticmethod
    async def delete_c3(db: AsyncSession, farm_id: uuid.UUID, record_id: uuid.UUID) -> bool:
        """Delete a C.3 production & sales record."""
        stmt = select(VietGAPC3ProductionSales).where(VietGAPC3ProductionSales.id == record_id, VietGAPC3ProductionSales.farm_id == farm_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return False
        await db.delete(record)
        await db.commit()
        return True

    @staticmethod
    async def get_c4(
        db: AsyncSession,
        farm_id: uuid.UUID,
        plot_reference: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> C4TableProjection:
        """Query C.4 contamination records and project into standard table."""
        stmt = select(VietGAPC4Contamination).where(VietGAPC4Contamination.farm_id == farm_id)
        if plot_reference:
            stmt = stmt.where(VietGAPC4Contamination.plot_reference == plot_reference)
        if start_date:
            stmt = stmt.where(VietGAPC4Contamination.contamination_detected_date >= start_date)
        if end_date:
            stmt = stmt.where(VietGAPC4Contamination.contamination_detected_date <= end_date)
        stmt = stmt.order_by(VietGAPC4Contamination.contamination_detected_date.desc(), VietGAPC4Contamination.created_at.desc())

        result = await db.execute(stmt)
        records = result.scalars().all()

        rows = [C4RecordResponse.model_validate(r) for r in records]
        return C4TableProjection(rows=rows, total_records=len(rows))

    @staticmethod
    async def create_c4(
        db: AsyncSession,
        farm_id: uuid.UUID,
        data: C4RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> C4RecordResponse:
        """Create a C.4 contamination record with contextual validation."""
        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c4(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.4 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        record = VietGAPC4Contamination(
            farm_id=farm_id,
            batch_id=data.batch_id,
            product_name=data.product_name,
            plot_reference=data.plot_reference,
            sale_date=data.sale_date,
            sold_quantity_kg=data.sold_quantity_kg,
            contamination_detected_date=data.contamination_detected_date,
            buyer_notification_date=data.buyer_notification_date,
            recall_date=data.recall_date,
            recalled_quantity_kg=data.recalled_quantity_kg,
            investigation_results=data.investigation_results,
            preventive_actions=data.preventive_actions,
            evidence_ref=data.evidence_ref,
            verification_status=status_val,
            created_by_user_id=user_id,
        )
        db.add(record)
        await audit_record(db,record,user_id,'CREATE')
        await db.commit()
        await db.refresh(record)
        return C4RecordResponse.model_validate(record)

    @staticmethod
    async def update_c4(
        db: AsyncSession,
        farm_id: uuid.UUID,
        record_id: uuid.UUID,
        data: C4RecordCreate,
        user_id: Optional[uuid.UUID] = None,
    ) -> Optional[C4RecordResponse]:
        """Update a C.4 contamination record with contextual validation."""
        stmt = select(VietGAPC4Contamination).where(
            VietGAPC4Contamination.id == record_id,
            VietGAPC4Contamination.farm_id == farm_id
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        is_final = not data.is_draft and (data.verification_status != "DRAFT")
        v_res = VietGAPValidator.validate_c4(data.model_dump(), is_final=is_final)
        if not v_res.is_valid:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Bản ghi C.4 không đáp ứng quy định TCVN 11892-1:2026",
                    "errors": [e.model_dump() for e in v_res.errors],
                    "warnings": v_res.warnings,
                }
            )

        status_val = "DRAFT" if data.is_draft else (data.verification_status or "FINALIZED")
        if data.batch_id is not None:
            record.batch_id = data.batch_id
        record.product_name = data.product_name
        record.plot_reference = data.plot_reference
        record.sale_date = data.sale_date
        record.sold_quantity_kg = data.sold_quantity_kg
        record.contamination_detected_date = data.contamination_detected_date
        record.buyer_notification_date = data.buyer_notification_date
        record.recall_date = data.recall_date
        record.recalled_quantity_kg = data.recalled_quantity_kg
        record.investigation_results = data.investigation_results
        record.preventive_actions = data.preventive_actions
        if data.evidence_ref is not None:
            record.evidence_ref = data.evidence_ref
        record.verification_status = status_val
        record.version += 1
        await audit_record(db,record,user_id,'UPDATE')

        await db.commit()
        await db.refresh(record)
        return C4RecordResponse.model_validate(record)

    @staticmethod
    async def delete_c4(db: AsyncSession, farm_id: uuid.UUID, record_id: uuid.UUID) -> bool:
        """Delete a C.4 contamination record."""
        stmt = select(VietGAPC4Contamination).where(VietGAPC4Contamination.id == record_id, VietGAPC4Contamination.farm_id == farm_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return False
        await db.delete(record)
        await db.commit()
        return True

    @staticmethod
    async def sync_from_farm_log(db: AsyncSession, log: FarmLog) -> Optional[VietGAPC3ProductionSales]:
        """Auto-synchronize verified FarmLog event into C.3 Production record."""
        act_date = log.logged_at.date() if log.logged_at else date.today()
        meta = log.metadata_ or {}

        # Check idempotency: avoid duplicate creation for same log
        existing_stmt = select(VietGAPC3ProductionSales).where(
            and_(
                VietGAPC3ProductionSales.source_entity == "farm_logs",
                VietGAPC3ProductionSales.source_record_id == str(log.id),
            )
        )
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing:
            return existing

        act_type = str(log.activity_type).lower()
        record_kwargs: Dict[str, Any] = {
            "farm_id": log.farm_id,
            "activity_date": act_date,
            "product_name_variety": meta.get("crop", "Dứa MD2"),
            "plot_reference": meta.get("plot", meta.get("plot_id", "Lô D01")),
            "area_m2": float(meta.get("area_m2", 10000.0)),
            "source_entity": "farm_logs",
            "source_record_id": str(log.id),
            "verification_status": "VERIFIED",
            "created_by_user_id": log.user_id,
        }

        if "fertiliz" in act_type:
            record_kwargs["fertilizer_name"] = meta.get("fertilizer_name", log.description)
            record_kwargs["fertilizer_quantity"] = f"{meta.get('quantity', '')} {meta.get('unit', 'kg')}".strip()
        elif "pest" in act_type:
            record_kwargs["pesticide_name_and_active_ingredient"] = meta.get("pesticide_name", log.description)
            record_kwargs["pesticide_concentration_quantity"] = f"{meta.get('dosage', '')} {meta.get('unit', '')}".strip()
            record_kwargs["pre_harvest_interval"] = int(meta.get("phi_days", 7))
            record_kwargs["application_reason"] = meta.get("target_pest", "Phòng trừ sâu bệnh hại")
        elif "harvest" in act_type:
            try:
                record_kwargs["harvest_quantity"] = float(meta.get("quantity", 0))
            except (ValueError, TypeError):
                record_kwargs["harvest_quantity"] = 0.0
            record_kwargs["processing_location_method"] = meta.get("processing", "Sơ chế tại kho phân loại trang trại")
        else:
            return None

        record = VietGAPC3ProductionSales(**record_kwargs)
        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record

    @staticmethod
    async def check_completeness(db: AsyncSession, farm_id: uuid.UUID) -> VietGAPCompletenessSummary:
        """Check completeness and data integrity across all four VietGAP forms."""
        farm_stmt = select(Farm).where(Farm.id == farm_id)
        farm = (await db.execute(farm_stmt)).scalar_one_or_none()
        farm_name = farm.name if farm else "Nông trại"

        # C1 stats
        c1_res = await VietGAPFormService.get_c1(db, farm_id)
        c1_missing = sum(1 for r in c1_res.rows if not r.result_pass and not r.result_fail)
        c1_score = 1.0 if (c1_res.total_records > 0 and c1_missing == 0) else (0.5 if c1_res.total_records > 0 else 0.0)

        # C2 stats
        c2_res = await VietGAPFormService.get_c2(db, farm_id)
        c2_missing = sum(1 for r in c2_res.rows if not r.supplier_name_address and not r.production_ingredients)
        c2_score = 1.0 if (c2_res.total_records > 0 and c2_missing == 0) else (0.5 if c2_res.total_records > 0 else 0.0)

        # C3 stats
        c3_res = await VietGAPFormService.get_c3(db, farm_id)
        c3_missing = sum(1 for r in c3_res.rows if not r.fertilizer_name and not r.pesticide_name_and_active_ingredient and not r.harvest_quantity and not r.sold_quantity)
        c3_score = 1.0 if (c3_res.total_records > 0 and c3_missing == 0) else (0.5 if c3_res.total_records > 0 else 0.0)

        # C4 stats
        c4_res = await VietGAPFormService.get_c4(db, farm_id)
        c4_missing = sum(1 for r in c4_res.rows if not r.investigation_results or not r.preventive_actions)
        c4_score = 1.0 if (c4_res.total_records > 0 and c4_missing == 0) else (None if c4_res.total_records == 0 else 0.5)

        items = [
            VietGAPCompletenessItem(
                form_code="C1",
                form_name="Biểu mẫu chỉ tiêu đất, nước, sản phẩm",
                required_leaf_columns=6,
                total_records=c1_res.total_records,
                missing_fields_count=c1_missing,
                completeness_score=round(c1_score, 2),
                status="COMPLETE" if c1_score == 1.0 else ("INCOMPLETE" if c1_res.total_records > 0 else "EMPTY"),
                recommendations=["Bổ sung phiếu phân tích đất và nước tưới định kỳ 6 tháng/lần"] if c1_score < 1.0 else [],
            ),
            VietGAPCompletenessItem(
                form_code="C2",
                form_name="Biểu mẫu vật tư đầu vào",
                required_leaf_columns=9,
                total_records=c2_res.total_records,
                missing_fields_count=c2_missing,
                completeness_score=round(c2_score, 2),
                status="COMPLETE" if c2_score == 1.0 else ("INCOMPLETE" if c2_res.total_records > 0 else "EMPTY"),
                recommendations=["Lưu trữ hóa đơn và hạn sử dụng của thuốc BVTV đã mua"] if c2_score < 1.0 else [],
            ),
            VietGAPCompletenessItem(
                form_code="C3",
                form_name="Biểu mẫu sản xuất và tiêu thụ",
                required_leaf_columns=12,
                total_records=c3_res.total_records,
                missing_fields_count=c3_missing,
                completeness_score=round(c3_score, 2),
                status="COMPLETE" if c3_score == 1.0 else ("INCOMPLETE" if c3_res.total_records > 0 else "EMPTY"),
                recommendations=["Ghi chép liên tục ngày bón phân, phòng trừ sâu bệnh và xuất bán"] if c3_score < 1.0 else [],
            ),
            VietGAPCompletenessItem(
                form_code="C4",
                form_name="Biểu mẫu theo dõi sản phẩm ô nhiễm",
                required_leaf_columns=10,
                total_records=c4_res.total_records,
                missing_fields_count=c4_missing,
                completeness_score=round(c4_score, 2) if c4_score is not None else None,
                status="NEEDS_APPLICABILITY" if c4_score is None else "COMPLETE" if c4_score == 1.0 else "INCOMPLETE",
                recommendations=["Chưa có bản ghi C4: xác minh có sự kiện ô nhiễm cần ghi hay không; không tự kết luận hoàn chỉnh hoặc không áp dụng."] if c4_score is None else (["Đảm bảo có biên bản điều tra nguyên nhân khi phát hiện sự cố ô nhiễm"] if c4_score < 1.0 else []),
            ),
        ]

        overall = round(sum(i.completeness_score for i in items) / len(items), 2) if all(i.completeness_score is not None for i in items) else None
        return VietGAPCompletenessSummary(
            farm_id=farm_id,
            farm_name=farm_name,
            overall_compliance=overall,
            forms=items,
        )

    # ── PDF EXPORT IMPLEMENTATION ─────────────────────────────────────────────

    @staticmethod
    def export_pdf(form_code: str, projection_data: Any) -> bytes:
        """Render standard A4 landscape PDF matching exact TCVN 11892-1:2026 specifications."""
        _register_vietnamese_fonts()
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A4),
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "VTitle",
            parent=styles["Normal"],
            fontName=_FONT_BOLD,
            fontSize=12,
            leading=16,
            alignment=1,  # Center
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=6,
        )
        subtitle_style = ParagraphStyle(
            "VSubtitle",
            parent=styles["Normal"],
            fontName=_FONT_REGULAR,
            fontSize=9,
            leading=12,
            alignment=1,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        )
        meta_style = ParagraphStyle(
            "VMeta",
            parent=styles["Normal"],
            fontName=_FONT_REGULAR,
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#1E293B"),
        )
        meta_bold = ParagraphStyle(
            "VMetaBold",
            parent=meta_style,
            fontName=_FONT_BOLD,
        )
        cell_style = ParagraphStyle(
            "VCell",
            parent=styles["Normal"],
            fontName=_FONT_REGULAR,
            fontSize=7.5,
            leading=9.5,
            alignment=0,
            textColor=colors.HexColor("#0F172A"),
        )
        cell_center = ParagraphStyle(
            "VCellCenter",
            parent=cell_style,
            alignment=1,
        )
        hdr_style = ParagraphStyle(
            "VHdr",
            parent=styles["Normal"],
            fontName=_FONT_BOLD,
            fontSize=7.5,
            leading=9.5,
            alignment=1,
            textColor=colors.HexColor("#0F172A"),
        )
        fn_style = ParagraphStyle(
            "VFootnote",
            parent=styles["Normal"],
            fontName=_FONT_REGULAR,
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#475569"),
            spaceBefore=8,
        )

        story = []

        code = form_code.upper()
        if code == "C1":
            p_data: C1TableProjection = projection_data
            story.append(Paragraph(p_data.title, title_style))
            story.append(Paragraph(f"Tiêu chuẩn: {p_data.standard_code}", subtitle_style))

            # 2-Tier Header
            # Row 0: Ngày đánh giá (0,0..0,1), Chỉ tiêu (1,0..1,1), Kết quả phân tích (2,0..3,0), Nguyên nhân (4,0..4,1), Ghi chú (5,0..5,1)
            hdr_row0 = [
                Paragraph("<b>Ngày đánh giá</b>", hdr_style),
                Paragraph("<b>Chỉ tiêu</b>", hdr_style),
                Paragraph("<b>Kết quả phân tích</b>", hdr_style),
                "",
                Paragraph("<b>Nguyên nhân và biện pháp khắc phục</b>", hdr_style),
                Paragraph("<b>Ghi chú</b>", hdr_style),
            ]
            hdr_row1 = [
                "",
                "",
                Paragraph("<b>Đạt</b>", hdr_style),
                Paragraph("<b>Không đạt</b>", hdr_style),
                "",
                "",
            ]
            table_data = [hdr_row0, hdr_row1]

            for r in p_data.rows:
                pass_mark = "X" if r.result_pass else ""
                fail_mark = "X" if r.result_fail else ""
                table_data.append([
                    Paragraph(r.evaluation_date.strftime("%d/%m/%Y"), cell_center),
                    Paragraph(f"[{r.target_type}] {r.indicator}", cell_style),
                    Paragraph(pass_mark, cell_center),
                    Paragraph(fail_mark, cell_center),
                    Paragraph(r.cause_and_corrective_action or "-", cell_style),
                    Paragraph(r.notes or "-", cell_style),
                ])

            col_widths = [75, 230, 45, 55, 210, 155]
            tbl = Table(table_data, colWidths=col_widths, repeatRows=2)
            tbl.setStyle(TableStyle([
                ("SPAN", (0, 0), (0, 1)),
                ("SPAN", (1, 0), (1, 1)),
                ("SPAN", (2, 0), (3, 0)),
                ("SPAN", (4, 0), (4, 1)),
                ("SPAN", (5, 0), (5, 1)),
                ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(tbl)
            for fn in p_data.footnotes:
                story.append(Paragraph(fn, fn_style))

        elif code == "C2":
            p_data: C2TableProjection = projection_data
            story.append(Paragraph(p_data.title, title_style))
            story.append(Paragraph(f"Tiêu chuẩn: {p_data.standard_code}", subtitle_style))

            hdr_row0 = [
                Paragraph("<b>Ngày mua/sản xuất</b>", hdr_style),
                Paragraph("<b>Tên vật tư</b>", hdr_style),
                Paragraph("<b>Khối lượng / Số lượng</b>", hdr_style),
                Paragraph("<b>Tên, địa chỉ nơi mua</b>", hdr_style),
                Paragraph("<b>Hạn sử dụng</b>", hdr_style),
                Paragraph("<b>Vật tư tự sản xuất</b>", hdr_style),
                "",
                "",
                "",
            ]
            hdr_row1 = [
                "",
                "",
                "",
                "",
                "",
                Paragraph("<b>Nguyên liệu sản xuất</b>", hdr_style),
                Paragraph("<b>Phương pháp xử lý</b>", hdr_style),
                Paragraph("<b>Hóa chất xử lý</b>", hdr_style),
                Paragraph("<b>Người thực hiện</b>", hdr_style),
            ]
            table_data = [hdr_row0, hdr_row1]

            for r in p_data.rows:
                exp_str = r.expiry_date.strftime("%d/%m/%Y") if r.expiry_date else "-"
                table_data.append([
                    Paragraph(r.purchase_or_production_date.strftime("%d/%m/%Y"), cell_center),
                    Paragraph(r.material_name, cell_style),
                    Paragraph(r.quantity, cell_center),
                    Paragraph(r.supplier_name_address or "-", cell_style),
                    Paragraph(exp_str, cell_center),
                    Paragraph(r.production_ingredients or "-", cell_style),
                    Paragraph(r.processing_method or "-", cell_style),
                    Paragraph(r.processing_chemicals or "-", cell_style),
                    Paragraph(r.processor or "-", cell_style),
                ])

            col_widths = [70, 110, 65, 115, 65, 95, 95, 80, 75]
            tbl = Table(table_data, colWidths=col_widths, repeatRows=2)
            tbl.setStyle(TableStyle([
                ("SPAN", (0, 0), (0, 1)),
                ("SPAN", (1, 0), (1, 1)),
                ("SPAN", (2, 0), (2, 1)),
                ("SPAN", (3, 0), (3, 1)),
                ("SPAN", (4, 0), (4, 1)),
                ("SPAN", (5, 0), (8, 0)),
                ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(tbl)
            for fn in p_data.footnotes:
                story.append(Paragraph(fn, fn_style))

        elif code == "C3":
            p_data: C3TableProjection = projection_data
            story.append(Paragraph(p_data.title, title_style))
            story.append(Paragraph(f"Tiêu chuẩn: {p_data.standard_code}", subtitle_style))

            # Header Metadata Box (before table)
            h = p_data.header_info
            p_date_str = h.planting_date.strftime("%d/%m/%Y") if h.planting_date else "Chưa ghi nhận"
            meta_table_data = [
                [
                    Paragraph(f"<b>Sản phẩm và giống:</b> {h.product_name_variety}", meta_style),
                    Paragraph(f"<b>Mã lô/thửa/vườn:</b> {h.plot_reference}", meta_style),
                ],
                [
                    Paragraph((f"<b>Diện tích:</b> {h.area_m2:,.0f} m² ({h.area_ha:.2f} ha)" if h.area_m2 is not None and h.area_ha is not None else "<b>Diện tích:</b> Chưa có dữ liệu"), meta_style),
                    Paragraph(f"<b>Ngày gieo/trồng:</b> {p_date_str}", meta_style),
                ],
            ]
            meta_tbl = Table(meta_table_data, colWidths=[385, 385])
            meta_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(meta_tbl)
            story.append(Spacer(1, 6))

            hdr_row0 = [
                Paragraph("<b>Ngày thực hiện</b>", hdr_style),
                Paragraph("<b>Bón phân</b>", hdr_style),
                "",
                Paragraph("<b>Sử dụng thuốc BVTV</b>", hdr_style),
                "",
                "",
                "",
                Paragraph("<b>Khối lượng thu hoạch (kg)</b>", hdr_style),
                Paragraph("<b>Địa điểm và phương pháp sơ chế</b>", hdr_style),
                Paragraph("<b>Ngày xuất hàng</b>", hdr_style),
                Paragraph("<b>Tên, địa chỉ nơi mua</b>", hdr_style),
                Paragraph("<b>Khối lượng bán (kg)</b>", hdr_style),
            ]
            hdr_row1 = [
                "",
                Paragraph("<b>Tên phân bón</b>", hdr_style),
                Paragraph("<b>Lượng bón</b>", hdr_style),
                Paragraph("<b>Tên thuốc và hoạt chất</b>", hdr_style),
                Paragraph("<b>Nồng độ / lượng dùng</b>", hdr_style),
                Paragraph("<b>Thời gian cách ly (ngày)</b>", hdr_style),
                Paragraph("<b>Lý do sử dụng</b>", hdr_style),
                "",
                "",
                "",
                "",
                "",
            ]
            table_data = [hdr_row0, hdr_row1]

            for r in p_data.rows:
                h_str = f"{r.harvest_quantity:,.1f}" if r.harvest_quantity is not None else "-"
                s_str = f"{r.sold_quantity:,.1f}" if r.sold_quantity is not None else "-"
                disp_str = r.product_dispatch_date.strftime("%d/%m/%Y") if r.product_dispatch_date else "-"
                phi_str = str(r.pre_harvest_interval) if r.pre_harvest_interval is not None else "-"
                table_data.append([
                    Paragraph(r.activity_date.strftime("%d/%m/%Y"), cell_center),
                    Paragraph(r.fertilizer_name or "-", cell_style),
                    Paragraph(r.fertilizer_quantity or "-", cell_center),
                    Paragraph(r.pesticide_name_and_active_ingredient or "-", cell_style),
                    Paragraph(r.pesticide_concentration_quantity or "-", cell_center),
                    Paragraph(phi_str, cell_center),
                    Paragraph(r.application_reason or "-", cell_style),
                    Paragraph(h_str, cell_center),
                    Paragraph(r.processing_location_method or "-", cell_style),
                    Paragraph(disp_str, cell_center),
                    Paragraph(r.buyer_name_address or "-", cell_style),
                    Paragraph(s_str, cell_center),
                ])

            col_widths = [55, 65, 45, 80, 55, 45, 75, 55, 75, 55, 110, 55]
            tbl = Table(table_data, colWidths=col_widths, repeatRows=2)
            tbl.setStyle(TableStyle([
                ("SPAN", (0, 0), (0, 1)),
                ("SPAN", (1, 0), (2, 0)),
                ("SPAN", (3, 0), (6, 0)),
                ("SPAN", (7, 0), (7, 1)),
                ("SPAN", (8, 0), (8, 1)),
                ("SPAN", (9, 0), (9, 1)),
                ("SPAN", (10, 0), (10, 1)),
                ("SPAN", (11, 0), (11, 1)),
                ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(tbl)
            for fn in p_data.footnotes:
                story.append(Paragraph(fn, fn_style))

        elif code == "C4":
            p_data: C4TableProjection = projection_data
            story.append(Paragraph(p_data.title, title_style))
            story.append(Paragraph(f"Tiêu chuẩn: {p_data.standard_code}", subtitle_style))

            hdr_row0 = [
                Paragraph("<b>Tên sản phẩm</b>", hdr_style),
                Paragraph("<b>Mã lô/thửa</b>", hdr_style),
                Paragraph("<b>Ngày bán</b>", hdr_style),
                Paragraph("<b>Khối lượng đã bán (kg)</b>", hdr_style),
                Paragraph("<b>Ngày phát hiện ô nhiễm</b>", hdr_style),
                Paragraph("<b>Ngày thông báo cho người mua</b>", hdr_style),
                Paragraph("<b>Ngày thu hồi</b>", hdr_style),
                Paragraph("<b>Khối lượng thu hồi (kg)</b>", hdr_style),
                Paragraph("<b>Kết quả điều tra nguyên nhân</b>", hdr_style),
                Paragraph("<b>Biện pháp khắc phục/phòng ngừa</b>", hdr_style),
            ]
            table_data = [hdr_row0]

            for r in p_data.rows:
                notif_str = r.buyer_notification_date.strftime("%d/%m/%Y") if r.buyer_notification_date else "-"
                recall_dt_str = r.recall_date.strftime("%d/%m/%Y") if r.recall_date else "-"
                recall_q_str = f"{r.recalled_quantity_kg:,.1f}" if r.recalled_quantity_kg is not None else "-"
                table_data.append([
                    Paragraph(r.product_name, cell_style),
                    Paragraph(r.plot_reference, cell_center),
                    Paragraph(r.sale_date.strftime("%d/%m/%Y"), cell_center),
                    Paragraph(f"{r.sold_quantity_kg:,.1f}", cell_center),
                    Paragraph(r.contamination_detected_date.strftime("%d/%m/%Y"), cell_center),
                    Paragraph(notif_str, cell_center),
                    Paragraph(recall_dt_str, cell_center),
                    Paragraph(recall_q_str, cell_center),
                    Paragraph(r.investigation_results or "-", cell_style),
                    Paragraph(r.preventive_actions or "-", cell_style),
                ])

            col_widths = [80, 60, 65, 65, 75, 75, 65, 65, 110, 100]
            tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(tbl)
            for fn in p_data.footnotes:
                story.append(Paragraph(fn, fn_style))

        doc.build(story, canvasmaker=NumberedCanvas)
        return buf.getvalue()

    # ── EXCEL EXPORT IMPLEMENTATION ───────────────────────────────────────────

    @staticmethod
    def export_excel(form_code: str, projection_data: Any) -> bytes:
        """Render standard Excel .xlsx with 2-tier merged headers and TCVN formatting."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = form_code.upper()

        # Styles
        title_font = Font(name="Calibri", size=14, bold=True, color="0F172A")
        sub_font = Font(name="Calibri", size=10, italic=True, color="475569")
        meta_bold_font = Font(name="Calibri", size=10, bold=True, color="1E293B")
        meta_reg_font = Font(name="Calibri", size=10, color="1E293B")
        hdr_font = Font(name="Calibri", size=10, bold=True, color="0F172A")
        data_font = Font(name="Calibri", size=9, color="0F172A")
        footnote_font = Font(name="Calibri", size=9, italic=True, color="64748B")

        hdr_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        thin_border = Border(
            left=Side(style="thin", color="94A3B8"),
            right=Side(style="thin", color="94A3B8"),
            top=Side(style="thin", color="94A3B8"),
            bottom=Side(style="thin", color="94A3B8"),
        )
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)

        code = form_code.upper()
        current_row = 1

        if code == "C1":
            p_data: C1TableProjection = projection_data
            ws.cell(row=current_row, column=1, value=p_data.title).font = title_font
            current_row += 1
            ws.cell(row=current_row, column=1, value=f"Tiêu chuẩn: {p_data.standard_code}").font = sub_font
            current_row += 2

            start_hdr_row = current_row
            ws.cell(row=start_hdr_row, column=1, value="Ngày đánh giá")
            ws.cell(row=start_hdr_row, column=2, value="Chỉ tiêu")
            ws.cell(row=start_hdr_row, column=3, value="Kết quả phân tích")
            ws.cell(row=start_hdr_row, column=5, value="Nguyên nhân và biện pháp khắc phục")
            ws.cell(row=start_hdr_row, column=6, value="Ghi chú")

            ws.cell(row=start_hdr_row + 1, column=3, value="Đạt")
            ws.cell(row=start_hdr_row + 1, column=4, value="Không đạt")

            ws.merge_cells(start_row=start_hdr_row, start_column=1, end_row=start_hdr_row + 1, end_column=1)
            ws.merge_cells(start_row=start_hdr_row, start_column=2, end_row=start_hdr_row + 1, end_column=2)
            ws.merge_cells(start_row=start_hdr_row, start_column=3, end_row=start_hdr_row, end_column=4)
            ws.merge_cells(start_row=start_hdr_row, start_column=5, end_row=start_hdr_row + 1, end_column=5)
            ws.merge_cells(start_row=start_hdr_row, start_column=6, end_row=start_hdr_row + 1, end_column=6)

            for r in range(start_hdr_row, start_hdr_row + 2):
                for c in range(1, 7):
                    cell = ws.cell(row=r, column=c)
                    cell.font = hdr_font
                    cell.fill = hdr_fill
                    cell.border = thin_border
                    cell.alignment = center_align

            current_row += 2
            for row_idx, record in enumerate(p_data.rows, start=current_row):
                ws.cell(row=row_idx, column=1, value=record.evaluation_date.strftime("%d/%m/%Y")).alignment = center_align
                ws.cell(row=row_idx, column=2, value=f"[{record.target_type}] {record.indicator}").alignment = left_align
                ws.cell(row=row_idx, column=3, value="X" if record.result_pass else "").alignment = center_align
                ws.cell(row=row_idx, column=4, value="X" if record.result_fail else "").alignment = center_align
                ws.cell(row=row_idx, column=5, value=record.cause_and_corrective_action or "-").alignment = left_align
                ws.cell(row=row_idx, column=6, value=record.notes or "-").alignment = left_align

                for c in range(1, 7):
                    ws.cell(row=row_idx, column=c).font = data_font
                    ws.cell(row=row_idx, column=c).border = thin_border
            current_row += len(p_data.rows) + 1

            for fn in p_data.footnotes:
                ws.cell(row=current_row, column=1, value=fn).font = footnote_font
                current_row += 1

            col_widths = {1: 15, 2: 40, 3: 10, 4: 12, 5: 35, 6: 25}
            for col_idx, width in col_widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        elif code == "C2":
            p_data: C2TableProjection = projection_data
            ws.cell(row=current_row, column=1, value=p_data.title).font = title_font
            current_row += 1
            ws.cell(row=current_row, column=1, value=f"Tiêu chuẩn: {p_data.standard_code}").font = sub_font
            current_row += 2

            start_hdr_row = current_row
            ws.cell(row=start_hdr_row, column=1, value="Ngày mua/sản xuất")
            ws.cell(row=start_hdr_row, column=2, value="Tên vật tư")
            ws.cell(row=start_hdr_row, column=3, value="Khối lượng / Số lượng")
            ws.cell(row=start_hdr_row, column=4, value="Tên, địa chỉ nơi mua")
            ws.cell(row=start_hdr_row, column=5, value="Hạn sử dụng")
            ws.cell(row=start_hdr_row, column=6, value="Vật tư tự sản xuất")

            ws.cell(row=start_hdr_row + 1, column=6, value="Nguyên liệu sản xuất")
            ws.cell(row=start_hdr_row + 1, column=7, value="Phương pháp xử lý")
            ws.cell(row=start_hdr_row + 1, column=8, value="Hóa chất xử lý")
            ws.cell(row=start_hdr_row + 1, column=9, value="Người thực hiện")

            ws.merge_cells(start_row=start_hdr_row, start_column=1, end_row=start_hdr_row + 1, end_column=1)
            ws.merge_cells(start_row=start_hdr_row, start_column=2, end_row=start_hdr_row + 1, end_column=2)
            ws.merge_cells(start_row=start_hdr_row, start_column=3, end_row=start_hdr_row + 1, end_column=3)
            ws.merge_cells(start_row=start_hdr_row, start_column=4, end_row=start_hdr_row + 1, end_column=4)
            ws.merge_cells(start_row=start_hdr_row, start_column=5, end_row=start_hdr_row + 1, end_column=5)
            ws.merge_cells(start_row=start_hdr_row, start_column=6, end_row=start_hdr_row, end_column=9)

            for r in range(start_hdr_row, start_hdr_row + 2):
                for c in range(1, 10):
                    cell = ws.cell(row=r, column=c)
                    cell.font = hdr_font
                    cell.fill = hdr_fill
                    cell.border = thin_border
                    cell.alignment = center_align

            current_row += 2
            for row_idx, record in enumerate(p_data.rows, start=current_row):
                exp_str = record.expiry_date.strftime("%d/%m/%Y") if record.expiry_date else "-"
                ws.cell(row=row_idx, column=1, value=record.purchase_or_production_date.strftime("%d/%m/%Y")).alignment = center_align
                ws.cell(row=row_idx, column=2, value=record.material_name).alignment = left_align
                ws.cell(row=row_idx, column=3, value=record.quantity).alignment = center_align
                ws.cell(row=row_idx, column=4, value=record.supplier_name_address or "-").alignment = left_align
                ws.cell(row=row_idx, column=5, value=exp_str).alignment = center_align
                ws.cell(row=row_idx, column=6, value=record.production_ingredients or "-").alignment = left_align
                ws.cell(row=row_idx, column=7, value=record.processing_method or "-").alignment = left_align
                ws.cell(row=row_idx, column=8, value=record.processing_chemicals or "-").alignment = left_align
                ws.cell(row=row_idx, column=9, value=record.processor or "-").alignment = center_align

                for c in range(1, 10):
                    ws.cell(row=row_idx, column=c).font = data_font
                    ws.cell(row=row_idx, column=c).border = thin_border
            current_row += len(p_data.rows) + 1

            for fn in p_data.footnotes:
                ws.cell(row=current_row, column=1, value=fn).font = footnote_font
                current_row += 1

            col_widths = {1: 15, 2: 25, 3: 15, 4: 25, 5: 15, 6: 25, 7: 20, 8: 20, 9: 18}
            for col_idx, width in col_widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        elif code == "C3":
            p_data: C3TableProjection = projection_data
            ws.cell(row=current_row, column=1, value=p_data.title).font = title_font
            current_row += 1
            ws.cell(row=current_row, column=1, value=f"Tiêu chuẩn: {p_data.standard_code}").font = sub_font
            current_row += 2

            # Header Metadata Box
            h = p_data.header_info
            ws.cell(row=current_row, column=1, value=f"Sản phẩm và giống: {h.product_name_variety}").font = meta_bold_font
            ws.cell(row=current_row, column=5, value=f"Mã lô/thửa/vườn: {h.plot_reference}").font = meta_bold_font
            current_row += 1
            p_dt_str = h.planting_date.strftime("%d/%m/%Y") if h.planting_date else "Chưa ghi nhận"
            ws.cell(row=current_row, column=1, value=(f"Diện tích: {h.area_m2:,.0f} m² ({h.area_ha:.2f} ha)" if h.area_m2 is not None and h.area_ha is not None else "Diện tích: Chưa có dữ liệu")).font = meta_reg_font
            ws.cell(row=current_row, column=5, value=f"Ngày gieo/trồng: {p_dt_str}").font = meta_reg_font
            current_row += 2

            start_hdr_row = current_row
            ws.cell(row=start_hdr_row, column=1, value="Ngày thực hiện")
            ws.cell(row=start_hdr_row, column=2, value="Bón phân")
            ws.cell(row=start_hdr_row, column=4, value="Sử dụng thuốc BVTV")
            ws.cell(row=start_hdr_row, column=8, value="Khối lượng thu hoạch (kg)")
            ws.cell(row=start_hdr_row, column=9, value="Địa điểm và phương pháp sơ chế")
            ws.cell(row=start_hdr_row, column=10, value="Ngày xuất hàng")
            ws.cell(row=start_hdr_row, column=11, value="Tên, địa chỉ nơi mua")
            ws.cell(row=start_hdr_row, column=12, value="Khối lượng bán (kg)")

            ws.cell(row=start_hdr_row + 1, column=2, value="Tên phân bón")
            ws.cell(row=start_hdr_row + 1, column=3, value="Lượng bón")
            ws.cell(row=start_hdr_row + 1, column=4, value="Tên thuốc và hoạt chất")
            ws.cell(row=start_hdr_row + 1, column=5, value="Nồng độ/Lượng dùng")
            ws.cell(row=start_hdr_row + 1, column=6, value="Thời gian cách ly (ngày)")
            ws.cell(row=start_hdr_row + 1, column=7, value="Lý do sử dụng")

            ws.merge_cells(start_row=start_hdr_row, start_column=1, end_row=start_hdr_row + 1, end_column=1)
            ws.merge_cells(start_row=start_hdr_row, start_column=2, end_row=start_hdr_row, end_column=3)
            ws.merge_cells(start_row=start_hdr_row, start_column=4, end_row=start_hdr_row, end_column=7)
            ws.merge_cells(start_row=start_hdr_row, start_column=8, end_row=start_hdr_row + 1, end_column=8)
            ws.merge_cells(start_row=start_hdr_row, start_column=9, end_row=start_hdr_row + 1, end_column=9)
            ws.merge_cells(start_row=start_hdr_row, start_column=10, end_row=start_hdr_row + 1, end_column=10)
            ws.merge_cells(start_row=start_hdr_row, start_column=11, end_row=start_hdr_row + 1, end_column=11)
            ws.merge_cells(start_row=start_hdr_row, start_column=12, end_row=start_hdr_row + 1, end_column=12)

            for r in range(start_hdr_row, start_hdr_row + 2):
                for c in range(1, 13):
                    cell = ws.cell(row=r, column=c)
                    cell.font = hdr_font
                    cell.fill = hdr_fill
                    cell.border = thin_border
                    cell.alignment = center_align

            current_row += 2
            for row_idx, record in enumerate(p_data.rows, start=current_row):
                h_val = record.harvest_quantity if record.harvest_quantity is not None else "-"
                s_val = record.sold_quantity if record.sold_quantity is not None else "-"
                disp_val = record.product_dispatch_date.strftime("%d/%m/%Y") if record.product_dispatch_date else "-"
                phi_val = record.pre_harvest_interval if record.pre_harvest_interval is not None else "-"

                ws.cell(row=row_idx, column=1, value=record.activity_date.strftime("%d/%m/%Y")).alignment = center_align
                ws.cell(row=row_idx, column=2, value=record.fertilizer_name or "-").alignment = left_align
                ws.cell(row=row_idx, column=3, value=record.fertilizer_quantity or "-").alignment = center_align
                ws.cell(row=row_idx, column=4, value=record.pesticide_name_and_active_ingredient or "-").alignment = left_align
                ws.cell(row=row_idx, column=5, value=record.pesticide_concentration_quantity or "-").alignment = center_align
                ws.cell(row=row_idx, column=6, value=phi_val).alignment = center_align
                ws.cell(row=row_idx, column=7, value=record.application_reason or "-").alignment = left_align
                ws.cell(row=row_idx, column=8, value=h_val).alignment = center_align
                ws.cell(row=row_idx, column=9, value=record.processing_location_method or "-").alignment = left_align
                ws.cell(row=row_idx, column=10, value=disp_val).alignment = center_align
                ws.cell(row=row_idx, column=11, value=record.buyer_name_address or "-").alignment = left_align
                ws.cell(row=row_idx, column=12, value=s_val).alignment = center_align

                for c in range(1, 13):
                    ws.cell(row=row_idx, column=c).font = data_font
                    ws.cell(row=row_idx, column=c).border = thin_border
            current_row += len(p_data.rows) + 1

            for fn in p_data.footnotes:
                ws.cell(row=current_row, column=1, value=fn).font = footnote_font
                current_row += 1

            col_widths = {1: 15, 2: 20, 3: 12, 4: 25, 5: 15, 6: 12, 7: 20, 8: 15, 9: 25, 10: 15, 11: 25, 12: 15}
            for col_idx, width in col_widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        elif code == "C4":
            p_data: C4TableProjection = projection_data
            ws.cell(row=current_row, column=1, value=p_data.title).font = title_font
            current_row += 1
            ws.cell(row=current_row, column=1, value=f"Tiêu chuẩn: {p_data.standard_code}").font = sub_font
            current_row += 2

            start_hdr_row = current_row
            headers = [
                "Tên sản phẩm",
                "Mã lô/thửa",
                "Ngày bán",
                "Khối lượng đã bán (kg)",
                "Ngày phát hiện ô nhiễm",
                "Ngày thông báo cho người mua",
                "Ngày thu hồi",
                "Khối lượng thu hồi (kg)",
                "Kết quả điều tra nguyên nhân",
                "Biện pháp khắc phục/phòng ngừa",
            ]
            for c_idx, h_text in enumerate(headers, start=1):
                cell = ws.cell(row=start_hdr_row, column=c_idx, value=h_text)
                cell.font = hdr_font
                cell.fill = hdr_fill
                cell.border = thin_border
                cell.alignment = center_align

            current_row += 1
            for row_idx, record in enumerate(p_data.rows, start=current_row):
                notif_val = record.buyer_notification_date.strftime("%d/%m/%Y") if record.buyer_notification_date else "-"
                rec_dt_val = record.recall_date.strftime("%d/%m/%Y") if record.recall_date else "-"
                rec_q_val = record.recalled_quantity_kg if record.recalled_quantity_kg is not None else "-"

                ws.cell(row=row_idx, column=1, value=record.product_name).alignment = left_align
                ws.cell(row=row_idx, column=2, value=record.plot_reference).alignment = center_align
                ws.cell(row=row_idx, column=3, value=record.sale_date.strftime("%d/%m/%Y")).alignment = center_align
                ws.cell(row=row_idx, column=4, value=record.sold_quantity_kg).alignment = center_align
                ws.cell(row=row_idx, column=5, value=record.contamination_detected_date.strftime("%d/%m/%Y")).alignment = center_align
                ws.cell(row=row_idx, column=6, value=notif_val).alignment = center_align
                ws.cell(row=row_idx, column=7, value=rec_dt_val).alignment = center_align
                ws.cell(row=row_idx, column=8, value=rec_q_val).alignment = center_align
                ws.cell(row=row_idx, column=9, value=record.investigation_results or "-").alignment = left_align
                ws.cell(row=row_idx, column=10, value=record.preventive_actions or "-").alignment = left_align

                for c in range(1, 11):
                    ws.cell(row=row_idx, column=c).font = data_font
                    ws.cell(row=row_idx, column=c).border = thin_border
            current_row += len(p_data.rows) + 1

            for fn in p_data.footnotes:
                ws.cell(row=current_row, column=1, value=fn).font = footnote_font
                current_row += 1

            col_widths = {1: 20, 2: 15, 3: 15, 4: 15, 5: 18, 6: 18, 7: 15, 8: 15, 9: 30, 10: 30}
            for col_idx, width in col_widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width

        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

