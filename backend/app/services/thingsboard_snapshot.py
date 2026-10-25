"""Persist ThingsBoard history as timestamped JSON documents for RAG."""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.core.database import get_session_context
from app.services.telemetry_service import _thingsboard_history, resolve_active_thingsboard_device

logger = logging.getLogger(__name__)


class ThingsBoardSnapshotService:
    """Build local, searchable telemetry snapshots without becoming a data source."""

    def __init__(self) -> None:
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._run(), name="thingsboard-snapshot")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        settings = get_settings()
        while self._running:
            try:
                await self.write_snapshot()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("ThingsBoard snapshot failed")
            await asyncio.sleep(settings.thingsboard_snapshot_interval_seconds)

    async def write_snapshot(self) -> Path | None:
        settings = get_settings()
        collected_at = datetime.now(timezone.utc)
        start = collected_at - timedelta(hours=settings.thingsboard_snapshot_hours)

        async with get_session_context() as db:
            active_device = await resolve_active_thingsboard_device(db)

        target_device_id = active_device["device_id"] if active_device else settings.thingsboard_device_id
        items = await _thingsboard_history(start, collected_at, settings.thingsboard_snapshot_limit, device_id=target_device_id)
        if items is None:
            logger.warning("Skipping snapshot because ThingsBoard history is unavailable for device %s", target_device_id)
            return None

        directory = Path(settings.telemetry_snapshot_dir)
        directory.mkdir(parents=True, exist_ok=True)
        snapshot = {
            "label": "thingsboard_telemetry_snapshot",
            "source": "thingsboard",
            "collected_at": collected_at.isoformat(),
            "window": {"from": start.isoformat(), "to": collected_at.isoformat()},
            "device_id": target_device_id,
            "telemetry": items,
        }
        filename = f"telemetry_{collected_at.strftime('%Y%m%dT%H%M%SZ')}.json"
        target = directory / filename
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(snapshot, ensure_ascii=True, indent=2), encoding="utf-8")
        temporary.replace(target)
        logger.info("Wrote ThingsBoard telemetry snapshot: %s", target)
        return target


thingsboard_snapshot_service = ThingsBoardSnapshotService()
