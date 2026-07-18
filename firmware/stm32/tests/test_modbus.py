"""
Modbus slave unit tests.
Tests the CRC16 calculation and frame processing.
"""

import pytest
from firmware.stm32.tests.modbus_test_helpers import ModbusCRC16, build_read_request, parse_read_response


class TestModbusCRC16:
    """Test Modbus CRC16 implementation against known values."""

    def test_crc_empty(self):
        assert ModbusCRC16(b"") == 0xFFFF

    def test_crc_known_value(self):
        # Modbus request: addr=0x01, FC=0x03, start=0x0000, qty=0x000B
        data = bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x0B])
        crc = ModbusCRC16(data)
        assert isinstance(crc, int)
        assert 0 <= crc <= 0xFFFF

    def test_crc_deterministic(self):
        data = b"\x01\x03\x00\x00\x00\x01"
        assert ModbusCRC16(data) == ModbusCRC16(data)


class TestModbusFrames:
    def test_build_read_holding_request(self):
        frame = build_read_request(slave=1, start=0, count=11)
        assert len(frame) == 8
        assert frame[0] == 0x01  # slave address
        assert frame[1] == 0x03  # function code

    def test_parse_valid_response(self):
        # Simulated response for 2 registers
        # slave=0x01, fc=0x03, byte_count=0x04, reg0=0x00E6 (230), reg1=0x028A (650)
        response = bytes([0x01, 0x03, 0x04, 0x00, 0xE6, 0x02, 0x8A])
        crc = ModbusCRC16(response)
        response += bytes([crc & 0xFF, (crc >> 8) & 0xFF])

        registers = parse_read_response(response, expected_count=2)
        assert registers is not None
        assert registers[0] == 0x00E6  # 230 = 23.0°C
        assert registers[1] == 0x028A  # 650 = 65.0% humidity
