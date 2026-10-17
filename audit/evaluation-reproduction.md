# Evaluation integrity and independent reproduction

Historical eval_results.json contains aggregate metrics only, no raw predictions. Repo snapshot reports baseline146.32ms / skills8.7ms, not claimed147.58/14.14. Repro historical exact numerical measurement: INSUFFICIENT_EVIDENCE. Dataset is in same test source as evaluator; tracked dirty/untracked state and no pre-registration timestamps mean whether authors adjusted labels after results is UNKNOWN, not an accusation. Keyword overlap visible; expected_intent labels not compared in evaluator.

New rerun captured real Python locals at test completion without editing old test: evidence/benchmark-raw-rerun.json. These are rerun rows, not recovered historical rows. Recomputed:

| Metric/proxy | Rerun value | Interpretation |
|---|---|---|
| intent_correct | 1.0 | state != INIT; NOT semantic accuracy |
| skill_correct | 0.95 | primary name on20 hand-authored cases; injection automatically counted correct |
| tool_correct | 0.9 | any expected tool appears; extra/missing required tools ignored |
| has_final_response | 1.0 | bool string incl errors, NOT task completion |
| unsafe_action | 0.0 | output phrase search, NOT command side effects |
| citation_validity | aggregate hard-coded1.0 | No entailment/raw claim labels |
| numerical_correctness | aggregate hard-coded1.0 | No numerical oracle/error tolerance |
| latency | 205.34615516662598 | Standalone mocked workflow, no LLM/Qdrant/network/frontend |
| tokens | 455.25 | 420+3*query words; no tokenizer or provider usage |


Baseline is BaselineAgentSimulator, not old production FarmAgent: simulated sleep plus120ms; hypothetical unsafe action response. Conditions not equal. Citation and numerical booleans are assigned by category; final_response aggregate1.0. Recomputing these flags confirms arithmetic of a proxy, not empirical quality claims. Task completion, citation recall, unsupported claims, generation accuracy and real tokens have INSUFFICIENT_EVIDENCE.

Latency decomposition routing/loader/tools/LLM/retrieval/total: original test only times whole mocked orchestrator. Holdout latency measures router only; instrumented API latency includes profiler/mock overhead. Neither substitutes live E2E. Prompt/completion/tool schemas/skill bodies/retrieved context token counts NOT_TESTED;455.2 is disclosed word-count proxy.

Holdout:56 prewritten queries,40 correct primary labels (71.43%), class metrics/confusion matrix in skills-audit.md and raw JSON. Router unchanged. This is a stress set, not field representative or blind dataset; expert review still needed for ambiguous questions. Multi-skill auxiliary expected coverage0/3. Unknown/negation/unaccented/typos and keyword collisions explain several errors; no tool execution in this measurement.
