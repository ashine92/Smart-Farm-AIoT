with open('frontend/src/lib/mcpToolLocalization.js', 'r', encoding='utf-8') as f:
    text = f.read()

category_replacements = [
    ("category: 'Notion Workspace'", "category: 'Search and read information'"),
    ("category: 'Notion Bộ nhớ'", "category: 'Search and read information'"),
    ("category: 'Notion Hệ thống'", "category: 'Search and read information'"),
    ("category: 'Notion Phân quyền'", "category: 'Search and read information'"),
    ("category: 'Notion Thảo luận & Bình luận'", "category: 'Work together in Notion'"),
    ("category: 'Notion Thảo luận'", "category: 'Work together in Notion'"),
    ("category: 'Notion Cơ sở dữ liệu'", "category: 'Manage databases and views'"),
    ("category: 'Notion Tệp tin'", "category: 'Work with files'"),
    ("category: 'Notion Kỹ năng Agent'", "category: 'Reuse instructions and delegate work'"),
    ("category: 'Notion Kỹ năng'", "category: 'Reuse instructions and delegate work'"),
    ("category: 'Notion Phiên làm việc'", "category: 'Reuse instructions and delegate work'"),
    ("category: 'Notion Lịch & Cuộc họp'", "category: 'Manage your time'"),
    ("category: 'Notion Lịch trình'", "category: 'Manage your time'"),
]

for old, new in category_replacements:
    text = text.replace(old, new)

with open('frontend/src/lib/mcpToolLocalization.js', 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated frontend/src/lib/mcpToolLocalization.js successfully.")
