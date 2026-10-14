"""
Edge service configuration.
"""

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class EdgeConfig(BaseSettings):
    """Raspberry Pi edge service configuration."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ThingsBoard direct telemetry transport
    thingsboard_host: str = "eu.thingsboard.cloud"
    thingsboard_port: int = 1883
    thingsboard_device_token: str = ""
    thingsboard_use_tls: bool = False
    thingsboard_ca_certs: str = ""
    thingsboard_qos: int = 1

    # Backend API (used for non-telemetry edge events)
    backend_url: str = "http://localhost:8000/api/v1"
    farm_id: str = "00000000-0000-0000-0000-000000000000"
    device_id: str = "00000000-0000-0000-0000-000000000000"
    api_key: str = ""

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
