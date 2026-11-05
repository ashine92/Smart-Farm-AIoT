"""
Script to add NotificationSettings to Notifications.jsx.
"""

def update():
    file_path = "frontend/src/pages/Notifications.jsx"
    with open(file_path, "r", encoding="utf-8") as f:
        c = f.read()

    # Import
    if "import NotificationSettings" not in c:
        c = c.replace(
            "import EmailAlerts from './EmailAlerts.jsx';",
            "import EmailAlerts from './EmailAlerts.jsx';\nimport NotificationSettings from '../components/NotificationSettings.jsx';\nimport { Sliders } from 'lucide-react';"
        )

    # Button
    button_code = '''            <button
              onClick={() => setSearchParams({ tab: 'settings' })}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                activeTab === 'settings'
                  ? "bg-card text-foreground shadow-sm font-bold"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Sliders size={14} />
              <span>Cấu hình thông báo</span>
            </button>'''

    target_btn = '''            <button
              onClick={() => setSearchParams({ tab: 'email' })}'''

    if "tab: 'settings'" not in c:
        c = c.replace(target_btn, button_code + "\n\n" + target_btn)

    # View
    view_code = '''      {/* ── TAB 4: NOTIFICATION SETTINGS (MODULE A) ────────────────────────── */}
      {activeTab === 'settings' && (
        <div className="mt-4">
          <NotificationSettings />
        </div>
      )}'''

    target_view = "      {/* ── TAB 3: EMAIL ALERTS"
    if "activeTab === 'settings'" not in c:
        c = c.replace(target_view, view_code + "\n\n" + target_view)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(c)
    print("Updated Notifications.jsx successfully!")

if __name__ == "__main__":
    update()

