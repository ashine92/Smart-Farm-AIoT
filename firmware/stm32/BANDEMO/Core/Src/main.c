
/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Hệ thống đọc cảm biến đất RS485 (SP3485), SHT30 I2C
  *                   và điều khiển bơm
  *                   - 9 thông số đất: moisture, temp, conductivity, pH,
  *                     nitrogen, phosphorus, potassium, salinity, TDS
  *                   - SP3485: DE/RE nối cứng (không cần GPIO điều khiển)
  *                   - UART1 (PA9/PA10) dùng cho RS485 cảm biến đất
  ******************************************************************************
  */
/* USER CODE END Header */

#include "main.h"
#include <stdio.h>
#include <string.h>



UART_HandleTypeDef huart1;
UART_HandleTypeDef huart3;
I2C_HandleTypeDef hi2c1;

uint8_t pump_status = 0;

/* ===== 9 thông số cảm biến đất ===== */
float soil_moisture    = 0.0f;
float soil_temp        = 0.0f;
float soil_conductivity = 0.0f;
float soil_ph          = 0.0f;
float soil_nitro       = 0.0f;
float soil_phospho     = 0.0f;
float soil_pota        = 0.0f;
float soil_salinity    = 0.0f;
float soil_tds         = 0.0f;

/* ===== Cảm biến SHT30 ===== */
float sht_temp = 0.0f;
float sht_hum  = 0.0f;

/* ===== Cấu hình cảm biến đất Modbus RTU ===== */
#define SOIL_SENSOR_ID        0x02
#define SOIL_SENSOR_REG_COUNT 9

enum SoilRegister {
    REG_MOISTURE = 0,
    REG_TEMPERATURE,
    REG_CONDUCTIVITY,
    REG_PH,
    REG_NITROGEN,
    REG_PHOSPHORUS,
    REG_POTASSIUM,
    REG_SALINITY,
    REG_TDS
};


void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART1_UART_Init(void);
static void MX_USART3_UART_Init(void);
static void MX_I2C1_Init(void);

void Debug_Print(const char *text);
void Read_Soil_Sensor(void);
void Read_SHT30(void);


/* USER CODE BEGIN 0 */

void Debug_Print(const char *text)
{
    HAL_UART_Transmit(&huart3, (uint8_t *)text, strlen(text), 1000);
}

static uint16_t Soil_Sensor_CRC16(const uint8_t *data, uint16_t len)
{
    uint16_t crc = 0xFFFF;

    for (uint16_t pos = 0; pos < len; pos++)
    {
        crc ^= (uint16_t)data[pos];
        for (uint8_t i = 0; i < 8; i++)
        {
            if ((crc & 0x0001U) != 0U)
            {
                crc >>= 1;
                crc ^= 0xA001U;
            }
            else
            {
                crc >>= 1;
            }
        }
    }

    return crc;
}

