/**
 * @file    main.h
 * @brief   Main header file for Smart Farm STM32 Sensor Node
 * @author  Smart Farm AIoT Team
 * @version 1.0.0
 * @target  STM32F103C8T6 (Blue Pill)
 */

#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f1xx_hal.h"
#include <stdint.h>
#include <stdbool.h>

/* Exported defines ----------------------------------------------------------*/
/* System Configuration */
#define FIRMWARE_VERSION        100     /* 1.00 */
#define SENSOR_READ_INTERVAL_MS 5000   /* Read sensors every 5 seconds */
#define MODBUS_SLAVE_ADDRESS    1       /* Default Modbus slave address */
#define WATCHDOG_TIMEOUT_MS     10000   /* Watchdog timeout */

/* Pin Definitions - Sensor Interfaces */
#define DHT22_GPIO_PORT         GPIOA
#define DHT22_GPIO_PIN          GPIO_PIN_0

#define SOIL_MOISTURE_ADC       ADC_CHANNEL_1   /* PA1 */
#define PH_SENSOR_ADC           ADC_CHANNEL_2   /* PA2 */
#define EC_SENSOR_ADC           ADC_CHANNEL_3   /* PA3 */
#define LIGHT_SENSOR_ADC        ADC_CHANNEL_4   /* PA4 */

/* Pin Definitions - NPK Sensor (RS485 via UART2) */
#define NPK_UART                huart2
#define NPK_DE_GPIO_PORT        GPIOA
#define NPK_DE_GPIO_PIN         GPIO_PIN_8

/* Pin Definitions - Modbus RTU (UART1 to Raspberry Pi) */
#define MODBUS_UART             huart1
#define MODBUS_DE_GPIO_PORT     GPIOB
#define MODBUS_DE_GPIO_PIN      GPIO_PIN_1

/* Pin Definitions - Actuator Outputs */
#define PUMP_GPIO_PORT          GPIOB
#define PUMP_GPIO_PIN           GPIO_PIN_12
#define FAN_GPIO_PORT           GPIOB
#define FAN_GPIO_PIN            GPIO_PIN_13
#define LED_GROW_GPIO_PORT      GPIOB
#define LED_GROW_GPIO_PIN       GPIO_PIN_14
#define VALVE1_GPIO_PORT        GPIOB
#define VALVE1_GPIO_PIN         GPIO_PIN_15
#define VALVE2_GPIO_PORT        GPIOA
#define VALVE2_GPIO_PIN         GPIO_PIN_11
#define HEATER_GPIO_PORT        GPIOA
#define HEATER_GPIO_PIN         GPIO_PIN_12
#define MIST_GPIO_PORT          GPIOB
#define MIST_GPIO_PIN           GPIO_PIN_5

/* Pin Definitions - Status LED */
#define STATUS_LED_GPIO_PORT    GPIOC
#define STATUS_LED_GPIO_PIN     GPIO_PIN_13

/* Exported types ------------------------------------------------------------*/
/**
 * @brief Sensor data structure
 */
typedef struct {
    int16_t  temperature;       /* Temperature x10 (°C) */
    uint16_t humidity;          /* Humidity x10 (%) */
    uint16_t soil_moisture;     /* Soil moisture x10 (%) */
    uint16_t ph;                /* pH x100 */
    uint16_t ec;                /* EC x100 (mS/cm) */
    uint16_t npk_n;             /* Nitrogen (mg/kg) */
    uint16_t npk_p;             /* Phosphorus (mg/kg) */
    uint16_t npk_k;             /* Potassium (mg/kg) */
    uint16_t light;             /* Light intensity (lux) */
    uint16_t device_status;     /* Status bitmap */
    uint16_t firmware_version;  /* Firmware version x100 */
} SensorData_t;

/**
 * @brief Actuator states structure
 */
typedef struct {
    bool pump;
    bool fan;
    bool led_grow;
    bool valve_1;
    bool valve_2;
    bool heater;
    bool mist;
} ActuatorState_t;

/**
 * @brief Device status bitmap
 */
typedef enum {
    STATUS_OK           = 0x0000,
    STATUS_DHT_ERROR    = 0x0001,
    STATUS_SOIL_ERROR   = 0x0002,
    STATUS_PH_ERROR     = 0x0004,
    STATUS_EC_ERROR     = 0x0008,
    STATUS_NPK_ERROR    = 0x0010,
    STATUS_LIGHT_ERROR  = 0x0020,
    STATUS_MODBUS_ERROR = 0x0040,
} DeviceStatus_t;

/* Exported variables --------------------------------------------------------*/
extern UART_HandleTypeDef huart1;
extern UART_HandleTypeDef huart2;
extern ADC_HandleTypeDef  hadc1;
extern TIM_HandleTypeDef  htim2;
extern IWDG_HandleTypeDef hiwdg;

extern SensorData_t     g_sensor_data;
extern ActuatorState_t  g_actuator_state;

/* Exported function prototypes ----------------------------------------------*/
void SystemClock_Config(void);
void Error_Handler(void);

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
