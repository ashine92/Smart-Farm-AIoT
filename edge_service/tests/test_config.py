"""
Tests for Edge Service configuration.
"""

from edge_service.core.config import EdgeConfig


def test_config_defaults():
    config = EdgeConfig()
    assert config.farm_id is not None
    assert config.device_id is not None
    assert config.thingsboard_host == "eu.thingsboard.cloud"
    assert config.thingsboard_port == 1883
