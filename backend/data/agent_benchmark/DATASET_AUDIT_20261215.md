# Agent65 dataset audit — 2026-12-15

## Scope and versions

- `scenarios65.json` is the original 65-case source (`12 environment, 12 weather, 13 irrigation, 13 control, 15 multi_turn`). It is a draft, not an approved oracle. AG42–AG45 have no `reference_tool_calls`.
- `v4-synthetic-readonly-20261213/scenarios65.json` fills all 65 call references and removes all `device.control` calls. It is explicitly `EXPLORATORY_SYNTHETIC_UNREVIEWED`; its 18 replacement entries are not directly comparable with the original live-control/missing-input cases.
- The existing v4 captures are observations of live read-only services. They do not constitute deterministic input fixtures. The fixed synthetic values are only irrigation area (1000 m²) and flow (2 m³/h).

## Reference audit

- Every v4 scenario has at least one reference call, a nonempty goal and topics, and 2 steps for each multi-turn case. The 8 allowed tool names are within the dataset validator's allowlist.
- References remain unapproved (`DRAFT` on the original cases and `EXPLORATORY_SYNTHETIC` for replacements). Text topics/goals are not a complete argument-level oracle; independent domain review is still required before claiming benchmark accuracy.
- The replacement cases deliberately change the target behavior: live control and form/UI interactions become read-only checks, and missing irrigation values become user-supplied synthetic inputs. Keep those results in a separate cohort.
- For the v4 synthetic suite, all 16 scenarios whose reference includes `irrigation.analyze_need` already pass the same explicit benchmark inputs: `irrigated_area_m2=1000` and `flow_rate_m3_h=2.0`. The three “farm missing area/flow/telemetry” placeholders bind to the same benchmark farm; they do not alter farm configuration. This is a fixed user input, not a claim about measured farm area or pump capacity.
- `canonicalization.draft.json` and `version2.py` propose some safe argument equivalences (ThingsBoard/internal device ID aliases, sensor field aliases, irrelevant forecast horizon fields, empty alarm severity). They are drafts. Do not silently normalize other fields: farm/device scope, time window, sensor type, flow/area, requested forecast granularity, and control intent are semantically meaningful.

## Legitimate call-path variants to adjudicate

The current reference format records one exact ordered call list. That is too narrow for equivalent plans. Reviewers should decide per case whether these paths are valid, then encode the accepted paths or a reviewed partial-order oracle:

1. Direct scoped read versus `database.get_devices` followed by a scoped sensor/history read when the station or pump must first be resolved.
2. Alarm/device/history reads in either order when independent, while preserving required prerequisites before a later action or recommendation.
3. A single combined read versus multiple narrower reads only when all requested scope and evidence are preserved.
4. Weather plus telemetry before irrigation analysis; neither source should substitute for the other when the question requires both.

Do not accept omitted, extra, cross-farm, wrong-device, wrong-window, or mutating calls as equivalent. For v4, any control RPC is invalid by construction.

## Fixed comparison inputs

The checked-in v4 manifest does **not** freeze IoT readings, weather responses, or device state. Its profile has empty `before_probes` and `outcome_probes`; captures contain real service output and time-dependent freshness. Therefore repeated runs can differ even with identical prompts and references. The existing capture set cannot support a controlled model comparison.

Before a comparable run, create a separate versioned fixture bundle and make the read-only tool layer consume it by fixture ID. Pin, with provenance and checksums:

- telemetry samples, station/device IDs, units, timestamps and freshness;
- current weather and forecast payloads, location, issue time and horizon;
- farm/device registry and online/offline state;
- alarm set and pump history for the scenarios that use them;
- synthetic irrigation inputs, explicitly labeled as simulated.

Replay the same fixture bundle for every model, capture tool outputs and fixture checksum in each record, and keep live-service evaluations in a separate cohort. Do not copy a past capture into a gold fixture without reviewing its data validity and redacting identifiers/secrets.

## Where to add references and how to approve them

- Add missing or corrected references to the source scenario file `scenarios65.json` for the original benchmark, under each case's `reference_tool_calls`, `reference_goal`, and `reference_topics`. For the read-only synthetic cohort, edit/rebuild `v4-synthetic-readonly-20261213/scenarios65.json` through `synthetic_readonly_dataset.py`; do not patch a generated manifest or scored capture as the source of truth.
- Each call has the shape `{"name": "registered.tool", "args": {...}}`. Use the tool's registered schema and the scenario text/preconditions to review every required argument, farm/device scope, units and time window. Keep alternatives in an explicit accepted-path field/table; do not infer them from model output.
- Independent approval means a human reviewer who did not author the references checks the scenario against tool schemas, domain requirements and fixture evidence, records case-level accept/reject notes and approved alternative paths, then writes reviewer identity, timestamp and a durable review-record path/checksum. The freeze step must require that record; a `DRAFT` label or generated references are not approval.

## Meaning of probes

`before_probes` and `outcome_probes` are read-only observations captured by the benchmark runner around one scenario. A before probe snapshots a relevant precondition (for example, pump state or active alarms) so the run can be interpreted against the starting state. An outcome probe checks the postcondition. For hardware/control evaluations it must separately establish an RPC receipt/absence and a fresh observed device state after the scenario began (`after_start` plus `max_age_seconds`); a successful HTTP/tool response alone does not prove the device changed. The v4 synthetic read-only cohort has no control RPC, so empty before/outcome probes are expected there, but they also mean it does not verify or freeze device state.

## Readiness

Structural validation passes for the v4 65-case shape, but references are not independently approved and the data plane is not fixed. Treat v4 scores as exploratory only. The deterministic data fixture and reviewer-approved accepted-call-path contract are blockers for a valid comparative benchmark.
