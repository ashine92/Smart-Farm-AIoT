import asyncio
import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_session_context
from app.models.farm import Farm
from app.models.batch import FarmBatch, BatchTimelineEvent

async def seed_data():
    async with get_session_context() as db:
        # Check if farm exists, create one if not
        result = await db.execute(select(Farm))
        farm = result.scalars().first()
        if not farm:
            farm = Farm(name="SATY Smart Farm", location="Hanoi", description="Default farm")
            db.add(farm)
            await db.commit()
            await db.refresh(farm)

        # Check if L01 exists
        result = await db.execute(select(FarmBatch).filter(FarmBatch.batch_code == 'L01'))
        if not result.scalars().first():
            batch = FarmBatch(
                batch_code="L01",
                name="Dứa MD2 Xuất Khẩu",
                farm_id=farm.id,
                status="Đã đóng gói",
                seed_date=datetime(2026, 1, 15, tzinfo=timezone.utc),
                harvest_date=datetime(2026, 7, 20, tzinfo=timezone.utc)
            )
            db.add(batch)
            await db.commit()
            await db.refresh(batch)

            events = [
                BatchTimelineEvent(batch_id=batch.id, step_name="Trồng chồi", description="Trồng chồi giống dứa MD2 chuẩn GlobalGAP, mật độ 55.000 chồi/ha.", event_date=datetime(2026, 1, 15, 8, 30, tzinfo=timezone.utc), is_completed=True, icon_type="Sprout"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Chăm sóc & Dinh dưỡng", description="Tưới nhỏ giọt bổ sung Kali, kiểm soát rệp sáp và nấm Phytophthora ngừa thối nõn.", event_date=datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Droplets"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Xử lý ra hoa", description="Kích thích ra hoa tập trung bằng Ethylene, che lưới giảm cháy nắng trái non.", event_date=datetime(2026, 5, 20, 7, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Sun"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Thu hoạch & Đóng gói", description="Thu hoạch dứa đạt độ brix > 14°, dán tem QR truy xuất nguồn gốc xuất khẩu.", event_date=datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Package"),
            ]
            db.add_all(events)
            await db.commit()
            print("Successfully seeded L01 batch data.")
        else:
            print("L01 batch data already exists.")

if __name__ == "__main__":
    asyncio.run(seed_data())
