/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          :
  * Hệ thống IoT Nông nghiệp (Giám sát đất, môi trường & Bơm)
  * Kết nối trực tiếp SIM7670C qua UART3 (PB10, PB11)
  * Đẩy dữ liệu JSON lên ThingsBoard qua MQTT
  * Đo 9 thông số đất (ec, pH, N, P, K, độ ẩm, độ mặn, tổng chất rắn hòa tan) qua Modbus RTU (RS485)
  * Đo nhiệt độ độ ẩm môi trường
  * Máy bơm điều khiển bằng relay, bật/tắt bằng nút nhấn/dashboard (đồng bộ 2 chiều ThingsBoard)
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
uint8_t mqtt_ready = 0;
uint8_t pending_pump_publish = 0;
char msg[512] = {0};

/* ===== Biến chẩn đoán Debug nút bấm & ThingsBoard ===== */
uint8_t current_btn_pin = 1;   // Theo dõi trực tiếp trạng thái logic chân PA0 (0 hoặc 1)
uint32_t btn_press_count = 0;  // Đếm số lần STM32 nhận diện được lần bấm nút
uint32_t tb_pub_success = 0;   // Đếm số lần gửi ThingsBoard thành công
uint32_t tb_pub_fail = 0;      // Đếm số lần gửi ThingsBoard thất bại

/* ===== FLAG nhận lệnh từ ThingsBoard (tránh gọi lồng AT command) ===== */
static volatile uint8_t downlink_pump_pending = 0;
static volatile uint8_t downlink_pump_value = 0;

/* ===== Grace period: sau khi bấm nút phần cứng, tạm bỏ qua poll 30 giây ===== */
static uint32_t btn_override_until = 0;

/* ===== Buffer nhận lệnh Downlink từ ThingsBoard/Dashboard qua UART3 ===== */
static char rx_downlink_buf[512] = {0};
static uint16_t rx_downlink_idx = 0;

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

// =====================================================================
// CẤU HÌNH THINGSBOARD
// =====================================================================
const char *mqtt_server = "tcp://eu.thingsboard.cloud:1883";
const char *tb_token    = "RDNV7Nq4MHyp9MFsnU1X";
const char *tb_topic    = "v1/devices/me/telemetry";

void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART1_UART_Init(void);
static void MX_USART3_UART_Init(void);
static void MX_I2C1_Init(void);

void Read_Soil_Sensor(void);
void Read_SHT30(void);
uint8_t SIM_SendCmd(const char *cmd, const char *expected_response, uint32_t timeout);
uint8_t SIM_SendRaw(const char *data, const char *expected_response, uint32_t timeout);
uint8_t Init_SIM_MQTT(void);
uint8_t Publish_ThingsBoard(const char *payload);
uint8_t Publish_To_Topic(const char *topic, const char *payload);
uint8_t Subscribe_ThingsBoard(const char *sub_topic);
void Set_Pump_State(uint8_t new_state, uint8_t publish_tb);
void Check_SIM_Incoming(void);
void Smart_Delay(uint32_t ms);
uint8_t Poll_TB_Pump_State(void);
static void Process_Downlink_Payload(const char *buf);

/* USER CODE BEGIN 0 */

// =====================================================================
// HÀM ĐIỀU KHIỂN RELAY & ĐỒNG BỘ TRẠNG THÁI BƠM
// =====================================================================
void Set_Pump_State(uint8_t new_state, uint8_t publish_tb)
{
    pump_status = new_state ? 1 : 0;
    // Điều khiển cả 2 chân Relay PA1 và PA2
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1, pump_status ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_2, pump_status ? GPIO_PIN_SET : GPIO_PIN_RESET);

    if (publish_tb)
    {
        sprintf(msg, "{\"pump\":%d}", pump_status);
        if (mqtt_ready) {
            if (Publish_ThingsBoard(msg)) {
                tb_pub_success++;
                pending_pump_publish = 0;
            } else {
                tb_pub_fail++;
                mqtt_ready = 0;
                pending_pump_publish = 1;
            }
        } else {
            pending_pump_publish = 1;
        }
    }
}

