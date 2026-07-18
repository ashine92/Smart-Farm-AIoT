"""
Device repository – queries for Device entities.
"""

import uuid
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.device import Device
from app.models.enums import DeviceStatus, DeviceType
from app.repositories.base import BaseRepository


class DeviceRepository(BaseRepository[Device]):
    """Repository for Device model."""

    model = Device

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        device_type: Optional[DeviceType] = None,
        status: Optional[DeviceStatus] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Device]:
        """List devices for a farm with optional type/status filter."""
        stmt = select(Device).where(Device.farm_id == farm_id)
        if device_type is not None:
            stmt = stmt.where(Device.device_type == device_type)
        if status is not None:
            stmt = stmt.where(Device.status == status)
        stmt = stmt.order_by(Device.name).offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_by_thingsboard_id(
        self, tb_id: str,
    ) -> Optional[Device]:
        """Look up a device by its ThingsBoard device ID."""
        result = await self.db.execute(
            select(Device).where(Device.thingsboard_id == tb_id),
        )
        return result.scalars().first()

    async def get_by_modbus_slave(
        self, farm_id: uuid.UUID, slave_id: int,
    ) -> Optional[Device]:
        """Look up a device by farm + Modbus slave address."""
        result = await self.db.execute(
            select(Device).where(
                Device.farm_id == farm_id,
                Device.modbus_slave_id == slave_id,
            ),
        )
        return result.scalars().first()