void Read_Soil_Sensor(void)
{
    uint8_t tx_data[8];
    /* 9 thanh ghi × 2 byte + 5 byte (addr+func+bytecnt+crc) = 23 byte */
    const uint8_t expected_len = (uint8_t)((SOIL_SENSOR_REG_COUNT * 2U) + 5U);
    uint8_t rx_data[23] = {0};
    char dbg[120];

    tx_data[0] = SOIL_SENSOR_ID;
    tx_data[1] = 0x03;
    tx_data[2] = 0x00;
    tx_data[3] = 0x00;
    tx_data[4] = 0x00;
    tx_data[5] = SOIL_SENSOR_REG_COUNT;

    uint16_t crc = Soil_Sensor_CRC16(tx_data, 6);
    tx_data[6] = (uint8_t)(crc & 0xFFU);
    tx_data[7] = (uint8_t)((crc >> 8) & 0xFFU);

    __HAL_UART_CLEAR_OREFLAG(&huart1);
    __HAL_UART_CLEAR_NEFLAG(&huart1);
    __HAL_UART_CLEAR_FEFLAG(&huart1);
    __HAL_UART_CLEAR_PEFLAG(&huart1);
    (void)huart1.Instance->DR;
    huart1.gState    = HAL_UART_STATE_READY;
    huart1.RxState   = HAL_UART_STATE_READY;
    huart1.ErrorCode = HAL_UART_ERROR_NONE;

    HAL_StatusTypeDef tx_st = HAL_UART_Transmit(&huart1, tx_data, 8, 1000);

    uint32_t tick = HAL_GetTick();
    while (__HAL_UART_GET_FLAG(&huart1, UART_FLAG_TC) == RESET)
    {
        if (HAL_GetTick() - tick > 500) break;
    }

    __HAL_UART_CLEAR_OREFLAG(&huart1);
    __HAL_UART_CLEAR_NEFLAG(&huart1);
    __HAL_UART_CLEAR_FEFLAG(&huart1);
    __HAL_UART_CLEAR_PEFLAG(&huart1);
    (void)huart1.Instance->DR;
    huart1.RxState   = HAL_UART_STATE_READY;
    huart1.ErrorCode = HAL_UART_ERROR_NONE;

    HAL_StatusTypeDef last_st = HAL_UART_Receive(&huart1, rx_data, expected_len, 1000);
    uint8_t received = (last_st == HAL_OK) ? expected_len : 0;

    uint32_t sr = huart1.Instance->SR;
    sprintf(dbg, "[RS485] tx=%d rx=%d st=%d SR=0x%04lX\r\n",
            (int)tx_st, received, (int)last_st, sr);
    Debug_Print(dbg);

    if (received > 0)
    {
        Debug_Print("[RS485] RAW: ");
        for (int i = 0; i < received; i++)
        {
            sprintf(dbg, "%02X ", rx_data[i]);
            Debug_Print(dbg);
        }
        Debug_Print("\r\n");
    }

    if (received == expected_len &&
        rx_data[0] == SOIL_SENSOR_ID &&
        rx_data[1] == 0x03 &&
        rx_data[2] == (SOIL_SENSOR_REG_COUNT * 2U))
    {
        uint16_t crc_rx   = (uint16_t)(rx_data[expected_len - 2] | (rx_data[expected_len - 1] << 8));
        uint16_t crc_calc = Soil_Sensor_CRC16(rx_data, (uint16_t)(expected_len - 2U));

        if (crc_rx == crc_calc)
        {
            soil_moisture     = (float)((uint16_t)((rx_data[3]  << 8) | rx_data[4]))  / 10.0f;
            soil_temp         = (float)((int16_t)((rx_data[5]  << 8) | rx_data[6]))  / 10.0f;
            soil_conductivity = (float)((uint16_t)((rx_data[7]  << 8) | rx_data[8]));
            soil_ph           = (float)((uint16_t)((rx_data[9]  << 8) | rx_data[10])) / 10.0f;
            soil_nitro        = (float)((uint16_t)((rx_data[11] << 8) | rx_data[12]));
            soil_phospho      = (float)((uint16_t)((rx_data[13] << 8) | rx_data[14]));
            soil_pota         = (float)((uint16_t)((rx_data[15] << 8) | rx_data[16]));
            soil_salinity     = (float)((uint16_t)((rx_data[17] << 8) | rx_data[18]));
            soil_tds          = (float)((uint16_t)((rx_data[19] << 8) | rx_data[20]));

            sprintf(dbg,
                "[SOIL] moist=%.1f temp=%.1f cond=%.0f pH=%.1f "
                "N=%.0f P=%.0f K=%.0f sal=%.0f TDS=%.0f\r\n",
                soil_moisture, soil_temp, soil_conductivity, soil_ph,
                soil_nitro, soil_phospho, soil_pota, soil_salinity, soil_tds);
            Debug_Print(dbg);
        }
        else
        {
            Debug_Print("[RS485] CRC mismatch\r\n");
        }
    }
    else if (received > 0)
    {
        Debug_Print("[RS485] Invalid response frame\r\n");
    }
    else
    {
        Debug_Print("[RS485] No response from sensor\r\n");
    }
}

/* Đọc cảm biến SHT30 qua I2C */
void Read_SHT30(void)
{
    uint8_t cmd[2] = {0x2C, 0x06};
    uint8_t data[6] = {0};


    if (HAL_I2C_Master_Transmit(&hi2c1, (0x44 << 1), cmd, 2, 100) == HAL_OK)
    {
        HAL_Delay(20);

        
        if (HAL_I2C_Master_Receive(&hi2c1, (0x44 << 1), data, 6, 100) == HAL_OK)
        {
            uint16_t t_raw = (data[0] << 8) | data[1];
            uint16_t h_raw = (data[3] << 8) | data[4];
            
            sht_temp = -45.0f + (175.0f * t_raw / 65535.0f);
            sht_hum = 100.0f * h_raw / 65535.0f;
        }
    }
}