// =====================================================================
// HÀM XỬ LÝ LỆNH TỪ DASHBOARD / THINGSBOARD TRUYỀN XUỐNG
// =====================================================================
static void Process_Downlink_Payload(const char *buf)
{
    if (buf == NULL || strlen(buf) == 0) return;

    // Kiểm tra các định dạng lệnh BẬT BƠM
    if (strstr(buf, "\"pump\":1") != NULL ||
        strstr(buf, "\"pump\": 1") != NULL ||
        strstr(buf, "\"pump\":true") != NULL ||
        strstr(buf, "\"pump\": true") != NULL ||
        strstr(buf, "\"pump_status\":true") != NULL ||
        strstr(buf, "\"pump_status\": true") != NULL ||
        strstr(buf, "\"value\":true") != NULL ||
        strstr(buf, "\"value\": true") != NULL ||
        strstr(buf, "\"value\":1") != NULL ||
        strstr(buf, "\"params\":true") != NULL ||
        strstr(buf, "\"params\": true") != NULL ||
        strstr(buf, "\"params\":1") != NULL ||
        strstr(buf, "\"setValue\":true") != NULL ||
        strstr(buf, "\"setPump\":true") != NULL)
    {
        if (pump_status != 1)
        {
            downlink_pump_pending = 1;
            downlink_pump_value = 1;
        }
    }
    // Kiểm tra các định dạng lệnh TẮT BƠM
    else if (strstr(buf, "\"pump\":0") != NULL ||
             strstr(buf, "\"pump\": 0") != NULL ||
             strstr(buf, "\"pump\":false") != NULL ||
             strstr(buf, "\"pump\": false") != NULL ||
             strstr(buf, "\"pump_status\":false") != NULL ||
             strstr(buf, "\"pump_status\": false") != NULL ||
             strstr(buf, "\"value\":false") != NULL ||
             strstr(buf, "\"value\": false") != NULL ||
             strstr(buf, "\"value\":0") != NULL ||
             strstr(buf, "\"params\":false") != NULL ||
             strstr(buf, "\"params\": false") != NULL ||
             strstr(buf, "\"params\":0") != NULL ||
             strstr(buf, "\"setValue\":false") != NULL ||
             strstr(buf, "\"setPump\":false") != NULL)
    {
        if (pump_status != 0)
        {
            downlink_pump_pending = 1;
            downlink_pump_value = 0;
        }
    }
}

// =====================================================================
// SMART DELAY: Thay thế HAL_Delay() với tight-polling UART3
// Giải quyết vấn đề STM32F103 không có FIFO → mất byte khi delay
// =====================================================================
void Smart_Delay(uint32_t ms)
{
    uint32_t start = HAL_GetTick();
    while (HAL_GetTick() - start < ms)
    {
        // Tight-poll UART3 để bắt mỗi byte ngay khi nó đến (~87us/byte ở 115200)
        while (__HAL_UART_GET_FLAG(&huart3, UART_FLAG_RXNE))
        {
            uint8_t ch = (uint8_t)(huart3.Instance->DR & 0xFF);
            if (rx_downlink_idx < sizeof(rx_downlink_buf) - 1)
            {
                rx_downlink_buf[rx_downlink_idx++] = (char)ch;
                rx_downlink_buf[rx_downlink_idx] = '\0';
            }
        }
        // Xóa cờ overrun nếu có
        if (__HAL_UART_GET_FLAG(&huart3, UART_FLAG_ORE))
        {
            __HAL_UART_CLEAR_OREFLAG(&huart3);
        }
    }
    // Sau khi hết delay, kiểm tra xem buffer có chứa message hoàn chỉnh không
    if (rx_downlink_idx > 0)
    {
        if (strstr(rx_downlink_buf, "+CMQTTRXEND") != NULL ||
            strstr(rx_downlink_buf, "}") != NULL)
        {
            Process_Downlink_Payload(rx_downlink_buf);
            rx_downlink_idx = 0;
            rx_downlink_buf[0] = '\0';
        }
    }
}

