"""
Sync manager for reconciling offline cache with cloud.
"""

import logging
from typing import List

from edge_service.cache.offline_store import OfflineStore

logger = logging.getLogger(__name__)


class SyncManager:
    """Manages synchronization of offline cached data with the cloud."""

    def __init__(self, db_path: str = "cache/offline_data.db") -> None:
        self.store = OfflineStore(db_path)

    async def sync_pending(self) -> int:
        """Sync all pending telemetry records."""
        pending = await self.store.get_pending_telemetry(limit=50)
        if not pending:
            return 0

        synced_ids: List[int] = []
        for record in pending:
            try:
                success = await self._send_to_cloud(record)
                if success:
                    synced_ids.append(record["id"])
            except Exception as e:
                logger.warning(f"Sync failed for record {record['id']}: {e}")
                break

        if synced_ids:
            await self.store.mark_synced(synced_ids)
            logger.info(f"Synced {len(synced_ids)} cached records")

        return len(synced_ids)

    async def _send_to_cloud(self, record: dict) -> bool:
        """Send a cached record to the cloud via MQTT or HTTP."""
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(
                    "http://localhost:8000/api/v1/sensors/data",
                    json={
                        "device_id": str(record["slave_id"]),
                        "farm_id": "default",
                        "recorded_at": record["recorded_at"],
                        **record["data"],
                    },
                )
                return response.status_code < 400
        except Exception:
            return False
