/**
 * @file    modbus_slave.h
 * @brief   Modbus RTU slave implementation for STM32
 */

#ifndef __MODBUS_SLAVE_H
#define __MODBUS_SLAVE_H

#include "main.h"

/* Modbus Configuration */
#define MODBUS_MAX_FRAME_SIZE   256
#define MODBUS_HOLDING_REG_COUNT 11
#define MODBUS_COIL_COUNT        7

/* Modbus Function Codes */
#define MODBUS_FC_READ_HOLDING  0x03
#define MODBUS_FC_READ_COILS    0x01
#define MODBUS_FC_WRITE_COIL    0x05
#define MODBUS_FC_WRITE_MULTI   0x10

/* Modbus Exception Codes */
#define MODBUS_EX_ILLEGAL_FUNC  0x01
#define MODBUS_EX_ILLEGAL_ADDR  0x02
#define MODBUS_EX_ILLEGAL_VALUE 0x03
#define MODBUS_EX_SLAVE_FAIL    0x04

/**
 * @brief Modbus slave context
 */
typedef struct {
    uint8_t  slave_address;
    uint16_t holding_registers[MODBUS_HOLDING_REG_COUNT];
    uint8_t  coils[MODBUS_COIL_COUNT];
    uint8_t  rx_buffer[MODBUS_MAX_FRAME_SIZE];
    uint8_t  tx_buffer[MODBUS_MAX_FRAME_SIZE];
    uint16_t rx_count;
    bool     frame_ready;
} ModbusContext_t;

/* Public API */
void    Modbus_Init(ModbusContext_t *ctx, uint8_t slave_addr);
void    Modbus_UpdateRegisters(ModbusContext_t *ctx, const SensorData_t *data);
void    Modbus_ProcessFrame(ModbusContext_t *ctx);
void    Modbus_GetCoilStates(const ModbusContext_t *ctx, ActuatorState_t *state);
void    Modbus_RxCallback(ModbusContext_t *ctx, uint8_t byte);

/* CRC16 */
uint16_t Modbus_CRC16(const uint8_t *data, uint16_t length);

#endif /* __MODBUS_SLAVE_H */
