# Component verification matrix

Snapshot commit `5d23b94e7f8fd63065de48351dc6f77214345377`, branch `master`; dirty tracked/untracked code thuộc phạm vi audit. Không chỉ kiểm commit HEAD.
File tồn tại không đồng nghĩa component hoạt động. Bảng dưới cần đọc cùng findings và traces.

| Component | Exists | Implementation | Production path | Unit evidence | Integration | Real dependency | Suite coverage |
|---|---|---|---|---|---|---|---|
| backend/app/agents/orchestrator.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 136/155 lines |
| backend/app/agents/skill_registry.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 93/127 lines |
| backend/app/agents/skill_loader.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 42/61 lines |
| backend/app/agents/skill_router.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 61/68 lines |
| backend/app/agents/execution_state.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 65/74 lines |
| backend/app/agents/response_builder.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 91/120 lines |
| backend/app/tools/base.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 53/55 lines |
| backend/app/tools/fao56_tool.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 80/88 lines |
| backend/app/tools/sensor_tool.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 11/33 lines |
| backend/app/tools/weather_tool.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 12/42 lines |
| backend/app/tools/rag_tool.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 10/37 lines |
| backend/app/tools/iot_control_tool.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 23/32 lines |
| backend/app/guardrails/sensor_guardrail.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 40/50 lines |
| backend/app/guardrails/citation_guardrail.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 49/57 lines |
| backend/app/guardrails/iot_safety_interlock.py | YES | Implementation; non-skeleton | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | Mock orchestrator | Live dependencies NOT_TESTED | 28/28 lines |
| backend/app/skills/disease-advisor/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/iot-control-safety/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/irrigation-advisor/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/pineapple-md2-expert/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/rag-evidence/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/sensor-validation/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |
| backend/app/skills/weather-analysis/SKILL.md | YES | Implementation; Markdown instructions | Không trong main API path; chỉ standalone orchestrator/tests | Test declarations + runtime evidence | File read only | Live dependencies NOT_TESTED | -/- lines |


Tất cả Python components mới import trong standalone chain hoặc tests. `skill_registry` được router/loader/orchestrator import; 5 wrappers gọi MCP registry cũ, không tạo registry execution riêng. Guardrail sensor nằm trong SensorTool; IoT trong IoTControlTool; citation chỉ chạy khi ResponseBuilder nhận llm_answer (orchestrator không truyền). Xem numbered sources trong evidence/source-lines và coverage-suite.json để biết dòng thực thi; không dùng import làm chứng cứ behavior.

Skill directory/file metadata kiểm bằng evidence/skills-inventory.json. Chỉ có7 name đã discover, không phải7 agent loops. API mock traces không load skill nào.
