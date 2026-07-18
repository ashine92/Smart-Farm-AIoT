/**
 * @file    modbus_slave.c
 * @brief   Modbus RTU slave implementation
 *          Supports: FC03 (Read Holding), FC01 (Read Coils), FC05 (Write Coil)
 */

#include "modbus_slave.h"
#include "main.h"
#include <string.h>

/* Private variables ---------------------------------------------------------*/
static volatile uint32_t s_last_rx_tick = 0;

/* CRC16 lookup table (Modbus standard polynomial 0xA001) */
static const uint16_t crc16_table[256] = {
    0x0000, 0xC0C1, 0xC181, 0x0140, 0xC301, 0x03C0, 0x0280, 0xC241,
    0xC601, 0x06C0, 0x0780, 0xC741, 0x0500, 0xC5C1, 0xC481, 0x0440,
    0xCC01, 0x0CC0, 0x0D80, 0xCD41, 0x0F00, 0xCFC1, 0xCE81, 0x0E40,
    0x0A00, 0xCAC1, 0xCB81, 0x0B40, 0xC901, 0x09C0, 0x0880, 0xC841,
    0xD801, 0x18C0, 0x1980, 0xD941, 0x1B00, 0xDBC1, 0xDA81, 0x1A40,
    0x1E00, 0xDEC1, 0xDF81, 0x1F40, 0xDD01, 0x1DC0, 0x1C80, 0xDC41,
    0x1400, 0xD4C1, 0xD581, 0x1540, 0xD701, 0x17C0, 0x1680, 0xD641,
    0xD201, 0x12C0, 0x1380, 0xD341, 0x1100, 0xD1C1, 0xD081, 0x1040,
    0xF001, 0x30C0, 0x3180, 0xF141, 0x3300, 0xF3C1, 0xF281, 0x3240,
    0x3600, 0xF6C1, 0xF781, 0x3740, 0xF501, 0x35C0, 0x3480, 0xF441,
    0x3C00, 0xFCC1, 0xFD81, 0x3D40, 0xFF01, 0x3FC0, 0x3E80, 0xFE41,
    0xFA01, 0x3AC0, 0x3B80, 0xFB41, 0x3900, 0xF9C1, 0xF881, 0x3840,
    0x2800, 0xE8C1, 0xE981, 0x2940, 0xEB01, 0x2BC0, 0x2A80, 0xEA41,
    0xEE01, 0x2EC0, 0x2F80, 0xEF41, 0x2D00, 0xEDC1, 0xEC81, 0x2C40,
    0xE401, 0x24C0, 0x2580, 0xE541, 0x2700, 0xE7C1, 0xE681, 0x2640,
    0x2200, 0xE2C1, 0xE381, 0x2340, 0xE101, 0x21C0, 0x2080, 0xE041,
    0xA001, 0x60C0, 0x6180, 0xA141, 0x6300, 0xA3C1, 0xA281, 0x6240,
    0x6600, 0xA6C1, 0xA781, 0x6740, 0xA501, 0x65C0, 0x6480, 0xA441,
    0x6C00, 0xACC1, 0xAD81, 0x6D40, 0xAF01, 0x6FC0, 0x6E80, 0xAE41,
    0xAA01, 0x6AC0, 0x6B80, 0xAB41, 0x6900, 0xA9C1, 0xA881, 0x6840,
    0x7800, 0xB8C1, 0xB981, 0x7940, 0xBB01, 0x7BC0, 0x7A80, 0xBA41,
    0xBE01, 0x7EC0, 0x7F80, 0xBF41, 0x7D00, 0xBDC1, 0xBC81, 0x7C40,
    0xB401, 0x74C0, 0x7580, 0xB541, 0x7700, 0xB7C1, 0xB681, 0x7640,
    0x7200, 0xB2C1, 0xB381, 0x7340, 0xB101, 0x71C0, 0x7080, 0xB041,
    0x5000, 0x90C1, 0x9181, 0x5140, 0x9301, 0x53C0, 0x5280, 0x9241,
    0x9601, 0x56C0, 0x5780, 0x9741, 0x5500, 0x95C1, 0x9481, 0x5440,
    0x9C01, 0x5CC0, 0x5D80, 0x9D41, 0x5F00, 0x9FC1, 0x9E81, 0x5E40,
    0x5A00, 0x9AC1, 0x9B81, 0x5B40, 0x9901, 0x59C0, 0x5880, 0x9841,
    0x8801, 0x48C0, 0x4980, 0x8941, 0x4B00, 0x8BC1, 0x8A81, 0x4A40,
    0x4E00, 0x8EC1, 0x8F81, 0x4F40, 0x8D01, 0x4DC0, 0x4C80, 0x8C41,
    0x4400, 0x84C1, 0x8581, 0x4540, 0x8701, 0x47C0, 0x4680, 0x8641,
    0x8201, 0x42C0, 0x4380, 0x8341, 0x4100, 0x81C1, 0x8081, 0x4040,
};

