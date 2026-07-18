/**
 * @file    sensor_driver.c
 * @brief   Sensor driver implementations
 *          DHT22, analog (soil, pH, EC, light), NPK RS485
 */

#include "sensor_driver.h"
#include "main.h"
#include <string.h>

/* Private defines -----------------------------------------------------------*/
#define DHT22_TIMEOUT       1000
#define NPK_FRAME_SIZE      8
#define NPK_RESPONSE_SIZE   11
#define ADC_RESOLUTION       4095.0f
#define ADC_VREF             3.3f

/* Private variables ---------------------------------------------------------*/
static uint8_t npk_tx_buf[NPK_FRAME_SIZE];
static uint8_t npk_rx_buf[NPK_RESPONSE_SIZE];

/* Microsecond delay using TIM2 */
static void delay_us(uint16_t us)
{
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (__HAL_TIM_GET_COUNTER(&htim2) < us);
}

/* DHT22 Implementation ------------------------------------------------------*/

HAL_StatusTypeDef DHT22_Init(void)
{
    /* Pull high and wait for sensor stabilization */
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_SET);
    HAL_Delay(2000);
    return HAL_OK;
}

HAL_StatusTypeDef DHT22_Read(DHT22_Data_t *data)
{
    uint8_t bits[5] = {0};
    uint8_t bit_idx = 0, byte_idx = 0;
    uint32_t timeout;

    data->valid = false;

    /* Send start signal: pull LOW for 1ms, then HIGH for 20-40us */
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_RESET);
    HAL_Delay(1);
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_SET);
    delay_us(30);

    /* Switch to input mode */
    GPIO_InitTypeDef GPIO_InitStruct = {0};
    GPIO_InitStruct.Pin = DHT22_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(DHT22_GPIO_PORT, &GPIO_InitStruct);

    /* Wait for sensor response (LOW 80us + HIGH 80us) */
    timeout = DHT22_TIMEOUT;
    while (HAL_GPIO_ReadPin(DHT22_GPIO_PORT, DHT22_GPIO_PIN) == GPIO_PIN_SET && timeout--);
    if (timeout == 0) goto dht_error;

    timeout = DHT22_TIMEOUT;
    while (HAL_GPIO_ReadPin(DHT22_GPIO_PORT, DHT22_GPIO_PIN) == GPIO_PIN_RESET && timeout--);
    if (timeout == 0) goto dht_error;

    timeout = DHT22_TIMEOUT;
    while (HAL_GPIO_ReadPin(DHT22_GPIO_PORT, DHT22_GPIO_PIN) == GPIO_PIN_SET && timeout--);
    if (timeout == 0) goto dht_error;

    /* Read 40 bits (5 bytes) */
    for (uint8_t i = 0; i < 40; i++)
    {
        /* Wait for LOW to end (50us) */
        timeout = DHT22_TIMEOUT;
        while (HAL_GPIO_ReadPin(DHT22_GPIO_PORT, DHT22_GPIO_PIN) == GPIO_PIN_RESET && timeout--);

        /* Measure HIGH duration */
        __HAL_TIM_SET_COUNTER(&htim2, 0);
        timeout = DHT22_TIMEOUT;
        while (HAL_GPIO_ReadPin(DHT22_GPIO_PORT, DHT22_GPIO_PIN) == GPIO_PIN_SET && timeout--);
        uint16_t duration = __HAL_TIM_GET_COUNTER(&htim2);

        /* HIGH > 40us = bit 1, else bit 0 */
        byte_idx = i / 8;
        bit_idx = 7 - (i % 8);
        if (duration > 40)
            bits[byte_idx] |= (1 << bit_idx);
    }

    /* Switch back to output mode */
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_OD;
    HAL_GPIO_Init(DHT22_GPIO_PORT, &GPIO_InitStruct);
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_SET);

    /* Verify checksum */
    uint8_t checksum = bits[0] + bits[1] + bits[2] + bits[3];
    if (checksum != bits[4]) goto dht_error;

    /* Parse humidity (0.1% resolution) */
    uint16_t raw_humidity = ((uint16_t)bits[0] << 8) | bits[1];
    data->humidity = raw_humidity / 10.0f;

    /* Parse temperature (0.1°C resolution, MSB of bits[2] = sign) */
    uint16_t raw_temp = ((uint16_t)(bits[2] & 0x7F) << 8) | bits[3];
    data->temperature = raw_temp / 10.0f;
    if (bits[2] & 0x80)
        data->temperature = -data->temperature;

    data->valid = true;
    return HAL_OK;

