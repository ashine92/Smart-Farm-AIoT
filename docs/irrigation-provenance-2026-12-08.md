# Provenance phân tích tưới — 08/12/2026

Nguồn: `backend/reports/operational_17_real_readonly.json`, tool thật/Open-Meteo thật, chỉ đọc. Không phải số đo hiệu chuẩn thực địa.

| Tham số | Giá trị | Đơn vị | Loại | Nguồn | Thời điểm | Chuẩn hóa / chất lượng / fallback |
|---|---|---|---|---|---|---|
| crop.Kcm_ini | 0.5 | - | default | FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| crop.Kcm_mid | 0.3 | - | default | FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema; Pineapple Kc is unusually low due to CAM metabolism |
| crop.Kcm_end | 0.3 | - | default | FAO-56 Table 12 (Allen et al., 1998, p.110) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| crop.Kcb_ini | 0.15 | - | default | FAO-56 Table 17 (Allen et al., 1998) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| crop.Kcb_mid | 0.25 | - | default | FAO-56 Table 17 (Allen et al., 1998) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema; Pineapple Kcb is low due to CAM (stomata open at night) |
| crop.Kcb_end | 0.25 | - | default | FAO-56 Table 17 (Allen et al., 1998) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| crop.Lini | 60 | days | default | Estimated from tropical pineapple cultivation guides | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; Varies with planting material type (sucker/crown/slip) |
| crop.Ldev | 120 | days | default | Estimated from tropical pineapple cultivation guides | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| crop.Lmid | 180 | days | default | Estimated from tropical pineapple cultivation guides | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; Chemical flower induction timing affects this duration |
| crop.Lend | 60 | days | default | Estimated from tropical pineapple cultivation guides | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| crop.hini | 0.2 | m | default | Estimated from pineapple cultivation literature | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| crop.hmax | 1.2 | m | default | FAO-56 Table 12 (Allen et al., 1998) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| crop.Zrini | 0.15 | m | default | Estimated (shallow root system at planting) | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| crop.Zrmax | 0.3 | m | default | FAO-56 Table 22 (Allen et al., 1998) - Pineapple (0.30-0.60 m) | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema; FAO-56 range is 0.30-0.60 m; using lower bound (conservative) |
| crop.pbase | 0.5 | - | default | FAO-56 Table 22 (Allen et al., 1998) - Pineapple | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema; Pineapple tolerates higher depletion due to CAM metabolism |
| soil.thetaFC | 0.3 | cm³/cm³ | default | Default value for loam soil (FAO-56 Table 19) | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; MUST be replaced with site-specific measurement |
| soil.thetaWP | 0.15 | cm³/cm³ | default | Default value for loam soil (FAO-56 Table 19) | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; MUST be replaced with site-specific measurement |
| soil.theta0 | 0.25 | cm³/cm³ | default | Default initial condition (between FC and WP) | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; Initial condition affects early simulation accuracy |
| soil.Ze | 0.1 | m | default | FAO-56 Table 19 & p.144 (Allen et al., 1998) | 2026-10-16 | as defined in model units; LITERATURE_REFERENCE; No site-specific configuration available in farm schema |
| soil.REW | 8.0 | mm | default | FAO-56 Table 19 (Allen et al., 1998) - Loam | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| system.fw | 1.0 | - | default | Default (full surface wetting) | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema; Drip: 0.3-0.5; Sprinkler: 1.0; Surface: 1.0 |
| system.efficiency | 0.85 | - | default | Typical drip irrigation efficiency | 2026-10-16 | as defined in model units; ASSUMED; No site-specific configuration available in farm schema |
| location | latitude=10.8231; longitude=106.6297 | degrees | configured | Farm GPS | Chưa có |  |
| elevation | 10.0 | m | default | irrigation_elevation_m | Chưa có |  |
| area | Chưa có | m² | configured | Farm.area_m2 | Chưa có |  |
| flow | Chưa có | m³/h | missing | tool argument | Chưa có |  |
| irrigation_history | 0 | mm/day | default | not connected to irrigation events | Chưa có | No verified irrigation-depth history loaded; 0 is an assumption, not observed absence of watering |
| sensor | 23.5 | raw %; VWC unverified | measured | latest farm telemetry | 2026-11-18T09:17:13+00:00 | No conversion to root-zone depletion; calibration missing; OFFLINE |
| weather.tmax_c | 33.2 | °C | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 25.3 | °C | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 75.0 | % | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 1.43 | m/s | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 18.39 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 0.2 | mm/day | forecast_model | OPEN-METEO | 2026-12-02 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 33.7 | °C | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 25.4 | °C | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 77.0 | % | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 1.02 | m/s | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 19.03 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 1.5 | mm/day | forecast_model | OPEN-METEO | 2026-12-03 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 33.5 | °C | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 24.9 | °C | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 70.0 | % | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 0.87 | m/s | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 14.56 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 0.1 | mm/day | forecast_model | OPEN-METEO | 2026-12-04 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 34.2 | °C | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 26.3 | °C | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 72.0 | % | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 0.91 | m/s | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 19.08 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 1.0 | mm/day | forecast_model | OPEN-METEO | 2026-12-05 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 33.1 | °C | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 26.5 | °C | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 78.0 | % | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 0.96 | m/s | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 16.77 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 4.2 | mm/day | forecast_model | OPEN-METEO | 2026-12-06 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 32.6 | °C | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmin_c | 25.3 | °C | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rhmean_pct | 80.0 | % | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.wind_speed_m_s | 1.25 | m/s | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.solar_radiation_mj_m2 | 19.41 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.rain_mm | 4.8 | mm/day | forecast_model | OPEN-METEO | 2026-12-07 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=False |
| weather.tmax_c | 34.0 | °C | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |
| weather.tmin_c | 25.4 | °C | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |
| weather.rhmean_pct | 76.0 | % | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |
| weather.wind_speed_m_s | 1.49 | m/s | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |
| weather.solar_radiation_mj_m2 | 18.84 | MJ/m²/day | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |
| weather.rain_mm | 3.3 | mm/day | forecast_model | OPEN-METEO | 2026-12-08 | open-meteo forecast-model daily aggregate; not station observation; is_forecast=True |

