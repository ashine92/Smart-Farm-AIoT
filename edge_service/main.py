"""
Edge service entry point.
"""

import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Main entry point for the edge service."""
    from edge_service.core.config import EdgeConfig
    from edge_service.core.service_manager import ServiceManager

    config = EdgeConfig()
    manager = ServiceManager(config)

    logger.info("=" * 50)
    logger.info("Smart Farm AIoT - Edge Service")
    logger.info("=" * 50)
    logger.info(f"Modbus port: {config.modbus_port}")
    logger.info(f"MQTT broker: {config.mqtt_broker_host}:{config.mqtt_broker_port}")
    logger.info(f"Slave IDs: {config.modbus_slave_ids}")
    logger.info("=" * 50)

    await manager.start()


if __name__ == "__main__":
    asyncio.run(main())
