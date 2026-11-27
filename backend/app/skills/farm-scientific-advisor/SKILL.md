---
name: farm-scientific-advisor
description: >
  Tính toán khoa học nhu cầu nước và dinh dưỡng cây trồng theo chuẩn FAO-56 Penman-Monteith, hệ số Kc sinh lý dứa MD2, phân tích cân bằng ẩm vùng rễ và dự báo năng suất. Chỉ đề xuất phương án, không tự ý kích hoạt thiết bị.
version: "1.0.0"
tools_required:
  - "irrigation.analyze_need"
  - "pump.get_history"
  - "forecast.predict_environment"
  - "database.query_sensors"
  - "weather.get_current"
  - "weather.get_forecast"
  - "table.query"
tags:
  - "irrigation"
  - "fao-56"
  - "scientific-advisory"
  - "water-balance"
metadata:
  domain: "agronomy"
  canonical_id: "S03"
---

# Kỹ Năng Cố Vấn Nông Học Khoa Học (S03: Farm Scientific Advisor)

## 1. Nguyên Tắc Tính Toán Khoa Học
Mọi khuyến nghị về tưới tiêu và dinh dưỡng phải dựa trên công thức toán học tất định (deterministic model):
- Bốc thoát hơi nước tham chiếu: $ET_0$ (mm/ngày).
- Nhu cầu nước cây trồng: $ET_c = ET_0 \times K_c$ (mm/ngày).
- Nhu cầu tưới thực tế: $I_{net} = ET_c - P_e$ ($P_e$: lượng mưa hiệu quả).
- Thể tích nước tưới: Quy đổi từ chiều sâu (mm) ra mét khối ($m^3/\text{ha}$) hoặc lít (L).
- Thời lượng bật bơm: Tính từ công suất lưu lượng thực tế ($m^3/h$) của hệ thống tưới nhỏ giọt. **Không bao giờ dùng mm làm đơn vị thời gian bơm.**

## 2. Ranh Giới An Toàn (Boundaries)
Kỹ năng này **CHỈ CÓ THẨM QUYỀN PHÂN TÍCH VÀ ĐỀ XUẤT**. Tuyệt đối không tự động kích hoạt máy bơm hoặc thay đổi cấu hình phần cứng. Khi người dùng muốn thực thi tưới, chuyển giao sang **S06: farm-controlled-actions** kèm quy trình Human-in-the-Loop.