## Kết quả và giới hạn

Ngày phân tích: 2026-12-08, Asia/Ho_Chi_Minh. Farm: Nông trại Dứa HCM.

Dr=2.51 mm; RAW=12.65 mm; Ks=1.0; calibration=ASSUMED.

Theo mô hình với tham số chưa hiệu chuẩn thực địa: Độ ẩm đất vẫn nằm trong vùng nước dễ tiêu (Dr = 2.5 mm < RAW = 12.7 mm). Cây dứa MD2 hấp thụ nước bình thường, không bị stress (Ks = 1.00). Chưa cần tưới. Đây chưa phải xác nhận tình trạng cây/đất thực tế.

Diện tích farm còn thiếu; lịch sử lượng tưới chưa được nối, 0 mm/ngày là giả định. Cảm biến % chưa xác minh VWC và có thể offline; không dùng để chứng minh trữ lượng nước vùng rễ.

Các tham số crop/soil mặc định chưa có cấu hình site-specific tương ứng trong schema farm hiện tại; không tạo bảng hiệu chuẩn giả. Các dòng derived/default phải được đọc theo nguồn này. Ngày last_updated của bộ tham số không phải ngày đo ngoài đồng.

Weather request: wind_speed_unit=ms; latitude=10.8231; longitude=106.6297; current=temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation,weather_code; daily=temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,relative_humidity_2m_max,relative_humidity_2m_min,wind_speed_10m_mean,precipitation_sum,precipitation_probability_max,shortwave_radiation_sum,et0_fao_evapotranspiration,weather_code; past_days=7; forecast_days=3; timezone=Asia/Ho_Chi_Minh.
Dữ liệu forecast model có past_days, không phải observed station history; đã ghi response units trong JSON nguồn.
