"""
Modbus RTU register map for STM32 nodes.
Defines holding register addresses for sensors and coils for actuators.
"""

from enum import IntEnum
from typing import Dict, NamedTuple


class RegisterInfo(NamedTuple):
    """Register metadata."""
    address: int
    name: str
    unit: str
    scale: float  # Multiply raw value by scale to get real value
    data_type: str  # 'uint16', 'int16', 'float32'


class HoldingRegister(IntEnum):
    """Holding register addresses for sensor data (read-only from master)."""
    TEMPERATURE = 0        # Temperature x10 (°C)
    HUMIDITY = 1           # Humidity x10 (%)
    SOIL_MOISTURE = 2      # Soil moisture x10 (%)
    PH = 3                 # pH x100
    EC = 4                 # EC x100 (mS/cm)
    NPK_N = 5              # Nitrogen (mg/kg)
    NPK_P = 6              # Phosphorus (mg/kg)
    NPK_K = 7              # Potassium (mg/kg)
    LIGHT = 8              # Light intensity (lux)
    DEVICE_STATUS = 9      # Device status bitmap
    FIRMWARE_VERSION = 10  # Firmware version x100


class CoilRegister(IntEnum):
    """Coil register addresses for actuator control (read-write)."""
    PUMP = 0           # Water pump on/off
    FAN = 1            # Ventilation fan on/off
    LED_GROW = 2       # LED grow light on/off
    VALVE_1 = 3        # Irrigation valve 1
    VALVE_2 = 4        # Irrigation valve 2
    HEATER = 5         # Heater on/off
    MIST = 6           # Misting system on/off


REGISTER_MAP: Dict[str, RegisterInfo] = {
    "temperature": RegisterInfo(
        address=HoldingRegister.TEMPERATURE,
        name="Temperature", unit="°C", scale=0.1, data_type="int16"
    ),
    "humidity": RegisterInfo(
        address=HoldingRegister.HUMIDITY,
        name="Humidity", unit="%", scale=0.1, data_type="uint16"
    ),
    "soil_moisture": RegisterInfo(
        address=HoldingRegister.SOIL_MOISTURE,
        name="Soil Moisture", unit="%", scale=0.1, data_type="uint16"
    ),
    "ph": RegisterInfo(
        address=HoldingRegister.PH,
        name="pH", unit="", scale=0.01, data_type="uint16"
    ),
    "ec": RegisterInfo(
        address=HoldingRegister.EC,
        name="EC", unit="mS/cm", scale=0.01, data_type="uint16"
    ),
    "npk_n": RegisterInfo(
        address=HoldingRegister.NPK_N,
        name="Nitrogen", unit="mg/kg", scale=1.0, data_type="uint16"
    ),
    "npk_p": RegisterInfo(
        address=HoldingRegister.NPK_P,
        name="Phosphorus", unit="mg/kg", scale=1.0, data_type="uint16"
    ),
    "npk_k": RegisterInfo(
        address=HoldingRegister.NPK_K,
        name="Potassium", unit="mg/kg", scale=1.0, data_type="uint16"
    ),
    "light": RegisterInfo(
        address=HoldingRegister.LIGHT,
        name="Light", unit="lux", scale=1.0, data_type="uint16"
    ),
}

COIL_MAP: Dict[str, int] = {
    "pump": CoilRegister.PUMP,
    "fan": CoilRegister.FAN,
    "led": CoilRegister.LED_GROW,
    "valve_1": CoilRegister.VALVE_1,
    "valve_2": CoilRegister.VALVE_2,
    "heater": CoilRegister.HEATER,
    "mist": CoilRegister.MIST,
}
