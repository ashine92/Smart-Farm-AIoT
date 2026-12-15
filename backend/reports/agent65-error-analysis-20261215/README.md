# Agent65 error analysis — existing run02

This is a read-only analysis of the persisted `v4-exploratory-initial` capture and scores. It is not a new model run. Per-case details are in `cases.json` and `cases.csv`; the machine-readable aggregate is `summary.json`.

## Coverage and integrity

- 65/65 captures have matching score-to-capture checksums.
- 6/65 actual ordered call lists exactly match the current references; 59 differ.
- References are still draft/exploratory (`DRAFT`: 33, `EXPLORATORY_SYNTHETIC`: 32). Call mismatches are therefore candidates for human adjudication, not confirmed agent defects.
- The 24 blocked TA and 24 blocked AGA results all say the judge input exceeded the 10,000-token cap. TCA and TCF1 scored all 65; no metric has an `ERROR` status in this run.

## Triage counts

Categories overlap because one case can have multiple issues:

| Category | Cases | Interpretation |
| --- | ---: | --- |
| Tool selection | 25 | Missing, extra, or differently named/ordered tools against the current reference |
| Parameters | 42 | One or more argument paths differ |
| Multi-turn memory candidate | 15 | A multi-turn call mismatch; inspect turn-by-turn state before calling it a memory defect |
| Routing/no execution | 15 | A nonempty expected call list but no executed tool call in capture |
| Evaluator coverage | 24 | TA/AGA blocked by the input token cap; not a model failure score |

## Reading the output

`cases.json`/`cases.csv` include, for each AG01–AG65: group/title, reference status/goal/topics, expected and actual structured calls, argument/call diffs, metric statuses and scores, capture evidence completeness, response, unexpected tools, physical outcome and checksum agreement. Argument diffs are exact path/value comparisons; aliases and accepted alternative paths have not been independently approved or canonicalized here.

Prioritize review in this order: (1) approve/correct references and valid call paths, (2) reclassify tool-name/order and argument mismatches against that approved oracle, (3) inspect multi-turn candidates with full session traces, (4) investigate no-call weather/routing cases, and (5) reduce evidence size safely for TA/AGA while retaining required judge evidence, then rescore in a separate score tag.
