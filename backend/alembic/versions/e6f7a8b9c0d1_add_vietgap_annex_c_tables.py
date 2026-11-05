"""add_vietgap_annex_c_tables

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-11-02 12:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e6f7a8b9c0d1'
down_revision: Union[str, None] = 'd5e6f7a8b9c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. vietgap_c1_assessments
    op.create_table(
        'vietgap_c1_assessments',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('farm_id', sa.UUID(), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('evaluation_date', sa.Date(), nullable=False),
        sa.Column('target_type', sa.String(length=50), server_default='SOIL', nullable=False),
        sa.Column('indicator', sa.String(length=255), nullable=False),
        sa.Column('result_pass', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('result_fail', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('cause_and_corrective_action', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('source_entity', sa.String(length=50), server_default='manual', nullable=False),
        sa.Column('source_record_id', sa.String(length=100), nullable=True),
        sa.Column('evidence_ref', sa.String(length=255), nullable=True),
        sa.Column('verification_status', sa.String(length=30), server_default='VERIFIED', nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_vietgap_c1_assessments_farm_id', 'vietgap_c1_assessments', ['farm_id'])
    op.create_index('ix_vietgap_c1_assessments_evaluation_date', 'vietgap_c1_assessments', ['evaluation_date'])

    # 2. vietgap_c2_input_materials
    op.create_table(
        'vietgap_c2_input_materials',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('farm_id', sa.UUID(), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('purchase_or_production_date', sa.Date(), nullable=False),
        sa.Column('material_name', sa.String(length=255), nullable=False),
        sa.Column('quantity', sa.String(length=100), nullable=False),
        sa.Column('supplier_name_address', sa.String(length=255), nullable=True),
        sa.Column('expiry_date', sa.Date(), nullable=True),
        sa.Column('production_ingredients', sa.Text(), nullable=True),
        sa.Column('processing_method', sa.Text(), nullable=True),
        sa.Column('processing_chemicals', sa.Text(), nullable=True),
        sa.Column('processor', sa.String(length=100), nullable=True),
        sa.Column('is_self_produced', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('source_entity', sa.String(length=50), server_default='manual', nullable=False),
        sa.Column('source_record_id', sa.String(length=100), nullable=True),
        sa.Column('evidence_ref', sa.String(length=255), nullable=True),
        sa.Column('verification_status', sa.String(length=30), server_default='VERIFIED', nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_vietgap_c2_input_materials_farm_id', 'vietgap_c2_input_materials', ['farm_id'])
    op.create_index('ix_vietgap_c2_input_materials_purchase_date', 'vietgap_c2_input_materials', ['purchase_or_production_date'])

    # 3. vietgap_c3_production_sales
    op.create_table(
        'vietgap_c3_production_sales',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('farm_id', sa.UUID(), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('batch_id', sa.UUID(), sa.ForeignKey('farm_batches.id', ondelete='SET NULL'), nullable=True),
        sa.Column('product_name_variety', sa.String(length=255), server_default='Dứa MD2', nullable=False),
        sa.Column('plot_reference', sa.String(length=100), nullable=False),
        sa.Column('area_m2', sa.Float(), server_default='10000.0', nullable=False),
        sa.Column('planting_date', sa.Date(), nullable=True),
        sa.Column('activity_date', sa.Date(), nullable=False),
        sa.Column('fertilizer_name', sa.String(length=255), nullable=True),
        sa.Column('fertilizer_quantity', sa.String(length=100), nullable=True),
        sa.Column('pesticide_name_and_active_ingredient', sa.String(length=255), nullable=True),
        sa.Column('pesticide_concentration_quantity', sa.String(length=100), nullable=True),
        sa.Column('pre_harvest_interval', sa.Integer(), nullable=True),
        sa.Column('application_reason', sa.Text(), nullable=True),
        sa.Column('harvest_quantity', sa.Float(), nullable=True),
        sa.Column('processing_location_method', sa.Text(), nullable=True),
        sa.Column('product_dispatch_date', sa.Date(), nullable=True),
        sa.Column('buyer_name_address', sa.String(length=255), nullable=True),
        sa.Column('sold_quantity', sa.Float(), nullable=True),
        sa.Column('source_entity', sa.String(length=50), server_default='manual', nullable=False),
        sa.Column('source_record_id', sa.String(length=100), nullable=True),
        sa.Column('verification_status', sa.String(length=30), server_default='VERIFIED', nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_vietgap_c3_production_sales_farm_id', 'vietgap_c3_production_sales', ['farm_id'])
    op.create_index('ix_vietgap_c3_production_sales_activity_date', 'vietgap_c3_production_sales', ['activity_date'])

    # 4. vietgap_c4_contaminations
    op.create_table(
        'vietgap_c4_contaminations',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('farm_id', sa.UUID(), sa.ForeignKey('farms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('batch_id', sa.UUID(), sa.ForeignKey('farm_batches.id', ondelete='SET NULL'), nullable=True),
        sa.Column('product_name', sa.String(length=255), nullable=False),
        sa.Column('plot_reference', sa.String(length=100), nullable=False),
        sa.Column('sale_date', sa.Date(), nullable=False),
        sa.Column('sold_quantity_kg', sa.Float(), nullable=False),
        sa.Column('contamination_detected_date', sa.Date(), nullable=False),
        sa.Column('buyer_notification_date', sa.Date(), nullable=True),
        sa.Column('recall_date', sa.Date(), nullable=True),
        sa.Column('recalled_quantity_kg', sa.Float(), nullable=True),
        sa.Column('investigation_results', sa.Text(), nullable=True),
        sa.Column('preventive_actions', sa.Text(), nullable=True),
        sa.Column('source_entity', sa.String(length=50), server_default='manual', nullable=False),
        sa.Column('source_record_id', sa.String(length=100), nullable=True),
        sa.Column('evidence_ref', sa.String(length=255), nullable=True),
        sa.Column('verification_status', sa.String(length=30), server_default='VERIFIED', nullable=False),
        sa.Column('created_by_user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_vietgap_c4_contaminations_farm_id', 'vietgap_c4_contaminations', ['farm_id'])
    op.create_index('ix_vietgap_c4_contaminations_detect_date', 'vietgap_c4_contaminations', ['contamination_detected_date'])


def downgrade() -> None:
    op.drop_table('vietgap_c4_contaminations')
    op.drop_table('vietgap_c3_production_sales')
    op.drop_table('vietgap_c2_input_materials')
    op.drop_table('vietgap_c1_assessments')

