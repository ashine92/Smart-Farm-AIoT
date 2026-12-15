#include <WiFi.h>
#include <PubSubClient.h>

// Thông tin WiFi
const char* ssid = "BenTre2004";
const char* password = "thothomphuc";

// Thông tin ThingsBoard
const char* mqtt_server = "eu.thingsboard.cloud"; 
const int mqtt_port = 1883;                      
const char* token = "RDNV7Nq4MHyp9MFsnU1X";          

WiFiClient espClient;
PubSubClient client(espClient);

// Định nghĩa chân UART2 để kết nối với STM32
#define RXp2 16 // Nối với TX của STM32 - pb11
#define TXp2 17 // Nối với RX của STM32 - pb10

void setup_wifi() {
  delay(10);
  Serial.println();
  Serial.print("Connecting to ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected");
}

void reconnect() {
  while (!client.connected()) {
    Serial.print("Attempting MQTT connection...");
    if (client.connect("ESP32Client", token, NULL)) {
      Serial.println("connected to ThingsBoard");
    } else {
      Serial.print("failed, rc=");
      Serial.print(client.state());
      Serial.println(" try again in 5 seconds");
      delay(5000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  Serial2.begin(115200, SERIAL_8N1, RXp2, TXp2);
  
  setup_wifi();
  client.setServer(mqtt_server, mqtt_port);
  
  // QUAN TRỌNG 1: Tăng kích thước bộ đệm để chứa đủ chuỗi JSON dài từ STM32
  client.setBufferSize(512); 
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop();

  if (Serial2.available()) {
    String payload = Serial2.readStringUntil('\n');
    payload.trim(); 
    
    if (payload.length() > 0) {
      Serial.print("Received from STM32: ");
      Serial.println(payload);
      
      // QUAN TRỌNG 2: Bộ lọc - Chỉ đẩy lên ThingsBoard nếu chuỗi là định dạng JSON hợp lệ
      if (payload.startsWith("{") && payload.endsWith("}")) {
        if(client.publish("v1/devices/me/telemetry", payload.c_str())) {
          Serial.println("-> Publish JSON success");
        } else {
          Serial.println("-> Publish JSON failed (Check size limit)");
        }
      } else {
        Serial.println("-> Ignored (Not a JSON format)");
      }
    }
  }
}