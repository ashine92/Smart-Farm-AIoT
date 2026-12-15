"""Export auditable per-scenario Agent65 call and evaluator error analysis."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def flatten(value, prefix=""):
    if isinstance(value, dict):
        return {key: item for child, val in value.items()
                for key, item in flatten(val, f"{prefix}.{child}" if prefix else child).items()}
    if isinstance(value, list):
        return {key: item for index, val in enumerate(value)
                for key, item in flatten(val, f"{prefix}[{index}]").items()}
    return {prefix: value}


def call_diffs(expected, actual):
    diffs = []
    for index in range(max(len(expected), len(actual))):
        exp = expected[index] if index < len(expected) else None
        got = actual[index] if index < len(actual) else None
        if exp is None or got is None:
            diffs.append({"index": index, "kind": "missing_call" if got is None else "extra_call",
                          "expected": exp, "actual": got})
            continue
        if exp.get("name") != got.get("name"):
            diffs.append({"index": index, "kind": "tool_name_mismatch",
                          "expected": exp.get("name"), "actual": got.get("name")})
        exp_args, got_args = flatten(exp.get("args", {})), flatten(got.get("args", {}))
        for key in sorted(set(exp_args) | set(got_args)):
            if exp_args.get(key, object()) != got_args.get(key, object()):
                diffs.append({"index": index, "kind": "argument_mismatch", "path": key,
                              "expected": exp_args.get(key), "actual": got_args.get(key)})
    return diffs


def categories(case, expected, actual, diffs, metric_items):
    labels = set()
    kinds = {d["kind"] for d in diffs}
    if "tool_name_mismatch" in kinds or "missing_call" in kinds or "extra_call" in kinds:
        labels.add("tool_selection")
    if "argument_mismatch" in kinds:
        labels.add("parameter")
    if case.get("group") == "multi_turn" and diffs:
        labels.add("memory_candidate")
    if expected and not actual:
        labels.add("routing_or_no_execution")
    if any(item.get("status") in {"BLOCKED", "ERROR", "N/A"} for item in metric_items.values()):
        labels.add("evaluator_or_metric_coverage")
    return sorted(labels)


def main(run: Path, scores_tag: str, output: Path):
    manifest = read(run / "manifest.json")
    score_dir = run / "scores" / scores_tag
    rows = []
    for case in manifest["cases"]:
        cid = case["case_id"]
        capture_path, score_path = run / cid / "capture.json", score_dir / f"{cid}.json"
        capture = read(capture_path) if capture_path.exists() else {}
        scored = read(score_path) if score_path.exists() else {}
        actual = [call for message in capture.get("messages", [])
                  for call in message.get("tool_calls", [])]
        expected = case.get("reference_tool_calls", [])
        diffs = call_diffs(expected, actual)
        metric_items = scored.get("metrics", {})
        rows.append({
            "case_id": cid, "group": case.get("group"), "title": case.get("title"),
            "capture_status": capture.get("status", "MISSING"),
            "reference_review_status": case.get("reference_review_status", manifest.get("reference_review_status")),
            "reference_goal": case.get("reference_goal"), "reference_topics": case.get("reference_topics", []),
            "expected_tool_calls": expected, "actual_tool_calls": actual,
            "call_sequence_exact_match": not diffs, "call_diffs": diffs,
            "error_categories": categories(case, expected, actual, diffs, metric_items),
            "metrics": metric_items, "evidence_completeness": capture.get("evidence_completeness", []),
            "unexpected_tools": capture.get("unexpected_tools", []),
            "response": capture.get("response", ""), "capture_sha256": capture.get("record_sha256"),
            "score_capture_sha256": scored.get("capture_sha256"),
            "score_provenance_ok": bool(capture.get("record_sha256") and
                                         capture.get("record_sha256") == scored.get("capture_sha256")),
            "physical_outcome": scored.get("physical_outcome", capture.get("physical_outcome")),
        })

    output.mkdir(parents=True, exist_ok=False)
    (output / "cases.json").write_text(json.dumps({
        "scope": "offline_error_analysis_existing_capture_and_scores",
        "run": str(run), "scores_tag": scores_tag,
        "manifest_sha256": manifest.get("manifest_sha256"),
        "case_count": len(rows), "cases": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = ["case_id", "group", "title", "capture_status", "reference_review_status",
               "call_sequence_exact_match", "error_categories", "expected_tool_calls", "actual_tool_calls",
               "call_diffs", "metrics", "score_provenance_ok", "physical_outcome", "response"]
    with (output / "cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(row[k], ensure_ascii=False) if isinstance(row[k], (dict, list)) else row[k]
                             for k in columns})

    error_counts = Counter(label for row in rows for label in row["error_categories"])
    metric_counts = {metric: dict(Counter(item.get("status", "MISSING")
                            for row in rows for item in [row["metrics"].get(metric, {})]))
                     for metric in ("TA", "TCA", "TCF1", "AGA")}
    summary = {
        "scope": "Existing captures and exploratory scores only; not a new evaluation",
        "case_count": len(rows), "exact_call_sequence_matches": sum(r["call_sequence_exact_match"] for r in rows),
        "call_sequence_mismatches": sum(not r["call_sequence_exact_match"] for r in rows),
        "score_capture_provenance_matches": sum(r["score_provenance_ok"] for r in rows),
        "error_category_case_counts": {label: sum(label in r["error_categories"] for r in rows)
                                       for label in sorted(error_counts)},
        "metric_status_counts": metric_counts,
        "reference_status_counts": dict(Counter(str(r["reference_review_status"]) for r in rows)),
        "limitations": [
            "Reference calls are unapproved draft/exploratory oracles, so mismatches identify disagreements, not proven agent defects.",
            "memory_candidate is a screening label for multi-turn mismatches; confirm with turn-by-turn trace and context before assigning root cause.",
            "No independent evaluator adjudication was performed; metric BLOCKED/ERROR/N/A is reported as evaluator coverage, not model failure.",
            "This analysis reads persisted captures/scores and sends no API requests.",
        ],
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--scores-tag", default="v4-exploratory-initial")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(main(args.run, args.scores_tag, args.out), ensure_ascii=False, indent=2))