dht_error:
    /* Restore output mode */
    GPIO_InitStruct.Pin = DHT22_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_OD;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(DHT22_GPIO_PORT, &GPIO_InitStruct);
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_SET);
    return HAL_ERROR;
}

/* ADC Implementation --------------------------------------------------------*/

uint16_t ADC_ReadChannel(uint32_t channel)
{
    ADC_ChannelConfTypeDef sConfig = {0};
    sConfig.Channel = channel;
    sConfig.Rank = ADC_REGULAR_RANK_1;
    sConfig.SamplingTime = ADC_SAMPLETIME_239CYCLES_5;
    HAL_ADC_ConfigChannel(&hadc1, &sConfig);

    HAL_ADC_Start(&hadc1);
    if (HAL_ADC_PollForConversion(&hadc1, 100) == HAL_OK)
    {
        uint16_t value = HAL_ADC_GetValue(&hadc1);
        HAL_ADC_Stop(&hadc1);
        return value;
    }
    HAL_ADC_Stop(&hadc1);
    return 0;
}

float SoilMoisture_Read(void)
{
    /* Capacitive soil moisture sensor: higher ADC = drier soil */
    uint16_t raw = ADC_ReadChannel(SOIL_MOISTURE_ADC);
    /* Calibration: dry=3200, wet=1400 → 0-100% */
    float moisture = (3200.0f - (float)raw) / (3200.0f - 1400.0f) * 100.0f;
    if (moisture < 0.0f) moisture = 0.0f;
    if (moisture > 100.0f) moisture = 100.0f;
    return moisture;
}

float PH_Read(void)
{
    /* Analog pH sensor: linear mapping from voltage to pH */
    uint16_t raw = ADC_ReadChannel(PH_SENSOR_ADC);
    float voltage = ((float)raw / ADC_RESOLUTION) * ADC_VREF;
    /* Calibration: pH = 3.5 * voltage - 1.2 (typical for common pH module) */
    float ph = 3.5f * voltage - 1.2f;
    if (ph < 0.0f) ph = 0.0f;
    if (ph > 14.0f) ph = 14.0f;
    return ph;
}

float EC_Read(void)
{
    /* Analog EC sensor: voltage to EC conversion */
    uint16_t raw = ADC_ReadChannel(EC_SENSOR_ADC);
    float voltage = ((float)raw / ADC_RESOLUTION) * ADC_VREF;
    /* EC = voltage * calibration_factor (K=1.0 cell) */
    float ec = voltage * 1.1f;
    if (ec < 0.0f) ec = 0.0f;
    return ec;
}

uint16_t Light_Read(void)
{
    /* BH1750 or LDR via ADC */
    uint16_t raw = ADC_ReadChannel(LIGHT_SENSOR_ADC);
    /* Linear mapping: 0-4095 ADC → 0-65535 lux (simplified) */
    uint32_t lux = ((uint32_t)raw * 65535) / ADC_RESOLUTION;
    return (uint16_t)(lux > 65535 ? 65535 : lux);
}

/* NPK RS485 Implementation --------------------------------------------------*/

HAL_StatusTypeDef NPK_Init(void)
{
    /* DE pin LOW = receive mode by default */
    HAL_GPIO_WritePin(NPK_DE_GPIO_PORT, NPK_DE_GPIO_PIN, GPIO_PIN_RESET);
    return HAL_OK;
}

/**
 * @brief  Read NPK values from RS485 sensor using Modbus RTU
 *         Sensor default address: 0x01
 *         Read holding registers 0x001E-0x0020 (N, P, K)
 */