/* USER CODE END 0 */


int main(void)
{
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_USART1_UART_Init();
    MX_USART3_UART_Init();
    MX_I2C1_Init();

    HAL_Delay(500);

    Debug_Print("\r\n========================================\r\n");
    Debug_Print("  SYSTEM STARTING... (SP3485 - 9 params)\r\n");
    Debug_Print("========================================\r\n");

    uint32_t last_sensor_read = 0;
    uint8_t last_btn_state = GPIO_PIN_SET;
    uint32_t last_btn_press = 0;

    char msg[300];

    while (1)
    {

        uint8_t btn_state = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0);
        if (btn_state == GPIO_PIN_RESET && last_btn_state == GPIO_PIN_SET) 
        {
            if (HAL_GetTick() - last_btn_press > 200)
            {
                pump_status = !pump_status;
                

                HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1, pump_status ? GPIO_PIN_SET : GPIO_PIN_RESET);
                HAL_GPIO_WritePin(GPIOA, GPIO_PIN_2, pump_status ? GPIO_PIN_SET : GPIO_PIN_RESET);
                
                last_btn_press = HAL_GetTick();
            }
        }
        last_btn_state = btn_state;

        // 2. Đọc cảm biến định kỳ mỗi 5 phút
        if (HAL_GetTick() - last_sensor_read >= 50000)
        {
            last_sensor_read = HAL_GetTick();

            Read_SHT30();
            Read_Soil_Sensor();

            // Gửi dữ liệu JSON lên ESP32 (9 thông số đất + SHT30 + pump)
            sprintf(msg,
                "{\"moisture\":%.1f,\"temperature\":%.1f,\"conductivity\":%.0f,"
                "\"pH\":%.1f,\"nitrogen\":%.0f,\"phosphorus\":%.0f,"
                "\"potassium\":%.0f,\"salinity\":%.0f,\"TDS\":%.0f,"
                "\"sht_temp\":%.1f,\"sht_hum\":%.1f,\"pump\":%d}\r\n",
                soil_moisture, soil_temp, soil_conductivity,
                soil_ph, soil_nitro, soil_phospho,
                soil_pota, soil_salinity, soil_tds,
                sht_temp, sht_hum, pump_status);
            Debug_Print(msg);
        }
        
        HAL_Delay(10);
    }
}


void SystemClock_Config(void)
{
    RCC_OscInitTypeDef RCC_OscInitStruct = {0};
    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    RCC_OscInitStruct.HSEState = RCC_HSE_ON;
    RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
    RCC_OscInitStruct.HSIState = RCC_HSI_ON;
    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
    RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;

    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
    {
        Error_Handler();
    }

    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_I2C1_Init(void)
{
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c1.Init.OwnAddress2 = 0;
    hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    if (HAL_I2C_Init(&hi2c1) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_USART1_UART_Init(void)
{
    huart1.Instance = USART1;
    huart1.Init.BaudRate = 4800;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;

    if (HAL_UART_Init(&huart1) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_USART3_UART_Init(void)
{
    huart3.Instance = USART3;
    huart3.Init.BaudRate = 115200;
    huart3.Init.WordLength = UART_WORDLENGTH_8B;
    huart3.Init.StopBits = UART_STOPBITS_1;
    huart3.Init.Parity = UART_PARITY_NONE;
    huart3.Init.Mode = UART_MODE_TX_RX;
    huart3.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart3.Init.OverSampling = UART_OVERSAMPLING_16;

    if (HAL_UART_Init(&huart3) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1 | GPIO_PIN_2, GPIO_PIN_RESET);

    /* PA0: Nút bấm (Input Pull-up) */
    GPIO_InitStruct.Pin = GPIO_PIN_0;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

    /* PA1, PA2: Output (LED + Relay) */
    GPIO_InitStruct.Pin = GPIO_PIN_1 | GPIO_PIN_2;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);
}

void Error_Handler(void)
{
    __disable_irq();
    while (1) {}
}


#ifdef USE_FULL_ASSERT

void assert_failed(
    uint8_t *file,
    uint32_t line
)
{
    /*
     * User can add implementation here.
     */
}

#endif
