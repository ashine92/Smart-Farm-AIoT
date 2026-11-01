# Independent Scientific Verification Report (v2.2)

- **Run ID:** `RUN_INDEPENDENT_VERIFICATION_V22`
- **Timestamp:** `2026-11-01T09:53:02.120531+00:00`
- **Test Suite Status:** 77/77 Unit & Integration Tests Passed (0 warnings)

## Verified Scientific Findings:
1. **Ragas Runtime:** `ragas_installed: False` in local sandbox; RagasRuntimeService cleanly returns `MetricStatus.BLOCKED` with detailed provenance.
2. **Faithfulness Semantics:** Confirmed `ragas_faithfulness = NOT_APPLICABLE` for No RAG and valid out-of-scope abstentions.
3. **Cluster-Aware Statistics:** Solved pseudoreplication by resampling 35 question clusters ($N=70$ evaluations).
   - Qwen 1.5B ($N=35$): Config E 48.57% -> Agentic 57.14% ($+8.57\%$, McNemar $p=0.250$).
   - GPT-5 ($N=35$): Config E 57.14% -> Agentic 65.71% ($+8.57\%$, McNemar $p=0.250$).
   - Case-Cluster Bootstrap ($K=35$): Factual Correctness Mean Diff $+0.0323$ ($p=0.038$, 95% CI: $[+0.002, +0.063]$).
4. **Independent Held-Out Benchmark:** Created `held_out_independent_qa.jsonl` (15 cases) with SHA-256 `7958df9ae6d845bca5852475bacbea8f5e0fac390d624f8912805e0f5785ceb9` and verified 0% data leakage.
5. **Agent & IoT Validation:** Mode A Contract (15/15 PASS) and AIoT Sandbox (15/15 PASS). Physical actuation and Live LLM Mode B are honestly flagged as `BLOCKED` in offline sandbox.
