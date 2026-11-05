"""
Audit script for VietGAP tables and models.
"""
import asyncio
from sqlalchemy import text
from app.core.database import get_session_context

async def audit():
    tables = [
        'vietgap_c1_assessments',
        'vietgap_c2_input_materials',
        'vietgap_c3_production_sales',
        'vietgap_c4_contaminations'
    ]
    async with get_session_context() as s:
        for t in tables:
            res = await s.execute(text("SELECT to_regclass('public." + t + "')"))
            reg = res.scalar()
            if reg:
                cnt = (await s.execute(text("SELECT count(*) FROM " + t))).scalar()
                print(f"Table {t}: EXISTS, row count = {cnt}")
            else:
                print(f"Table {t}: MISSING")

if __name__ == "__main__":
    asyncio.run(audit())

