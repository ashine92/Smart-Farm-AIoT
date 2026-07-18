"""
Tests for Edge Service configuration.
"""

from edge_service.core.config import get_config


def test_config_defaults():
    config = get_config()
    assert config.farm_id is not None
    assert config.device_id is not None
    assert config.mqtt_broker_host == "localhost"
    assert config.mqtt_broker_port == 1883
