"""
Edge service configuration.
"""

import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class EdgeConfig(BaseSettings):
    """Raspberry Pi edge service configuration."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # MQTT
    mqtt_broker_host: str = "localhost"
    mqtt_broker_port: int = 1883
    mqtt_username: str = "smartfarm"
    mqtt_password: str = "smartfarm_mqtt"
    mqtt_client_id: str = "edge_rpi_01"

    # Modbus
    modbus_port: str = "/dev/ttyUSB0"
    modbus_baudrate: int = 9600
    modbus_parity: str = "N"
    modbus_stopbits: int = 1
    modbus_timeout: float = 1.0
    modbus_slave_ids: list[int] = [1, 2, 3]

    # Camera
    camera_index: int = 0
    camera_resolution_w: int = 640
    camera_resolution_h: int = 480
    capture_interval: int = 300  # seconds

    # YOLO
    yolo_model_path: str = "models/yolov8n_pineapple.onnx"
    yolo_confidence: float = 0.5

    # Voice
    vosk_model_path: str = "models/vosk-model-small-en-us"
    tts_rate: int = 150

    # Cache
    cache_db_path: str = "cache/offline_data.db"
    cache_max_records: int = 10000

    # Polling intervals (seconds)
    sensor_poll_interval: int = 30
    device_status_interval: int = 60

    # Topics
    telemetry_topic: str = "v1/devices/me/telemetry"
    attributes_topic: str = "v1/devices/me/attributes"
    rpc_topic: str = "v1/devices/me/rpc/request/+"
