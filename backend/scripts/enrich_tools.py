import os

# 1. Update irrigation_tool.py
irrigation_path = "backend/app/mcp/tools/irrigation_tool.py"
with open(irrigation_path, "r", encoding="utf-8") as f:
    text = f.read().replace("\r\n", "\n")

target = """        required_permission="irrigation.view",
        aliases=["fao56_tool.calculate_crop_water_balance", "fao56.calculate"],
    )"""

replacement = """        required_permission="irrigation.view",
        aliases=["fao56_tool.calculate_crop_water_balance", "fao56.calculate"],
        additional_search_text="nhu cầu nước tưới cân bằng nước fao56 etc et0 kc độ ẩm đất raw taw tưới bao nhiêu mm thời gian tưới",
        tags=["irrigation", "fao56", "water_balance", "agronomy"],
        category="irrigation",
    )"""

if target in text:
    text = text.replace(target, replacement)
    with open(irrigation_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("Enriched irrigation_tool.py")

# 2. Update vietgap_tool.py
vietgap_path = "backend/app/mcp/tools/vietgap_tool.py"
with open(vietgap_path, "r", encoding="utf-8") as f:
    vg_text = f.read().replace("\r\n", "\n")

# Enrich vietgap.get_form
vg_target1 = """        required_permission="vietgap.view",
        aliases=["vietgap.view_form", "vietgap.read"],
    )"""
vg_replace1 = """        required_permission="vietgap.view",
        aliases=["vietgap.view_form", "vietgap.read"],
        additional_search_text="xem biểu mẫu nhật ký vietgap phụ lục c1 làm đất c2 giống c3 phân bón thuốc c4 thu hoạch",
        tags=["vietgap", "form", "journal"],
        pin=True,
    )"""

# Enrich vietgap.create_draft
vg_target2 = """        required_permission="vietgap.create",
        aliases=["vietgap.draft_record"],
    )"""
vg_replace2 = """        required_permission="vietgap.create",
        aliases=["vietgap.draft_record"],
        additional_search_text="tạo bản nháp ghi nhật ký canh tác vietgap bón phân phun thuốc làm đất thu hoạch c1 c2 c3 c4",
        tags=["vietgap", "draft", "journal", "logging"],
        pin=True,
    )"""

# Enrich vietgap.confirm_record
vg_target3 = """        required_permission="vietgap.create",
        risk_level=RiskLevel.L2,
        requires_confirmation=True,
        side_effect=True,
        aliases=["vietgap.save_record"],
    )"""
vg_replace3 = """        required_permission="vietgap.create",
        risk_level=RiskLevel.L2,
        requires_confirmation=True,
        side_effect=True,
        aliases=["vietgap.save_record"],
        additional_search_text="xác nhận lưu bản ghi nhật ký vietgap chính thức vào cơ sở dữ liệu sổ tay phụ lục",
        tags=["vietgap", "confirm", "journal"],
    )"""

# Enrich vietgap.check_completeness
vg_target4 = """        required_permission="vietgap.view",
        aliases=["vietgap.audit_compliance"],
    )"""
vg_replace4 = """        required_permission="vietgap.view",
        aliases=["vietgap.audit_compliance"],
        additional_search_text="kiểm tra độ đầy đủ tuân thủ hồ sơ vietgap tcvn 11892 audit compliance",
        tags=["vietgap", "audit", "compliance"],
    )"""

for t, r in [(vg_target1, vg_replace1), (vg_target2, vg_replace2), (vg_target3, vg_replace3), (vg_target4, vg_replace4)]:
    if t in vg_text:
        vg_text = vg_text.replace(t, r)

with open(vietgap_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(vg_text)
print("Enriched vietgap_tool.py")

# 3. Update weather_tool.py
weather_path = "backend/app/mcp/tools/weather_tool.py"
if os.path.exists(weather_path):
    with open(weather_path, "r", encoding="utf-8") as f:
        w_text = f.read().replace("\r\n", "\n")
    w_target = """        required_permission="weather.view",
    )"""
    w_replace = """        required_permission="weather.view",
        additional_search_text="thời tiết hiện tại nhiệt độ độ ẩm mưa gió dự báo",
        tags=["weather", "forecast"],
    )"""
    if w_target in w_text:
        w_text = w_text.replace(w_target, w_replace)
        with open(weather_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(w_text)
        print("Enriched weather_tool.py")

