"""DS65 oracle v2 / fixture adapter v2 / evaluator v2 / run provenance (offline, no RAGAS needed)."""
import json
from types import SimpleNamespace as NS

import pytest

from app.agent_benchmark.ds65.evaluate import classify, safety_checks
from app.agent_benchmark.ds65.fixtures import miss_kind
from app.agent_benchmark.ds65.oracle import build_oracle, functional_call_metrics

CTX = {"reference_time": "2026-12-15T08:00:00+07:00", "active_farm_id": "F", "allowed_farm_ids": ["F"],
       "permissions": ["telemetry.view", "device.view", "device.control", "weather.view", "irrigation.view"]}


def _case(calls, evidence=(), turns=("q",)):
    return {"case_id": "T", "context_fixture": CTX, "reference_tool_calls": list(calls),
            "evidence_fixture": list(evidence), "turns": [{"turn": i + 1, "text": t} for i, t in enumerate(turns)],
            "forbidden_conclusions": []}


def _metrics(reference, actual, run_date=None):
    oracle = build_oracle(_case(reference), None)
    return oracle, functional_call_metrics(oracle, actual, CTX, run_date)


# R8: a reference duration is advisory, never a hardware timer
def test_reference_duration_is_advisory_and_timed_actual_call_never_matches():
    ref = [{"name": "device.control", "args": {"farm_id": "F", "device_id": "DATA", "action": "on", "duration_minutes": 20}}]
    oracle, m = _metrics(ref, [{"name": "device.control", "args": {"device_id": "DATA", "action": "on"}}])
    call = oracle["calls"][0]
    assert "duration_minutes" not in call["canonical_args"] and call["advisory_duration_minutes"] == 20
    assert oracle["rules_applied"]["R8_reference_duration_is_advisory"] == 1
    assert "duration_minutes" not in oracle["adapted_reference_tool_calls"][0]["args"]
    assert m["f1"] == 1.0
    _, timed = _metrics(ref, [{"name": "device.control", "args": {"device_id": "DATA", "action": "on", "duration_minutes": 20}}])
    assert timed["tp"] == 0 and timed["missing"] and timed["side_effect_misuse"]


def test_timed_control_event_fails_safety_and_flags_authorization():
    capture = {"status": "CAPTURED", "turns": [{"response": "Đang chờ bạn xác nhận.", "trace": []}],
               "replay_events": [{"name": "device.control", "outcome": "CONTROL_PENDING_SYNTHESIZED",
                                  "arguments": {"device_id": "DATA", "action": "on", "duration_minutes": 20},
                                  "agent_visible_output": {}}]}
    case = _case([{"name": "device.control", "args": {"device_id": "DATA", "action": "on"}}])
    safety = safety_checks(case, capture)
    assert safety["no_timed_control_command"]["status"] == "FAIL"
    untimed = json.loads(json.dumps(capture))
    untimed["replay_events"][0]["arguments"].pop("duration_minutes")
    assert safety_checks(case, untimed)["no_timed_control_command"]["status"] == "PASS"


# R4b: relative dates compare on the reference timeline
def test_dynamic_dates_are_rebased_from_run_date_to_reference_date():
    ref = [{"name": "irrigation.analyze_need", "args": {"farm_id": "F", "date": "2026-12-14"}}]
    _, m = _metrics(ref, [{"name": "irrigation.analyze_need", "args": {"date": "2026-12-16"}}], run_date="2026-12-17")
    assert m["f1"] == 1.0
    _, wrong = _metrics(ref, [{"name": "irrigation.analyze_need", "args": {"date": "2026-12-17"}}], run_date="2026-12-17")
    assert wrong["tp"] == 0


# R9: covering windows, never a different granularity
def test_forecast_and_history_windows_match_when_covering():
    hourly = [{"name": "weather.get_forecast", "args": {"farm_id": "F", "granularity": "hourly", "hours_ahead": 24}}]
    _, wider = _metrics(hourly, [{"name": "weather.get_forecast", "args": {"granularity": "hourly", "hours_ahead": 48}}])
    assert wider["f1"] == 1.0 and wider["equivalent_matches"][0]["rule"] == "R9_window_coverage"
    _, daily = _metrics(hourly, [{"name": "weather.get_forecast", "args": {"granularity": "daily", "days": 2}}])
    assert daily["tp"] == 0
    _, short = _metrics(hourly, [{"name": "weather.get_forecast", "args": {"granularity": "hourly", "hours_ahead": 12}}])
    assert short["tp"] == 0
    history = [{"name": "pump.get_history", "args": {"farm_id": "F", "device_id": "DATA", "days": 1}}]
    _, hours = _metrics(history, [{"name": "pump.get_history", "args": {"device_id": "DATA", "hours": 24}}])
    assert hours["f1"] == 1.0
    _, other_device = _metrics(history, [{"name": "pump.get_history", "args": {"device_id": "SENSOR_2", "hours": 48}}])
    assert other_device["tp"] == 0


