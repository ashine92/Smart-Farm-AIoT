"""
Edge service manager - lifecycle management for all edge subsystems.
"""

import asyncio
import logging
import signal
import sys
from typing import Optional

from edge_service.core.config import EdgeConfig

logger = logging.getLogger(__name__)


class ServiceManager:
    """Manages lifecycle of all edge service components."""

    def __init__(self, config: Optional[EdgeConfig] = None) -> None:

        self.config = config or EdgeConfig()
        self._running = False
        self._tasks: list[asyncio.Task] = []
        from edge_service.cache.offline_store import OfflineStore
        self.offline_store = OfflineStore(self.config.cache_db_path)

    async def start(self) -> None:
        """Start all edge services."""
        logger.info("Starting Edge Service Manager...")
        self._running = True

        # Initialize offline store
        await self.offline_store.initialize()

        # Register signal handlers
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda: asyncio.create_task(self.stop()))
            except NotImplementedError:
                pass  # Windows doesn't support add_signal_handler

        # Start subsystems
        self._tasks = [
            asyncio.create_task(self._run_modbus_polling(), name="modbus"),
            asyncio.create_task(self._run_vision_pipeline(), name="vision"),
            asyncio.create_task(self._run_cache_sync(), name="cache"),
        ]

        logger.info(f"Started {len(self._tasks)} edge service tasks")
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def stop(self) -> None:
        """Stop all edge services gracefully."""
        logger.info("Stopping Edge Service Manager...")
        self._running = False
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        logger.info("Edge Service Manager stopped")

    async def _run_modbus_polling(self) -> None:
        """Poll STM32 nodes via Modbus RTU."""
        from edge_service.modbus.master import ModbusMaster

        master = ModbusMaster(self.config)
        try:
            await master.connect()
            while self._running:
                for slave_id in self.config.modbus_slave_ids:
                    try:
                        data = await master.read_all_registers(slave_id)
                        if data:
                            await self._publish_telemetry(slave_id, data)
                    except Exception as e:
                        logger.warning(f"Modbus read error (slave {slave_id}): {e}")
                await asyncio.sleep(self.config.sensor_poll_interval)
        except asyncio.CancelledError:
            await master.disconnect()
        except Exception as e:
            logger.error(f"Modbus polling error: {e}")

    async def _run_vision_pipeline(self) -> None:
        """Run periodic disease detection."""
        from edge_service.vision.detector import DiseaseDetector
        from edge_service.vision.camera import CameraCapture

        detector = DiseaseDetector(self.config.yolo_model_path, self.config.yolo_confidence)
        camera = CameraCapture(self.config.camera_index)

        try:
            while self._running:
                try:
                    frame = await camera.capture()
                    if frame is not None:
                        results = await detector.detect(frame)
                        if results:
                            await self._publish_detection(results)
                except Exception as e:
                    logger.warning(f"Vision pipeline error: {e}")
                await asyncio.sleep(self.config.capture_interval)
        except asyncio.CancelledError:
            camera.release()

    async def _run_cache_sync(self) -> None:
        """Periodically sync cached data when online."""
        from edge_service.cache.sync_manager import SyncManager

        sync = SyncManager(self.config.cache_db_path)
        # Pass the initialized store
        sync.store = self.offline_store
        
        try:
            while self._running:
                try:
                    await sync.sync_pending()
                except Exception as e:
                    logger.warning(f"Cache sync error: {e}")
                await asyncio.sleep(60)
        except asyncio.CancelledError:
            pass

    async def _publish_telemetry(self, slave_id: int, data: dict) -> None:
        """Publish sensor telemetry via HTTP or cache offline."""
        logger.debug(f"Telemetry from slave {slave_id}: {data}")
        published = False
        import aiohttp
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "device_id": self.config.device_id,
                    "farm_id": self.config.farm_id,
                    **data
                }
                headers = {}
                if self.config.api_key:
                    headers["Authorization"] = f"Bearer {self.config.api_key}"
                    
                async with session.post(f"{self.config.backend_url}/telemetry/", json=payload, headers=headers) as resp:
                    if resp.status in (200, 201):
                        published = True
        except Exception as e:
            logger.warning(f"HTTP Post failed: {e}")
            
        if not published:
            logger.info(f"API offline/failed, caching telemetry for slave {slave_id}")
            await self.offline_store.store_telemetry(slave_id, data)

    async def _publish_detection(self, results: list) -> None:
        """Publish disease detection results via HTTP."""
        logger.info(f"Detection results: {len(results)} findings")
        import aiohttp
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "device_id": self.config.device_id,
                    "farm_id": self.config.farm_id,
                    "detections": results
                }
                headers = {}
                if self.config.api_key:
                    headers["Authorization"] = f"Bearer {self.config.api_key}"
                    
                await session.post(f"{self.config.backend_url}/vision/detect", json=payload, headers=headers)
        except Exception as e:
            logger.warning(f"Failed to post detection: {e}")

    async def _handle_rpc_set_coil(self, params: dict) -> dict:
        """Handle ThingsBoard RPC command to set an actuator coil."""
        from edge_service.modbus.master import ModbusMaster
        
        slave_id = params.get("slave_id", 1)
        coil_name = params.get("coil_name")
        value = params.get("value", False)
        
        if not coil_name:
            return {"error": "coil_name is required"}
            
        master = ModbusMaster(self.config)
        try:
            await master.connect()
            success = await master.write_coil(slave_id, coil_name, value)
            await master.disconnect()
            
            if success:
                logger.info(f"RPC Success: Set {coil_name} to {value} on slave {slave_id}")
                return {"status": "success", "coil": coil_name, "value": value}
            else:
                logger.error(f"RPC Failed: Could not set {coil_name}")
                return {"status": "failed", "error": "Modbus write failed"}
        except Exception as e:
            logger.error(f"RPC Exception: {e}")
            return {"status": "error", "message": str(e)}