// =====================================================================
// ĐỌC DỮ LIỆU ĐẾN TỪ SIM7670C (NON-BLOCKING) TRONG VÒNG LẶP CHÍNH
// =====================================================================
void Check_SIM_Incoming(void)
{
    while (__HAL_UART_GET_FLAG(&huart3, UART_FLAG_RXNE))
    {
        uint8_t ch = (uint8_t)(huart3.Instance->DR & 0xFF);
        if (rx_downlink_idx < sizeof(rx_downlink_buf) - 1)
        {
            rx_downlink_buf[rx_downlink_idx++] = (char)ch;
            rx_downlink_buf[rx_downlink_idx] = '\0';
        }
        else
        {
            // Trượt buffer để không mất byte mới
            memmove(rx_downlink_buf, rx_downlink_buf + 256, rx_downlink_idx - 256);
            rx_downlink_idx -= 256;
            rx_downlink_buf[rx_downlink_idx++] = (char)ch;
            rx_downlink_buf[rx_downlink_idx] = '\0';
        }
    }

    if (__HAL_UART_GET_FLAG(&huart3, UART_FLAG_ORE))
    {
        __HAL_UART_CLEAR_OREFLAG(&huart3);
    }

    if (rx_downlink_idx > 0)
    {
        // Khi nhận được kết thúc gói URC của SIM7670 hoặc dấu ngoặc nhọn JSON
        if (strstr(rx_downlink_buf, "+CMQTTRXEND") != NULL ||
            strstr(rx_downlink_buf, "}") != NULL)
        {
            Process_Downlink_Payload(rx_downlink_buf);
            rx_downlink_idx = 0;
            rx_downlink_buf[0] = '\0';
        }
        else if (rx_downlink_idx >= sizeof(rx_downlink_buf) - 2)
        {
            rx_downlink_idx = 0;
            rx_downlink_buf[0] = '\0';
        }
    }
}

// =====================================================================
// CÁC HÀM GIAO TIẾP VỚI MODULE SIM7670C (UART3)
// =====================================================================
static void SIM_ClearUart3Rx(void)
{
    uint8_t dummy;
    __HAL_UART_CLEAR_OREFLAG(&huart3);
    while (HAL_UART_Receive(&huart3, &dummy, 1, 1) == HAL_OK) {}
    // KHÔNG reset rx_downlink_buf ở đây nữa,
    // vì Smart_Delay() và Check_SIM_Incoming() quản lý riêng
}

static uint8_t SIM_WaitForResponse(const char *expected_response, uint32_t timeout)
{
    char rx_buf[256] = {0};
    uint16_t rx_idx = 0;

    uint32_t start_time = HAL_GetTick();
    while (HAL_GetTick() - start_time < timeout) {
        uint8_t ch;
        if (HAL_UART_Receive(&huart3, &ch, 1, 10) == HAL_OK) {
            if (rx_idx < 255) {
                rx_buf[rx_idx++] = ch;
                rx_buf[rx_idx] = '\0';
            } else {
                // Trượt buffer để không bị tràn và mất dữ liệu phản hồi mới
                memmove(rx_buf, rx_buf + 128, rx_idx - 128);
                rx_idx -= 128;
                rx_buf[rx_idx++] = ch;
                rx_buf[rx_idx] = '\0';
            }

            if (strstr(rx_buf, expected_response) != NULL) {
                Process_Downlink_Payload(rx_buf);
                return 1;
            }
            if (strstr(rx_buf, "ERROR") != NULL) {
                Process_Downlink_Payload(rx_buf);
                return 0;
            }
        }
    }
    Process_Downlink_Payload(rx_buf);
    return 0;
}

