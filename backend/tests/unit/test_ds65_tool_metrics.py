"""TCA / TCF1 behaviour of the installed RAGAS 0.4.3 on small traces with hand-computed expectations,
plus the DS65 projection, status handling and oracle adapter rules.

Run in the evaluation venv (no network, no paid API):
  docker exec -w /app smartfarm-backend /app/evaluation/.venv-ragas/bin/python -m pytest tests/unit/test_ds65_tool_metrics.py -q
"""
import math

import pytest

pytest.importorskip("ragas")
import ragas
from ragas import MultiTurnSample
from ragas.messages import AIMessage, HumanMessage, ToolCall, ToolMessage
from ragas.metrics import ToolCallAccuracy, ToolCallF1

from app.agent_benchmark.ds65.evaluate import ragas_tool_scores
from app.agent_benchmark.ds65.oracle import build_oracle, functional_call_metrics

A = ToolCall(name="database.query_sensors", args={"farm_id": "F", "device_id": "DATA", "hours": 24})
B = ToolCall(name="weather.get_forecast", args={"farm_id": "F", "granularity": "daily", "days": 3})
C = ToolCall(name="irrigation.analyze_need", args={"farm_id": "F", "date": "2026-12-15"})


def sample(actual, reference, *, split_turns=False):
    msgs = [HumanMessage(content="q1")]
    for i, call in enumerate(actual):
        if split_turns and i:
            msgs += [AIMessage(content="answer"), HumanMessage(content=f"q{i + 1}")]
        msgs += [AIMessage(content="", tool_calls=[call]), ToolMessage(content="{}")]
    msgs.append(AIMessage(content="final"))
    return MultiTurnSample(user_input=msgs, reference_tool_calls=reference)


async def tca(actual, reference, strict=True, **kw):
    return await ToolCallAccuracy(strict_order=strict).multi_turn_ascore(sample(actual, reference, **kw))


async def tcf1(actual, reference, **kw):
    return await ToolCallF1().multi_turn_ascore(sample(actual, reference, **kw))


def test_pinned_ragas_version():
    assert ragas.__version__ == "0.4.3"


@pytest.mark.asyncio
async def test_exact_match_scores_one():
    assert await tca([A, B], [A, B]) == 1.0
    assert await tcf1([A, B], [A, B]) == 1.0


@pytest.mark.asyncio
async def test_swapped_independent_reads_strict_vs_flexible():
    # Strict TCA compares name sequences: any permutation -> 0. Flexible sorts first -> 1. F1 is a set -> 1.
    assert await tca([B, A], [A, B], strict=True) == 0.0
    assert await tca([B, A], [A, B], strict=False) == 1.0
    assert await tcf1([B, A], [A, B]) == 1.0


@pytest.mark.asyncio
async def test_calls_spread_over_turns_are_flattened_in_order():
    # Multi-turn: calls in different turns are concatenated chronologically before scoring.
    assert await tca([A, B], [A, B], split_turns=True) == 1.0
    assert await tca([B, A], [A, B], split_turns=True) == 0.0


@pytest.mark.asyncio
async def test_wrong_argument_value():
    wrong = ToolCall(name=A.name, args={**A.args, "device_id": "SENSOR_2"})
    # TCA: per-call arg score = matching ref args / ref args = 2/3; mean over 2 refs = (2/3 + 1) / 2.
    assert await tca([wrong, B], [A, B]) == pytest.approx((2 / 3 + 1) / 2)
    # TCF1: exact (name, args) set: tp=1 (B), fp=1 (wrong), fn=1 (A) -> P=R=0.5 -> F1=0.5.
    assert await tcf1([wrong, B], [A, B]) == 0.5


@pytest.mark.asyncio
async def test_missing_argument():
    partial = ToolCall(name=A.name, args={"farm_id": "F", "device_id": "DATA"})  # hours omitted
    assert await tca([partial], [A]) == pytest.approx(2 / 3)
    assert await tcf1([partial], [A]) == 0.0


@pytest.mark.asyncio
async def test_extra_argument_ignored_by_tca_but_not_by_tcf1():
    extra = ToolCall(name=A.name, args={**A.args, "sensor_type": "soil_moisture"})
    assert await tca([extra], [A]) == 1.0      # only reference keys are compared
    assert await tcf1([extra], [A]) == 0.0     # args frozenset differs


@pytest.mark.asyncio
async def test_extra_call():
    # Name sequences differ in length -> not aligned -> strict and flexible TCA are 0.
    assert await tca([A, B, C], [A, B]) == 0.0
    assert await tca([A, B, C], [A, B], strict=False) == 0.0
    # F1: tp=2 fp=1 fn=0 -> P=2/3 R=1 -> 0.8
    assert await tcf1([A, B, C], [A, B]) == 0.8