/* CRC16 Calculation ---------------------------------------------------------*/

uint16_t Modbus_CRC16(const uint8_t *data, uint16_t length)
{
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < length; i++)
    {
        uint8_t idx = (crc ^ data[i]) & 0xFF;
        crc = (crc >> 8) ^ crc16_table[idx];
    }
    return crc;
}

/* Modbus Initialization -----------------------------------------------------*/

void Modbus_Init(ModbusContext_t *ctx, uint8_t slave_addr)
{
    memset(ctx, 0, sizeof(ModbusContext_t));
    ctx->slave_address = slave_addr;
    ctx->frame_ready = false;
}

/* Update Holding Registers with Sensor Data ---------------------------------*/

void Modbus_UpdateRegisters(ModbusContext_t *ctx, const SensorData_t *data)
{
    ctx->holding_registers[0]  = (uint16_t)data->temperature;
    ctx->holding_registers[1]  = data->humidity;
    ctx->holding_registers[2]  = data->soil_moisture;
    ctx->holding_registers[3]  = data->ph;
    ctx->holding_registers[4]  = data->ec;
    ctx->holding_registers[5]  = data->npk_n;
    ctx->holding_registers[6]  = data->npk_p;
    ctx->holding_registers[7]  = data->npk_k;
    ctx->holding_registers[8]  = data->light;
    ctx->holding_registers[9]  = data->device_status;
    ctx->holding_registers[10] = data->firmware_version;
}

/* Get Coil States -----------------------------------------------------------*/

void Modbus_GetCoilStates(const ModbusContext_t *ctx, ActuatorState_t *state)
{
    state->pump     = ctx->coils[0];
    state->fan      = ctx->coils[1];
    state->led_grow = ctx->coils[2];
    state->valve_1  = ctx->coils[3];
    state->valve_2  = ctx->coils[4];
    state->heater   = ctx->coils[5];
    state->mist     = ctx->coils[6];
}

/* Frame Reception Callback --------------------------------------------------*/

void Modbus_RxCallback(ModbusContext_t *ctx, uint8_t byte)
{
    uint32_t now = HAL_GetTick();

    /* Detect frame boundary: 3.5 character gap at 9600 baud ≈ 4ms */
    if (now - s_last_rx_tick > 4)
    {
        ctx->rx_count = 0;
    }
    s_last_rx_tick = now;

    if (ctx->rx_count < MODBUS_MAX_FRAME_SIZE)
    {
        ctx->rx_buffer[ctx->rx_count++] = byte;
    }

    /* Minimum frame: addr(1) + fc(1) + data(2+) + crc(2) = 6 bytes */
    if (ctx->rx_count >= 6)
    {
        /* Simple heuristic: if no new byte in 2ms, frame is complete */
        /* This is handled by the gap detection above */
        ctx->frame_ready = true;
    }
}

/* Process Received Modbus Frame ---------------------------------------------*/

