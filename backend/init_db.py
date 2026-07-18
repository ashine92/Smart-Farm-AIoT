import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from app.models.base import BaseModel
from app.core.config import get_settings
from app.models.user import User
from app.models.conversation import Conversation

async def init_db():
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.create_all)
    print("Database tables created successfully!")

if __name__ == "__main__":
    asyncio.run(init_db())