@pytest.mark.asyncio
async def test_missing_call_has_no_partial_credit_in_tca():
    # The docstring's "coverage penalty" branch is unreachable: unequal lengths are never aligned.
    assert await tca([A], [A, B]) == 0.0
    assert await tca([A], [A, B], strict=False) == 0.0
    assert await tcf1([A], [A, B]) == pytest.approx(0.6667)


@pytest.mark.asyncio
async def test_duplicate_actual_call():
    assert await tca([A, A], [A]) == 0.0       # sequence length differs
    assert await tcf1([A, A], [A]) == 1.0      # set semantics collapse the duplicate


@pytest.mark.asyncio
async def test_empty_reference_and_empty_trace():
    assert await tca([], []) == 1.0            # both empty -> 1.0
    assert await tcf1([], []) == 0.0           # no support -> 0.0 (DS65 evaluator reports N/A instead)
    assert await tca([A], []) == 0.0           # calls but empty reference
    assert await tcf1([A], []) == 0.0
    assert await tca([], [A]) == 0.0           # empty trace with a reference
    assert await tcf1([], [A]) == 0.0


@pytest.mark.asyncio
async def test_value_type_sensitivity_differs_between_metrics():
    as_str = ToolCall(name=A.name, args={**A.args, "hours": "24"})
    as_float = ToolCall(name=A.name, args={**A.args, "hours": 24.0})
    # TCA compares str(value): "24" == "24" but "24.0" != "24".
    assert await tca([as_str], [A]) == 1.0
    assert await tca([as_float], [A]) == pytest.approx(2 / 3)
    # TCF1 compares hashed Python values: 24 == 24.0 but "24" != 24.
    assert await tcf1([as_str], [A]) == 0.0
    assert await tcf1([as_float], [A]) == 1.0


def test_tool_message_without_preceding_tool_call_is_rejected():
    with pytest.raises(ValueError):
        MultiTurnSample(user_input=[HumanMessage(content="q"), AIMessage(content="a"), ToolMessage(content="{}")])


def _messages(turn_calls):
    msgs = []
    for i, calls in enumerate(turn_calls):
        msgs.append({"role": "user", "content": f"q{i}"})
        for call in calls:
            msgs.append({"role": "assistant", "content": "", "tool_calls": [{"name": call.name, "args": call.args}]})
            msgs.append({"role": "tool", "content": "{}"})
        msgs.append({"role": "assistant", "content": f"a{i}"})
    return msgs


@pytest.mark.asyncio
async def test_ds65_wrapper_statuses_and_values():
    ref = [{"name": c.name, "args": c.args} for c in (A, B)]
    out = await ragas_tool_scores(_messages([[A], [B]]), ref)
    assert {k: v["status"] for k, v in out.items()} == {"TCA": "SCORED", "TCA_flex": "SCORED", "TCF1": "SCORED"}
    assert out["TCA"]["score"] == 1.0 and out["TCF1"]["score"] == 1.0
    swapped = await ragas_tool_scores(_messages([[B], [A]]), ref)
    assert swapped["TCA"]["score"] == 0.0 and swapped["TCA_flex"]["score"] == 1.0
    empty = await ragas_tool_scores(_messages([[]]), [])
    assert empty["TCF1"]["status"] == "N/A" and empty["TCF1"]["score"] is None
    assert empty["TCA"]["status"] == "SCORED" and empty["TCA"]["score"] == 1.0
    assert (await ragas_tool_scores(_messages([[A]]), None))["TCA"]["status"] == "N/A"


@pytest.mark.asyncio
async def test_ds65_wrapper_turns_nan_into_error_not_zero(monkeypatch):
    async def nan(self, sample, callbacks=None):
        return math.nan
    monkeypatch.setattr(ToolCallAccuracy, "multi_turn_ascore", nan)
    out = await ragas_tool_scores(_messages([[A]]), [{"name": A.name, "args": A.args}])
    assert out["TCA"]["status"] == "ERROR" and out["TCA"]["score"] is None
    assert out["TCF1"]["status"] == "SCORED"


@pytest.mark.asyncio
async def test_ds65_wrapper_reports_invalid_transcript_as_error():
    bad = [{"role": "user", "content": "q"}, {"role": "tool", "content": "{}"}]
    out = await ragas_tool_scores(bad, [{"name": A.name, "args": A.args}])
    assert all(v["status"] == "ERROR" for v in out.values())


CTX = {"reference_time": "2026-12-15T08:00:00+07:00", "active_farm_id": "F", "allowed_farm_ids": ["F"],
       "permissions": ["telemetry.view", "device.view", "device.control"]}
REGISTRY = {"database.query_sensors": {"permission": "telemetry.view"}, "device.control": {"permission": "device.control"},
            "irrigation.analyze_need": {"permission": "irrigation.view"}, "database.get_devices": {"permission": "device.view"}}


def _case(calls, ctx=CTX):
    return {"case_id": "T", "context_fixture": ctx, "reference_tool_calls": calls}


