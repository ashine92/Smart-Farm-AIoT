import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text, select, delete
from app.core.database import get_session_context
from app.models.farm import Farm
from app.models.device import Device
from app.models.telemetry import Telemetry
from app.models.batch import FarmBatch, BatchTimelineEvent
from app.models.enums import DeviceType, DeviceStatus
from app.models.user import User

async def clear_data(db):
    print("Clearing existing data...")
    # Delete telemetry, events, batches, devices, and farms
    await db.execute(delete(Telemetry))
    await db.execute(delete(BatchTimelineEvent))
    await db.execute(delete(FarmBatch))
    await db.execute(delete(Device))
    await db.execute(delete(Farm))
    await db.commit()
    print("Data cleared.")

async def seed_data():
    async with get_session_context() as db:
        await clear_data(db)

        print("Seeding Farm...")
        farm = Farm(name="Smart Farm", location="Ho Chi Minh", description="Main demonstrator farm")
        db.add(farm)
        await db.commit()
        await db.refresh(farm)

        # Keep existing accounts usable after the farm reset.
        users = (await db.execute(select(User))).scalars().all()
        for user in users:
            user.farm_id = farm.id
        if users:
            await db.commit()

        print("Seeding Devices...")
        devices = []
        device_types = [DeviceType.SENSOR_NODE, DeviceType.SENSOR_NODE, DeviceType.ACTUATOR, DeviceType.CAMERA]
        for i, dtype in enumerate(device_types):
            device = Device(
                farm_id=farm.id,
                name=f"Device {i+1} - {dtype.value.capitalize()}",
                device_type=dtype,
                status=DeviceStatus.ONLINE if i < 3 else DeviceStatus.OFFLINE,
                last_seen=datetime.now(timezone.utc) - timedelta(minutes=random.randint(0, 10))
            )
            db.add(device)
            devices.append(device)
        await db.commit()
        for d in devices:
            await db.refresh(d)

        print("Seeding Telemetry...")
        now = datetime.now(timezone.utc)
        sensors = [d for d in devices if d.device_type == DeviceType.SENSOR_NODE]
        telemetry_records = []
        for sensor in sensors:
            for hours_ago in range(24 * 3, -1, -1): # Last 3 days, hourly
                recorded_time = now - timedelta(hours=hours_ago)
                telemetry = Telemetry(
                    device_id=sensor.id,
                    farm_id=farm.id,
                    temperature=random.uniform(22.0, 35.0),
                    humidity=random.uniform(50.0, 90.0),
                    soil_moisture=random.uniform(40.0, 80.0),
                    ph=random.uniform(5.5, 7.5),
                    ec=random.uniform(1.0, 2.5),
                    light=random.uniform(100, 10000),
                    recorded_at=recorded_time
                )
                telemetry_records.append(telemetry)
        
        db.add_all(telemetry_records)
        await db.commit()

        print("Seeding Batches and Events...")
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
            BatchTimelineEvent(batch_id=batch.id, step_name="Trồng chồi", description="Trồng chồi giống dứa MD2 chuẩn GlobalGAP.", event_date=datetime(2026, 1, 15, 8, 30, tzinfo=timezone.utc), is_completed=True, icon_type="Sprout"),
            BatchTimelineEvent(batch_id=batch.id, step_name="Chăm sóc & Dinh dưỡng", description="Tưới nhỏ giọt bổ sung Kali, kiểm soát rệp sáp.", event_date=datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Droplets"),
            BatchTimelineEvent(batch_id=batch.id, step_name="Xử lý ra hoa", description="Kích thích ra hoa tập trung bằng Ethylene.", event_date=datetime(2026, 5, 20, 7, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Sun"),
            BatchTimelineEvent(batch_id=batch.id, step_name="Thu hoạch & Đóng gói", description="Thu hoạch dứa đạt độ brix > 14°.", event_date=datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc), is_completed=True, icon_type="Package"),
        ]
        db.add_all(events)
        await db.commit()

        print("Successfully seeded all dummy data.")

if __name__ == "__main__":
    asyncio.run(seed_data())
