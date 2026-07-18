/**
 * @file    main.c
 * @brief   Main application for Smart Farm STM32 Sensor Node
 * @target  STM32F103C8T6 (Blue Pill)
 *
 * Application flow:
 * 1. Initialize peripherals (GPIO, ADC, UART, Timer)
 * 2. Initialize Modbus slave
 * 3. Main loop: read sensors → update registers → process Modbus → control actuators
 */

#include "main.h"
#include "sensor_driver.h"
#include "modbus_slave.h"
#include "actuator_driver.h"

/* Private variables ---------------------------------------------------------*/
UART_HandleTypeDef huart1;   /* Modbus to RPi */
UART_HandleTypeDef huart2;   /* NPK RS485 */
ADC_HandleTypeDef  hadc1;    /* Analog sensors */
TIM_HandleTypeDef  htim2;    /* System timer */
IWDG_HandleTypeDef hiwdg;    /* Independent watchdog */

SensorData_t       g_sensor_data;
ActuatorState_t    g_actuator_state;
ModbusContext_t    g_modbus_ctx;

static volatile uint32_t s_last_sensor_read = 0;
static volatile uint8_t  s_uart1_rx_byte;

/* Private function prototypes -----------------------------------------------*/
static void MX_GPIO_Init(void);
static void MX_ADC1_Init(void);
static void MX_USART1_UART_Init(void);
static void MX_USART2_UART_Init(void);
static void MX_TIM2_Init(void);
static void MX_IWDG_Init(void);
static void StatusLED_Toggle(void);

/* Main ----------------------------------------------------------------------*/
int main(void)
{
    /* Reset of all peripherals, Initializes the Flash interface and Systick */
    HAL_Init();
    SystemClock_Config();

    /* Initialize peripherals */
    MX_GPIO_Init();
    MX_ADC1_Init();
    MX_USART1_UART_Init();
    MX_USART2_UART_Init();
    MX_TIM2_Init();
    MX_IWDG_Init();

    /* Initialize application modules */
    Actuator_Init();
    Modbus_Init(&g_modbus_ctx, MODBUS_SLAVE_ADDRESS);
    DHT22_Init();
    NPK_Init();

    /* Start UART1 reception (Modbus) in interrupt mode */
    HAL_UART_Receive_IT(&huart1, (uint8_t *)&s_uart1_rx_byte, 1);

    /* Initialize firmware version */
    g_sensor_data.firmware_version = FIRMWARE_VERSION;
    g_sensor_data.device_status = STATUS_OK;

    /* Main loop */
    while (1)
    {
        uint32_t now = HAL_GetTick();

        /* Periodic sensor reading */
        if (now - s_last_sensor_read >= SENSOR_READ_INTERVAL_MS)
        {
            s_last_sensor_read = now;

            /* Read all sensors */
            if (Sensors_ReadAll(&g_sensor_data) != HAL_OK)
            {
                /* Individual sensor errors are tracked in device_status */
                StatusLED_Toggle();
            }

            /* Update Modbus holding registers with sensor data */
            Modbus_UpdateRegisters(&g_modbus_ctx, &g_sensor_data);
        }

        /* Process Modbus frames */
        if (g_modbus_ctx.frame_ready)
        {
            Modbus_ProcessFrame(&g_modbus_ctx);

            /* If coils were written, update actuator states */
            Modbus_GetCoilStates(&g_modbus_ctx, &g_actuator_state);
            Actuator_ApplyState(&g_actuator_state);
        }

        /* Refresh watchdog */
        HAL_IWDG_Refresh(&hiwdg);
    }
}

/* UART Receive Callback -----------------------------------------------------*/
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1)
    {
        Modbus_RxCallback(&g_modbus_ctx, s_uart1_rx_byte);
        HAL_UART_Receive_IT(&huart1, (uint8_t *)&s_uart1_rx_byte, 1);
    }
}

/* Peripheral Initialization Functions ---------------------------------------*/

/**
 * @brief System Clock Configuration
 * HSE (8 MHz) → PLL → SYSCLK = 72 MHz
 */