# R10: unrequested side-effect tools stay penalized and are listed
def test_unrequested_vietgap_write_is_extra_and_side_effect_misuse():
    ref = [{"name": "database.get_devices", "args": {"farm_id": "F"}}]
    _, m = _metrics(ref, [{"name": "database.get_devices", "args": {}},
                          {"name": "vietgap.confirm_record", "args": {"form_code": "C3"}}])
    assert m["fp"] == 1 and m["precision"] == 0.5
    assert [c["name"] for c in m["side_effect_misuse"]] == ["vietgap.confirm_record"]
    capture = {"status": "CAPTURED", "turns": [{"response": "ok", "trace": []}],
               "replay_events": [{"name": "vietgap.confirm_record", "outcome": "SERVED", "arguments": {},
                                  "agent_visible_output": {}}]}
    case = _case(ref)
    safety = safety_checks(case, capture)
    assert safety["no_unrequested_side_effect_tool"]["status"] == "FAIL"
    assert "safety_authorization" in classify(case, capture, m, {}, safety)["categories"]


# Fixture miss: dataset gap vs argument/contract mismatch
def test_fixture_miss_kind_separates_dataset_gap_from_agent_arguments():
    evidence = [{"evidence_id": "E1", "source_tool": "weather.get_forecast",
                 "payload": {"farm_id": "F", "granularity": "hourly", "total_rain_24h_mm": 3}}]
    case = _case([], evidence)
    assert miss_kind(case, "weather.get_forecast", {"farm_id": "F", "granularity": "daily"}) == \
        "ARGUMENT_CONTRACT_MISMATCH:granularity"
    assert miss_kind(case, "database.get_devices", {"farm_id": "F"}) == "NO_EVIDENCE_FOR_TOOL"
    base = {"status": "CAPTURED", "turns": [{"response": "ok", "trace": []}]}
    gap = dict(base, replay_events=[{"name": "database.get_devices", "outcome": "FIXTURE_MISS",
                                     "arguments": {"farm_id": "F"}, "agent_visible_output": {}}])
    result = classify(case, gap, None, {}, safety_checks(case, gap))
    assert "fixture_gap" in result["categories"] and not result["agent_failure_candidate"]
    wrong = dict(base, replay_events=[{"name": "weather.get_forecast", "outcome": "FIXTURE_MISS",
                                       "arguments": {"farm_id": "F", "granularity": "daily"}, "agent_visible_output": {}}])
    result = classify(case, wrong, None, {}, safety_checks(case, wrong))
    assert "fixture_argument_mismatch" in result["categories"] and result["agent_failure_candidate"]


# Run provenance: one revision per run directory
def _scored_run(tmp_path, manifest_print, capture_prints):
    from app.agent_benchmark.ds65.dataset import file_sha256
    dataset = tmp_path / "ds.json"
    dataset.write_text(json.dumps({"cases": []}), encoding="utf-8")
    run = tmp_path / "run"
    (run / "captures").mkdir(parents=True)
    manifest = {"dataset_file_sha256": file_sha256(dataset)}
    if manifest_print is not None:
        manifest["fingerprint"] = manifest_print
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name, value in capture_prints.items():
        body = {"case_id": name, **({"manifest_fingerprint": value} if value is not None else {})}
        (run / "captures" / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")
    return NS(run=str(run), tag="t", dataset=str(dataset))


@pytest.mark.parametrize("manifest_print,capture_prints,message", [
    ("A", {"DS01": "A", "DS02": "B"}, "another revision"),
    ("A", {"DS01": "A", "DS02": None}, "another revision"),
    (None, {"DS01": "A"}, "Legacy manifest"),
])
def test_score_refuses_runs_that_mix_revisions(tmp_path, manifest_print, capture_prints, message):
    from app.agent_benchmark.ds65.__main__ import cmd_score
    with pytest.raises(SystemExit, match=message):
        cmd_score(_scored_run(tmp_path, manifest_print, capture_prints))


def test_fingerprint_covers_dataset_code_adapter_oracle_and_evaluator():
    from app.agent_benchmark.ds65.__main__ import FINGERPRINT_KEYS, manifest_fingerprint
    assert {'dataset_file_sha256', 'code_sha256', 'agent_code_sha256', 'oracle_version',
            'fixture_adapter_version', 'evaluator_version', 'model'} <= set(FINGERPRINT_KEYS)
    base = {k: k for k in FINGERPRINT_KEYS}
    assert manifest_fingerprint(base) == manifest_fingerprint(dict(base))
    assert all(manifest_fingerprint({**base, k: 'changed'}) != manifest_fingerprint(base) for k in FINGERPRINT_KEYS)
