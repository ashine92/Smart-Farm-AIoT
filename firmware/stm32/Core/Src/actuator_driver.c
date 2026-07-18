/**
 * @file    actuator_driver.c
 * @brief   Actuator control (relay outputs via GPIO)
 */

#include "actuator_driver.h"
#include "main.h"

/* Private types -------------------------------------------------------------*/
typedef struct {
    GPIO_TypeDef *port;
    uint16_t      pin;
} ActuatorPin_t;

/* Pin mapping (must match Actuator_t enum order) */
static const ActuatorPin_t actuator_pins[ACTUATOR_COUNT] = {
    { PUMP_GPIO_PORT,     PUMP_GPIO_PIN     },  /* ACTUATOR_PUMP */
    { FAN_GPIO_PORT,      FAN_GPIO_PIN      },  /* ACTUATOR_FAN */
    { LED_GROW_GPIO_PORT, LED_GROW_GPIO_PIN },  /* ACTUATOR_LED_GROW */
    { VALVE1_GPIO_PORT,   VALVE1_GPIO_PIN   },  /* ACTUATOR_VALVE_1 */
    { VALVE2_GPIO_PORT,   VALVE2_GPIO_PIN   },  /* ACTUATOR_VALVE_2 */
    { HEATER_GPIO_PORT,   HEATER_GPIO_PIN   },  /* ACTUATOR_HEATER */
    { MIST_GPIO_PORT,     MIST_GPIO_PIN     },  /* ACTUATOR_MIST */
};

/* Public API ----------------------------------------------------------------*/

void Actuator_Init(void)
{
    /* All actuators OFF at startup */
    Actuator_AllOff();
}

void Actuator_Set(Actuator_t actuator, bool state)
{
    if (actuator >= ACTUATOR_COUNT) return;

    HAL_GPIO_WritePin(
        actuator_pins[actuator].port,
        actuator_pins[actuator].pin,
        state ? GPIO_PIN_SET : GPIO_PIN_RESET
    );
}

bool Actuator_Get(Actuator_t actuator)
{
    if (actuator >= ACTUATOR_COUNT) return false;

    return HAL_GPIO_ReadPin(
        actuator_pins[actuator].port,
        actuator_pins[actuator].pin
    ) == GPIO_PIN_SET;
}

void Actuator_ApplyState(const ActuatorState_t *state)
{
    Actuator_Set(ACTUATOR_PUMP,     state->pump);
    Actuator_Set(ACTUATOR_FAN,      state->fan);
    Actuator_Set(ACTUATOR_LED_GROW, state->led_grow);
    Actuator_Set(ACTUATOR_VALVE_1,  state->valve_1);
    Actuator_Set(ACTUATOR_VALVE_2,  state->valve_2);
    Actuator_Set(ACTUATOR_HEATER,   state->heater);
    Actuator_Set(ACTUATOR_MIST,     state->mist);
}

void Actuator_AllOff(void)
{
    for (int i = 0; i < ACTUATOR_COUNT; i++)
    {
        Actuator_Set((Actuator_t)i, false);
    }
}
