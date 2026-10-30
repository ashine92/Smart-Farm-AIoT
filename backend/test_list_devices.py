import asyncio
from uuid import UUID
from app.core.database import get_session_context
from app.api.v1.device import list_devices
from app.models.user import User

async def run():
    async with get_session_context() as db:
        user = User(id=UUID('15ca3122-5716-48bf-8f4e-fa4e79d2dbee'), role='ADMIN', farm_id=UUID('9fb132f3-3c60-4e7e-a56c-5336e7fe3d9b'), is_active=True)
        res = await list_devices(farm_id=UUID('9fb132f3-3c60-4e7e-a56c-5336e7fe3d9b'), db=db, current_user=user)
        print("SUCCESS! Devices count:", len(res.data))
        for d in res.data:
            print(f"Device: {d.name} | Status: {d.status} | TB ID: {d.metadata.get('thingsboard_id') if d.metadata else 'None'}")

if __name__ == '__main__':
    asyncio.run(run())
