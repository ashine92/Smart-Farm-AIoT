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
                name="Xà Lách Thủy Canh",
                farm_id=farm.id,
                status="Đã đóng gói",
                seed_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
                harvest_date=datetime(2026, 7, 20, tzinfo=timezone.utc)
            )
            db.add(batch)
            await db.commit()
            await db.refresh(batch)

            events = [
                BatchTimelineEvent(batch_id=batch.id, step_name="Gieo hạt", description="Gieo hạt giống xà lách chịu nhiệt Lolo Bionda.", event_date=datetime(2026, 6, 1, 8, 30, tzinfo=timezone.utc), is_completed=True, icon_type="Sprout"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Chăm sóc & Dinh dưỡng", description="Kiểm soát TDS 800ppm, pH 6.0, phun sương làm mát tự động.", event_date=datetime(2026, 6, 5, 10, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Droplets"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Thu hoạch", description="Thu hoạch sớm tránh héo rũ, kiểm tra dư lượng Nitrat đạt chuẩn an toàn.", event_date=datetime(2026, 7, 19, 6, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Leaf"),
                BatchTimelineEvent(batch_id=batch.id, step_name="Đóng gói", description="Đóng gói màng bọc chống mờ, dán mã QR truy xuất.", event_date=datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Package"),
            ]
            db.add_all(events)
            await db.commit()
            print("Successfully seeded L01 batch data.")
        else:
            print("L01 batch data already exists.")

if __name__ == "__main__":
    asyncio.run(seed_data())
