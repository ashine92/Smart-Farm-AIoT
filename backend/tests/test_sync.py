import asyncio
import os
import sys

from app.core.database import async_session_factory
from app.models.knowledge import KnowledgeDocument
from sqlalchemy import select
from pathlib import Path

async def main():
    async with async_session_factory() as session:
        res = await session.execute(select(KnowledgeDocument))
        docs = res.scalars().all()
        print(f"Found {len(docs)} docs in DB")
        base_dir = Path("/knowledge_base")
        for d in docs:
            parts = d.file_path.split("/knowledge_base/")
            dp = base_dir / parts[1] if len(parts) == 2 else None
            exists = dp.exists() if dp else False
            print(f"[{'EXISTS' if exists else 'MISSING'}] {d.title}: {d.file_path} -> {dp}")
            
            if not exists:
                print(f"  -> Should be deleted!")

if __name__ == "__main__":
    asyncio.run(main())
