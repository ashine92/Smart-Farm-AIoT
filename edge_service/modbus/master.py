"""
Modbus RTU Master for communicating with STM32 nodes.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional

from pymodbus.client import AsyncModbusSerialClient
from pymodbus.constants import Endian
from pymodbus.payload import BinaryPayloadDecoder

from edge_service.core.config import EdgeConfig
from edge_service.modbus.register_map import (
    COIL_MAP,
    REGISTER_MAP,
    HoldingRegister,
)

logger = logging.getLogger(__name__)


class ModbusMaster:
    """Modbus RTU master for reading STM32 sensor nodes."""

    def __init__(self, config: EdgeConfig) -> None:
        self.config = config
        self._client: Optional[AsyncModbusSerialClient] = None

    async def connect(self) -> bool:
        """Connect to the Modbus serial port."""
        try:
            self._client = AsyncModbusSerialClient(
                port=self.config.modbus_port,
                baudrate=self.config.modbus_baudrate,
                parity=self.config.modbus_parity,
                stopbits=self.config.modbus_stopbits,
                timeout=self.config.modbus_timeout,
            )
            connected = await self._client.connect()
            if connected:
                logger.info(
                    f"Modbus connected on {self.config.modbus_port} "
                    f"at {self.config.modbus_baudrate} baud"
                )
            else:
                logger.error("Modbus connection failed")
            return connected
        except Exception as e:
            logger.error(f"Modbus connection error: {e}")
            return False

    async def disconnect(self) -> None:
        """Disconnect from the serial port."""
        if self._client:
            self._client.close()
            logger.info("Modbus disconnected")

    async def read_all_registers(
        self, slave_id: int
    ) -> Optional[Dict[str, float]]:
        """Read all sensor registers from a slave device."""
        if not self._client or not self._client.connected:
            logger.warning("Modbus not connected")
            return None

        try:
            # Read 11 holding registers starting from address 0
            result = await self._client.read_holding_registers(
                address=0,
                count=11,
                slave=slave_id,
            )

            if result.isError():
                logger.error(
                    f"Modbus read error (slave {slave_id}): {result}"
                )
                return None

            # Decode register values
            data: Dict[str, float] = {}
            for sensor_name, reg_info in REGISTER_MAP.items():
                raw_value = result.registers[reg_info.address]
                if reg_info.data_type == "int16" and raw_value > 32767:
                    raw_value -= 65536
                data[sensor_name] = round(raw_value * reg_info.scale, 2)

            logger.debug(f"Read from slave {slave_id}: {data}")
            return data

        except Exception as e:
            logger.error(f"Modbus read exception (slave {slave_id}): {e}")
            return None

    async def read_single_register(
        self, slave_id: int, register_name: str
    ) -> Optional[float]:
        """Read a single register from a slave."""
        if register_name not in REGISTER_MAP:
            logger.error(f"Unknown register: {register_name}")
            return None

        reg_info = REGISTER_MAP[register_name]

        try:
            result = await self._client.read_holding_registers(
                address=reg_info.address,
                count=1,
                slave=slave_id,
            )
            if result.isError():
                return None

            raw_value = result.registers[0]
            if reg_info.data_type == "int16" and raw_value > 32767:
                raw_value -= 65536
            return round(raw_value * reg_info.scale, 2)
        except Exception as e:
            logger.error(f"Register read error: {e}")
            return None

    async def write_coil(
        self, slave_id: int, coil_name: str, value: bool
    ) -> bool:
        """Write a coil (actuator control) on a slave."""
        if coil_name not in COIL_MAP:
            logger.error(f"Unknown coil: {coil_name}")
            return False

        address = COIL_MAP[coil_name]

        try:
            result = await self._client.write_coil(
                address=address,
                value=value,
                slave=slave_id,
            )
            if result.isError():
                logger.error(f"Coil write error: {result}")
                return False

            state = "ON" if value else "OFF"
            logger.info(
                f"Set {coil_name} to {state} on slave {slave_id}"
            )
            return True
        except Exception as e:
            logger.error(f"Coil write exception: {e}")
            return False

    async def scan_slaves(
        self, slave_ids: Optional[List[int]] = None
    ) -> Dict[int, bool]:
        """Scan for online slave devices."""
        ids = slave_ids or self.config.modbus_slave_ids
        status: Dict[int, bool] = {}

        for slave_id in ids:
            try:
                result = await self._client.read_holding_registers(
                    address=HoldingRegister.DEVICE_STATUS,
                    count=1,
                    slave=slave_id,
                )
                status[slave_id] = not result.isError()
            except Exception:
                status[slave_id] = False

        return status