void Modbus_ProcessFrame(ModbusContext_t *ctx)
{
    ctx->frame_ready = false;

    if (ctx->rx_count < 6) return;

    /* Check slave address */
    if (ctx->rx_buffer[0] != ctx->slave_address) {
        ctx->rx_count = 0;
        return;
    }

    /* Verify CRC */
    uint16_t received_crc = ((uint16_t)ctx->rx_buffer[ctx->rx_count - 1] << 8)
                          | ctx->rx_buffer[ctx->rx_count - 2];
    uint16_t calc_crc = Modbus_CRC16(ctx->rx_buffer, ctx->rx_count - 2);
    if (received_crc != calc_crc) {
        ctx->rx_count = 0;
        return;
    }

    uint8_t fc = ctx->rx_buffer[1];
    uint16_t tx_len = 0;

    switch (fc)
    {
    case MODBUS_FC_READ_HOLDING:
    {
        uint16_t start_addr = ((uint16_t)ctx->rx_buffer[2] << 8) | ctx->rx_buffer[3];
        uint16_t quantity   = ((uint16_t)ctx->rx_buffer[4] << 8) | ctx->rx_buffer[5];

        if (start_addr + quantity > MODBUS_HOLDING_REG_COUNT) {
            /* Exception: illegal data address */
            ctx->tx_buffer[0] = ctx->slave_address;
            ctx->tx_buffer[1] = fc | 0x80;
            ctx->tx_buffer[2] = MODBUS_EX_ILLEGAL_ADDR;
            tx_len = 3;
            break;
        }

        ctx->tx_buffer[0] = ctx->slave_address;
        ctx->tx_buffer[1] = fc;
        ctx->tx_buffer[2] = (uint8_t)(quantity * 2);
        for (uint16_t i = 0; i < quantity; i++) {
            ctx->tx_buffer[3 + i * 2]     = (ctx->holding_registers[start_addr + i] >> 8) & 0xFF;
            ctx->tx_buffer[3 + i * 2 + 1] = ctx->holding_registers[start_addr + i] & 0xFF;
        }
        tx_len = 3 + quantity * 2;
        break;
    }

    case MODBUS_FC_READ_COILS:
    {
        uint16_t start_addr = ((uint16_t)ctx->rx_buffer[2] << 8) | ctx->rx_buffer[3];
        uint16_t quantity   = ((uint16_t)ctx->rx_buffer[4] << 8) | ctx->rx_buffer[5];

        if (start_addr + quantity > MODBUS_COIL_COUNT) {
            ctx->tx_buffer[0] = ctx->slave_address;
            ctx->tx_buffer[1] = fc | 0x80;
            ctx->tx_buffer[2] = MODBUS_EX_ILLEGAL_ADDR;
            tx_len = 3;
            break;
        }

        uint8_t byte_count = (quantity + 7) / 8;
        ctx->tx_buffer[0] = ctx->slave_address;
        ctx->tx_buffer[1] = fc;
        ctx->tx_buffer[2] = byte_count;
        memset(&ctx->tx_buffer[3], 0, byte_count);

        for (uint16_t i = 0; i < quantity; i++) {
            if (ctx->coils[start_addr + i]) {
                ctx->tx_buffer[3 + i / 8] |= (1 << (i % 8));
            }
        }
        tx_len = 3 + byte_count;
        break;
    }

    case MODBUS_FC_WRITE_COIL:
    {
        uint16_t coil_addr = ((uint16_t)ctx->rx_buffer[2] << 8) | ctx->rx_buffer[3];
        uint16_t coil_val  = ((uint16_t)ctx->rx_buffer[4] << 8) | ctx->rx_buffer[5];

        if (coil_addr >= MODBUS_COIL_COUNT) {
            ctx->tx_buffer[0] = ctx->slave_address;
            ctx->tx_buffer[1] = fc | 0x80;
            ctx->tx_buffer[2] = MODBUS_EX_ILLEGAL_ADDR;
            tx_len = 3;
            break;
        }

        ctx->coils[coil_addr] = (coil_val == 0xFF00) ? 1 : 0;

        /* Echo request as response */
        memcpy(ctx->tx_buffer, ctx->rx_buffer, 6);
        tx_len = 6;
        break;
    }

    default:
        ctx->tx_buffer[0] = ctx->slave_address;
        ctx->tx_buffer[1] = fc | 0x80;
        ctx->tx_buffer[2] = MODBUS_EX_ILLEGAL_FUNC;
        tx_len = 3;
        break;
    }

    /* Append CRC and transmit */
    uint16_t crc = Modbus_CRC16(ctx->tx_buffer, tx_len);
    ctx->tx_buffer[tx_len++] = crc & 0xFF;
    ctx->tx_buffer[tx_len++] = (crc >> 8) & 0xFF;

    /* Enable RS485 transmit */
    HAL_GPIO_WritePin(MODBUS_DE_GPIO_PORT, MODBUS_DE_GPIO_PIN, GPIO_PIN_SET);
    HAL_UART_Transmit(&MODBUS_UART, ctx->tx_buffer, tx_len, 100);
    HAL_GPIO_WritePin(MODBUS_DE_GPIO_PORT, MODBUS_DE_GPIO_PIN, GPIO_PIN_RESET);

    ctx->rx_count = 0;
}