HAL_StatusTypeDef NPK_Read(NPK_Data_t *data)
{
    data->valid = false;

    /* Build Modbus request: Read holding registers */
    npk_tx_buf[0] = 0x01;   /* Slave address */
    npk_tx_buf[1] = 0x03;   /* Function code: Read holding registers */
    npk_tx_buf[2] = 0x00;   /* Start address high */
    npk_tx_buf[3] = 0x1E;   /* Start address low (0x001E = Nitrogen) */
    npk_tx_buf[4] = 0x00;   /* Quantity high */
    npk_tx_buf[5] = 0x03;   /* Quantity low (3 registers: N, P, K) */

    /* Calculate CRC16 */
    extern uint16_t Modbus_CRC16(const uint8_t *data, uint16_t length);
    uint16_t crc = Modbus_CRC16(npk_tx_buf, 6);
    npk_tx_buf[6] = crc & 0xFF;
    npk_tx_buf[7] = (crc >> 8) & 0xFF;

    /* Enable transmit */
    HAL_GPIO_WritePin(NPK_DE_GPIO_PORT, NPK_DE_GPIO_PIN, GPIO_PIN_SET);
    HAL_UART_Transmit(&NPK_UART, npk_tx_buf, NPK_FRAME_SIZE, 100);

    /* Switch to receive */
    HAL_GPIO_WritePin(NPK_DE_GPIO_PORT, NPK_DE_GPIO_PIN, GPIO_PIN_RESET);
    memset(npk_rx_buf, 0, sizeof(npk_rx_buf));

    /* Wait for response (11 bytes: addr + fc + len + 6 data bytes + 2 CRC) */
    if (HAL_UART_Receive(&NPK_UART, npk_rx_buf, NPK_RESPONSE_SIZE, 500) != HAL_OK)
        return HAL_ERROR;

    /* Verify response */
    if (npk_rx_buf[0] != 0x01 || npk_rx_buf[1] != 0x03 || npk_rx_buf[2] != 0x06)
        return HAL_ERROR;

    /* Verify CRC */
    crc = Modbus_CRC16(npk_rx_buf, 9);
    if (npk_rx_buf[9] != (crc & 0xFF) || npk_rx_buf[10] != ((crc >> 8) & 0xFF))
        return HAL_ERROR;

    /* Parse values */
    data->nitrogen   = ((uint16_t)npk_rx_buf[3] << 8) | npk_rx_buf[4];
    data->phosphorus = ((uint16_t)npk_rx_buf[5] << 8) | npk_rx_buf[6];
    data->potassium  = ((uint16_t)npk_rx_buf[7] << 8) | npk_rx_buf[8];
    data->valid = true;

    return HAL_OK;
}

/* Aggregated sensor read ----------------------------------------------------*/

HAL_StatusTypeDef Sensors_ReadAll(SensorData_t *sensor_data)
{
    uint16_t status = STATUS_OK;

    /* DHT22 - Temperature & Humidity */
    DHT22_Data_t dht;
    if (DHT22_Read(&dht) == HAL_OK && dht.valid)
    {
        sensor_data->temperature = (int16_t)(dht.temperature * 10.0f);
        sensor_data->humidity = (uint16_t)(dht.humidity * 10.0f);
    }
    else
    {
        status |= STATUS_DHT_ERROR;
    }

    /* Soil Moisture */
    float soil = SoilMoisture_Read();
    if (soil >= 0.0f)
    {
        sensor_data->soil_moisture = (uint16_t)(soil * 10.0f);
    }
    else
    {
        status |= STATUS_SOIL_ERROR;
    }

    /* pH */
    float ph = PH_Read();
    sensor_data->ph = (uint16_t)(ph * 100.0f);

    /* EC */
    float ec = EC_Read();
    sensor_data->ec = (uint16_t)(ec * 100.0f);

    /* Light */
    sensor_data->light = Light_Read();

    /* NPK (RS485 - may take longer) */
    NPK_Data_t npk;
    if (NPK_Read(&npk) == HAL_OK && npk.valid)
    {
        sensor_data->npk_n = npk.nitrogen;
        sensor_data->npk_p = npk.phosphorus;
        sensor_data->npk_k = npk.potassium;
    }
    else
    {
        status |= STATUS_NPK_ERROR;
    }

    sensor_data->device_status = status;
    return (status == STATUS_OK) ? HAL_OK : HAL_ERROR;
}
