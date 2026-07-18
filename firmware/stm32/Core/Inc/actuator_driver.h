/**
 * @file    actuator_driver.h
 * @brief   Actuator control driver (relay outputs)
 */

#ifndef __ACTUATOR_DRIVER_H
#define __ACTUATOR_DRIVER_H

#include "main.h"

/**
 * @brief Actuator identifiers
 */
typedef enum {
    ACTUATOR_PUMP = 0,
    ACTUATOR_FAN,
    ACTUATOR_LED_GROW,
    ACTUATOR_VALVE_1,
    ACTUATOR_VALVE_2,
    ACTUATOR_HEATER,
    ACTUATOR_MIST,
    ACTUATOR_COUNT
} Actuator_t;

/* Public API */
void Actuator_Init(void);
void Actuator_Set(Actuator_t actuator, bool state);
bool Actuator_Get(Actuator_t actuator);
void Actuator_ApplyState(const ActuatorState_t *state);
void Actuator_AllOff(void);

#endif /* __ACTUATOR_DRIVER_H */
