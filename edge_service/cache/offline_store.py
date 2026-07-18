"""
Offline data cache using SQLite for network resilience.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite

logger = logging.getLogger(__name__)


class OfflineStore:
    """SQLite-based offline data cache for network resilience."""

    def __init__(self, db_path: str = "cache/offline_data.db") -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self) -> None:
        """Create the cache tables if they don't exist."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slave_id INTEGER NOT NULL,
                    data TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    synced INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS command_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slave_id INTEGER NOT NULL,
                    command TEXT NOT NULL,
                    params TEXT NOT NULL,
                    executed INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_telemetry_synced
                ON telemetry_cache(synced)
            """)
            await db.commit()
            logger.info("Offline cache initialized")

    async def store_telemetry(
        self, slave_id: int, data: Dict[str, Any]
    ) -> None:
        """Store telemetry data for later sync."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO telemetry_cache (slave_id, data, recorded_at) VALUES (?, ?, ?)",
                (slave_id, json.dumps(data), datetime.now(timezone.utc).isoformat()),
            )
            await db.commit()

    async def get_pending_telemetry(
        self, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get unsynced telemetry records."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM telemetry_cache WHERE synced = 0 ORDER BY id LIMIT ?",
                (limit,),
            )
            rows = await cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "slave_id": row["slave_id"],
                    "data": json.loads(row["data"]),
                    "recorded_at": row["recorded_at"],
                }
                for row in rows
            ]

    async def mark_synced(self, record_ids: List[int]) -> None:
        """Mark telemetry records as synced."""
        if not record_ids:
            return
        placeholders = ",".join("?" * len(record_ids))
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                f"UPDATE telemetry_cache SET synced = 1 WHERE id IN ({placeholders})",
                record_ids,
            )
            await db.commit()

    async def cleanup_old(self, days: int = 7) -> int:
        """Delete old synced records."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM telemetry_cache WHERE synced = 1 AND created_at < datetime('now', ?)",
                (f"-{days} days",),
            )
            await db.commit()
            return cursor.rowcount or 0