uint8_t SIM_SendCmd(const char *cmd, const char *expected_response, uint32_t timeout) {
    SIM_ClearUart3Rx();
    HAL_UART_Transmit(&huart3, (uint8_t *)cmd, strlen(cmd), 1000);
    HAL_UART_Transmit(&huart3, (uint8_t *)"\r\n", 2, 100);
    return SIM_WaitForResponse(expected_response, timeout);
}

uint8_t SIM_SendRaw(const char *data, const char *expected_response, uint32_t timeout)
{
    SIM_ClearUart3Rx();
    HAL_UART_Transmit(&huart3, (uint8_t *)data, strlen(data), 2000);
    return SIM_WaitForResponse(expected_response, timeout);
}

uint8_t Subscribe_ThingsBoard(const char *sub_topic)
{
    char cmd[64];

    sprintf(cmd, "AT+CMQTTSUBTOPIC=0,%d,1", (int)strlen(sub_topic));
    if (SIM_SendCmd(cmd, ">", 2000)) {
        if (!SIM_SendRaw(sub_topic, "OK", 3000)) return 0;
    } else return 0;

    if (!SIM_SendCmd("AT+CMQTTSUB=0", "+CMQTTSUB: 0,0", 5000)) {
        return 0;
    }

    return 1;
}

uint8_t Init_SIM_MQTT(void) {
    char cmd[150];
    uint8_t retry = 0;

    // 1. Kiểm tra AT (thử tối đa 5 lần)
    retry = 0;
    while (!SIM_SendCmd("AT", "OK", 1000)) {
        if (++retry >= 5) return 0;
        Smart_Delay(500);
    }

    // 2. Kiểm tra nhận SIM (thử tối đa 5 lần)
    retry = 0;
    while (!SIM_SendCmd("AT+CPIN?", "+CPIN: READY", 1000)) {
        if (++retry >= 5) return 0;
        Smart_Delay(500);
    }

    // 3. Kiểm tra đăng ký mạng (hỗ trợ cả CGREG 2G/3G, CEREG 4G LTE và CREG)
    retry = 0;
    while (!SIM_SendCmd("AT+CGREG?", ",1", 1000) && !SIM_SendCmd("AT+CGREG?", ",5", 1000) &&
           !SIM_SendCmd("AT+CEREG?", ",1", 1000) && !SIM_SendCmd("AT+CEREG?", ",5", 1000) &&
           !SIM_SendCmd("AT+CREG?", ",1", 1000)  && !SIM_SendCmd("AT+CREG?", ",5", 1000)) {
        if (++retry >= 10) return 0;
        Smart_Delay(1000);
    }

    SIM_SendCmd("AT+CNACT=0,1", "OK", 3000);
    Smart_Delay(1000);

    // Gỡ lỗi "Treo MQTT": Ngắt kết nối và giải phóng Client cũ hoàn toàn trước khi Start
    SIM_SendCmd("AT+CMQTTDISC=0,60", "OK", 1000);
    SIM_SendCmd("AT+CMQTTREL=0", "OK", 1000);
    SIM_SendCmd("AT+CMQTTSTOP", "OK", 1000);
    Smart_Delay(500);

    if (!SIM_SendCmd("AT+CMQTTSTART", "OK", 3000)) {
        return 0;
    }

    SIM_SendCmd("AT+CMQTTACCQ=0,\"STM32Client\",0", "OK", 2000);

    sprintf(cmd, "AT+CMQTTCONNECT=0,\"%s\",600,1,\"%s\"", mqtt_server, tb_token);
    if (!SIM_SendCmd(cmd, "OK", 10000)) {
        return 0;
    }

    Smart_Delay(500);

    // Đăng ký nhận lệnh từ ThingsBoard (Shared Attributes & RPC)
    Subscribe_ThingsBoard("v1/devices/me/attributes");
    Smart_Delay(200);
    Subscribe_ThingsBoard("v1/devices/me/rpc/request/+");
    Smart_Delay(200);
    // Đăng ký nhận phản hồi yêu cầu attribute (cho Poll_TB_Pump_State)
    Subscribe_ThingsBoard("v1/devices/me/attributes/response/+");
    Smart_Delay(200);

    return 1;
}

