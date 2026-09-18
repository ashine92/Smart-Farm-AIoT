#!/usr/bin/env python
"""
CLI script to inspect Agent Memories for debugging.
"""

import argparse
import asyncio
import uuid
import sys
import os

# Ensure app path is available
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.core.database import get_session_context
from app.memory.models import AgentMemory
from app.memory.repository import MemoryRepository

async def main():
    parser = argparse.ArgumentParser(description="Inspect Agent Memories")
    parser.add_argument("--user-id", type=str, required=True, help="User UUID")
    parser.add_argument("--farm-id", type=str, help="Optional Farm UUID")
    parser.add_argument("--status", type=str, default="active", help="Memory status filter (default: active)")
    
    args = parser.parse_args()
    
    try:
        user_uuid = uuid.UUID(args.user_id)
        farm_uuid = uuid.UUID(args.farm_id) if args.farm_id else None
    except ValueError as e:
        print(f"Invalid UUID: {e}")
        return

    async with get_session_context() as db:
        stmt = select(AgentMemory).where(AgentMemory.user_id == user_uuid)
        
        if farm_uuid:
            stmt = stmt.where(AgentMemory.farm_id == farm_uuid)
            
        if args.status and args.status != "all":
            stmt = stmt.where(AgentMemory.status == args.status)
            
        stmt = stmt.order_by(AgentMemory.updated_at.desc())
        
        result = await db.execute(stmt)
        memories = result.scalars().all()
        
        if not memories:
            print("No memories found.")
            return
            
        print(f"--- Memories for User {user_uuid} ---")
        for m in memories:
            farm_str = str(m.farm_id) if m.farm_id else "GLOBAL"
            print(f"[{m.memory_type}] {m.subject} = {m.content}")
            print(f"    Status: {m.status} | Farm: {farm_str} | Conf: {m.confidence:.2f}")
            print(f"    Source Excerpt: {m.source_excerpt}")
            print("-" * 50)

if __name__ == "__main__":
    asyncio.run(main())
