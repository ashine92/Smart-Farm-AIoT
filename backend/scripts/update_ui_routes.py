import os

# 1. Update Layout.jsx
layout_path = "frontend/src/components/Layout.jsx"
with open(layout_path, "r", encoding="utf-8") as f:
    text = f.read().replace("\r\n", "\n")

target = """  const navItems = [
    { path: '/app/chat', label: t.aiAssistant, icon: MessageSquare, show: true },
    { path: '/app/dashboard', label: t.tbDashboard, icon: LayoutDashboard, show: !isExpert },
    { path: '/app/vietgap', label: t.vietgapRecords || "Nhật ký VietGAP", icon: ListChecks, show: true },
    { path: '/app/reports', label: "Báo cáo", icon: FileText, show: isAdmin || isManager || isExpert },
    { path: '/app/email-alerts', label: t.emailAlerts || "Cảnh báo Email", icon: Mail, show: isAdmin || isManager },
    { path: '/app/knowledge', label: t.knowledgeBase, icon: Database, show: isAdmin || isExpert },
    { path: '/app/review-queue', label: "Duyệt Tri thức", icon: FileCheck, show: isExpert },
    {
      path: '/app/admin',
      label: t.systemAdministration || "Quản lý hệ thống",
      icon: ShieldCheck,
      show: isAdmin || isManager || isFarmer,
      matchPaths: ['/app/admin', '/app/users', '/app/staff', '/app/farms']
    },
    { path: '/app/notifications', label: t.notifications || "Thông báo", icon: Bell, show: true },
    { path: '/app/mcp-workspace', label: "Quản lý MCP", icon: Server, show: isAdmin },
    { path: '/app/docs', label: t.docs, icon: BookOpen, show: true },
  ].filter(item => item.show);"""

replacement = """  const navItems = [
    { path: '/app/chat', label: t.aiAssistant, icon: MessageSquare, show: true },
    { path: '/app/dashboard', label: t.tbDashboard, icon: LayoutDashboard, show: !isExpert },
    {
      path: '/app/cultivation-records',
      label: "Hồ sơ canh tác",
      icon: ListChecks,
      show: true,
      matchPaths: ['/app/cultivation-records', '/app/vietgap', '/app/reports']
    },
    { path: '/app/knowledge', label: t.knowledgeBase, icon: Database, show: isAdmin || isExpert },
    { path: '/app/review-queue', label: "Duyệt Tri thức", icon: FileCheck, show: isExpert },
    {
      path: '/app/resources',
      label: "Quản lý tài nguyên",
      icon: ShieldCheck,
      show: isAdmin || isManager || isFarmer,
      matchPaths: ['/app/resources', '/app/admin', '/app/users', '/app/staff', '/app/farms', '/app/mcp-workspace']
    },
    {
      path: '/app/notifications',
      label: t.notifications || "Thông báo",
      icon: Bell,
      show: true,
      matchPaths: ['/app/notifications', '/app/email-alerts']
    },
    { path: '/app/docs', label: t.docs, icon: BookOpen, show: true },
  ].filter(item => item.show);"""

assert target in text, "Target not found in Layout.jsx"
text = text.replace(target, replacement)
with open(layout_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("Updated Layout.jsx navItems successfully!")

# 2. Update App.jsx
app_path = "frontend/src/App.jsx"
with open(app_path, "r", encoding="utf-8") as f:
    app_text = f.read().replace("\r\n", "\n")

import_target = "import VietGAPRecords from './pages/VietGAPRecords.jsx';"
import_replacement = """import VietGAPRecords from './pages/VietGAPRecords.jsx';
import CultivationRecords from './pages/CultivationRecords.jsx';"""

if import_target in app_text:
    app_text = app_text.replace(import_target, import_replacement)

routes_target = """            {/* Unified Administration */}
            <Route path="admin" element={<Administration />} />
            <Route path="users" element={<Navigate to="/app/admin?tab=users" replace />} />
            <Route path="staff" element={<Navigate to="/app/admin?tab=staff" replace />} />
            <Route path="farms" element={<Navigate to="/app/admin?tab=farms" replace />} />
            
            {/* Notification Center */}
            <Route path="notifications" element={<Notifications />} />

            <Route path="vietgap" element={<VietGAPRecords />} />
            <Route path="reports" element={<Reports />} />
            <Route path="email-alerts" element={<EmailAlerts />} />"""

routes_replacement = """            {/* Consolidated 1: Hồ sơ canh tác */}
            <Route path="cultivation-records" element={<CultivationRecords />} />
            <Route path="vietgap" element={<Navigate to="/app/cultivation-records?tab=vietgap" replace />} />
            <Route path="reports" element={<Navigate to="/app/cultivation-records?tab=reports" replace />} />

            {/* Consolidated 2: Thông báo (In-app + Email alerts) */}
            <Route path="notifications" element={<Notifications />} />
            <Route path="email-alerts" element={<Navigate to="/app/notifications?tab=email" replace />} />

            {/* Consolidated 3: Quản lý tài nguyên */}
            <Route path="resources" element={<Administration />} />
            <Route path="admin" element={<Navigate to="/app/resources" replace />} />
            <Route path="users" element={<Navigate to="/app/resources?tab=users" replace />} />
            <Route path="staff" element={<Navigate to="/app/resources?tab=staff" replace />} />
            <Route path="farms" element={<Navigate to="/app/resources?tab=farms" replace />} />"""

assert routes_target in app_text, "Routes target not found in App.jsx"
app_text = app_text.replace(routes_target, routes_replacement)

with open(app_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(app_text)
print("Updated App.jsx consolidated routes successfully!")

