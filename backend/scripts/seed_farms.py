import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app.core.database import get_session_context
from app.models.farm import Farm
from sqlalchemy import select

async def main():
    async with get_session_context() as db:
        farms = (await db.execute(select(Farm))).scalars().all()
        # Delete existing farms
        for f in farms:
            await db.delete(f)
        if farms:
            await db.commit()
            print(f"Deleted {len(farms)} old farms.")

        print("Creating new Farms...")
        farm1 = Farm(name="Tien Giang Pineapple Farm", location="Tien Giang", area_m2=20000.0, crop_type="pineapple")
        farm2 = Farm(name="Dak Lak Coffee Estate", location="Dak Lak", area_m2=50000.0, crop_type="coffee")
        farm3 = Farm(name="Dong Nai Pepper Farm", location="Dong Nai", area_m2=15000.0, crop_type="pepper")
        db.add_all([farm1, farm2, farm3])
        await db.commit()
        print("Created 3 farms successfully.")

if __name__ == "__main__":
    asyncio.run(main())
