"""
Add soil_temperature to models/telemetry.py and update FarmMonitoringDashboard.jsx
"""
import re

def update_model():
    file_path = "backend/app/models/telemetry.py"
    with open(file_path, "r", encoding="utf-8") as f:
        c = f.read()

    if "soil_temperature:" not in c:
        target = '    soil_moisture: Mapped[float] = mapped_column(\n        Float, nullable=True, comment="Soil moisture (%)",\n    )'
        if target not in c:
            # try CRLF
            target = target.replace("\n", "\r\n")
        replacement = target + ('\n' if '\r\n' not in target else '\r\n') + '    soil_temperature: Mapped[float] = mapped_column(\n        Float, nullable=True, comment="Soil temperature (°C)",\n    )'.replace('\n', '\r\n' if '\r\n' in target else '\n')
        c = c.replace(target, replacement)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(c)
        print("Updated models/telemetry.py with soil_temperature")
    else:
        print("models/telemetry.py already has soil_temperature")

if __name__ == "__main__":
    update_model()