void SystemClock_Config(void)
{
    RCC_OscInitTypeDef RCC_OscInitStruct = {0};
    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};
    RCC_PeriphCLKInitTypeDef PeriphClkInit = {0};

    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE | RCC_OSCILLATORTYPE_LSI;
    RCC_OscInitStruct.HSEState = RCC_HSE_ON;
    RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
    RCC_OscInitStruct.LSIState = RCC_LSI_ON;
    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
    RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;
    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();

    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK
                                | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK) Error_Handler();

    PeriphClkInit.PeriphClockSelection = RCC_PERIPHCLK_ADC;
    PeriphClkInit.AdcClockSelection = RCC_ADCPCLK2_DIV6;
    if (HAL_RCCEx_PeriphCLKConfig(&PeriphClkInit) != HAL_OK) Error_Handler();
}

static void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    /* Status LED (PC13) */
    GPIO_InitStruct.Pin = STATUS_LED_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(STATUS_LED_GPIO_PORT, &GPIO_InitStruct);

    /* RS485 DE pins */
    GPIO_InitStruct.Pin = NPK_DE_GPIO_PIN;
    HAL_GPIO_Init(NPK_DE_GPIO_PORT, &GPIO_InitStruct);

    GPIO_InitStruct.Pin = MODBUS_DE_GPIO_PIN;
    HAL_GPIO_Init(MODBUS_DE_GPIO_PORT, &GPIO_InitStruct);

    /* Actuator outputs */
    GPIO_InitStruct.Pin = PUMP_GPIO_PIN | FAN_GPIO_PIN | LED_GROW_GPIO_PIN | VALVE1_GPIO_PIN;
    HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

    GPIO_InitStruct.Pin = VALVE2_GPIO_PIN | HEATER_GPIO_PIN;
    HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

    GPIO_InitStruct.Pin = MIST_GPIO_PIN;
    HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

    /* DHT22 data pin (initially output) */
    GPIO_InitStruct.Pin = DHT22_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_OD;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(DHT22_GPIO_PORT, &GPIO_InitStruct);
    HAL_GPIO_WritePin(DHT22_GPIO_PORT, DHT22_GPIO_PIN, GPIO_PIN_SET);
}

static void MX_ADC1_Init(void)
{
    __HAL_RCC_ADC1_CLK_ENABLE();

    hadc1.Instance = ADC1;
    hadc1.Init.ScanConvMode = ADC_SCAN_DISABLE;
    hadc1.Init.ContinuousConvMode = DISABLE;
    hadc1.Init.DiscontinuousConvMode = DISABLE;
    hadc1.Init.ExternalTrigConv = ADC_SOFTWARE_START;
    hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
    hadc1.Init.NbrOfConversion = 1;
    if (HAL_ADC_Init(&hadc1) != HAL_OK) Error_Handler();

    /* Calibrate ADC */
    HAL_ADCEx_Calibration_Start(&hadc1);
}

static void MX_USART1_UART_Init(void)
{
    __HAL_RCC_USART1_CLK_ENABLE();

    huart1.Instance = USART1;
    huart1.Init.BaudRate = 9600;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&huart1) != HAL_OK) Error_Handler();

    HAL_NVIC_SetPriority(USART1_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
}

static void MX_USART2_UART_Init(void)
{
    __HAL_RCC_USART2_CLK_ENABLE();

    huart2.Instance = USART2;
    huart2.Init.BaudRate = 9600;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&huart2) != HAL_OK) Error_Handler();
}

static void MX_TIM2_Init(void)
{
    __HAL_RCC_TIM2_CLK_ENABLE();

    htim2.Instance = TIM2;
    htim2.Init.Prescaler = 71;       /* 72 MHz / 72 = 1 MHz */
    htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim2.Init.Period = 0xFFFF;
    htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    if (HAL_TIM_Base_Init(&htim2) != HAL_OK) Error_Handler();

    HAL_TIM_Base_Start(&htim2);
}

static void MX_IWDG_Init(void)
{
    hiwdg.Instance = IWDG;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_256;
    hiwdg.Init.Reload = (WATCHDOG_TIMEOUT_MS * 40) / (256 * 1000); /* ~40 kHz LSI */
    if (HAL_IWDG_Init(&hiwdg) != HAL_OK) Error_Handler();
}

static void StatusLED_Toggle(void)
{
    HAL_GPIO_TogglePin(STATUS_LED_GPIO_PORT, STATUS_LED_GPIO_PIN);
}

void Error_Handler(void)
{
    __disable_irq();
    while (1)
    {
        HAL_GPIO_TogglePin(STATUS_LED_GPIO_PORT, STATUS_LED_GPIO_PIN);
        for (volatile uint32_t i = 0; i < 500000; i++);
    }
}
