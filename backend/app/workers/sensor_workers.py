import asyncio
import httpx 
import time
from app.websocket.manager import ws_manager
from app.core.config import get_settings
from app.core.tb_auth import get_tb_token

SENSOR_KEYS = "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,ec,conductivity,npk_n,nitrogen,npk_p,phosphorus,npk_k,potassium,light,pump"

async def fetch_and_broadcast_live_data():
    """Vòng lặp chạy mỗi 2 phút để lấy số liệu trung bình mới nhất gửi qua WebSockets"""
    while True:
        try:
            current_token = await get_tb_token()
            
            if current_token:
                settings = get_settings()
                end_ts = int(time.time() * 1000)
                start_ts = end_ts - 120000 
                
                url = (
                    f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                    f"{settings.thingsboard_device_id}/values/timeseries"
                )
                params = {
                    "keys": SENSOR_KEYS,
                    "interval": 120000,
                    "agg": "AVG",
                    "startTs": start_ts,
                    "endTs": end_ts
                }
                # Dùng token vừa lấy được
                headers = {"X-Authorization": f"Bearer {current_token}"}
                
                async with httpx.AsyncClient() as client:
                    response = await client.get(url, params=params, headers=headers)
                    response.raise_for_status()
                    data = response.json()
                    
                    # Trích xuất giá trị mới nhất cho mỗi key
                    payload = {
                        "type": "NEW_SENSOR_DATA",
                        "timestamp": end_ts,
                    }
                    
                    for key in SENSOR_KEYS.split(","):
                        if key in data and data[key]:
                            latest_point = max(data[key], key=lambda point: point["ts"])
                            payload[key] = round(float(latest_point["value"]), 1)
                            # Cập nhật timestamp chính xác nhất
                            payload["timestamp"] = max(payload["timestamp"], latest_point["ts"])
                    
                    # Chỉ broadcast nếu có ít nhất 1 giá trị cảm biến
                    if len(payload) > 2:  # Nhiều hơn type + timestamp
                        await ws_manager.broadcast_all(message=payload)
                        print(f"Đã phát dữ liệu mới qua Socket: {payload}")
                    
        except Exception as e:
            print(f"Lỗi lấy dữ liệu ThingsBoard trong Worker: {e}")
            
        await asyncio.sleep(120)