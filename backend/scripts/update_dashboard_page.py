"""
Script to update Dashboard.jsx to use FarmMonitoringDashboard component.
"""

def update():
    file_path = "frontend/src/pages/Dashboard.jsx"
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Add import
    if "import FarmMonitoringDashboard" not in content:
        content = "import FarmMonitoringDashboard from '../components/FarmMonitoringDashboard';\n" + content

    # 2. Find start and end of activeMainTab === 'monitoring'
    start_str = "{activeMainTab === 'monitoring' && (\n        <div className=\"space-y-6\">"
    end_str = "      {/* ── DEVICE MANAGEMENT MODULE"

    if start_str in content and end_str in content:
        start_idx = content.find(start_str)
        end_idx = content.find(end_str)

        replacement = """{activeMainTab === 'monitoring' && (
        <FarmMonitoringDashboard
          farmId={farmId}
          onOpen3D={() => setIs3DModalOpen(true)}
        />
      )}

"""
        content = content[:start_idx] + replacement + content[end_idx:]
    else:
        # Try alternate newline pattern
        start_marker = "{activeMainTab === 'monitoring' && ("
        start_idx = content.find(start_marker, 20000) # after tabs
        end_idx = content.find("      {/* ── DEVICE MANAGEMENT MODULE")
        if start_idx != -1 and end_idx != -1:
            replacement = """{activeMainTab === 'monitoring' && (
        <FarmMonitoringDashboard
          farmId={farmId}
          onOpen3D={() => setIs3DModalOpen(true)}
        />
      )}

"""
            content = content[:start_idx] + replacement + content[end_idx:]

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    print("Updated Dashboard.jsx successfully!")

if __name__ == "__main__":
    update()