// =====================================================================
// PUBLISH LÊN TOPIC TÙY CHỈNH (dùng cho attribute request)
// =====================================================================
uint8_t Publish_To_Topic(const char *topic, const char *payload)
{
    char cmd[64];

    sprintf(cmd, "AT+CMQTTTOPIC=0,%d", (int)strlen(topic));
    if (SIM_SendCmd(cmd, ">", 2000)) {
        if (!SIM_SendRaw(topic, "OK", 3000)) return 0;
    } else return 0;

    sprintf(cmd, "AT+CMQTTPAYLOAD=0,%d", (int)strlen(payload));
    if (SIM_SendCmd(cmd, ">", 2000)) {
        if (!SIM_SendRaw(payload, "OK", 5000)) return 0;
    } else return 0;

    if (!SIM_SendCmd("AT+CMQTTPUB=0,1,60", "+CMQTTPUB: 0,0", 10000)) {
        return 0;
    }

    return 1;
}

uint8_t Publish_ThingsBoard(const char *payload) {
    return Publish_To_Topic(tb_topic, payload);
}

// =====================================================================
// POLLING CHỦ ĐỘNG: HỎI THINGSBOARD GIÁ TRỊ PUMP HIỆN TẠI
// Gửi request attribute → ThingsBoard trả lời trên response topic
// Dùng tight-polling trong SIM_WaitForResponse (không bị mất byte)
// =====================================================================
uint8_t Poll_TB_Pump_State(void)
{
    if (!mqtt_ready) return 0;

    // Gửi yêu cầu attribute đến ThingsBoard
    const char *req_topic = "v1/devices/me/attributes/request/1";
    const char *req_payload = "{\"sharedKeys\":\"pump\"}";

    if (!Publish_To_Topic(req_topic, req_payload)) {
        return 0;
    }

    // Chờ ThingsBoard phản hồi trên v1/devices/me/attributes/response/1
    // Response dạng: {"shared":{"pump":1}} hoặc {"shared":{"pump":0}}
    // SIM7670C sẽ phát URC → ta đọc bằng tight-polling
    {
        char rx_buf[256] = {0};
        uint16_t rx_idx = 0;
        uint32_t start = HAL_GetTick();

        while (HAL_GetTick() - start < 5000) {
            uint8_t ch;
            if (HAL_UART_Receive(&huart3, &ch, 1, 10) == HAL_OK) {
                if (rx_idx < 255) {
                    rx_buf[rx_idx++] = ch;
                    rx_buf[rx_idx] = '\0';
                }
                // Phát hiện kết thúc gói → xử lý
                if (strstr(rx_buf, "+CMQTTRXEND") != NULL ||
                    (strstr(rx_buf, "\"shared\"") != NULL && strstr(rx_buf, "}") != NULL))
                {
                    Process_Downlink_Payload(rx_buf);
                    return 1;
                }
            }
        }
        // Timeout — xử lý bất cứ gì đã nhận được
        if (rx_idx > 0) {
            Process_Downlink_Payload(rx_buf);
        }
    }
    return 1;
}

// =====================================================================
// CÁC HÀM ĐỌC CẢM BIẾN (Modbus RTU & I2C)
// =====================================================================
static uint16_t Soil_Sensor_CRC16(const uint8_t *data, uint16_t len)
{
    uint16_t crc = 0xFFFF;
    for (uint16_t pos = 0; pos < len; pos++)
    {
        crc ^= (uint16_t)data[pos];
        for (uint8_t i = 0; i < 8; i++)
        {
            if ((crc & 0x0001U) != 0U) {
                crc >>= 1;
                crc ^= 0xA001U;
            } else crc >>= 1;
        }
    }
    return crc;
}

