import asyncio
import sys
import os

# Ensure the parent directory is in sys.path so 'app' can be found
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import delete, update

from app.core.database import engine
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.auth_service import AuthService

async def seed_users():
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    users_to_create = [
        UserCreate(
            username="admin", 
            email="admin@smartfarm.com", 
            full_name="System Admin", 
            password="Password123!", 
            role=UserRole.ADMIN
        ),
        UserCreate(
            username="manager", 
            email="manager@smartfarm.com", 
            full_name="Farm Manager", 
            password="Password123!", 
            role=UserRole.FARM_MANAGER
        ),
        UserCreate(
            username="farmer", 
            email="farmer@smartfarm.com", 
            full_name="Farm Operator", 
            password="Password123!", 
            role=UserRole.FARMER
        ),
        UserCreate(
            username="expert", 
            email="expert@smartfarm.com", 
            full_name="Agricultural Expert", 
            password="Password123!", 
            role=UserRole.AGRICULTURAL_EXPERT
        ),
        UserCreate(
            username="viewer", 
            email="viewer@smartfarm.com", 
            full_name="Demo Viewer", 
            password="Password123!", 
            role=UserRole.VIEWER
        ),
    ]

    print("Cleaning up old seed accounts...")
    for user_data in users_to_create:
        async with async_session() as db:
            try:
                await db.execute(delete(User).where(User.username == user_data.username))
                await db.commit()
            except Exception as e:
                await db.rollback()
                print(f"[WARN] Cannot delete {user_data.username} (FK constraints). Updating password to Password123! instead.")
                await db.execute(
                    update(User).where(User.username == user_data.username).values(
                        hashed_password=hash_password("Password123!"), 
                        role=user_data.role
                    )
                )
                await db.commit()

    print("Starting seed users creation...")
    for user_data in users_to_create:
        async with async_session() as db:
            service = AuthService(db)
            try:
                user = await service.register(user_data)
                await db.commit()
                print(f"[OK] Successfully created user: {user.username} (Role: {user.role})")
            except Exception as e:
                await db.rollback()
                print(f"[SKIP] Skipped user {user_data.username}. Error: {str(e)}")

if __name__ == "__main__":
    asyncio.run(seed_users())
