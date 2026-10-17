# Reproduction of reported82 tests

Command exactly: `python -m pytest tests/unit tests/integration tests/evaluation tests/test_irrigation.py tests/test_tool_execution.py -v`, cwd `/audit/sandbox/backend` (byte-identical copied code/tests). Python3.11.17, pytest8.3.4, exit0, collected82, passed82, failed0, skipped0, warnings9, pytest runtime7.45s (process wall24.85s). Evidence: test-logs/reproduction.log and reproduction.json. Separate branch-coverage run also82 passed,9 warnings,6.44s.

Host `python` missing on PATH, py launcher no installed interpreter; bundled Python3.12.14 lacks pytest/PyYAML/pyfao56/FastAPI. Found existing Docker image; no dependency install. Runtime package versions: {"pyfao56": "1.4.3", "pandas": "3.0.6", "pytest": "8.3.4", "pytest-cov": "6.0.0", "fastapi": "0.115.6", "semantic-kernel": "1.45.0", "PyYAML": "6.0.3", "pydantic": "2.13.5"}. Docker network none, readonly root, writable /audit and tmpfs/tmp; no host.env/real DB mounts; no services started.

Old evaluation writes eval_results.json; tests have file writing and SQLite drop_all fixtures. Copied tests untouched; only sandbox outputs allowed. Full source pre/post hashes are evidence, not an assumption. Local failed host command outputs were observed; authoritative reproducibility log is container run.

Per-test inventory: evidence/test-taxonomy.csv (82 tests). None is verified live API E2E/HIL in this execution. 'Integration' directory mostly patches tools. Test08 manually adds parser-error traces without invoking a JSON parser or LLM; test09 makes fallback conditional in test itself. FAO tool test only2≤ETo≤8, misses wrong ea. Forecast rain-positive absent from standardized balance test. Weather tests can succeed with sample data. Auth fixture supplies ADMIN permissions.

Coverage of selected packages, not whole repo: statement 1573/2900=54.24%; branch 256/782=32.74%. Import-executed lines contribute; coverage ≠ assertions ≠ correctness. API/security modules excluded from this coverage denominator; independent harness coverage separate.

| Module | Statements covered/total | Branches covered/total |
|---|---|---|
| app/agents/farm_agent.py | 72/735 | 2/254 |
| app/agents/orchestrator.py | 136/155 | 26/38 |
| app/agents/skill_loader.py | 42/61 | 11/20 |
| app/agents/skill_registry.py | 93/127 | 24/42 |
| app/agents/skill_router.py | 61/68 | 11/14 |
| app/guardrails/citation_guardrail.py | 49/57 | 22/30 |
| app/guardrails/iot_safety_interlock.py | 28/28 | 11/12 |
| app/guardrails/sensor_guardrail.py | 40/50 | 17/24 |
| app/services/irrigation/__init__.py | 4/4 | 0/0 |
| app/services/irrigation/crop_parameters.py | 89/94 | 10/12 |
| app/services/irrigation/decision_service.py | 155/179 | 24/34 |
| app/services/irrigation/fao56_service.py | 236/279 | 37/50 |
| app/tools/__init__.py | 7/7 | 0/0 |
| app/tools/base.py | 53/55 | 0/0 |
| app/tools/fao56_tool.py | 80/88 | 9/12 |
| app/tools/iot_control_tool.py | 23/32 | 3/8 |
| app/tools/rag_tool.py | 10/37 | 0/8 |
| app/tools/sensor_tool.py | 11/33 | 0/6 |
| app/tools/weather_tool.py | 12/42 | 0/8 |


Independent regression probes: 46 checks, 17 pass, 29 fail against requirements, 0 harness errors in final run. A failing probe is evidence of unmet requirement, not failure to run audit. Harness corrected its own MCP text method and Semantic Kernel mock method before final evidence; no expectations/production/tests changed to force pass.
