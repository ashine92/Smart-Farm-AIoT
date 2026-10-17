# Skill Development Guide (AgentSkills.io Standard)

This guide documents how to create, test, and register new Agent Skills in the Smart Farm AIoT system adhering to the official [agentskills.io](https://agentskills.io/specification) standard.

---

## 1. Skill Directory Structure

Each skill resides in its own isolated directory under `backend/app/skills/`:

```
backend/app/skills/<skill-name>/
├── SKILL.md             # Mandatory: Entry point with YAML frontmatter + prompt body
├── references/          # Optional: Deep agronomic reference files loaded on demand
│   └── parameter_table.md
└── scripts/             # Optional: Deterministic helper utilities (never executed automatically)
    └── data_validator.py
```

### Constraints:
- Folder name must match the skill `name` attribute in `SKILL.md` (lowercase alphanumeric and hyphens only).
- Max size for `SKILL.md` is strictly enforced (< 15 KB) to preserve LLM context budget.
- Subdirectories must not exceed traversal paths outside `backend/app/skills/`.

---

## 2. SKILL.md Format & Frontmatter

Every `SKILL.md` must start with a valid YAML frontmatter block enclosed by `---`:

```markdown
---
name: fertilizer-advisor
version: 1.0.0
description: Cung cấp khuyến nghị phân bón NPK và vi lượng cho dứa MD2 theo giai đoạn sinh trưởng.
author: SmartFarm AIoT Team
tags:
  - fertilizer
  - nutrition
  - pineapple-md2
metadata:
  target_crop: "Pineapple MD2 (Ananas comosus)"
  safety_critical: true
  required_tools:
    - sensor_tool.get_latest_telemetry
    - rag_tool.search_knowledge
---

# Hướng Dẫn Kỹ Thuật (Fertilizer Advisor Skill)

## 1. Mục Đích & Phạm Vi
Đưa ra liều lượng dinh dưỡng cân đối dựa trên phân tích EC đất và giai đoạn sinh trưởng của dứa MD2.

## 2. Quy Trình Các Bước Thực Hiện
1. Kiểm tra chỉ số độ dẫn điện EC hiện tại từ trạm cảm biến.
2. Xác định giai đoạn sinh trưởng (Bén rễ, sinh trưởng sinh dưỡng, xử lý ra hoa, nuôi quả).
3. Tra cứu bảng nhu cầu NPK trong Knowledge Base thông qua RAG Tool.
4. Tổng hợp khuyến nghị có căn cứ khoa học rõ ràng.

## 3. Ràng Buộc An Toàn Nông Học
- KHÔNG khuyến nghị bón phân nếu EC đất đang vượt ngưỡng 1.5 mS/cm (nguy cơ cháy rễ).
- KHÔNG bón đạm cao sau khi xử lý ra hoa (gây sượng trái, giảm brix).
```

---

## 3. Progressive Disclosure Workflow

The Skill Loader implements a 3-tier loading mechanism:

1. **Discovery (Startup):**
   `SkillRegistry.discover_skills()` scans directories, reads frontmatter only, and caches metadata in memory.
2. **Routing (Per Query):**
   `SkillRouter` reads skill metadata to select the primary skill.
3. **Execution (On Selection):**
   `SkillLoader.load_skill(name, load_references=True)` reads the full markdown body and links reference documents into the prompt context.

---

## 4. Verification & Testing

Every new skill must be validated against the automated unit test suite:

```bash
cd backend
python -m pytest tests/unit/test_skill_system.py -v
```

### Checklist for PR Acceptance:
- [ ] Frontmatter contains all required fields (`name`, `version`, `description`).
- [ ] Description is clear and explains what the skill does in Vietnamese/English.
- [ ] No hardcoded agronomic equations; relies on verified tools or cited RAG evidence.
- [ ] Explicitly defines negative constraints ("KHÔNG làm gì khi thiếu dữ liệu").