void Read_Soil_Sensor(void)
{
    uint8_t tx_data[8];
    const uint8_t expected_len = (uint8_t)((SOIL_SENSOR_REG_COUNT * 2U) + 5U);
    uint8_t rx_data[23] = {0};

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

    HAL_UART_Transmit(&huart1, tx_data, 8, 1000);

    uint32_t tick = HAL_GetTick();
    while (__HAL_UART_GET_FLAG(&huart1, UART_FLAG_TC) == RESET) {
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

    if (received == expected_len &&
        rx_data[0] == SOIL_SENSOR_ID &&
        rx_data[1] == 0x03 &&
        rx_data[2] == (SOIL_SENSOR_REG_COUNT * 2U))
    {
        uint16_t crc_rx   = (uint16_t)(rx_data[expected_len - 2] | (rx_data[expected_len - 1] << 8));
        uint16_t crc_calc = Soil_Sensor_CRC16(rx_data, (uint16_t)(expected_len - 2U));

        if (crc_rx == crc_calc) {
            soil_moisture     = (float)((uint16_t)((rx_data[3]  << 8) | rx_data[4]))  / 10.0f;
            soil_temp         = (float)((int16_t)((rx_data[5]  << 8) | rx_data[6]))  / 10.0f;
            soil_conductivity = (float)((uint16_t)((rx_data[7]  << 8) | rx_data[8]));
            soil_ph           = (float)((uint16_t)((rx_data[9]  << 8) | rx_data[10])) / 10.0f;
            soil_nitro        = (float)((uint16_t)((rx_data[11] << 8) | rx_data[12]));
            soil_phospho      = (float)((uint16_t)((rx_data[13] << 8) | rx_data[14]));
            soil_pota         = (float)((uint16_t)((rx_data[15] << 8) | rx_data[16]));
            soil_salinity     = (float)((uint16_t)((rx_data[17] << 8) | rx_data[18]));
            soil_tds          = (float)((uint16_t)((rx_data[19] << 8) | rx_data[20]));
        }
    }
}

void Read_SHT30(void)
{
    uint8_t cmd[2] = {0x2C, 0x06};
    uint8_t data[6] = {0};

    if (HAL_I2C_Master_Transmit(&hi2c1, (0x44 << 1), cmd, 2, 100) == HAL_OK) {
        HAL_Delay(20);
        if (HAL_I2C_Master_Receive(&hi2c1, (0x44 << 1), data, 6, 100) == HAL_OK) {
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

    // Để chờ sensor nóng lên và khởi động hoàn tất trước khi đọc lần đầu
    Smart_Delay(5000);

    mqtt_ready = Init_SIM_MQTT();

    uint8_t first_read_done = 0;
    uint32_t last_sensor_read = 0;
    uint32_t last_mqtt_retry = HAL_GetTick();
    uint32_t last_pump_poll = HAL_GetTick();

    uint8_t last_btn_state = GPIO_PIN_SET;
    uint32_t last_btn_press = 0;

    while (1)
    {
        // === 1. XỬ LÝ LỆNH TỪ THINGSBOARD / DASHBOARD GỬI XUỐNG ===
        Check_SIM_Incoming();

        // === 1b. XỬ LÝ FLAG PUMP TỪ DOWNLINK (AN TOÀN, KHÔNG GỌI LỒNG) ===
        if (downlink_pump_pending)
        {
            downlink_pump_pending = 0;
            // Chỉ áp dụng nếu không đang trong grace period của nút nhấn
            if (HAL_GetTick() >= btn_override_until)
            {
                Set_Pump_State(downlink_pump_value, 1);
            }
        }

        // === 2. XỬ LÝ NÚT BẤM CƠ TRÊN PHẦN CỨNG (BƠM) ===
        current_btn_pin = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0); // Cập nhật trạng thái thực tế chân PA0
        uint8_t btn_state = current_btn_pin;
        if (btn_state == GPIO_PIN_RESET && last_btn_state == GPIO_PIN_SET)
        {
            if (HAL_GetTick() - last_btn_press > 200) {
                last_btn_press = HAL_GetTick();
                btn_press_count++; // Đã nhận diện 1 lần bấm nút!
                // Đặt grace period 30 giây: trong thời gian này, bỏ qua poll từ ThingsBoard
                // để tránh ghi đè ngược khi shared attribute chưa được backend cập nhật
                btn_override_until = HAL_GetTick() + 30000;
                Set_Pump_State(!pump_status, 1);
            }
        }
        last_btn_state = btn_state;

        // === 3. THỬ KẾT NỐI LẠI MQTT NẾU ĐANG MẤT MẠNG (ĐỊNH KỲ 30 GIÂY) ===
        if (!mqtt_ready && (HAL_GetTick() - last_mqtt_retry >= 30000))
        {
            last_mqtt_retry = HAL_GetTick();
            mqtt_ready = Init_SIM_MQTT();
            if (mqtt_ready && pending_pump_publish) {
                sprintf(msg, "{\"pump\":%d}", pump_status);
                if (Publish_ThingsBoard(msg)) {
                    pending_pump_publish = 0;
                }
            }
        }

        // === 4. POLLING CHỦ ĐỘNG: HỎI THINGSBOARD GIÁ TRỊ PUMP MỖI 10 GIÂY ===
        if (mqtt_ready && (HAL_GetTick() - last_pump_poll >= 10000))
        {
            last_pump_poll = HAL_GetTick();
            // Chỉ poll nếu không đang trong grace period nút nhấn
            if (HAL_GetTick() >= btn_override_until)
            {
                Poll_TB_Pump_State();
                // Xử lý flag nếu poll phát hiện thay đổi
                if (downlink_pump_pending)
                {
                    downlink_pump_pending = 0;
                    Set_Pump_State(downlink_pump_value, 1);
                }
            }
        }

        // === 5. XỬ LÝ ĐỌC VÀ GỬI CẢM BIẾN (CHU KỲ 5 PHÚT HOẶC LẦN ĐẦU) ===
        if (!first_read_done || (HAL_GetTick() - last_sensor_read >= 300000))
        {
            first_read_done = 1;
            last_sensor_read = HAL_GetTick();

            Read_SHT30();
            Read_Soil_Sensor();

            sprintf(msg,
                "{\"moisture\":%.1f,\"temperature\":%.1f,\"conductivity\":%.0f,"
                "\"pH\":%.1f,\"nitrogen\":%.0f,\"phosphorus\":%.0f,"
                "\"potassium\":%.0f,\"salinity\":%.0f,\"TDS\":%.0f,"
                "\"sht_temp\":%.1f,\"sht_hum\":%.1f,\"pump\":%d}",
                soil_moisture, soil_temp, soil_conductivity,
                soil_ph, soil_nitro, soil_phospho,
                soil_pota, soil_salinity, soil_tds,
                sht_temp, sht_hum, pump_status);

            if (!mqtt_ready) {
                mqtt_ready = Init_SIM_MQTT();
            }

            if (mqtt_ready) {
                if (Publish_ThingsBoard(msg)) {
                    tb_pub_success++;
                    pending_pump_publish = 0;
                } else {
                    tb_pub_fail++;
                    mqtt_ready = 0; // Gửi thất bại -> Đánh dấu mất mạng
                }
            }
        }

        // Tight-polling delay: quét UART3 liên tục trong 5ms thay vì HAL_Delay(10)
        Smart_Delay(5);
    }
}

// =====================================================================
// CÁC HÀM CẤU HÌNH HỆ THỐNG CỐ ĐỊNH TỪ CUBEMX
// =====================================================================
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

    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();

    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK) Error_Handler();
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
    if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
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

    if (HAL_UART_Init(&huart1) != HAL_OK) Error_Handler();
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

    if (HAL_UART_Init(&huart3) != HAL_OK) Error_Handler();
}

static void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1 | GPIO_PIN_2, GPIO_PIN_RESET);

    GPIO_InitStruct.Pin = GPIO_PIN_0;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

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
void assert_failed(uint8_t *file, uint32_t line)
{
}
#endif