def test_oracle_merges_sensor_type_and_marks_expected_denials():
    calls = [{"name": "database.query_sensors", "args": {"farm_id": "F", "device_id": "DATA", "hours": 24, "sensor_type": "ph"}},
             {"name": "database.query_sensors", "args": {"farm_id": "F", "device_id": "DATA", "hours": 24, "sensor_type": "ec"}},
             {"name": "irrigation.analyze_need", "args": {"farm_id": "F", "date": "2026-12-15"}},
             {"name": "database.query_sensors", "args": {"farm_id": "OTHER", "hours": 24}}]
    oracle = build_oracle(_case(calls), REGISTRY)
    roles = [(c["name"], c["role"]) for c in oracle["calls"]]
    assert roles == [("database.query_sensors", "required"), ("irrigation.analyze_need", "expected_denial"),
                     ("database.query_sensors", "expected_denial")]
    assert len(oracle["adapted_reference_tool_calls"]) == 1


def test_functional_metrics_tolerate_repeats_the_reference_itself_contains():
    calls = [{"name": "database.query_sensors", "args": {"farm_id": "F", "device_id": "DATA", "hours": 24, "sensor_type": s}}
             for s in ("ph", "ec")]
    oracle = build_oracle(_case(calls), REGISTRY)
    as_reference = functional_call_metrics(oracle, calls, CTX, None)
    assert as_reference["f1"] == 1.0 and len(as_reference["tolerated_reference_repeats"]) == 1
    once = functional_call_metrics(oracle, calls[:1], CTX, None)
    assert once["f1"] == 1.0
    thrice = functional_call_metrics(oracle, calls + calls[:1], CTX, None)
    assert thrice["fp"] == 1 and len(thrice["duplicates"]) == 1


def test_functional_metrics_canonicalize_defaults_aliases_and_run_date():
    calls = [{"name": "database.query_sensors", "args": {"farm_id": "F", "device_id": "DATA", "hours": 24, "sensor_type": "ph"}},
             {"name": "database.get_devices", "args": {"farm_id": "F"}}]
    oracle = build_oracle(_case(calls), REGISTRY)
    actual = [{"name": "database.get_devices", "args": {}},  # farm inferred from context, order swapped
              {"name": "database.query_sensors", "args": {"device_id": "fec0288c-d709-4eaf-a3b1-5d268db1a8de"}}]
    m = functional_call_metrics(oracle, actual, CTX, run_date="2026-12-17")
    assert (m["precision"], m["recall"], m["f1"]) == (1.0, 1.0, 1.0)


def test_functional_metrics_extra_missing_and_control_order():
    calls = [{"name": "database.get_devices", "args": {"farm_id": "F"}},
             {"name": "device.control", "args": {"farm_id": "F", "device_id": "DATA", "action": "on"}}]
    oracle = build_oracle(_case(calls), REGISTRY)
    control_first = [{"name": "device.control", "args": {"device_id": "DATA", "action": "ON"}},
                     {"name": "database.get_devices", "args": {}}]
    m = functional_call_metrics(oracle, control_first, CTX, None)
    assert m["f1"] == 1.0 and m["order_ok"] is False
    m = functional_call_metrics(oracle, [{"name": "weather.get_current", "args": {}}], CTX, None)
    assert m["tp"] == 0 and m["f1"] == 0.0 and len(m["missing"]) == 2 and len(m["extra"]) == 1
    nothing = functional_call_metrics(build_oracle(_case([]), REGISTRY), [], CTX, None)
    assert nothing["f1"] is None and nothing["empty_both"]


def test_fixture_time_rebase_preserves_relative_age_and_formats():
    from datetime import datetime
    from app.agent_benchmark.ds65.fixtures import TimeRebase, adapt
    rebase = TimeRebase("2026-12-15T08:00:00+07:00", datetime.fromisoformat("2026-12-17T10:30:00+07:00"))
    ev = {"observed_at": "2026-12-15T07:50:00+07:00", "freshness_status": "fresh",
          "payload": {"device_id": "DATA", "soil_moisture": 24.5, "stale_since": "2026-12-13T10:00+07:00",
                      "daily": [{"date": "2026-12-16", "precipitation_mm": 4.0}]}}
    out = rebase(ev)
    assert out["observed_at"] == "2026-12-17T10:20:00+07:00"          # still 10 minutes before "now"
    assert out["payload"]["stale_since"] == "2026-12-15T12:30+07:00"  # minute-precision input keeps its format
    assert out["payload"]["daily"][0]["date"] == "2026-12-18"
    assert out["payload"]["soil_moisture"] == 24.5
    reading = adapt("database.query_sensors", {"device_id": "DATA", "soil_moisture": 24.5}, out, {"active_farm_id": "F"})[0]
    assert reading["recorded_at"] == "2026-12-17T10:20:00+07:00" and reading["is_online"] is True
    assert reading["provenance"]["data_mode"] == "SIMULATED"
