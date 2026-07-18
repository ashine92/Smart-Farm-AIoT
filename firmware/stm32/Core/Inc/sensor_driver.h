/**
 * @file    sensor_driver.h
 * @brief   Sensor driver interface for all sensors on the node
 */

#ifndef __SENSOR_DRIVER_H
#define __SENSOR_DRIVER_H

#include "main.h"

/* DHT22 Temperature & Humidity Sensor */
typedef struct {
    float temperature;
    float humidity;
    bool  valid;
} DHT22_Data_t;

HAL_StatusTypeDef DHT22_Init(void);
HAL_StatusTypeDef DHT22_Read(DHT22_Data_t *data);

/* Analog Sensors (via ADC) */
uint16_t ADC_ReadChannel(uint32_t channel);
float    SoilMoisture_Read(void);     /* Returns 0-100% */
float    PH_Read(void);               /* Returns 0-14 pH */
float    EC_Read(void);               /* Returns mS/cm */
uint16_t Light_Read(void);            /* Returns lux */

/* NPK Sensor (RS485) */
typedef struct {
    uint16_t nitrogen;      /* mg/kg */
    uint16_t phosphorus;    /* mg/kg */
    uint16_t potassium;     /* mg/kg */
    bool     valid;
} NPK_Data_t;

HAL_StatusTypeDef NPK_Init(void);
HAL_StatusTypeDef NPK_Read(NPK_Data_t *data);

/* Aggregated sensor read */
HAL_StatusTypeDef Sensors_ReadAll(SensorData_t *sensor_data);

#endif /* __SENSOR_DRIVER_H */
